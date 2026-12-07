import asyncio
import json
import logging

from pydantic import ValidationError

from app.core.execution_limits import INTERACTIVE
from app.providers.base import Message, ProviderError, ToolCall
from app.providers.router import Router
from app.tools.registry import Dispatcher, Tool

logger = logging.getLogger("uvicorn.error.atlas.execution")
MAX_TURNS, MAX_CALLS = INTERACTIVE
TASK_TIMEOUT = 180


class ExecutionLimit(Exception):
    pass


async def authorize_checkpoint(history, tools, permissions, *, db=None):
    """A stored extension result is private until its original grant is rechecked."""
    calls = {}
    for message in history:
        for item in message.get("tool_calls") or ():
            calls[item["id"]] = item
        if message["role"] != "tool" or not json.loads(message["content"]).get("guarded"):
            continue
        try:
            call = ToolCall.model_validate(calls[message["tool_call_id"]])
            tool = tools[call.function.name]
            args = tool.schema.model_validate_json(call.function.arguments)
        except (KeyError, ValidationError):
            raise ExecutionLimit("Tool access changed since the checkpoint.") from None
        if tool.permission not in permissions or not tool.authorize:
            raise ExecutionLimit("Tool access changed since the checkpoint.")
        if db is None:
            if not await Dispatcher.access(tool, args):
                raise ExecutionLimit("Tool access changed since the checkpoint.")
        else:
            try:
                if not tool.authorize_commit:
                    raise ValueError
                await tool.authorize_commit(args, db)
            except Exception:
                raise ExecutionLimit("Tool access changed since the checkpoint.") from None


async def execute(router: Router, messages: tuple[Message, ...], request_id: str,
                  permissions: frozenset[str], tools: dict[str, Tool], *, max_turns=None, max_calls=None,
                  timeout=None, progress=None, saved_history=None, checkpoint=None, tool_event=None, current_grants=None,
                  current_limits=None, used_turns=0, used_calls=0, tool_timeout=None,
                  strict_output=False, tool_warnings=None, before_batch=None, before_answer=None):
    history = saved_history or [message.model_dump() for message in messages]
    dispatcher = Dispatcher(tools, permissions, timeout=tool_timeout, durable=checkpoint is not None)

    async def grants():
        return await current_grants() if dispatcher.allowed and current_grants else permissions

    turn_count = used_turns
    call_count = used_calls
    turn_limit = MAX_TURNS if max_turns is None else max_turns
    call_limit = MAX_CALLS if max_calls is None else max_calls

    async def check_budget(add_calls=0):
        turns, calls = await current_limits() if current_limits else (turn_limit, call_limit)
        if turn_count >= min(turns, turn_limit):
            raise ExecutionLimit("Model turn budget exhausted")
        if call_count + add_calls > min(calls, call_limit):
            raise ExecutionLimit("Tool call budget exhausted")
        return min(calls, call_limit) - call_count

    async with asyncio.timeout(TASK_TIMEOUT if timeout is None else timeout):
        pending = []
        if saved_history and history[-1].get("tool_calls"):
            pending = [ToolCall.model_validate(call) for call in history[-1]["tool_calls"]]
        if checkpoint and saved_history is None:
            await checkpoint(history, 0)
        while True:
            # Checkpoint complete batches. The durable dispatcher reconciles any partial batch.
            for call in pending:
                await check_budget()
                if tool_event:
                    await tool_event(call.function.name, "started")
                tool = dispatcher.allowed.get(call.function.name)
                if tool is None or tool.permission not in await grants():
                    status, result = "denied", "Tool unavailable or permission denied."
                else:
                    status, result = await dispatcher.dispatch(call)
                    if tool.permission not in await grants():
                        status, result = "denied", "Tool unavailable or permission denied."
                if tool_event:
                    await tool_event(call.function.name, status)
                if tool_warnings is not None and status not in ("success", "reused"):
                    tool_warnings.add(call.function.name)
                logger.info("request=%s tool=%s outcome=%s", request_id, call.function.name, status)
                payload = {"outcome": status, "result": result}
                if tool and tool.authorize and status in ("success", "reused"):
                    payload["guarded"] = True
                history.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(payload)})
            if pending and checkpoint:
                await checkpoint(history, 0)
            calls_remaining = await check_budget()
            if progress:
                await progress(1, 0)
            definitions = []
            if calls_remaining:
                effective = await grants()
                definitions = [tool.definition() for tool in dispatcher.allowed.values() if tool.permission in effective]
            await authorize_checkpoint(history, dispatcher.allowed, await grants())
            turn_count += 1
            provider, turn = await router.chat(history, request_id, definitions)
            logger.info("request=%s turn=%d provider=%s calls=%d", request_id,
                        turn_count, provider.name, len(turn.tool_calls))
            if not turn.tool_calls:
                if strict_output and (turn.truncated or not (turn.content or "").strip()):
                    raise ProviderError("truncated" if turn.truncated else "empty")
                await authorize_checkpoint(history, dispatcher.allowed, await grants())
                if before_answer:
                    await before_answer(history)
                return provider, turn.content
            if before_batch is not None and not call_count:
                await before_batch(history, turn, turn_count)
            await check_budget(len(turn.tool_calls))
            if progress and not checkpoint:
                await progress(0, len(turn.tool_calls))
            history.append({"role": "assistant", **turn.model_dump()})
            pending = turn.tool_calls
            call_count += len(pending)
            if checkpoint:
                await checkpoint(history, len(pending))
