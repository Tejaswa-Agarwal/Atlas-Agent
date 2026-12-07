import asyncio
import json
import re
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

from app.config import ProviderConfig
from app.providers.capabilities import compatible_reasoning, sampling_parameters
from app.providers.base import AssistantTurn, ProviderError


def retry_delay(value: str) -> float:
    if value.isdecimal() and len(value) < 10:
        return int(value)
    try:
        return max(0, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
    except (ValueError, TypeError, OverflowError):
        return 0


def failure(status: int, delay: float) -> ProviderError:
    if status == 429:
        return ProviderError("rate_limit", delay)
    if status == 402:
        return ProviderError("billing")
    if status == 404:
        return ProviderError("not_found")
    if status in (401, 403):
        return ProviderError("credentials")
    if status == 408:
        return ProviderError("timeout")
    if status >= 500:
        return ProviderError("server", delay)
    if status in (400, 413, 422):
        return ProviderError("rejected")
    return ProviderError("protocol")


class CompatibleProvider:
    """Adapter for approved gateways using the chat completions wire format."""

    def __init__(self, config: ProviderConfig, client: httpx.AsyncClient):
        self.name = config.name
        self.model = config.model
        self.config = config
        self.client = client

    def payload(self, messages, tools, *, stream):
        limit_field = "max_completion_tokens" if self.name == "groq" else "max_tokens"
        payload = {"model": self.model, "messages": messages, limit_field: self.config.max_tokens, "stream": stream}
        payload.update(sampling_parameters(self.config))
        payload.update(compatible_reasoning(self.config))
        if self.config.decision_schema:
            payload["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "atlas_decision", "strict": True, "schema": self.config.decision_schema}}
            if self.name == "openrouter":
                payload["provider"] = {"require_parameters": True}
        elif self.config.decision_json_object:
            payload["response_format"] = {"type": "json_object"}
        if tools:
            payload["tools"] = tools
        return payload

    async def complete(self, messages: list[dict], tools: list[dict]) -> AssistantTurn:
        payload = self.payload(messages, tools, stream=False)
        try:
            async with asyncio.timeout(self.config.timeout_seconds), self.client.stream(
                "POST", self.config.base_url + "/chat/completions",
                headers={"Authorization": "Bearer " + self.config.key.get_secret_value()},
                json=payload, timeout=self.config.timeout_seconds, follow_redirects=False,
            ) as response:
                delay = retry_delay(response.headers.get("retry-after", ""))
                if not response.is_success:
                    if self.config.decision_mode and response.status_code in (400, 413, 422):
                        raise ProviderError("decision_rejected", detail=f"Chat completions returned HTTP {response.status_code}.")
                    raise failure(response.status_code, delay)
                body = bytearray()
                async for chunk in response.aiter_bytes(8192):
                    body.extend(chunk)
                    if len(body) > 2 * 1024 * 1024:
                        raise ProviderError("protocol")
        except (TimeoutError, httpx.TimeoutException):
            raise ProviderError("timeout") from None
        except httpx.RequestError:
            raise ProviderError("network") from None
        try:
            data = json.loads(body)
            if "error" in data:
                code = data["error"]["code"]
                raise failure(code, delay) if isinstance(code, int) else ProviderError("protocol")
            choice = data["choices"][0]
            message = choice["message"]
            fields = {key: message[key] for key in ("content", "tool_calls") if key in message}
            if self.config.decision_mode:
                reason = choice.get("finish_reason")
                if reason == "content_filter":
                    raise ProviderError("rejected")
                fields["truncated"] = reason in ("length", "max_tokens")
                fields["finish_reason"] = reason if reason in ("stop", "length", "max_tokens", "tool_calls") else None
                actual = data.get("model")
                fields["actual_model"] = actual if isinstance(actual, str) and "://" not in actual and re.fullmatch(
                    r"[\w.:/+\-]{1,160}", actual, re.ASCII) else None
                fields["reasoning_only"] = not fields.get("content") and bool(message.get("reasoning_content") or message.get("reasoning"))
                if fields.get("tool_calls") is None:
                    fields.pop("tool_calls", None)
            turn = AssistantTurn.model_validate(fields)
            if turn.tool_calls:
                if (not tools and not self.config.decision_mode) or len({call.id for call in turn.tool_calls}) != len(turn.tool_calls):
                    raise ValueError
            elif not self.config.decision_mode and (not turn.content or not turn.content.strip()):
                raise ValueError
            usage = data.get("usage")
            if isinstance(usage, dict):
                counts = (usage.get("prompt_tokens"), usage.get("completion_tokens"))
                if all(type(count) is int and 0 <= count <= 100000000 for count in counts):
                    turn = turn.model_copy(update={"reported_tokens": counts})
            return turn
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("protocol") from None

    async def stream(self, messages, tools=()):
        """Yield text deltas only after reading them from the provider's SSE response."""
        import json

        payload = self.payload(messages, tools, stream=True)
        fragments = {}
        try:
            async with self.client.stream("POST", self.config.base_url + "/chat/completions",
                    headers={"Authorization": "Bearer " + self.config.key.get_secret_value()},
                    json=payload, timeout=self.config.timeout_seconds, follow_redirects=False) as response:
                if not response.is_success:
                    raise failure(response.status_code, retry_delay(response.headers.get("retry-after", "")))
                finished = False
                truncated = False
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    chunk = json.loads(data)
                    if chunk.get("error"):
                        raise ProviderError("server")
                    if not chunk.get("choices"):
                        continue
                    choice = chunk["choices"][0]
                    for part in choice["delta"].get("tool_calls", []):
                        idx = part["index"]
                        if type(idx) is not int or not 0 <= idx < 10:
                            raise ProviderError("protocol")
                        call = fragments.setdefault(idx, {"id":"","type":"function","function":{"name":"","arguments":""}})
                        call["id"] += part.get("id") or ""
                        for key in ("name","arguments"):
                            call["function"][key] += (part.get("function") or {}).get(key) or ""
                        if len(call["function"]["arguments"]) > 8192 or len(call["id"]) > 128 or len(call["function"]["name"]) > 64:
                            raise ProviderError("protocol")
                    delta = choice["delta"].get("content")
                    if delta:
                        if not isinstance(delta, str):
                            raise ProviderError("protocol")
                        yield delta
                    finished |= choice.get("finish_reason") in ("stop", "length", "tool_calls")
                    truncated |= choice.get("finish_reason") == "length"
                if not finished:
                    raise ProviderError("interrupted")
                if truncated:
                    raise ProviderError("truncated")
                if fragments:
                    turn = AssistantTurn(tool_calls=[fragments[i] for i in sorted(fragments)])
                    if not tools or len({c.id for c in turn.tool_calls}) != len(turn.tool_calls):
                        raise ProviderError("protocol")
                    yield turn
        except httpx.TimeoutException:
            raise ProviderError("timeout") from None
        except httpx.RequestError:
            raise ProviderError("network") from None
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("protocol") from None
