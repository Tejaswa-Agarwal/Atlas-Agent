"""Owner catalog and access management for deployment-approved executable profiles."""
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field

from app.api.team import Actor, Approval
from app.tools import local_execution as tools
from app.tools.registry import ToolFailure
from app.workers.queue import one

routes = APIRouter(prefix="/v1/integrations/executables",tags=["Approved executables"])


class Grant(Approval):
    scope: Literal["personal","project"]
    subject: str = Field(min_length=1,max_length=64)
    enabled: bool


@routes.get("")
async def catalog(request:Request, actor:Actor):
    actor.require("owner")
    state = request.app.state
    profiles = {}
    versions = {}
    for name in sorted(tools.profile_names(state.settings)):
        try:
            selected = tools.profile(state.settings,name)
        except ToolFailure as exc:
            profiles[name] = {"id":name,"error":str(exc),"description":""}
        else:
            profiles[name] = {"id":name,"description":selected.description}
            versions[name] = selected.version
    async with state.db.execute("SELECT profile,scope,subject,version FROM executable_grants ORDER BY profile,scope,subject") as cursor:
        grants = []
        async for name,scope,subject,version in cursor:
            if name not in profiles:
                profiles[name] = {"id":name,"description":"","error":"This profile is absent from the deployment."}
            grants.append({"id":name,"scope":scope,"subject":subject,"stale":version!=versions.get(name)})
    return {"profiles":list(profiles.values()),"grants":grants}


@routes.post("/{name}/test")
async def probe(name:str, data:Approval, request:Request, actor:Actor):
    actor.require("owner")
    state = request.app.state
    try:
        profile = tools.profile(state.settings,name)
        async with state.executable_slot:
            if name in tools.SOURCE_PROFILES:
                await tools.run_reviewed(state.settings,profile.program,name)
            else:
                await tools.run(profile.program,b"",timeout=4,probe=True)
    except ToolFailure as exc:
        raise HTTPException(422,str(exc)) from None
    return {"ready":True}


@routes.put("/{name}/grants")
async def grant(name:str, data:Grant, request:Request, actor:Actor):
    actor.require("owner")
    state = request.app.state
    async with state.team.change(actor,"grant_executable",name,("owner",)) as db:
        if not data.enabled:
            await db.execute("DELETE FROM executable_grants WHERE profile=? AND scope=? AND subject=?",
                             (name,data.scope,data.subject))
            return {"saved":True}
        if name in tools.SOURCE_PROFILES and data.scope != "personal":
            raise HTTPException(422,"Reviewed source execution requires a personal chat grant.")
        try:
            selected = tools.profile(state.settings,name)
        except ToolFailure as exc:
            raise HTTPException(422,str(exc)) from None
        table = "projects" if data.scope == "project" else "users"
        if not await one(db,f"SELECT id FROM {table} WHERE id=?",(data.subject,)):
            raise HTTPException(404,"Grant recipient not found.")
        existing = await one(db,"SELECT version FROM executable_grants WHERE profile=? AND scope=? AND subject=?",
                             (name,data.scope,data.subject))
        if not existing and (await one(db,"SELECT count(*) AS n FROM executable_grants"))["n"] >= 240:
            raise HTTPException(409,"The executable grant limit has been reached.")
        await db.execute("""INSERT INTO executable_grants(profile,scope,subject,version,epoch) VALUES(?,?,?,?,?)
            ON CONFLICT(profile,scope,subject) DO UPDATE SET version=excluded.version,epoch=excluded.epoch
            WHERE version!=excluded.version""",(name,data.scope,data.subject,selected.version,uuid4().hex))
    return {"saved":True}
