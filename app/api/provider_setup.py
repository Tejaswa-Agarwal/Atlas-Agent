"""Browser-managed credentials for approved free routes."""
import asyncio
import json
import re

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field, SecretStr

from app.api.admin import apply_sampling, load_preferences
from app.api.team import Actor, Approval
from app.config import AI_HORDE_BASE, DEFAULTS, ProviderConfig, ai_horde_route
from app.core.team import row
from app.providers.base import ProviderError
from app.providers.capabilities import model_profile
from app.providers.compatible import CompatibleProvider
from app.providers.ollama import OllamaProvider
from app.providers.gemini import GeminiProvider
from app.providers.ai_horde import AIHordeProvider
from app.providers.custom import reserved_custom_keys, other_custom_keys, seal_custom_key, unseal_custom_key

routes=APIRouter(prefix="/v1/provider-setup",tags=["Provider setup"])


def eligible(name,model):
    return model==DEFAULTS[name][1] or (name=="openrouter" and bool(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+:free",model)))


class Edit(Approval):
    base_url:str=Field(max_length=256)
    model:str=Field(min_length=1,max_length=160)
    key:SecretStr | None=Field(default=None,min_length=1,max_length=1024)
    enabled:bool=True


async def current(state,name):
    if name == "ollama" and (ollama := state.settings.ollama_route):
        saved = await row(state.db, "SELECT base_url,model,enabled FROM managed_providers WHERE name='ollama'")
        enabled = bool(saved[2]) if saved and saved[:2] == ollama else True
        return *ollama, None, enabled
    route = state.settings.credential_routes.get(name)
    if route or name == "aihorde":
        saved = await row(state.db, "SELECT base_url,model,encrypted_key,enabled FROM managed_providers WHERE name=?", (name,))
        if name == "aihorde" and route is None:
            route = (ai_horde_route(saved[1]) if saved else None) or (AI_HORDE_BASE, "")
        key = unseal_custom_key(state.vault, name, route, saved[2]) if saved and saved[:2] == route else None
        if key and key in await reserved_custom_keys(state.db, state.vault, state.settings):
            key = None
        return *route, key, bool(key and saved[3])
    if name not in DEFAULTS:
        raise HTTPException(404,"Unknown provider")
    env=next((p for p in state.settings.providers if p.name==name),None)
    saved=await row(state.db,"SELECT base_url,model,encrypted_key,enabled FROM managed_providers WHERE name=?",(name,))
    base,model=DEFAULTS[name]
    if saved:
        base,model,encrypted,enabled=saved
        key=SecretStr(state.vault.decrypt(encrypted).decode()) if encrypted else (env.key if env else None)
        return base,model,key,bool(enabled)
    return (env.base_url,env.model,env.key,True) if env else (base,model,None,False)


@routes.get("")
async def catalog(request:Request,actor:Actor,include_capabilities:bool=False):
    actor.require("owner","admin")
    result=[]
    settings = request.app.state.settings
    names = dict.fromkeys((*DEFAULTS, *settings.credential_routes, "aihorde"))
    if settings.ollama_route:
        names["ollama"] = None
    for name in names:
        base,model,key,enabled=await current(request.app.state,name)
        item = {"name":name,"base_url":base,"model":model,"has_key":bool(key),"enabled":enabled}
        if name == "aihorde":
            item["model_locked"] = bool(settings.ai_horde_model)
        if include_capabilities:
            item["profile"] = model_profile(name, base, model)
        result.append(item)
    return result


@routes.put("/{name}")
async def edit(name:str,data:Edit,request:Request,actor:Actor):
    actor.require("owner","admin")
    state=request.app.state
    if name == "ollama" and (ollama := state.settings.ollama_route):
        if (data.base_url.rstrip("/"), data.model) != ollama or data.key is not None:
            raise HTTPException(422, "Use the approved local Ollama endpoint and model without a key")
        async with state.routing_lock:
            async with state.team.change(actor, "configure_provider", name, ("owner", "admin")) as db:
                await db.execute("""INSERT INTO managed_providers VALUES('ollama',?,?,NULL,?)
                    ON CONFLICT(name) DO UPDATE SET base_url=excluded.base_url,model=excluded.model,
                    enabled=excluded.enabled,encrypted_key=NULL""", (*ollama, data.enabled))
            await load_preferences(state)
            state.router.reset_provider(name)
        return {"saved": True}
    custom = state.settings.credential_routes.get(name)
    if name == "aihorde" and not state.settings.ai_horde_model:
        custom = ai_horde_route(data.model)
        if custom is None:
            raise HTTPException(422, "Enter an AI Horde chat model ID from the catalog")
    if custom:
        if (data.base_url.rstrip("/"), data.model) != custom:
            raise HTTPException(422, "Use the deployment-approved endpoint and model")
        await save_custom(state, actor, name, custom, data)
        return {"saved": True}
    if name not in DEFAULTS or data.base_url.rstrip("/")!=DEFAULTS[name][0] or not eligible(name,data.model):
        raise HTTPException(422,"Choose an approved free model and its official endpoint")
    async with state.routing_lock:
        _,_,key,_=await current(state,name)
        if data.enabled and not (data.key or key):
            raise HTTPException(422,"Enter a provider key to enable this route")
        if data.key and data.key in await other_custom_keys(state.db, state.vault, state.settings):
            raise HTTPException(422, "Use a dedicated key for this route")
        encrypted=state.vault.encrypt(data.key.get_secret_value().encode()) if data.key else None
        async with state.team.change(actor,"configure_provider",name,("owner","admin")) as db:
            await db.execute("""INSERT INTO managed_providers VALUES(?,?,?,?,?)
                ON CONFLICT(name) DO UPDATE SET base_url=excluded.base_url,model=excluded.model,
                enabled=excluded.enabled,encrypted_key=coalesce(excluded.encrypted_key,managed_providers.encrypted_key)""",
                (name,DEFAULTS[name][0],data.model,encrypted,data.enabled))
        await load_preferences(state)
        state.router.reset_provider(name)
    return {"saved":True}


async def save_custom(state, actor, name, route, data):
    async with state.routing_lock:
        base, model, saved_key, _ = await current(state, name)
        key = data.key or (saved_key if (base, model) == route else None)
        if data.enabled and not key:
            raise HTTPException(422, "Save a dedicated key to enable this route")
        if key:
            if not re.fullmatch(r"[!-~]{1,1024}", key.get_secret_value()):
                raise HTTPException(422, "Use a printable API key with no spaces")
            other_keys = await reserved_custom_keys(state.db, state.vault, state.settings)
            other_keys += await other_custom_keys(state.db, state.vault, state.settings, exclude=name)
            if key in other_keys:
                raise HTTPException(422, "Use a dedicated key for this route")
        encrypted = seal_custom_key(state.vault, name, route, key) if key else None
        async with state.team.change(actor, "configure_provider", name, ("owner", "admin")) as db:
            await db.execute("""INSERT INTO managed_providers VALUES(?,?,?,?,?)
                ON CONFLICT(name) DO UPDATE SET base_url=excluded.base_url,model=excluded.model,
                enabled=excluded.enabled,encrypted_key=excluded.encrypted_key""", (name, *route, encrypted, data.enabled))
        await load_preferences(state)
        state.router.reset_provider(name)


@routes.delete("/{name}")
async def remove_custom(name: str, data: Approval, request: Request, actor: Actor):
    state = request.app.state
    actor.require("owner", "admin")
    if name != "aihorde" and name not in state.settings.credential_routes:
        raise HTTPException(404, "Unknown managed provider")
    async with state.routing_lock:
        async with state.team.change(actor, "remove_provider", name, ("owner", "admin")) as db:
            await db.execute("DELETE FROM managed_providers WHERE name=?", (name,))
            await db.execute("DELETE FROM provider_preferences WHERE name=?", (name,))
            await db.execute("DELETE FROM provider_sampling WHERE name=?", (name,))
        await load_preferences(state)
        state.router.reset_provider(name)
    return {"removed": True}


def local_provider(state, model, base, max_tokens=1024):
    return OllamaProvider(
        ProviderConfig("ollama", base, model, SecretStr(""), max_tokens, state.router.timeout_seconds),
        state.custom_provider_client,
    )


@routes.post("/{name}/test")
async def test_connection(name:str,request:Request,actor:Actor):
    actor.require("owner","admin")
    state=request.app.state
    base,model,key,_=await current(state,name)
    if not key and name != "ollama":
        raise HTTPException(422,"Save a provider key first")
    preference = await row(state.db, "SELECT max_tokens FROM provider_preferences WHERE name=?", (name,))
    env = next((p for p in state.settings.providers if p.name == name), None)
    max_tokens = preference[0] if preference else (env.max_tokens if env else 1024)
    client = state.custom_provider_client if name in state.settings.custom_free_routes else state.tool_client
    adapter = {"gemini": GeminiProvider, "aihorde": AIHordeProvider}.get(name, CompatibleProvider)
    if name == "ollama":
        provider = local_provider(state, model, base, max_tokens)
    else:
        timeout = state.router.timeout_seconds if name == "aihorde" else 15
        config = await apply_sampling(state.db, ProviderConfig(name, base, model, key, max_tokens, timeout))
        provider = adapter(config, client)
    try:
        await provider.complete([{"role":"user","content":"Reply with OK."}],[])
    except ProviderError as exc:
        raise HTTPException(502,"Provider test failed: "+exc.kind) from None
    return {"ok":True,"model":model}


@routes.get("/openrouter/free-quota")
async def free_quota(request: Request, response: Response, actor: Actor):
    actor.require("owner", "admin")
    state = request.app.state
    _, _, key, _ = await current(state, "openrouter")
    if not key:
        raise HTTPException(422, "Save an OpenRouter API key first")

    # This request contains a credential. Pin the destination and refuse redirects.
    url = DEFAULTS["openrouter"][0] + "/key"
    try:
        async with asyncio.timeout(10), state.tool_client.stream(
            "GET", url, headers={"Authorization": "Bearer " + key.get_secret_value()}, follow_redirects=False
        ) as upstream:
            upstream.raise_for_status()
            payload = bytearray()
            async for chunk in upstream.aiter_bytes(8192):
                payload.extend(chunk)
                if len(payload) > 64 * 1024:
                    raise ValueError("Quota response too large")
        data = json.loads(payload)["data"]
        if not isinstance(data, dict):
            raise ValueError("Invalid quota response")
    except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError):
        raise HTTPException(502, "OpenRouter quota lookup failed") from None

    reported = data.get("free_model_daily_requests")
    daily = {}
    if isinstance(reported, dict):
        for field in ("limit", "remaining", "used"):
            value = reported.get(field)
            if type(value) is int and 0 <= value <= 2**53 - 1:
                daily[field] = value
    response.headers["Cache-Control"] = "no-store"
    return {"daily_requests": daily or None}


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


@routes.get("/{name}/models")
async def models(name:str,request:Request,actor:Actor,include_capabilities:bool=False):
    actor.require("owner","admin")
    state=request.app.state
    base,model,key,_=await current(state,name)
    if name == "ollama":
        try:
            local_models = await local_provider(state, model, base).models()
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
            result["capabilities"] = catalog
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
        async with client.stream("GET", base+"/models",
                headers={"Authorization": "Bearer "+key.get_secret_value()} if key else {}, follow_redirects=False) as res:
            res.raise_for_status()
            content=bytearray()
            async for part in res.aiter_bytes(16384):
                content.extend(part)
                if len(content)>4*1024*1024:
                    raise ValueError
        entries = json.loads(content)["data"]
        if not isinstance(entries, list):
            raise ValueError
        discovered = {}
        limits = {}
        for entry in entries:
            model = entry.get("id") if isinstance(entry, dict) else None
            if isinstance(model, str) and len(model) <= 160 and (
                eligible(name, model) if name in DEFAULTS else model == state.settings.credential_routes[name][1]
            ):
                discovered[model] = model_capabilities(entry)
                if include_capabilities and name == "openrouter" and model != DEFAULTS["openrouter"][1]:
                    if model_limits := catalog_token_limits(entry):
                        limits[model] = model_limits
    except Exception:
        raise HTTPException(502,"Model discovery unavailable. Enter an approved model ID manually.") from None
    result = {"models": sorted(discovered)}
    if include_capabilities:
        result["capabilities"] = discovered
        if limits:
            result["limits"] = limits
    return result
