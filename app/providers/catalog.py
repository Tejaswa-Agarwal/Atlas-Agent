"""Provider-native catalogs and policy for selecting chat models."""
import asyncio
import copy
from dataclasses import replace
import json
import re
from time import monotonic

from fastapi import HTTPException
import httpx
from pydantic import SecretStr

from app.config import AI_HORDE_BASE, DEFAULTS, ProviderConfig, ai_horde_route
from app.providers.ai_horde import AIHordeProvider
from app.providers.base import ProviderError
from app.providers.capabilities import accepts_images
from app.providers.gemini import GeminiProvider
from app.providers.ollama import OllamaProvider


def eligible(name, model):
    return isinstance(model, str) and (model == DEFAULTS[name][1] or (
        name == "openrouter" and bool(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+:free", model))
    ))


def model_capabilities(entry):
    # Catalog fields are provider claims. Missing or malformed fields carry no evidence.
    architecture = entry.get("architecture")
    modalities = architecture.get("input_modalities") if isinstance(architecture, dict) else None
    parameters = entry.get("supported_parameters")
    has_modalities = isinstance(modalities, list) and bool(modalities) and all(isinstance(item, str) for item in modalities)
    has_parameters = isinstance(parameters, list) and all(isinstance(item, str) for item in parameters)
    return {
        "images": "image" in modalities if has_modalities else None,
        "tools": "tools" in parameters if has_parameters else None,
        # Some catalogs omit transport options even when streaming works.
        "streaming": True if has_parameters and "stream" in parameters else None,
    }


def catalog_token_limits(entry):
    top_provider = entry.get("top_provider")
    output = top_provider.get("max_completion_tokens") if isinstance(top_provider, dict) else None
    return {
        field: value
        for field, value in (("context_tokens", entry.get("context_length")), ("output_tokens", output))
        if type(value) is int and 0 < value <= 2**53 - 1
    }


async def discover_models(state, name, base, model, key, *, include_capabilities=False):
    if name == "ollama":
        try:
            config = ProviderConfig(name, base, model, SecretStr(""), timeout_seconds=state.router.timeout_seconds)
            local_models = await OllamaProvider(config, state.custom_provider_client).models()
        except ProviderError as exc:
            raise HTTPException(502, "Ollama model discovery failed: " + exc.kind) from None
        result = {"models": [model] if model in local_models else []}
        if include_capabilities:
            result["capabilities"] = {}
        return result
    if name == "aihorde":
        try:
            provider = AIHordeProvider(ProviderConfig(name, base, model, SecretStr("")), state.tool_client)
            catalog = await provider.models()
        except (ProviderError, TimeoutError):
            raise HTTPException(502, "AI Horde chat model discovery is unavailable") from None
        result = {"models": sorted(catalog)}
        if include_capabilities:
            result["capabilities"] = {model: info["capabilities"] for model, info in catalog.items()}
            result["availability"] = {model: info["availability"] for model, info in catalog.items()}
            if supported := [model for model, info in catalog.items() if info["json_schema"]]:
                result["structured_models"] = supported
        return result
    if name == "gemini":
        if not key:
            raise HTTPException(422, "Save a Gemini API key first")
        try:
            provider = GeminiProvider(ProviderConfig(name, base, model, key), state.tool_client)
            methods = await provider.generation_methods()
        except ProviderError as exc:
            raise HTTPException(502, "Gemini model discovery failed: " + exc.kind) from None
        supported = bool(methods & {"generateContent", "streamGenerateContent"})
        result = {"models": [model] if supported else []}
        if include_capabilities:
            result["capabilities"] = {model: {
                "images": None, "tools": None, "streaming": True if "streamGenerateContent" in methods else None,
            }} if supported else {}
        return result
    client = state.custom_provider_client if name in state.settings.custom_free_routes else state.tool_client
    try:
        headers = {"Authorization": "Bearer " + key.get_secret_value()} if key else {}
        async with client.stream("GET", base + "/models", headers=headers, follow_redirects=False) as res:
            res.raise_for_status()
            content = bytearray()
            async for part in res.aiter_bytes(16384):
                content.extend(part)
                if len(content) > 4 * 1024 * 1024:
                    raise ValueError
        entries = json.loads(content)["data"]
        if not isinstance(entries, list):
            raise ValueError
        discovered = {}
        limits = {}
        structured = []
        for entry in entries:
            candidate = entry.get("id") if isinstance(entry, dict) else None
            if isinstance(candidate, str) and len(candidate) <= 160 and (
                eligible(name, candidate) if name in DEFAULTS else candidate == model
            ):
                discovered[candidate] = model_capabilities(entry)
                if isinstance(entry.get("supported_parameters"), list) and "structured_outputs" in entry["supported_parameters"]:
                    structured.append(candidate)
                if include_capabilities and name == "openrouter" and candidate != DEFAULTS["openrouter"][1]:
                    if model_limits := catalog_token_limits(entry):
                        limits[candidate] = model_limits
    except (httpx.HTTPError, ValueError, KeyError, TypeError, RecursionError):
        raise HTTPException(502, "Model discovery unavailable. Enter an approved model ID manually.") from None
    result = {"models": sorted(discovered)}
    if include_capabilities:
        result["capabilities"] = discovered
        if structured:
            result["structured_models"] = structured
        if limits:
            result["limits"] = limits
    return result


class ChatCatalog:
    """One bounded, short-lived snapshot per provider, shared by chat scopes."""

    def __init__(self, state):
        self.state = state
        self.entries = {}
        self.locks = {}
        self.slots = asyncio.Semaphore(3)

    @staticmethod
    def identity(provider):
        cfg = provider.config
        return cfg.base_url, cfg.model, cfg.key

    def cached(self, provider):
        item = self.entries.get(provider.name)
        if item and item[0] == self.identity(provider) and item[1] > monotonic():
            return item[2]
        return None

    async def models(self, provider):
        lock = self.locks.setdefault(provider.name, asyncio.Lock())
        async with lock:
            if (cached := self.cached(provider)) is not None:
                return cached
            cfg = provider.config
            async with self.slots:
                try:
                    async with asyncio.timeout(5):
                        raw = await discover_models(self.state, provider.name, cfg.base_url, cfg.model, cfg.key,
                                                    include_capabilities=True)
                except (HTTPException, TimeoutError, ProviderError, RecursionError):
                    raw = {"models": [], "unavailable": True}
            ttl = 15 if raw.get("unavailable") or provider.name == "aihorde" else 60
            self.entries[provider.name] = (self.identity(provider), monotonic() + ttl, raw)
            return raw

    def can_browse(self, provider):
        cfg = provider.config
        return (
            (provider.name == "openrouter" and cfg.base_url == DEFAULTS["openrouter"][0])
            or (provider.name == "aihorde" and cfg.base_url == AI_HORDE_BASE
                and not self.state.settings.ai_horde_model)
        )

    async def entries_for(self, provider, managed):
        catalog = await self.models(provider)
        listed = set(catalog["models"])
        candidates = [provider.model]
        if not managed and self.can_browse(provider):
            candidates.extend(model for model in catalog["models"] if model != provider.model)
        availability = catalog.get("availability", {})
        return {
            "provider": provider.name,
            "status": "unavailable" if catalog.get("unavailable") else "live",
            "models": [
                {"id": model, "configured": model == provider.model, "listed": model in listed,
                 "images": self.image_support(provider, model), **catalog.get("limits", {}).get(model, {}),
                 **({"availability": availability[model]} if model in availability else {})}
                for model in candidates
                if provider.name != "aihorde" or model in listed
            ],
        }

    def image_support(self, provider, model=None):
        model = model or provider.model
        known = accepts_images(provider.name, model)
        if known is not None:
            return known
        return (self.cached(provider) or {}).get("capabilities", {}).get(model, {}).get("images")

    async def select(self, provider, model, *, managed=False):
        if provider.model == model:
            return provider
        if not model or managed or not self.can_browse(provider):
            return None
        if provider.name == "openrouter":
            allowed = eligible(provider.name, model)
        else:
            allowed = ai_horde_route(model) and model in (await self.models(provider))["models"]
        if not allowed:
            return None
        # Alternate models share the already authorized endpoint and request-local limits.
        adapter = copy.copy(provider)
        adapter.config = replace(provider.config, model=model)
        adapter.model = model
        return adapter
