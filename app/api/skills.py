"""Owner management and scoped catalog for inert skills."""
import json
from secrets import randbits
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field

from app.api.team import Actor, Approval
from app.tools import skills
from app.workers.queue import one

routes = APIRouter(prefix="/v1/skills",tags=["Skills"])


class Toggle(Approval):
    enabled: bool


class Grant(Toggle):
    scope: Literal["personal","project"]
    subject: str = Field(min_length=1,max_length=64)


def catalog_item(item):
    return {key:item[key] for key in ("id","builtin","enabled","description","permissions")}


@routes.get("")
async def catalog(request: Request, actor: Actor, project_id: str | None = None):
    return [catalog_item(item) for item in await skills.accessible(request.app.state,actor,project_id)]


@routes.get("/manage")
async def manage(request: Request, actor: Actor):
    actor.require("owner")
    return [catalog_item(item) for item in await skills.list_all(request.app.state.db)]


@routes.post("/import",status_code=201)
async def import_skill(request: Request, actor: Actor, confirm: bool = False, replace: bool = False):
    actor.require("owner")
    if not confirm:
        raise HTTPException(422,"Skill import requires confirmation.")
    buffer = bytearray()
    async for chunk in request.stream():
        if len(buffer)+len(chunk) > skills.WIRE_LIMIT:
            raise HTTPException(413,"Skill archive exceeds 256 KiB.")
        buffer.extend(chunk)
    try:
        sid,item = skills.archive(buffer)
    except (ValueError, OSError) as exc:
        raise HTTPException(422,str(exc)) from None
    if sid in skills.BUILTIN:
        raise HTTPException(409,"Bundled skills cannot be replaced.")
    async with request.app.state.team.change(actor,"import_skill",sid,("owner",)) as db:
        exists = await one(db,"SELECT id FROM skills WHERE id=?",(sid,))
        if exists and not replace:
            raise HTTPException(409,"This skill already exists. Select update to replace it.")
        if not exists and (await one(db,"SELECT count(*) AS n FROM skills"))["n"] >= 24:
            raise HTTPException(409,"The installation skill limit has been reached.")
        await db.execute("""INSERT INTO skills(id,version,settings) VALUES(?,?,?) ON CONFLICT(id)
            DO UPDATE SET version=excluded.version,settings=excluded.settings,enabled=0""",
            (sid,randbits(54)+1,json.dumps(item,ensure_ascii=False)))
        await db.execute("DELETE FROM skill_grants WHERE skill_id=?",(sid,))
    return {"id":sid,"enabled":False}


@routes.get("/manage/{sid}")
async def details(sid: str, request: Request, actor: Actor):
    actor.require("owner")
    item = await skills.read(request.app.state.db,sid)
    if not item:
        raise HTTPException(404,"Skill not found.")
    async with request.app.state.db.execute("SELECT scope,subject FROM skill_grants WHERE skill_id=? ORDER BY scope,subject",(sid,)) as cursor:
        grants = [{"scope":scope,"subject":subject} for scope,subject in await cursor.fetchall()]
    return {**catalog_item(item),"instructions":item["instructions"],"references":sorted(item["files"]),"grants":grants}


@routes.put("/manage/{sid}")
async def toggle(sid: str, data: Toggle, request: Request, actor: Actor):
    actor.require("owner")
    async with request.app.state.team.change(actor,"toggle_skill",sid,("owner",)) as db:
        found = await skills.read(db,sid)
        if not found:
            raise HTTPException(404,"Skill not found.")
        await db.execute("""INSERT INTO skills(id,enabled,settings) VALUES(?,?,'{}')
            ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled,version=version+1""",(sid,data.enabled))
    return {"saved":True}


@routes.put("/manage/{sid}/grants")
async def grant(sid: str, data: Grant, request: Request, actor: Actor):
    actor.require("owner")
    async with request.app.state.team.change(actor,"grant_skill",sid,("owner",)) as db:
        skill = await one(db,"SELECT enabled FROM skills WHERE id=?",(sid,))
        if not skill or sid in skills.BUILTIN:
            raise HTTPException(404,"Imported skill not found.")
        if data.enabled:
            table = "users" if data.scope == "personal" else "projects"
            if not skill["enabled"] or not await one(db,f"SELECT id FROM {table} WHERE id=?",(data.subject,)):
                raise HTTPException(409,"Enable the skill and choose an existing recipient.")
            if (await one(db,"SELECT count(*) AS n FROM skill_grants WHERE skill_id=?",(sid,)))["n"] >= 100:
                raise HTTPException(409,"The skill grant limit has been reached.")
            await db.execute("INSERT OR IGNORE INTO skill_grants VALUES(?,?,?)",(sid,data.scope,data.subject))
        else:
            await db.execute("DELETE FROM skill_grants WHERE skill_id=? AND scope=? AND subject=?",
                             (sid,data.scope,data.subject))
    return {"saved":True}


@routes.delete("/manage/{sid}")
async def remove(sid: str, data: Approval, request: Request, actor: Actor):
    actor.require("owner")
    if sid in skills.BUILTIN:
        raise HTTPException(409,"Bundled skills can be disabled.")
    async with request.app.state.team.change(actor,"remove_skill",sid,("owner",)) as db:
        if not (await db.execute("DELETE FROM skills WHERE id=?",(sid,))).rowcount:
            raise HTTPException(404,"Skill not found.")
    return {"removed":True}
