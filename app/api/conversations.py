from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request

from app.api.team import Actor, Approval, Input, Name

routes = APIRouter(prefix="/v1/conversations", tags=["Conversations"])


class NewConversation(Input):
    name: Name
    project_id: str | None = None


class ConversationSettings(Approval):
    name: Name
    archived: bool


@routes.get("")
async def conversations(request: Request, actor: Actor, project_id: str | None = None,
                        q: str = Query("", max_length=100), archived: bool = False,
                        offset: int = Query(0, ge=0)):
    team = request.app.state.team
    await team.access(actor.id, project_id)
    async with team.db.execute("""
        SELECT id,name FROM conversations WHERE project_id IS ? AND archived=?
        AND instr(lower(name), lower(?)) > 0
        AND ((project_id IS NULL AND creator=?) OR EXISTS
             (SELECT 1 FROM project_members WHERE project_id=conversations.project_id AND user_id=?))
        ORDER BY name COLLATE NOCASE,id LIMIT 50 OFFSET ?
    """, (project_id, archived, q, actor.id, actor.id, offset)) as cur:
        return [{"id": cid, "name": name} for cid, name in await cur.fetchall()]


@routes.post("", status_code=201)
async def create(data: NewConversation, request: Request, actor: Actor):
    cid = uuid4().hex
    team = request.app.state.team
    async with team.change(actor, "create_conversation", cid, ("owner","admin","member")) as db:
        cur = await db.execute("""
            INSERT INTO conversations(id,creator,project_id,name)
            SELECT ?,?,?,? WHERE ? IS NULL OR EXISTS
            (SELECT 1 FROM project_members WHERE user_id=? AND project_id=?)
        """, (cid, actor.id, data.project_id, data.name, data.project_id, actor.id, data.project_id))
        if not cur.rowcount:
            raise HTTPException(404, "Project not found")
    return {"id": cid, "name": data.name}


@routes.get("/{cid}")
async def detail(cid: str, request: Request, actor: Actor, project_id: str | None = None):
    return await request.app.state.team.conversation(actor.id, project_id, cid)


@routes.put("/{cid}")
async def update(cid: str, data: ConversationSettings, request: Request, actor: Actor):
    return await modify(request.app.state.team, actor, cid, data)


@routes.delete("/{cid}")
async def delete(cid: str, data: Approval, request: Request, actor: Actor):
    return await modify(request.app.state.team, actor, cid, None)


async def modify(team, actor, cid, settings):
    action = "update_conversation" if settings else "delete_conversation"
    async with team.change(actor, action, cid, ("owner","admin","member")) as db:
        where = """ WHERE id=? AND creator=? AND (project_id IS NULL OR EXISTS
            (SELECT 1 FROM project_members WHERE project_id=conversations.project_id AND user_id=?))"""
        args = (cid, actor.id, actor.id)
        if settings:
            cur = await db.execute("UPDATE conversations SET name=?, archived=?" + where,
                                   (settings.name, settings.archived, *args))
        else:
            cur = await db.execute("DELETE FROM conversations" + where, args)
        if not cur.rowcount:
            raise HTTPException(404, "Manageable conversation not found")
    return {"updated": True}
