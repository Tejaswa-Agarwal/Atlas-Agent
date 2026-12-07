"""Pinned AI Horde queued chat adapter."""
import asyncio
import json
from uuid import UUID, uuid4

import httpx

from app.config import AI_HORDE_BASE, ai_horde_route
from app.providers.base import AssistantTurn, ProviderError
from app.providers.compatible import failure, retry_delay

MAX_OUTPUT = 16_384
MAX_BODY = 2 * 1024 * 1024
CLIENT_AGENT = "Atlas:0.9.3:github.com/Tejaswa-Agarwal/Atlas-Agent"
POLL_SECONDS = 1.0
HORDEREJECTIONS = {
    "NoEligibleWorker": ("not_found", "No eligible worker"),
    "UnknownChatModel": ("not_found", "Unknown chat model"),
    "UnsupportedChatParameter": ("unsupported", "Unsupported chat parameter"),
    "ChatRequestConflict": ("unsupported", "Conflicting chat fields"),
    "ChatPromptTooLong": ("decision_rejected", "Prompt exceeds the eligible worker context"),
    "InvalidAPIKey": ("credentials", "Invalid API key"),
    "KudosUpfront": ("billing", "Insufficient kudos for submission"),
}
CHAT_ERRORS = {
    "not_found": "AI Horde has no eligible worker for this request. Choose another model or try Automatic route.",
    "queue_timeout": "AI Horde timed out waiting for a reply. Try another model or Automatic route.",
    "worker_fault": "An AI Horde worker failed to complete the request. Try another model or Automatic route.",
    "truncated": "AI Horde reached the model’s output limit before completing the reply.",
    "empty": "AI Horde returned no visible reply. Try another model or increase the output limit.",
    "interrupted": "AI Horde did not confirm the request. Try again in a moment.",
    "credentials": "AI Horde rejected the saved API key. Ask an administrator to check the provider settings.",
    "rate_limit": "AI Horde is rate-limiting this route. Try again later or choose another provider.",
    "billing": "AI Horde refused the request because the account lacks the required quota.",
    "unsupported": "AI Horde could not serve this request with the selected features.",
    "rejected": "AI Horde rejected the request.",
}


def chat_error(kind):
    return CHAT_ERRORS.get(kind, "AI Horde could not complete the request. Try another model or Automatic route.")


def catalog_count(value):
    if type(value) in (int, float) and 0 <= value <= 2**53 - 1 and value % 1 == 0:
        return int(value)
    return None


