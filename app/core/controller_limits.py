"""Bounded installation policy for user-requested execution."""
import asyncio
from contextlib import asynccontextmanager
from copy import copy
from dataclasses import replace
import json

from pydantic import BaseModel, ConfigDict, Field

from app.providers.base import ProviderError

ACTIVE_EXECUTIONS = """(SELECT count(*) FROM chat_runs r WHERE r.status='running' AND NOT EXISTS(
    SELECT 1 FROM jobs j WHERE j.chat_run=r.id AND j.status!='running')) +
    (SELECT count(*) FROM jobs WHERE kind='agent' AND status='running' AND chat_run IS NULL)"""


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    turns: int = Field(default=8, ge=1, le=32)
    calls: int = Field(default=10, ge=0, le=64)
    interactive_timeout: int = Field(default=180, ge=5, le=600)
    background_timeout: int = Field(default=300, ge=5, le=3600)
    background_turns: int = Field(default=24, ge=1, le=32)
    background_calls: int = Field(default=32, ge=0, le=64)
    tool_timeout: int = Field(default=30, ge=1, le=120)
    provider_timeout: int = Field(default=120, ge=1, le=120)
    input_tokens: int = Field(default=131072, ge=1024, le=262144)
    output_tokens: int = Field(default=32768, ge=128, le=32768)
    retries: int = Field(default=2, ge=0, le=4)
    concurrency: int = Field(default=16, ge=1, le=16)

    @property
    def interactive(self):
        return self.turns, self.calls

    @property
    def background(self):
        return self.background_turns, self.background_calls


async def load(state):
    async with state.db.execute("SELECT policy FROM controller_execution_limits WHERE id=1") as cursor:
        saved = await cursor.fetchone()
    config = state.settings
    return Limits.model_validate_json(saved[0]) if saved else Limits(
        background_timeout=config.job_timeout, background_turns=config.job_turns, background_calls=config.job_calls,
    )


@asynccontextmanager
async def slot(state):
    from fastapi import HTTPException

    async with state.execution_admission:
        async with state.db.execute(f"SELECT {ACTIVE_EXECUTIONS}") as cursor:
            active, = await cursor.fetchone()
        if active + state.direct_executions >= state.execution.concurrency:
            raise HTTPException(409, "The controller is busy. Try again shortly.")
        state.direct_executions += 1
    try:
        yield
    finally:
        state.direct_executions -= 1


def check_input(history, maximum):
    # UTF-8 bytes are a conservative bound for text. Images are independently bounded by attachment policy.
    size = 0
    for item in history:
        if isinstance(item.get("content"), list):
            item = {**item, "content": [part.get("text", "") for part in item["content"] if part["type"] == "text"]}
        size += len(json.dumps(item, ensure_ascii=False).encode())
        if size > maximum:
            from app.core.executor import ExecutionLimit
            raise ExecutionLimit("Input budget exhausted")


def cap_provider(provider, policy):
    capped = copy(provider)
    capped.config = replace(provider.config, max_tokens=min(provider.config.max_tokens, policy.output_tokens),
                            timeout_seconds=min(provider.config.timeout_seconds, policy.provider_timeout))
    return capped


async def complete(state, messages, request_id, tools, *, on_attempt=None):
    policy = state.execution
    check_input(messages, policy.input_tokens)

    async def attempt(provider):
        capped = cap_provider(provider, policy)
        if on_attempt:
            await on_attempt(capped)
        try:
            async with asyncio.timeout(capped.config.timeout_seconds):
                reply = await capped.complete(messages, tools)
            if reply.truncated or (not reply.tool_calls and not (reply.content or "").strip()):
                raise ProviderError("truncated" if reply.truncated else "empty")
            return reply
        except TimeoutError:
            raise ProviderError("timeout") from None

    return await state.router.chat(messages, request_id, tools, complete=attempt, max_retries=policy.retries)
