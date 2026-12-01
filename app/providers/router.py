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
        self.timeout_seconds = 15
        self.retries = 2
        self.cooldown_seconds = 30
        self.cooldowns: dict[str, float] = {}

    async def chat(self, messages: list[dict], request_id: str, tools: list[dict], *, providers=None, complete=None):
        for provider in self.providers if providers is None else providers:
            for attempt in range(self.retries + 1):
                if self.cooldowns.get(provider.name, 0) > time.monotonic():
                    break
                try:
                    reply = await (provider.complete(messages, tools) if complete is None else complete(provider))
                    return provider, reply
                except ProviderError as exc:
                    logger.warning("request=%s provider=%s attempt=%d error=%s",
                                   request_id, provider.name, attempt + 1, exc.kind)
                    if exc.kind == "rejected":
                        raise
                    transient = exc.kind in {"network", "server", "timeout"}
                    if transient and not exc.retry_after and attempt < self.retries:
                        await asyncio.sleep(0.25 * 2 ** attempt)
                        continue
                    seconds = max(exc.retry_after, 300 if exc.kind in {"credentials", "billing"} else self.cooldown_seconds)
                    self.cooldowns[provider.name] = max(
                        self.cooldowns.get(provider.name, 0), time.monotonic() + seconds
                    )
                    break
        raise Unavailable
