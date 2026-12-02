from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field

from app.api.team import Actor, Approval
from app.core.agent_settings import resolve
from app.core.team import row
from app.core.tool_policy import tool_policy
from app.config import TOOL_GRANTS

routes = APIRouter(prefix="/v1/agent-settings", tags=["Agent settings"])
Scope = Literal["installation", "personal", "project"]


class Preferences(Approval):
    tone: Literal["technical", "concise", "socratic"] | None
    instructions: str | None = Field(max_length=2000)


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


@routes.get("")
async def get_settings(request: Request, response: Response, actor: Actor, scope: Scope, project_id: str | None = None):
    db = request.app.state.db
    can_edit = await permissions(db, actor, scope, project_id)
    settings = await resolve(db, actor.id if scope == "personal" else None, project_id)
    tools = await tool_policy(db, request.app.state.settings, actor.role, actor.id if scope == "personal" else None, project_id)
    if project_id is not None:
        await request.app.state.team.access(actor.id, project_id)
    response.headers["Cache-Control"] = "no-store"
    return {**settings, "tools": tools, "can_edit": can_edit}


@routes.put("")
async def save_settings(data: Preferences, request: Request, actor: Actor, scope: Scope, project_id: str | None = None):
    uid = actor.id if scope == "personal" else None
    team = request.app.state.team
    async with team.change(actor, "agent_settings", project_id or uid or "installation", EDIT_ROLES[scope]) as db:
        if not await permissions(db, actor, scope, project_id):
            raise HTTPException(403, "Settings are read-only")
        await db.execute("DELETE FROM agent_settings WHERE user_id IS ? AND project_id IS ?", (uid, project_id))
        if data.tone or data.instructions:
            await db.execute("INSERT INTO agent_settings(user_id,project_id,tone,instructions) VALUES(?,?,?,?)",
                             (uid, project_id, data.tone, data.instructions or None))
    return {"saved": True}
