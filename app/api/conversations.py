import asyncio
import re
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse

from app.core import agents, attachments, image_preview, office_extract
from app.core.team import row
from app.providers.capabilities import accepts_images
from pydantic import Field
from app.api.team import Actor, Approval, Input, Name

routes = APIRouter(prefix="/v1/conversations", tags=["Conversations"])


class NewConversation(Input):
    name: Name
    project_id: str | None = None
    agent_id: str | None = Field(default=None, max_length=64)


class ConversationSettings(Approval):
    name: Name
    archived: bool


@routes.get("")
async def conversations(request: Request, actor: Actor, project_id: str | None = None,
                        q: str = Query("", max_length=100), archived: bool = False,
                        offset: int = Query(0, ge=0), recent: bool = False):
    team = request.app.state.team
    await team.access(actor.id, project_id)
    async with team.db.execute(f"""
        SELECT c.id,c.name,a.name FROM conversations c LEFT JOIN agents a ON a.id=c.agent_id
        WHERE c.project_id IS :project AND c.archived=:archived
        AND (c.agent_id IS NULL OR {agents.VISIBLE})
        AND (instr(lower(c.name),lower(:q)) > 0 OR EXISTS (
            SELECT 1 FROM session_turns t WHERE t.conversation_id=c.id
            AND (instr(lower(t.prompt),lower(:q))>0 OR instr(lower(t.reply),lower(:q))>0)))
        AND ((c.project_id IS NULL AND c.creator=:actor) OR EXISTS
             (SELECT 1 FROM project_members WHERE project_id=c.project_id AND user_id=:actor))
        ORDER BY CASE WHEN :recent THEN (SELECT max(t.id) FROM session_turns t WHERE t.conversation_id=c.id) END DESC,
            CASE WHEN :recent THEN c.rowid END DESC, c.name COLLATE NOCASE,c.id LIMIT 50 OFFSET :offset
    """, {"project": project_id, "archived": archived, "q": q, "actor": actor.id, "offset": offset,
          "recent": recent}) as cur:
        return [{"id": cid, "name": name, **({"agent_name": agent} if agent else {})}
                for cid, name, agent in await cur.fetchall()]


@routes.post("", status_code=201)
async def create(data: NewConversation, request: Request, actor: Actor):
    cid = uuid4().hex
    team = request.app.state.team
    agent_id = data.agent_id if data.agent_id != agents.LEGACY else None
    async with team.change(actor, "create_conversation", cid, ("owner","admin","member")) as db:
        if agent_id is not None:
            if data.project_id is not None:
                raise HTTPException(422, "Managed agents currently use private conversations")
            await agents.lookup(db, agent_id, actor.id, available=True)
        cur = await db.execute("""
            INSERT INTO conversations(id,creator,project_id,name,agent_id)
            SELECT ?,?,?,?,? WHERE ? IS NULL OR EXISTS
            (SELECT 1 FROM project_members WHERE user_id=? AND project_id=?)
        """, (cid, actor.id, data.project_id, data.name, agent_id, data.project_id, actor.id, data.project_id))
        if not cur.rowcount:
            raise HTTPException(404, "Project not found")
    return {"id": cid, "name": data.name}


@routes.get("/attachment-capabilities")
async def attachment_capabilities(request: Request, actor: Actor):
    return {"image_resize": image_preview.available(), "upload_limit_bytes": request.app.state.settings.attachment_limit_bytes}


@routes.get("/earlier-history")
async def earlier_history(request: Request, actor: Actor, project_id: str | None = None,
                          q: str = Query("", max_length=100)):
    team = request.app.state.team
    await team.access(actor.id, project_id)
    present = await row(team.db, """SELECT 1 FROM session_turns WHERE conversation_id IS NULL AND project_id IS ?
        AND (project_id IS NOT NULL OR author=?)
        AND (?='' OR instr(lower(prompt),lower(?))>0 OR instr(lower(reply),lower(?))>0) LIMIT 1""",
        (project_id, actor.id, q, q, q))
    return {"available": bool(present)}


@routes.post("/clear-history")
async def clear_history(data: Approval, request: Request, actor: Actor, conversation_id: str | None = None):
    team = request.app.state.team
    async with team.change(actor, "clear_history", conversation_id or actor.id, ("owner", "admin", "member")) as db:
        if conversation_id:
            if not await row(db, "SELECT 1 FROM conversations WHERE id=? AND creator=? AND project_id IS NULL",
                             (conversation_id, actor.id)):
                raise HTTPException(404, "Private conversation not found")
            await agents.conversation_agent(db, conversation_id, actor.id)
        scope = "project_id IS NULL AND conversation_id IS ? AND author=?"
        args = (conversation_id, actor.id)
        if await row(db, f"SELECT 1 FROM chat_runs WHERE {scope} AND status='running' LIMIT 1", args):
            raise HTTPException(409, "Stop the active generation first")
        await decline_run_reviews(db, scope, args)
        await db.execute(f"DELETE FROM chat_runs WHERE {scope}", args)
        await db.execute(f"DELETE FROM session_turns WHERE {scope}", args)
        if conversation_id:
            await db.execute("DELETE FROM conversation_summaries WHERE conversation_id=?", (conversation_id,))
            await db.execute("DELETE FROM chat_files WHERE conversation_id=?", (conversation_id,))
    return {"cleared": True}


