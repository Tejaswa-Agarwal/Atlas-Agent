from functools import partial
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.api.chat import authenticate, generate, ChatResponse
from app.core.team import User
from app.core import discord_identity
from app.memory.context import route_budget

routes = APIRouter(prefix="/v1")
Actor = Annotated[User, Depends(authenticate)]
Role = Literal["admin", "member", "viewer"]
Snowflake = Annotated[str, Field(pattern=r"^[1-9][0-9]{0,19}$")]
Name = Annotated[str, Field(min_length=1, max_length=100)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class Approval(Input):
    confirm: Literal[True]


class DiscordLink(Approval):
    discord_id: Snowflake


class Registration(Approval):
    name: Name
    role: Role = "member"
    discord_id: Snowflake | None = None


class RoleChange(Approval):
    role: Role


class Project(Approval):
    name: Name
    discord_channel: Snowflake | None = None


class Membership(Approval):
    enabled: bool


class Prompt(Input):
    prompt: str = Field(min_length=1, max_length=16000)
    project_id: str | None = Field(default=None, min_length=1, max_length=64)
    conversation_id: str | None = Field(default=None, min_length=1, max_length=64)
    use_tools: bool = False


@routes.get("/me")
async def me(actor: Actor):
    return actor


@routes.get("/me/discord")
async def discord_link_status(request: Request, response: Response, actor: Actor):
    response.headers["Cache-Control"] = "no-store"
    return await discord_identity.link_status(request.app.state.team, actor.id)


@routes.post("/me/discord", status_code=201)
async def request_discord_link(data: DiscordLink, request: Request, response: Response, actor: Actor):
    response.headers["Cache-Control"] = "no-store"
    return await discord_identity.create_challenge(request.app.state.team, actor, data.discord_id)


@routes.delete("/me/discord")
async def disconnect_discord(data: Approval, request: Request, actor: Actor):
    await discord_identity.unlink(request.app.state.team, actor, actor.id)
    return {"updated": True}


@routes.delete("/users/{uid}/discord")
async def revoke_discord(uid: str, data: Approval, request: Request, actor: Actor):
    actor.require("owner", "admin")
    await discord_identity.unlink(request.app.state.team, actor, uid)
    return {"updated": True}


@routes.post("/users", status_code=201)
async def register(data: Registration, request: Request, response: Response, actor: Actor):
    response.headers["Cache-Control"] = "no-store"
    return await request.app.state.team.register(actor, data.name, data.role, data.discord_id)


@routes.put("/users/{uid}/role")
async def role(uid: str, data: RoleChange, request: Request, actor: Actor):
    await request.app.state.team.role(actor, uid, data.role)
    return {"updated": True}


@routes.post("/projects", status_code=201)
async def project(data: Project, request: Request, actor: Actor):
    return await request.app.state.team.project(actor, data.name, data.discord_channel)


@routes.get("/projects")
async def projects(request: Request, actor: Actor):
    async with request.app.state.db.execute("""
        SELECT p.id,p.name FROM projects p JOIN project_members m ON m.project_id=p.id
        WHERE m.user_id=? ORDER BY p.name,p.id
    """, (actor.id,)) as cursor:
        return [{"id": pid, "name": name} for pid,name in await cursor.fetchall()]


@routes.put("/projects/{pid}/members/{uid}")
async def membership(pid: str, uid: str, data: Membership, request: Request, actor: Actor):
    await request.app.state.team.membership(actor, pid, uid, data.enabled)
    return {"enabled": data.enabled}


@routes.get("/session")
async def history(request: Request, actor: Actor, project_id: str | None = None, conversation_id: str | None = None,
                  before: int | None = Query(None, ge=1), include_ids: bool = False):
    return await request.app.state.team.history(actor.id, project_id, cid=conversation_id, before=before, include_ids=include_ids)


@routes.post("/session", response_model=ChatResponse)
async def session(data: Prompt, request: Request, actor: Actor):
    state = request.app.state
    return await state.team.converse(actor, data.project_id, data.prompt, data.use_tools, partial(generate, state, user=actor, pid=data.project_id), cid=data.conversation_id,
                                     model_limit=min(state.execution.input_tokens, route_budget(provider.config for provider in state.router.providers) or state.execution.input_tokens),
                                     timeout=state.execution.interactive_timeout)


@routes.get("/team/audit")
async def audit(request: Request, actor: Actor):
    actor.require("owner")
    async with request.app.state.db.execute("""
        SELECT actor,action,subject,created_at FROM team_audit ORDER BY id DESC LIMIT 100
    """) as cursor:
        return [{"actor": a, "action": k, "subject": s, "time": t} for a,k,s,t in await cursor.fetchall()]
