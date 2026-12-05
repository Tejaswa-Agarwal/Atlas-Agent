from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field

from app.api.team import Actor, Approval
from app.core.agent_settings import assistant_name, identity_document, resolve, soul_document
from app.core.execution_limits import resolve_limits
from app.core.controller_limits import Limits as ControllerLimits
from app.core.team import row
from app.core.tool_policy import tool_policy
from app.config import TOOL_GRANTS

routes = APIRouter(prefix="/v1/agent-settings", tags=["Agent settings"])
Scope = Literal["installation", "personal", "project"]


class Preferences(Approval):
    tone: Literal["technical", "concise", "socratic"] | None
    instructions: str | None = Field(max_length=2000)
    name: str | None = Field(default=None, min_length=1, max_length=60, pattern=r"^[^\x00-\x1f\x7f]+$")
    purpose: str | None = Field(default=None, min_length=1, max_length=400)


async def permissions(db, actor, scope, pid):
    if (scope == "project") != (pid is not None):
        raise HTTPException(422, "Supply a project ID only for project settings")
    if scope == "project":
        record = await row(db, """SELECT p.created_by FROM projects p JOIN project_members m ON m.project_id=p.id
            WHERE p.id=? AND m.user_id=?""", (pid, actor.id))
        if not record:
            raise HTTPException(404, "Project not found")
        return actor.role == "owner" or (actor.role == "admin" and record[0] == actor.id)
    return actor.role == "owner" if scope == "installation" else actor.role != "viewer"


EDIT_ROLES = {"personal": ("owner", "admin", "member"), "installation": ("owner",), "project": ("owner", "admin")}


class Restriction(Approval):
    restricted: bool


@routes.put("/tools/{permission}")
async def restrict_tool(permission: str, data: Restriction, request: Request, actor: Actor,
                        scope: Scope, project_id: str | None = None):
    if permission not in TOOL_GRANTS:
        raise HTTPException(422, "Unknown tool permission")
    uid = actor.id if scope == "personal" else None
    async with request.app.state.team.change(actor, "tool_restrict" if data.restricted else "tool_restore",
                                             f"{project_id or uid or 'installation'}/{permission}", EDIT_ROLES[scope]) as db:
        if not await permissions(db, actor, scope, project_id):
            raise HTTPException(403, "Settings are read-only")
        if data.restricted:
            await db.execute("INSERT OR IGNORE INTO tool_restrictions(permission,user_id,project_id) VALUES(?,?,?)",
                             (permission, uid, project_id))
        else:
            await db.execute("DELETE FROM tool_restrictions WHERE permission=? AND user_id IS ? AND project_id IS ?",
                             (permission, uid, project_id))
    return {"saved": True}


class Limits(Approval):
    turns: int | None = Field(ge=1, le=2**31 - 1)
    calls: int | None = Field(ge=0, le=2**31 - 1)


class SaveControllerLimits(Approval):
    policy: ControllerLimits


@routes.get("/controller-limits")
async def get_controller_limits(request: Request, actor: Actor):
    actor.require("owner")
    return request.app.state.execution


