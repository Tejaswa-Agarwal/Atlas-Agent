"""Owner-only management of installation agent documents."""
import re

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field

from app.api.team import Actor, Approval
from app.core.agent_documents import DEFAULTS, REQUIRED, STRUCTURED, content_for, documents

routes = APIRouter(prefix="/v1/agent-documents", tags=["Agent documents"])
MAX_CUSTOM = 8


class Edit(Approval):
    model_config = {"str_strip_whitespace": False}
    content: str = Field(max_length=4000)
    active: bool = False
    original: str | None = Field(default=None, max_length=4000)


class Removal(Approval):
    model_config = {"str_strip_whitespace": False}
    original: str = Field(max_length=4000)


def canonical_name(name):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9 _-]{0,63}\.md", name, re.I):
        raise HTTPException(422, "Use a simple .md filename")
    return next((required for required in REQUIRED if name.lower() == required.lower()), name.lower())


@routes.get("")
async def list_documents(request: Request, response: Response, actor: Actor):
    actor.require("owner")
    saved = await documents(request.app.state.db)
    response.headers["Cache-Control"] = "no-store"
    return [{"name": name, "required": name in REQUIRED, "structured": name in STRUCTURED,
             "active": name in REQUIRED or saved[name][1]} for name in sorted(REQUIRED | saved.keys())]


@routes.get("/{name}")
async def get_document(name: str, request: Request, response: Response, actor: Actor):
    actor.require("owner")
    name = canonical_name(name)
    db = request.app.state.db
    saved = await documents(db)
    content = await content_for(db, name, saved)
    if content is None:
        raise HTTPException(404, "Agent document not found")
    response.headers["Cache-Control"] = "no-store"
    return {"name": name, "content": content, "required": name in REQUIRED,
            "structured": name in STRUCTURED, "active": name in REQUIRED or saved[name][1]}


@routes.put("/{name}")
async def save_document(name: str, data: Edit, request: Request, actor: Actor):
    actor.require("owner")
    name = canonical_name(name)
    if name in STRUCTURED:
        raise HTTPException(409, "Edit this document in installation identity and persona settings")
    if "\x00" in data.content or (name in REQUIRED and not data.content.strip()):
        raise HTTPException(422, "Enter valid Markdown content")
    async with request.app.state.team.change(actor, "edit_agent_document", name, ("owner",)) as db:
        saved = await documents(db)
        if await content_for(db, name, saved) != data.original:
            raise HTTPException(409, "Agent document changed. Reload it before saving.")
        if name not in DEFAULTS and name not in saved and len(saved.keys() - REQUIRED) >= MAX_CUSTOM:
            raise HTTPException(409, "Custom agent document limit reached")
        await db.execute("""INSERT INTO agent_documents(name,content,active) VALUES(?,?,?)
            ON CONFLICT(name) DO UPDATE SET content=excluded.content,active=excluded.active""",
            (name, data.content, name in REQUIRED or data.active))
    return {"saved": True}


@routes.delete("/{name}")
async def remove_document(name: str, data: Removal, request: Request, actor: Actor):
    actor.require("owner")
    name = canonical_name(name)
    if name in REQUIRED:
        raise HTTPException(409, "Required agent documents cannot be deleted")
    async with request.app.state.team.change(actor, "delete_agent_document", name, ("owner",)) as db:
        result = await db.execute("DELETE FROM agent_documents WHERE name=? AND content=?", (name, data.original))
        if not result.rowcount:
            raise HTTPException(409, "Agent document changed or was already deleted")
    return {"deleted": True}
