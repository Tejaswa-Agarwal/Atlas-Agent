"""Owner management and scoped catalog for inert skills."""
from base64 import b64decode
import json
import re
from secrets import randbits
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request, Response
from starlette.concurrency import run_in_threadpool
from pydantic import Field

from app.api.team import Actor, Approval
from app.tools import git_skills, skills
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
async def catalog(request: Request, actor: Actor, project_id: str | None = None,
                  agent_id: str | None = Query(None,max_length=64)):
    if agent_id and project_id:
        raise HTTPException(422,"Managed agents are available in private chats.")
    return [catalog_item(item) for item in await skills.accessible(request.app.state,actor,project_id,agent_id=agent_id)]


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
        sid,item = await run_in_threadpool(skills.archive,bytes(buffer))
    except (ValueError, OSError) as exc:
        raise HTTPException(422,str(exc)) from None
    return await save(request.app.state,actor,sid,item,replace)


class GitImport(Approval):
    source: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,31}$")
    replace: bool = False


@routes.get("/git-sources")
async def git_sources(request: Request, actor: Actor):
    actor.require("owner")
    sources = []
    for name,spec in sorted(request.app.state.settings.git_skill_sources.items()):
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}",name):
            continue
        try:
            _,commit,path = git_skills.approved(spec)
        except ValueError as exc:
            sources.append({"id":name,"error":str(exc)})
        else:
            sources.append({"id":name,"commit":commit,"directory":path})
    return {"available":git_skills.GIT.is_file(),"sources":sources}


@routes.post("/import-git",status_code=201)
async def import_git(request: Request, actor: Actor, data: GitImport):
    actor.require("owner")
    state = request.app.state
    if data.source not in state.settings.git_skill_sources:
        raise HTTPException(404,"Approved Git source not found.")
    spec = state.settings.git_skill_sources[data.source]
    if state.git_skill_slot.locked():
        raise HTTPException(409,"Another Git skill import is in progress.")
    async with state.git_skill_slot:
        try:
            _,commit,path = git_skills.approved(spec)
            sid,item = await git_skills.load(spec)
        except ValueError as exc:
            raise HTTPException(422,str(exc)) from None
        item["source"] = {"id":data.source,"commit":commit,"directory":path}
        return await save(state,actor,sid,item,data.replace)


async def save(state, actor, sid, item, replace):
    if sid in skills.BUILTIN:
        raise HTTPException(409,"Bundled skills cannot be replaced.")
    async with state.team.change(actor,"import_skill",sid,("owner",)) as db:
        exists = await one(db,"SELECT settings FROM skills WHERE id=?",(sid,))
        if exists and not replace:
            raise HTTPException(409,"This skill already exists. Select update to replace it.")
        if not exists and (await one(db,"SELECT count(*) AS n FROM skills"))["n"] >= 24:
            raise HTTPException(409,"The installation skill limit has been reached.")
        if exists:
            await archive_version(db,sid,exists["settings"])
        await install(db,sid,json.dumps(item,ensure_ascii=False))
    return {"id":sid,"enabled":False}


async def archive_version(db, sid, settings):
    await db.execute("INSERT INTO skill_versions(skill_id,settings) VALUES(?,?)",(sid,settings))
    await db.execute("""DELETE FROM skill_versions WHERE skill_id=? AND id NOT IN
        (SELECT id FROM skill_versions WHERE skill_id=? ORDER BY id DESC LIMIT 4)""",(sid,sid))


async def install(db, sid, settings):
    await db.execute("""INSERT INTO skills(id,version,settings) VALUES(?,?,?) ON CONFLICT(id)
        DO UPDATE SET version=excluded.version,settings=excluded.settings,enabled=0""",
        (sid,randbits(54)+1,settings))
    await db.execute("DELETE FROM skill_grants WHERE skill_id=?",(sid,))


@routes.get("/manage/{sid}/versions")
async def versions(sid: str, request: Request, actor: Actor):
    actor.require("owner")
    async with request.app.state.db.execute("""SELECT id,archived_at,json_extract(settings,'$.description'),
        json_extract(settings,'$.source.commit'),json_extract(settings,'$.package_info.metadata.version')
        FROM skill_versions WHERE skill_id=? ORDER BY id DESC""",(sid,)) as cursor:
        return [{"id":version,"archived_at":when,"description":summary,"commit":commit,"package_version":label}
                async for version,when,summary,commit,label in cursor]


