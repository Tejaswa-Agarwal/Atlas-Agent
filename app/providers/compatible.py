import asyncio
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import httpx

from app.config import ProviderConfig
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
    """NIM and OpenRouter share the text chat completions wire format."""

    def __init__(self, config: ProviderConfig, client: httpx.AsyncClient):
        self.name = config.name
        self.model = config.model
        self.config = config
        self.client = client

    async def complete(self, messages: list[dict], tools: list[dict]) -> AssistantTurn:
        payload = {"model": self.model, "messages": messages,
                   "max_tokens": self.config.max_tokens, "stream": False}
        if tools:
            payload["tools"] = tools
        try:
            async with asyncio.timeout(15):
                response = await self.client.post(
                    self.config.base_url + "/chat/completions",
                    headers={"Authorization": "Bearer " + self.config.key.get_secret_value()},
                    json=payload,
                )
        except (TimeoutError, httpx.TimeoutException):
            raise ProviderError("timeout") from None
        except httpx.RequestError:
            raise ProviderError("network") from None
        delay = retry_delay(response.headers.get("retry-after", ""))
        if not response.is_success:
            raise failure(response.status_code, delay)
        try:
            data = response.json()
            if "error" in data:
                code = data["error"]["code"]
                raise failure(code, delay) if isinstance(code, int) else ProviderError("protocol")
            turn = AssistantTurn.model_validate(data["choices"][0]["message"])
            if turn.tool_calls:
                if not tools or len({call.id for call in turn.tool_calls}) != len(turn.tool_calls):
                    raise ValueError
            elif not turn.content or not turn.content.strip():
                raise ValueError
            return turn
        except (KeyError, IndexError, TypeError, ValueError):
            raise ProviderError("protocol") from None
