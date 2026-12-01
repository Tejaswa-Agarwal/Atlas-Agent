import asyncio
import logging
import time

from app.providers.base import Provider, ProviderError

logger = logging.getLogger("atlas.routing")


class Unavailable(Exception):
    pass


class Router:
    def __init__(self, providers: list[Provider]):
        self.providers = providers
        self.cooldowns: dict[str, float] = {}

    async def chat(self, messages: list[dict], request_id: str, tools: list[dict]):
        for provider in self.providers:
            for attempt in range(3):
                if self.cooldowns.get(provider.name, 0) > time.monotonic():
                    break
                try:
                    reply = await provider.complete(messages, tools)
                    return provider, reply
                except ProviderError as exc:
                    logger.warning("request=%s provider=%s attempt=%d error=%s",
                                   request_id, provider.name, attempt + 1, exc.kind)
                    if exc.kind == "rejected":
                        raise
                    transient = exc.kind in {"network", "server", "timeout"}
                    if transient and not exc.retry_after and attempt < 2:
                        await asyncio.sleep(0.25 * 2 ** attempt)
                        continue
                    seconds = max(exc.retry_after, 300 if exc.kind in {"credentials", "billing"} else 30)
                    self.cooldowns[provider.name] = max(
                        self.cooldowns.get(provider.name, 0), time.monotonic() + seconds
                    )
                    break
        raise Unavailable
