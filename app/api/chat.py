import logging
from functools import partial
from secrets import compare_digest
from time import monotonic
from types import SimpleNamespace
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from app.tools.scoped import bind
from app.tools import mcp, skills
from app.core.web_identity import cookie_user
from app.core.team import User, digest, principal, row
from app.core.execution_limits import current_limits
from app.core.tool_policy import current_grants
from app.core.executor import ExecutionLimit, execute
from app.core import controller_limits
from app.providers.base import Message, ProviderError
from app.providers.router import Unavailable

routes = APIRouter()
bearer = HTTPBearer(auto_error=False)
logger = logging.getLogger("atlas.chat")


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    use_tools: bool = Field(default=False, strict=True)
    messages: tuple[Message, ...] = Field(min_length=1, max_length=32)


class ChatResponse(BaseModel):
    request_id: str
    provider: str
    model: str
    reply: str
    write_proposals: list[str] = Field(default_factory=list)


    @classmethod
    def introduction(cls, request_id: str, reply: str):
        return cls(request_id=request_id, provider="atlas", model="identity", reply=reply)


async def authenticate(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    expected = request.app.state.settings.token.get_secret_value().encode()
    if credentials:
        if expected and compare_digest(credentials.credentials.encode(), expected):
            if not await row(request.app.state.db,"SELECT 1 FROM installation WHERE token_retired=0"):
                raise HTTPException(401,"Unrecognized identity")
            return User("owner", "owner")
        return await principal(request.app.state.db, "token", digest(credentials.credentials))
    return await cookie_user(request)


@routes.post("/v1/chat")
async def chat(payload: ChatRequest, request: Request, user: User = Depends(authenticate)) -> ChatResponse:
    user.require("owner", "admin", "member")
    return await generate(request.app.state, payload.messages, payload.use_tools, user=user)


async def generate(state, messages, use_tools, *, user, pid=None, introduction=None) -> ChatResponse:
    request_id = str(uuid4())
    start = monotonic()
    if introduction is not None:
        answer = ChatResponse.introduction(request_id, introduction)
        await state.db.execute(
            "INSERT INTO chat_requests(id,outcome,provider,model,duration_ms) VALUES (?, 'success', ?, ?, ?)",
            (request_id, answer.provider, answer.model, round((monotonic() - start) * 1000)),
        )
        return answer
    provider = None
    attempted = None
    proposals = []
    error = None

    async def attempt(selected):
        nonlocal attempted
        attempted = selected
    try:
        permissions = state.settings.tool_permissions if use_tools else frozenset()
        tools = bind(state, user, pid, request_id, proposals) if permissions else {}
        prompt = next((message.content for message in reversed(messages) if message.role == "user"), "")
        if "mcp.read" in permissions:
            tools.update(await mcp.bind(state,user,pid,prompt))
        if "skills.read" in permissions:
            tools.update(await skills.bind(state,user,pid,prompt))
        policy = state.execution
        async with controller_limits.slot(state):
            provider, reply = await execute(SimpleNamespace(chat=partial(controller_limits.complete, state, on_attempt=attempt)), messages, request_id, permissions, tools,
                                            max_turns=policy.turns, max_calls=policy.calls, timeout=policy.interactive_timeout,
                                            tool_timeout=policy.tool_timeout, strict_output=True,
                                            current_grants=lambda: current_grants(state, user, pid),
                                            current_limits=lambda: current_limits(state.db, user.id, pid, state.execution.interactive))
        outcome = "success"
    except Unavailable:
        outcome = "unavailable"
    except ProviderError:
        outcome = "rejected"
    except ExecutionLimit:
        outcome = "rejected"
        error = HTTPException(422, "Agent execution limit reached", headers={"X-Request-ID": request_id})
    except TimeoutError:
        outcome = "unavailable"
        error = HTTPException(504, "Interactive task timed out", headers={"X-Request-ID": request_id})
    duration = round((monotonic() - start) * 1000)
    route = provider or attempted
    await state.db.execute(
        "INSERT INTO chat_requests(id, outcome, provider, model, duration_ms) VALUES (?, ?, ?, ?, ?)",
        (request_id, outcome, route.name if route else None, route.model if route else None, duration),
    )
    logger.info("request=%s outcome=%s duration_ms=%d", request_id, outcome, duration)
    if error:
        raise error
    if outcome == "unavailable":
        raise HTTPException(503, "Providers unavailable", headers={"X-Request-ID": request_id})
    if outcome == "rejected":
        raise HTTPException(422, "Provider rejected chat input", headers={"X-Request-ID": request_id})
    return ChatResponse(request_id=request_id, provider=provider.name, model=provider.model, reply=reply, write_proposals=proposals)
