from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import Field

from app.api.team import Actor, Input
from app.memory import store

routes = APIRouter(prefix="/v1/memories", tags=["Memory"])


class Note(Input):
    scope: store.Scope = "personal"
    project_id: str | None = Field(default=None, min_length=1, max_length=64)
    kind: store.Kind = "fact"
    content: str = Field(min_length=1, max_length=2000)


@routes.post("")
async def remember(note: Note, request: Request, actor: Actor):
    item_id = await store.save(request.app.state.db, actor.id, note.scope, note.project_id, note.kind, note.content)
    return {"id": item_id}


@routes.get("")
async def search(request: Request, actor: Actor, scope: store.Scope = "personal",
                 project_id: str | None = None, q: Annotated[str | None, Query(max_length=512)] = None,
                 limit: Annotated[int, Query(ge=1, le=50)] = 20):
    if (scope == "project") != (project_id is not None):
        raise HTTPException(422, "Supply project_id only for project memory")
    if project_id is not None:
        await request.app.state.team.access(actor.id, project_id)
    return await store.retrieve(request.app.state.db, actor.id, project_id, [scope], q, limit)


@routes.delete("/{item_id}")
async def forget(item_id: int, request: Request, actor: Actor, confirm: bool = False):
    if not confirm:
        raise HTTPException(422, "Confirm memory deletion")
    await store.forget(request.app.state.db, actor.id, item_id)
    return {"deleted": True}
