import json
from typing import Annotated

import aiosqlite
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import Field, ValidationError

from app.api.team import Actor, Input
from app.memory import store

routes = APIRouter(prefix="/v1/memories", tags=["Memory"])


class NoteContent(Input):
    kind: store.Kind = "fact"
    content: str = Field(min_length=1, max_length=2000)


class Note(NoteContent):
    scope: store.Scope = "personal"
    project_id: str | None = Field(default=None, min_length=1, max_length=64)


class MemoryArchive(Input):
    memories: list[NoteContent] = Field(max_length=1000)


async def check_scope(request, actor, scope, project_id):
    if (scope == "project") != (project_id is not None):
        raise HTTPException(422, "Supply project_id only for project memory")
    if project_id is not None:
        await request.app.state.team.access(actor.id, project_id)


@routes.post("")
async def remember(note: Note, request: Request, actor: Actor):
    item_id = await store.save(request.app.state.db, actor.id, note.scope, note.project_id, note.kind, note.content)
    return {"id": item_id}


@routes.get("")
async def search(request: Request, response: Response, actor: Actor, scope: store.Scope = "personal",
                 project_id: str | None = None, q: Annotated[str | None, Query(max_length=512)] = None,
                 limit: Annotated[int, Query(ge=1, le=50)] = 20,
                 offset: Annotated[int, Query(ge=0)] = 0):
    await check_scope(request, actor, scope, project_id)
    response.headers["Cache-Control"] = "no-store"
    return await store.retrieve(request.app.state.db, actor.id, project_id, [scope], q, limit, offset)


@routes.get("/export")
async def export_notes(request: Request, actor: Actor, scope: store.Scope = "personal", project_id: str | None = None):
    await check_scope(request, actor, scope, project_id)
    notes = await store.retrieve(request.app.state.db, actor.id, project_id, [scope], None, 1001)
    if len(notes) > 1000:
        raise HTTPException(409, "Export supports scopes with at most 1,000 memories")
    archive = {"memories": [{"kind": item["kind"], "content": item["content"]} for item in notes]}
    return Response(json.dumps(archive,ensure_ascii=False),media_type="application/json",
                    headers={"Content-Disposition":'attachment; filename="atlas-memories.json"',"Cache-Control":"no-store"})


@routes.post("/import")
async def import_notes(request: Request, actor: Actor, scope: store.Scope = "personal", project_id: str | None = None):
    await check_scope(request, actor, scope, project_id)
    actor.require(*(("owner","admin") if scope == "team" else ("owner","admin","member")))
    raw = bytearray()
    async for block in request.stream():
        if len(raw) + len(block) > 12 * 1024 * 1024:
            raise HTTPException(413, "Memory import exceeds 12 MiB")
        raw.extend(block)
    try:
        archive = MemoryArchive.model_validate_json(raw)
    except ValidationError:
        raise HTTPException(422, "Invalid memory archive. Use an Atlas export with at most 1,000 memories") from None
    state = request.app.state
    async with aiosqlite.connect(state.settings.database) as db:
        await db.execute("PRAGMA foreign_keys=ON")
        await db.execute("BEGIN IMMEDIATE")
        for item in archive.memories:
            await store.save(db,actor.id,scope,project_id,item.kind,item.content)
        await db.commit()
    return {"processed":len(archive.memories)}


@routes.put("/{item_id}")
async def edit(item_id: int, note: NoteContent, request: Request, actor: Actor):
    await store.update(request.app.state.db, actor.id, item_id, note.kind, note.content)
    return {"updated":True}


@routes.delete("/{item_id}")
async def forget(item_id: int, request: Request, actor: Actor, confirm: bool = False):
    if not confirm:
        raise HTTPException(422, "Confirm memory deletion")
    await store.forget(request.app.state.db, actor.id, item_id)
    return {"deleted": True}
