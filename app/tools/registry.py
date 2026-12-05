import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.providers.base import ToolCall


class NoArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Offset(NoArguments):
    start: date
    days: int = Field(ge=-365000, le=365000)


async def utc_now(args: NoArguments) -> str:
    return datetime.now(timezone.utc).isoformat()


async def offset_date(args: Offset) -> str:
    return (args.start + timedelta(days=args.days)).isoformat()


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    schema: type[BaseModel]
    permission: str
    handler: Callable[..., Awaitable[str]]
    timeout: float | None = None

    def definition(self):
        return {"type": "function", "function": {"name": self.name, "description": self.description,
                "parameters": self.schema.model_json_schema()}}


TOOLS = {
    t.name: t for t in (
        Tool("utc_now", "Get the current UTC date and time.", NoArguments, "clock.read", utc_now),
        Tool("offset_date", "Add a signed number of calendar days to an ISO date.",
             Offset, "calendar.calculate", offset_date),
    )
}


class ApprovalPending(Exception):
    def __init__(self, proposal_id):
        self.proposal_id = proposal_id


class ToolFailure(Exception):
    """An error carrying a controlled message safe for the tool caller."""


class Dispatcher:
    """One instance per task. Cache terminal outcomes, including ambiguous failures."""

    def __init__(self, tools: dict[str, Tool], permissions: frozenset[str], *, timeout=None):
        self.allowed = {name: t for name, t in tools.items() if t.permission in permissions}
        self.results: dict[tuple[str, str], tuple[str, str]] = {}
        self.ids: dict[str, tuple[str, str]] = {}
        self.timeout = timeout

    async def dispatch(self, call: ToolCall) -> tuple[str, str]:
        tool = self.allowed.get(call.function.name)
        if tool is None:
            return "denied", "Tool unavailable or permission denied."
        try:
            args = tool.schema.model_validate_json(call.function.arguments)
        except ValidationError:
            return "invalid", "Invalid tool arguments."
        key = (tool.name, json.dumps(args.model_dump(mode="json"), sort_keys=True))
        if self.ids.setdefault(call.id, key) != key:
            return "invalid", "Call ID already used for different arguments."
        if key in self.results:
            return "reused", self.results[key][1]
        try:
            timeout = self.timeout if self.timeout is not None else 30
            if tool.timeout is not None:
                timeout = min(timeout, tool.timeout)
            async with asyncio.timeout(timeout):
                result = await tool.handler(args)
            outcome = ("success", result)
        except ApprovalPending:
            raise
        except ToolFailure as exc:
            outcome = ("failed", str(exc))
        except TimeoutError:
            outcome = ("timeout", "Tool timed out.")
        except Exception:
            outcome = ("failed", "Tool execution failed.")
        self.results[key] = outcome
        return outcome
