import asyncio
import logging
import math
from dataclasses import dataclass
import time

from app.providers.base import Provider, ProviderError

logger = logging.getLogger("atlas.routing")


class Unavailable(Exception):
    pass


@dataclass(frozen=True)
class RateLimit:
    model: str
    observed_at: int
    retry_after_until: float | None


class Router:
    def __init__(self, providers: list[Provider]):
        self.providers = providers
        self.timeout_seconds = 15
        self.retries = 2
        self.cooldown_seconds = 30
        self.cooldowns: dict[str, float] = {}
        self.rate_limits: dict[str, RateLimit] = {}
        self._provider_revisions: dict[str, int] = {}

    def reset_provider(self, name: str):
        self._provider_revisions[name] = self._provider_revisions.get(name, 0) + 1
        self.cooldowns.pop(name, None)
        self.rate_limits.pop(name, None)

    def rate_limit_status(self):
        now = time.monotonic()
        results = []
        for provider in self.providers:
            observed = self.rate_limits.get(provider.name)
            retry_at = observed.retry_after_until if observed else None
            results.append({
                "name": provider.name,
                "limited_model": observed.model if observed else None,
                "observed_at": observed.observed_at if observed else None,
                "retry_after_seconds": max(0, math.ceil(retry_at - now)) if retry_at is not None else None,
                "cooldown_seconds": max(0, math.ceil(self.cooldowns.get(provider.name, 0) - now)),
            })
        return results

    async def chat(self, messages: list[dict], request_id: str, tools: list[dict], *, providers=None, complete=None, cognitive=False, max_retries=None):
        revisions = self._provider_revisions.copy()
        retries = 0 if cognitive else self.retries if max_retries is None else min(self.retries, max_retries)
        for provider in self.providers if providers is None else providers:
            revision = revisions.get(provider.name, 0)
            for attempt in range(retries + 1):
                if (revision != self._provider_revisions.get(provider.name, 0)
                        or self.cooldowns.get(provider.name, 0) > time.monotonic()):
                    break
                try:
                    reply = await (provider.complete(messages, tools) if complete is None else complete(provider))
                    return provider, reply
                except ProviderError as exc:
                    logger.warning("request=%s provider=%s attempt=%d error=%s",
                                   request_id, provider.name, attempt + 1, exc.kind)
                    if exc.kind == "rejected" and not cognitive:
                        raise
                    if cognitive and exc.kind in {"rejected", "decision_rejected", "invalid_json", "invalid_decision", "disallowed_action",
                                                  "empty", "reasoning_only", "truncated", "timeout", "queue_timeout"}:
                        break
                    if exc.kind in {"unsupported", "truncated", "empty"} or (provider.name == "aihorde" and exc.kind in {
                        "not_found", "queue_timeout", "worker_fault", "truncated", "empty",
                    }):
                        break
                    if revision != self._provider_revisions.get(provider.name, 0):
                        break
                    if exc.kind == "rate_limit":
                        now = time.monotonic()
                        self.rate_limits[provider.name] = RateLimit(
                            provider.model, int(time.time()), now + exc.retry_after if exc.retry_after else None
                        )
                    transient = exc.kind in {"network", "server", "timeout"}
                    if transient and not exc.retry_after and attempt < retries:
                        await asyncio.sleep(0.25 * 2 ** attempt)
                        continue
                    seconds = max(exc.retry_after, 300 if exc.kind in {"credentials", "billing"} else self.cooldown_seconds)
                    self.cooldowns[provider.name] = max(
                        self.cooldowns.get(provider.name, 0), time.monotonic() + seconds
                    )
                    break
        raise Unavailable