async def decline_run_reviews(db, scope, args):
    await db.execute(f"""UPDATE write_proposals SET status='declined' WHERE status='pending'
        AND request_id IN (SELECT id FROM chat_runs WHERE {scope})""", args)


@routes.get("/route-options")
async def default_choices(request: Request, actor: Actor, project_id: str | None = None,
                          agent_id: str | None = Query(None, max_length=64)):
    state = request.app.state
    await state.team.access(actor.id, project_id)
    agent = await agents.lookup(state.db, agent_id, actor.id) if agent_id else None
    return route_options(state.router, agent, include_capabilities=True)


@routes.get("/model-catalog")
async def model_catalog(request: Request, response: Response, actor: Actor, project_id: str | None = None,
                        conversation_id: str | None = None, agent_id: str | None = Query(None, max_length=64)):
    actor.require("owner", "admin", "member")
    state = request.app.state
    await state.team.access(actor.id, project_id)
    if conversation_id:
        await state.team.conversation(actor.id, project_id, conversation_id)
        agent = await agents.conversation_agent(state.db, conversation_id, actor.id)
    elif agent_id and agent_id != agents.LEGACY:
        agent = await agents.lookup(state.db, agent_id, actor.id)
    else:
        agent = None
    providers = agents.providers_for(state.router, agent) if agent else state.router.providers
    response.headers["Cache-Control"] = "no-store"
    return {"providers": await asyncio.gather(
        *(state.chat_catalog.entries_for(provider, managed=bool(agent)) for provider in providers)
    )}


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
        if not settings or settings.archived:
            async with db.execute("SELECT 1 FROM conversations" + where, args) as cur:
                if not await cur.fetchone():
                    raise HTTPException(404, "Manageable conversation not found")
            async with db.execute("SELECT 1 FROM chat_runs WHERE conversation_id=? AND status='running'", (cid,)) as cur:
                if await cur.fetchone():
                    raise HTTPException(409, "Stop the active generation first")
        if settings:
            cur = await db.execute("UPDATE conversations SET name=?, archived=?" + where,
                                   (settings.name, settings.archived, *args))
        else:
            await decline_run_reviews(db, "conversation_id=?", (cid,))
            cur = await db.execute("DELETE FROM conversations" + where, args)
        if not cur.rowcount:
            raise HTTPException(404, "Manageable conversation not found")
    return {"updated": True}


class RoutePreference(Input):
    provider: str = Field("", max_length=64)
    model: str = Field("", max_length=160)


def route_options(router, agent=None, *, preferred=(None, None), include_capabilities=False):
    providers = agents.providers_for(router, agent) if agent else router.providers
    available = [[provider.name, provider.model] for provider in providers]
    result = {"preferred": preferred, "choices": available}
    if agent:
        result["managed"] = True
    if include_capabilities:
        result["image_support"] = [[name, model, accepts_images(name, model)] for name, model in available]
    return result


@routes.get("/{cid}/routes")
async def choices(cid: str, request: Request, actor: Actor, project_id: str | None = None,
                  include_capabilities: bool = False):
    state = request.app.state
    detail = await state.team.conversation(actor.id, project_id, cid)
    if detail.get("agent"):
        agent = await agents.lookup(state.db, detail["agent"]["id"], actor.id)
        return route_options(state.router, agent, include_capabilities=include_capabilities)
    preferred = await row(state.db, "SELECT preferred_provider,preferred_model FROM conversations WHERE id=?", (cid,))
    return route_options(state.router, preferred=preferred or (None, None), include_capabilities=include_capabilities)


@routes.put("/{cid}/routes")
async def preference(cid: str, data: RoutePreference, request: Request, actor: Actor, project_id: str | None = None):
    state = request.app.state
    available = await choices(cid, request, actor, project_id)
    if available.get("managed"):
        raise HTTPException(403, "The owner manages this agent's provider chain")
    if data.provider or data.model:
        provider = next((p for p in state.router.providers if p.name == data.provider), None)
        if not provider or not await state.chat_catalog.select(provider, data.model):
            raise HTTPException(422, "Select an enabled route")
    async with state.team.change(actor,"conversation_route",cid,("owner","admin","member")) as db:
        cur = await db.execute("""UPDATE conversations SET preferred_provider=?,preferred_model=?
            WHERE id=? AND creator=? AND archived=0 AND (project_id IS NULL OR EXISTS
            (SELECT 1 FROM project_members WHERE project_id=conversations.project_id AND user_id=?))""",
            (data.provider or None,data.model or None,cid,actor.id,actor.id))
        if not cur.rowcount:
            raise HTTPException(403, "Conversation is read-only")
    return {"updated": True}


