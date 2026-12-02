import asyncio
import json
import logging

from app.providers.base import Message, ToolCall
from app.providers.router import Router
from app.tools.registry import Dispatcher, Tool

logger = logging.getLogger("uvicorn.error.atlas.execution")
MAX_TURNS = 8
MAX_CALLS = 10
TASK_TIMEOUT = 180


class ExecutionLimit(Exception):
    pass


async def execute(router: Router, messages: tuple[Message, ...], request_id: str,
                  permissions: frozenset[str], tools: dict[str, Tool], *, max_turns=None, max_calls=None,
                  timeout=None, progress=None, saved_history=None, checkpoint=None, tool_event=None, current_grants=None):
    history = saved_history or [message.model_dump() for message in messages]
    dispatcher = Dispatcher(tools, permissions)
    async def grants():
        return await current_grants() if dispatcher.allowed and current_grants else permissions
    call_count = 0
    turn_limit = MAX_TURNS if max_turns is None else max_turns
    call_limit = MAX_CALLS if max_calls is None else max_calls
    async with asyncio.timeout(TASK_TIMEOUT if timeout is None else timeout):
        pending = []
        if saved_history and history[-1].get("tool_calls"):
            pending = [ToolCall.model_validate(call) for call in history[-1]["tool_calls"]]
        for turn_number in range(1, turn_limit + 2):
            # Checkpoint complete batches. The durable dispatcher reconciles any partial batch.
            for call in pending:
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
                logger.info("request=%s tool=%s outcome=%s", request_id, call.function.name, status)
                history.append({"role": "tool", "tool_call_id": call.id,
                                "content": json.dumps({"outcome": status, "result": result})})
            if pending and checkpoint:
                await checkpoint(history)
            if turn_number > turn_limit:
                raise ExecutionLimit
            if progress:
                await progress(1, 0)
            effective = await grants()
            definitions = [tool.definition() for tool in dispatcher.allowed.values() if tool.permission in effective]
            provider, turn = await router.chat(history, request_id, definitions)
            logger.info("request=%s turn=%d provider=%s calls=%d", request_id,
                        turn_number, provider.name, len(turn.tool_calls))
            if not turn.tool_calls:
                return provider, turn.content
            if turn_number == turn_limit or call_count + len(turn.tool_calls) > call_limit:
                raise ExecutionLimit
            if progress:
                await progress(0, len(turn.tool_calls))
            history.append({"role": "assistant", **turn.model_dump()})
            pending = turn.tool_calls
            call_count += len(pending)
            if checkpoint:
                await checkpoint(history)
    raise ExecutionLimit