class AIHordeProvider:
    def __init__(self, config, client):
        self.name = config.name
        self.model = config.model
        self.config = config
        self.client = client

    async def request(self, method, path, *, submit=False, **kwargs):
        if self.config.base_url != AI_HORDE_BASE:
            raise ProviderError("protocol")
        headers = {"Client-Agent": CLIENT_AGENT}
        if submit:
            headers["apikey"] = self.config.key.get_secret_value()
        try:
            async with self.client.stream(method, AI_HORDE_BASE + path, headers=headers,
                                          follow_redirects=False, timeout=min(15, self.config.timeout_seconds),
                                          **kwargs) as response:
                data = bytearray()
                async for chunk in response.aiter_bytes(8192):
                    data.extend(chunk)
                    if len(data) > MAX_BODY:
                        raise ProviderError("protocol")
                if not response.is_success:
                    # Inspect only the fixed return code. Provider messages can contain user data.
                    if response.status_code in (400, 403, 404):
                        try:
                            rc = json.loads(data).get("rc")
                        except (ValueError, AttributeError):
                            rc = None
                        if isinstance(rc, str) and rc in HORDEREJECTIONS:
                            kind, detail = HORDEREJECTIONS[rc]
                            raise ProviderError(kind, detail=f"AI Horde {method} HTTP {response.status_code}: {detail}.")
                    if self.config.decision_mode and response.status_code in (400, 413, 422):
                        raise ProviderError("decision_rejected", detail=f"AI Horde {method} returned HTTP {response.status_code}.")
                    raise failure(response.status_code, retry_delay(response.headers.get("Retry-After", "")))
                return json.loads(data)
        except httpx.TimeoutException:
            raise ProviderError("interrupted" if submit else "timeout") from None
        except httpx.RequestError:
            # A lost submission response can leave a queued request whose ID we never received.
            raise ProviderError("interrupted" if submit else "network") from None
        except (ValueError, TypeError):
            raise ProviderError("protocol") from None

    async def models(self):
        async with asyncio.timeout(self.config.timeout_seconds):
            items = await self.request("GET", "/status/models", params={"type": "text", "chat": "true"})
        if not isinstance(items, list):
            raise ProviderError("protocol")
        models = {}
        for item in items:
            if not isinstance(item, dict):
                continue
            name, offer = item.get("name"), item.get("chat")
            if not isinstance(name, str) or not ai_horde_route(name) or not isinstance(offer, dict):
                continue
            workers = catalog_count(offer.get("workers"))
            if not workers:
                continue
            features = offer.get("features")
            models[name] = {
                "capabilities": {"images": False, "streaming": False,
                                 "tools": "tools" in features if isinstance(features, list) else None},
                "availability": {"workers": workers, "queued_jobs": catalog_count(item.get("jobs")),
                                 "eta_seconds": catalog_count(item.get("eta"))},
                "json_schema": isinstance(features, list) and "json_schema" in features,
            }
        return models

    @staticmethod
    def final(status, tools):
        try:
            generation = status["generations"][0]
            if generation["finish_reason"] == "content_filter":
                raise ProviderError("rejected")
            message = generation["message"]
            if message.get("role") != "assistant":
                raise ValueError
            reason = generation["finish_reason"]
            actual = generation.get("model")
            turn = AssistantTurn(content=message.get("content"), tool_calls=message.get("tool_calls") or [],
                                 truncated=reason == "length", finish_reason=reason if reason in ("stop", "length", "tool_calls") else None,
                                 actual_model=actual if isinstance(actual, str) and "://" not in actual and ai_horde_route(actual) else None,
                                 reasoning_only=not message.get("content") and bool(message.get("reasoning_content")))
            if turn.tool_calls and (not tools or len({call.id for call in turn.tool_calls}) != len(turn.tool_calls)):
                raise ValueError
            counts = (generation.get("prompt_tokens"), generation.get("completion_tokens"))
            if all(type(count) is int and 0 <= count <= 100000000 for count in counts):
                turn.reported_tokens = counts
            return turn
        except (KeyError, IndexError, TypeError, AttributeError, ValueError):
            raise ProviderError("protocol") from None

    async def complete(self, messages, tools):
        if self.config.max_tokens < 16 or any(isinstance(message["content"], list) for message in messages):
            raise ProviderError("unsupported")
        path = None
        done = False
        try:
            async with asyncio.timeout(self.config.timeout_seconds):
                queued = await self.request("POST", "/generate/chat/async", submit=True, json={
                    "model": self.model, "messages": messages, "max_tokens": min(self.config.max_tokens, MAX_OUTPUT),
                    "horde": {"operation_key": str(uuid4()), "trusted_workers": True,
                              "validated_backends": True, "context_fit": "grow" if self.config.decision_mode else "reject", "availability_mode": "wait",
                              "include_reasoning": False},
                    **({"response_format": {"type": "json_schema", "json_schema": {
                        "name": "atlas_decision", "schema": self.config.decision_schema, "strict": True}}}
                       if self.config.decision_schema else {}),
                    **({"tools": tools} if tools else {}),
                })
                path = "/generate/chat/status/" + str(UUID(queued["id"]))
                while True:
                    try:
                        status = await self.request("GET", path)
                    except ProviderError as exc:
                        if exc.kind not in {"timeout", "network", "server"}:
                            raise
                        await asyncio.sleep(POLL_SECONDS)
                        continue
                    if status.get("faulted") is True:
                        done = True
                        raise ProviderError("worker_fault", detail="AI Horde reported a terminal worker fault.")
                    if status.get("done") is True:
                        done = True
                        turn = self.final(status, tools)
                        if not self.config.decision_mode and not turn.tool_calls:
                            if turn.truncated:
                                raise ProviderError("truncated")
                            if not turn.content or not turn.content.strip():
                                raise ProviderError("empty")
                        return turn
                    if status.get("is_possible") is False and status.get("impossible_reason") and not status.get("processing"):
                        raise ProviderError("not_found", detail="No active AI Horde worker met the request’s capability or context requirements.")
                    await asyncio.sleep(POLL_SECONDS)
        except TimeoutError:
            raise ProviderError("queue_timeout" if path else "interrupted",
                                detail="AI Horde queue/generation deadline." if path else "AI Horde submission deadline.") from None
        except (KeyError, AttributeError, ValueError, TypeError):
            raise ProviderError("protocol") from None
        finally:
            if path and not done:
                try:
                    async with asyncio.timeout(2):
                        await self.request("DELETE", path)
                except (TimeoutError, ProviderError):
                    pass

    async def stream(self, messages, tools=()):
        yield await self.complete(messages, tools)