@routes.post("/{cid}/files", status_code=201)
async def upload(cid: str, request: Request, actor: Actor, name: str = Query(min_length=1,max_length=100),
                 project_id: str | None = None):
    team = request.app.state.team
    detail = await team.conversation(actor.id, project_id, cid)
    actor.require("member", "admin", "owner")
    if detail["archived"]:
        raise HTTPException(409, "Conversation is archived")
    suffix = office_extract.suffix(name)
    document = suffix if suffix in office_extract.DOCUMENTS else None
    limit = request.app.state.settings.attachment_limit_bytes
    if not re.fullmatch(r"[\w .-]+\.[a-z]+", name, re.I) or (
        suffix not in attachments.TEXT_SUFFIXES and not attachments.image_mime(name) and not document
    ):
        raise HTTPException(422, "Choose a supported text, source code, Office, PDF, ZIP, PNG or JPEG file")
    declared = request.headers.get("content-length")
    if declared:
        try:
            size_hint = int(declared)
        except ValueError:
            raise HTTPException(400, "Invalid content length") from None
        if size_hint > limit:
            raise HTTPException(413, f"Attachment exceeds the configured limit of {limit:,} bytes")
    fid = uuid4().hex
    with attachments.temporary_file(team.path.parent) as file:
        size = await attachments.stage(request, file, attachments.image_mime(name), document=document, maximum=limit)
        async with team.change(actor, "attach_file", cid, ("owner", "admin", "member")) as db:
            await agents.conversation_agent(db, cid, actor.id)
            used, = await row(db, f"SELECT coalesce(sum({attachments.FILE_SIZE}),0) + (SELECT coalesce(sum(size),0) FROM library_files) FROM chat_files")
            if used + size > request.app.state.settings.attachment_storage_bytes:
                raise HTTPException(413, "Attachment storage quota reached")
            cur = await db.execute("""INSERT INTO chat_files(id,conversation_id,author,name,content,size)
                SELECT ?,id,?,?,X'',? FROM conversations WHERE id=? AND archived=0 AND
                ((project_id IS NULL AND creator=?) OR EXISTS
                (SELECT 1 FROM project_members WHERE project_id=conversations.project_id AND user_id=?))
                AND (SELECT count(*) FROM chat_files WHERE conversation_id=?)<16""",
                (fid, actor.id, name, size, cid, actor.id, actor.id, cid))
            if not cur.rowcount:
                raise HTTPException(409, "Conversation unavailable or attachment limit reached")
            await attachments.store_parts(db, fid, file, size)
    return {"id": fid, "name": name, "size": size} | ({"processing_state": "stored"} if document else {})


@routes.get("/{cid}/files")
async def files(cid: str, request: Request, actor: Actor, project_id: str | None = None):
    team = request.app.state.team
    await team.conversation(actor.id, project_id, cid)
    async with team.db.execute(f"""SELECT id,name,{attachments.FILE_SIZE},i.partial
        FROM chat_files LEFT JOIN chat_document_index i ON i.file_id=chat_files.id
        WHERE conversation_id=? ORDER BY chat_files.rowid""", (cid,)) as cur:
        items = []
        for fid, name, size, partial in await cur.fetchall():
            item = {"id": fid, "name": name, "size": size}
            if office_extract.suffix(name) in office_extract.DOCUMENTS | {"csv","tsv"}:
                item["processing_state"] = ("stored" if partial is None else
                                            "partially indexed" if partial else "supported text indexed")
            items.append(item)
        return items


@routes.get("/{cid}/files/{fid}")
async def download(cid: str, fid: str, request: Request, actor: Actor, project_id: str | None = None):
    team = request.app.state.team
    await team.conversation(actor.id, project_id, cid)
    item = await row(team.db, "SELECT name,size FROM chat_files WHERE conversation_id=? AND id=?", (cid, fid))
    if not item:
        raise HTTPException(404, "Attachment not found")
    name, size = item
    headers = {
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(name),
        "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store",
    }
    if size is None:
        legacy = await row(team.db, "SELECT content FROM chat_files WHERE id=?", (fid,))
        if legacy is None:
            raise HTTPException(404, "Attachment not found")
        await team.conversation(actor.id, project_id, cid)
        return Response(legacy[0], media_type="application/octet-stream", headers=headers)
    await team.conversation(actor.id, project_id, cid)
    headers["Content-Length"] = str(size)
    async def download_parts():
        async for part in attachments.parts(team.db, fid, size):
            try:
                await team.conversation(actor.id, project_id, cid)
            except HTTPException:
                return
            yield part

    return StreamingResponse(download_parts(), media_type="application/octet-stream", headers=headers)