@routes.put("/controller-limits")
async def save_controller_limits(data: SaveControllerLimits, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    async with state.execution_policy_lock:
        async with state.team.change(actor, "controller_execution_limits", "installation", ("owner",)) as db:
            await db.execute("""INSERT INTO controller_execution_limits VALUES(1,?)
                ON CONFLICT(id) DO UPDATE SET policy=excluded.policy""", (data.policy.model_dump_json(),))
        state.execution = data.policy
    return state.execution


@routes.put("/limits")
async def save_limits(data: Limits, request: Request, actor: Actor, scope: Scope, project_id: str | None = None):
    uid = actor.id if scope == "personal" else None
    state = request.app.state
    async with state.team.change(actor, "execution_limits", project_id or uid or "installation", EDIT_ROLES[scope]) as db:
        if not await permissions(db, actor, scope, project_id):
            raise HTTPException(403, "Settings are read-only")
        policy = state.execution
        ceilings = (max(policy.turns, policy.background_turns), max(policy.calls, policy.background_calls))
        if any(value is not None and value > cap for value, cap in zip((data.turns, data.calls), ceilings, strict=True)):
            raise HTTPException(422, "Limit exceeds the controller ceiling")
        await db.execute("DELETE FROM execution_limits WHERE user_id IS ? AND project_id IS ?", (uid, project_id))
        if data.turns is not None or data.calls is not None:
            await db.execute("INSERT INTO execution_limits(user_id,project_id,turns,calls) VALUES(?,?,?,?)",
                             (uid, project_id, data.turns, data.calls))
    return {"saved": True}


@routes.get("/identity")
async def identity(request: Request, response: Response, actor: Actor, project_id: str | None = None):
    state = request.app.state
    values = (await resolve(state.db, actor.id, project_id))["effective"]
    await state.team.access(actor.id, project_id)
    response.headers["Cache-Control"] = "no-store"
    return {"name": assistant_name(values)}


@routes.get("/documents/{name}")
async def get_document(name: Literal["IDENTITY.md", "SOUL.md"], request: Request, actor: Actor,
                       scope: Scope, project_id: str | None = None):
    team = request.app.state.team
    await permissions(team.db, actor, scope, project_id)
    settings = await resolve(team.db, actor.id if scope == "personal" else None, project_id)
    if project_id is not None:
        await team.access(actor.id, project_id)
    render = identity_document if name == "IDENTITY.md" else soul_document
    return Response(render(settings["effective"]), media_type="text/markdown", headers={
        "Content-Disposition": f'attachment; filename="{name}"',
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
    })


@routes.get("")
async def get_settings(request: Request, response: Response, actor: Actor, scope: Scope, project_id: str | None = None):
    db = request.app.state.db
    can_edit = await permissions(db, actor, scope, project_id)
    settings = await resolve(db, actor.id if scope == "personal" else None, project_id)
    tools = await tool_policy(db, request.app.state.settings, actor.role, actor.id if scope == "personal" else None, project_id)
    uid = actor.id if scope == "personal" else None
    policy = request.app.state.execution
    overrides, interactive = await resolve_limits(db, uid, project_id, policy.interactive)
    _, jobs = await resolve_limits(db, uid, project_id, policy.background)
    limits = {"overrides": overrides, "interactive": interactive, "jobs": jobs}
    if project_id is not None:
        await request.app.state.team.access(actor.id, project_id)
    response.headers["Cache-Control"] = "no-store"
    return {**settings, "tools": tools, "limits": limits, "can_edit": can_edit}


@routes.put("")
async def save_settings(data: Preferences, request: Request, actor: Actor, scope: Scope, project_id: str | None = None):
    uid = actor.id if scope == "personal" else None
    team = request.app.state.team
    async with team.change(actor, "agent_settings", project_id or uid or "installation", EDIT_ROLES[scope]) as db:
        if not await permissions(db, actor, scope, project_id):
            raise HTTPException(403, "Settings are read-only")
        current = await row(db, "SELECT name,purpose FROM agent_settings WHERE user_id IS ? AND project_id IS ?",
                            (uid, project_id))
        name, purpose = current or (None, None)
        if "name" in data.model_fields_set:
            name = data.name
        if "purpose" in data.model_fields_set:
            purpose = data.purpose
        values = (data.tone, data.instructions or None, name, purpose)
        await db.execute("DELETE FROM agent_settings WHERE user_id IS ? AND project_id IS ?", (uid, project_id))
        if any(values):
            await db.execute("""INSERT INTO agent_settings(user_id,project_id,tone,instructions,name,purpose)
                VALUES(?,?,?,?,?,?)""", (uid, project_id, *values))
    return {"saved": True}
