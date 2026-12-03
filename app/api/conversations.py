import re
from urllib.parse import quote
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse

from app.api.provider_setup import eligible
from app.config import DEFAULTS
from app.core import attachments, image_preview, office_extract
from app.core.team import row
from app.providers.capabilities import accepts_images
from pydantic import Field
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
        AND (instr(lower(name), lower(?)) > 0 OR EXISTS (SELECT 1 FROM session_turns t WHERE t.conversation_id=conversations.id AND (instr(lower(t.prompt),lower(?))>0 OR instr(lower(t.reply),lower(?))>0)))
        AND ((project_id IS NULL AND creator=?) OR EXISTS
             (SELECT 1 FROM project_members WHERE project_id=conversations.project_id AND user_id=?))
        ORDER BY name COLLATE NOCASE,id LIMIT 50 OFFSET ?
    """, (project_id, archived, q, q, q, actor.id, actor.id, offset)) as cur:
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


@routes.get("/attachment-capabilities")
async def attachment_capabilities(request: Request, actor: Actor):
    return {"image_resize": image_preview.available(), "upload_limit_bytes": request.app.state.settings.attachment_limit_bytes}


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
            cur = await db.execute("DELETE FROM conversations" + where, args)
        if not cur.rowcount:
            raise HTTPException(404, "Manageable conversation not found")
    return {"updated": True}


class RoutePreference(Input):
    provider: str = ""
    model: str = Field("", max_length=160)


@routes.get("/{cid}/routes")
async def choices(cid: str, request: Request, actor: Actor, project_id: str | None = None,
                  include_capabilities: bool = False):
    state = request.app.state
    await state.team.conversation(actor.id, project_id, cid)
    async with state.db.execute("SELECT preferred_provider,preferred_model FROM conversations WHERE id=?", (cid,)) as cur:
        preferred = await cur.fetchone()
    available = [[provider.name, provider.model] for provider in state.router.providers]
    result = {"preferred": preferred, "choices": available}
    if include_capabilities:
        result["image_support"] = [[name, model, accepts_images(name, model)] for name, model in available]
    return result


@routes.put("/{cid}/routes")
async def preference(cid: str, data: RoutePreference, request: Request, actor: Actor, project_id: str | None = None):
    state = request.app.state
    available = await choices(cid, request, actor, project_id)
    enabled = {name for name,_ in available["choices"]}
    custom = data.provider in enabled and data.provider in DEFAULTS and eligible(data.provider,data.model)
    if (data.provider or data.model) and not custom and [data.provider,data.model] not in available["choices"]:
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
            used, = await row(db, f"SELECT coalesce(sum({attachments.FILE_SIZE}),0) FROM chat_files")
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
            if office_extract.suffix(name) in office_extract.DOCUMENTS:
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