@routes.get("/manage/{sid}/versions/{version}")
async def preview(sid: str, version: int, request: Request, actor: Actor):
    actor.require("owner")
    selected = await one(request.app.state.db,"SELECT settings FROM skill_versions WHERE skill_id=? AND id=?",(sid,version))
    if not selected:
        raise HTTPException(404,"Archived skill version not found.")
    item = json.loads(selected["settings"])
    return {"instructions":item["instructions"],"references":sorted(item["files"]),
            "scripts":sorted(item.get("scripts",{})),"assets":sorted(item.get("assets",{}))}


@routes.post("/manage/{sid}/versions/{version}/restore")
async def restore(sid: str, version: int, data: Approval, request: Request, actor: Actor):
    actor.require("owner")
    async with request.app.state.team.change(actor,"restore_skill_version",sid,("owner",)) as db:
        current = await one(db,"SELECT settings FROM skills WHERE id=?",(sid,))
        selected = await one(db,"SELECT settings FROM skill_versions WHERE skill_id=? AND id=?",(sid,version))
        if not current or not selected:
            raise HTTPException(404,"Archived skill version not found.")
        await archive_version(db,sid,current["settings"])
        await install(db,sid,selected["settings"])
    return {"id":sid,"enabled":False}


@routes.get("/manage/{sid}")
async def details(sid: str, request: Request, actor: Actor):
    actor.require("owner")
    item = await skills.read(request.app.state.db,sid)
    if not item:
        raise HTTPException(404,"Skill not found.")
    async with request.app.state.db.execute("SELECT scope,subject FROM skill_grants WHERE skill_id=? ORDER BY scope,subject",(sid,)) as cursor:
        grants = [{"scope":scope,"subject":subject} for scope,subject in await cursor.fetchall()]
    return {**catalog_item(item),"instructions":item["instructions"],"references":sorted(item["files"]),"scripts":sorted(item.get("scripts",{})),"assets":sorted(item.get("assets",{})),"grants":grants, "source":item.get("source"), "package_info":item.get("package_info",{})}


@routes.get("/manage/{sid}/reference")
async def reference(sid: str, request: Request, actor: Actor, path: str = Query(min_length=1,max_length=256)):
    actor.require("owner")
    item = await skills.read(request.app.state.db,sid)
    if not item:
        raise HTTPException(404,"Skill reference not found.")
    text = item["files"].get(path,item.get("scripts",{}).get(path))
    if text is None:
        raise HTTPException(404,"Skill file not found.")
    return {"text":text}


def asset_response(item, path):
    encoded = item.get("assets",{}).get(path) if item else None
    if not encoded:
        raise HTTPException(404,"Skill asset not found.")
    return Response(b64decode(encoded),media_type="application/octet-stream",headers={
        "Content-Disposition":"attachment; filename*=UTF-8''"+quote(path.rsplit("/",1)[-1]),
        "Cache-Control":"no-store","X-Content-Type-Options":"nosniff",
    })


@routes.get("/manage/{sid}/asset")
async def review_asset(sid: str, request: Request, actor: Actor, path: str = Query(min_length=1,max_length=256)):
    actor.require("owner")
    return asset_response(await skills.read(request.app.state.db,sid),path)


@routes.get("/{sid}/asset")
async def download_asset(sid: str, request: Request, actor: Actor, path: str = Query(min_length=1,max_length=256),
                         revision: str = Query(min_length=1,max_length=64),
                         project_id: str | None = Query(None,max_length=64),
                         agent_id: str | None = Query(None,max_length=64)):
    if project_id and agent_id:
        raise HTTPException(422,"Managed agents are available in private chats.")
    state = request.app.state
    selected = await skills.select(state,actor,project_id,sid,agent_id=agent_id)
    item = await skills.read(state.db,sid) if selected and skills.alias(selected)==revision else None
    if not item or skills.alias({**item,"agent_epoch":selected.get("agent_epoch")})!=skills.alias(selected):
        raise HTTPException(404,"Skill asset not found.")
    return asset_response(item,path)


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
