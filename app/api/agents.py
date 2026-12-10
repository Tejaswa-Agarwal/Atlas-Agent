"""Owner-only agent management and authenticated discovery."""
import asyncio
import json
import time
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field

from app.api.team import Actor, Approval, Name
from app.core import agent_capabilities, agents, cognitive_workspace
from app.core.team import row

routes = APIRouter(prefix="/v1/agents", tags=["Agents"])


class AgentSettings(Approval):
    name: Name
    description: str = Field(default="", max_length=400)
    avatar: str = Field(default="✦", min_length=1, max_length=12, pattern=r"^[^\x00-\x1f\x7f]+$")
    purpose: str = Field(default="", max_length=500)
    identity_md: str = Field(default="", max_length=2000)
    soul_md: str = Field(default="", max_length=4000)
    knowledge_md: str = Field(default="", max_length=4000)
    routes: list[list[str]] = Field(default_factory=list, max_length=6)
    grants: list[str] = Field(default_factory=list, max_length=len(agents.SAFE_GRANTS))
    experimental: bool = False
    memory_enabled: bool = False
    context_tokens: int = Field(default=8192, ge=2048, le=32000)
    concurrency: int = Field(default=2, ge=1, le=8)
    max_tokens: int = Field(default=1024, ge=1, le=8192)
    daily_tokens: int = Field(default=100000, ge=1, le=10000000)
    turns: int = Field(default=4, ge=1, le=8)
    calls: int = Field(default=4, ge=0, le=10)


class Publication(Approval):
    visibility: Literal["private", "restricted", "public"]
    published: bool


class StateChange(Approval):
    action: Literal["pause", "resume", "stop", "archive", "restore"]


class Grant(Approval):
    enabled: bool


class ScheduleSettings(Approval):
    prompt: str = Field(min_length=1, max_length=4000)
    interval_seconds: int = Field(ge=60, le=31536000)
    enabled: bool


async def stop_jobs(state, agent_id):
    async with state.db.execute("""UPDATE jobs SET status='cancelled',progress='Cancelled',finished_at=?
        WHERE agent_id=? AND status IN ('queued','running') RETURNING id""",
        (int(time.time()), agent_id)) as cursor:
        cancelled = await cursor.fetchall()
    queue = state.jobs
    if (queue.active_id,) in cancelled and queue.task:
        queue.task.cancel()
        await asyncio.gather(queue.task, return_exceptions=True)


async def stop_runs(state, agent_id, uid=None):
    async with state.db.execute("""
        SELECT r.id FROM chat_runs r JOIN conversations c ON c.id=r.conversation_id
        WHERE c.agent_id=? AND r.status='running' AND (? IS NULL OR r.author=?)
    """, (agent_id, uid, uid)) as cursor:
        running = await cursor.fetchall()
    tasks = [state.run_tasks[rid] for (rid,) in running if rid in state.run_tasks]
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
    await state.db.executemany("UPDATE chat_runs SET status='cancelled' WHERE id=? AND status='running'", running)


def checked_values(data, router):
    values = data.model_dump(exclude={"confirm"})
    enabled = {(p.name, p.model) for p in router.providers}
    configured = [tuple(pair) for pair in data.routes]
    if any(pair not in enabled for pair in configured) or len(set(configured)) != len(configured):
        raise HTTPException(422, "Select distinct enabled provider and model routes")
    if set(data.grants) - agents.SAFE_GRANTS:
        raise HTTPException(422, "Only isolated tools can be granted to managed agents")
    for field in ("routes", "grants"):
        values[field] = json.dumps(values[field])
    return values


@routes.get("")
async def directory(request: Request, response: Response, actor: Actor):
    state = request.app.state
    response.headers["Cache-Control"] = "no-store"
    response.headers["Vary"] = "Authorization, Cookie"
    from app.core.agent_settings import assistant_name, resolve

    legacy = {"id": agents.LEGACY, "name": assistant_name((await resolve(state.db))["effective"]),
              "avatar": "✦", "description": "The original Atlas assistant", "purpose": "",
              "paused": False, "capabilities": ["chat", "attachments", "tools"], "mode": "on-demand"}
    async with state.db.execute(f"SELECT a.id FROM agents a WHERE {agents.VISIBLE} AND a.archived=0 ORDER BY a.name,a.id",
                                {"actor": actor.id}) as cursor:
        ids = await cursor.fetchall()
    visible = [legacy]
    for (aid,) in ids:
        try:
            item = await agents.lookup(state.db, aid, actor.id)
        except HTTPException as exc:
            if exc.status_code == 404:
                continue
            raise
        if not item["archived"]:
            profile = agents.profile(item)
            if await row(state.db, "SELECT 1 FROM job_schedules WHERE agent_id=? AND enabled=1", (aid,)):
                profile.update(mode="scheduled", capabilities=[*profile["capabilities"], "owner-scheduled runs"])
            profile["available"] = not item["paused"] and bool(agents.providers_for(state.router, item))
            visible.append(profile)
    default, = await row(state.db, "SELECT agent_id FROM agent_default")
    return {"default": default if any(item["id"] == default and item.get("available", not item["paused"]) for item in visible) else agents.LEGACY,
            "agents": visible}


@routes.get("/manage")
async def manage(request: Request, response: Response, actor: Actor):
    actor.require("owner")
    response.headers["Cache-Control"] = "no-store"
    state = request.app.state
    async with state.db.execute("SELECT id FROM agents WHERE deleted=0 ORDER BY name,id") as cursor:
        ids = await cursor.fetchall()
    default, = await row(state.db, "SELECT agent_id FROM agent_default")
    items = []
    for (aid,) in ids:
        item = await agents.lookup(state.db, aid, actor.id, management=True)
        async with state.db.execute("""SELECT u.id,u.name FROM agent_access a
            JOIN users u ON u.id=a.user_id WHERE a.agent_id=? ORDER BY u.name,u.id""", (aid,)) as cursor:
            item["users"] = [{"id": uid, "name": name} for uid, name in await cursor.fetchall()]
        active, finished = await row(state.db, """SELECT count(CASE WHEN r.status='running' THEN 1 END),
            count(CASE WHEN r.status='completed' THEN 1 END) FROM chat_runs r JOIN conversations c ON c.id=r.conversation_id
            WHERE c.agent_id=?""", (aid,))
        usage = await row(state.db, "SELECT reserved_tokens,attempts FROM agent_daily_usage WHERE agent_id=? AND day=date('now')",
                          (aid,))
        scheduled = await row(state.db, """SELECT json_extract(spec,'$.prompt'),interval_seconds,next_run,enabled
            FROM job_schedules WHERE agent_id=?""", (aid,))
        item["schedule"] = dict(zip(("prompt", "interval_seconds", "next_run", "enabled"), scheduled)) if scheduled else None
        if item["schedule"]:
            item["schedule"]["enabled"] = bool(item["schedule"]["enabled"])
        async with state.db.execute("""SELECT id,status,run_at FROM jobs WHERE agent_id=?
            ORDER BY run_at DESC LIMIT 5""", (aid,)) as cursor:
            item["jobs"] = [dict(id=jid, status=status, run_at=when) for jid, status, when in await cursor.fetchall()]
        item.update(active=active, completed=finished, reserved_today=usage[0] if usage else 0, attempts_today=usage[1] if usage else 0)
        items.append(item)
    return {"agents": items, "default": default or agents.LEGACY,
            "routes": [[p.name, p.model] for p in state.router.providers]}


@routes.post("/manage", status_code=201)
async def create(data: AgentSettings, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    values = checked_values(data, state.router)
    aid = uuid4().hex
    async with state.team.change(actor, "create_agent", aid, ("owner",)) as db:
        await db.execute(f"INSERT INTO agents(id,{','.join(values)}) VALUES(:id,{','.join(':'+k for k in values)})",
                         {**values, "id": aid})
    return {"id": aid}


@routes.put("/manage/{aid}")
async def edit(aid: str, data: AgentSettings, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    values = checked_values(data, state.router)
    async with state.team.change(actor, "edit_agent", aid, ("owner",)) as db:
        before = await agents.lookup(db, aid, actor.id, management=True)
        if data.experimental and before["published"]:
            raise HTTPException(409, "Unpublish this agent before making it experimental")
        await db.execute(f"UPDATE agents SET {','.join(k+'=:'+k for k in values)} WHERE id=:id", {**values, "id": aid})
        await db.execute("UPDATE cognitive_goals SET lease=NULL,pending=NULL WHERE agent_id=?", (aid,))
        await cognitive_workspace.invalidate(db, aid)
    await stop_runs(state, aid)
    await stop_jobs(state, aid)
    await state.cognition.interrupt(aid)
    return {"saved": True}


@routes.post("/manage/{aid}/duplicate", status_code=201)
async def duplicate(aid: str, data: Approval, request: Request, actor: Actor):
    actor.require("owner")
    created = uuid4().hex
    state = request.app.state
    async with state.team.change(actor, "duplicate_agent", created, ("owner",)) as db:
        original = await agents.lookup(db, aid, actor.id, management=True)
        fields = list(AgentSettings.model_fields.keys() - {"confirm"})
        values = {field: original[field] for field in fields}
        values.update(id=created, name=original["name"][:95] + " copy")
        for field in ("grants", "routes"):
            values[field] = json.dumps(values[field])
        await db.execute(f"INSERT INTO agents({','.join(values)}) VALUES({','.join(':'+k for k in values)})", values)
    return {"id": created}


@routes.put("/manage/{aid}/publication")
async def publish(aid: str, data: Publication, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    async with state.team.change(actor, "publish_agent" if data.published else "unpublish_agent", aid, ("owner",)) as db:
        item = await agents.lookup(db, aid, actor.id, management=True)
        if data.published and (item["experimental"] or item["archived"]):
            raise HTTPException(422, "Archived and experimental agents cannot be published")
        await db.execute("UPDATE agents SET visibility=?,published=? WHERE id=?", (data.visibility, data.published, aid))
    await stop_runs(state, aid)
    return {"saved": True}


@routes.put("/manage/{aid}/access/{uid}")
async def grant(aid: str, uid: str, data: Grant, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    async with state.team.change(actor, "grant_agent" if data.enabled else "revoke_agent", aid, ("owner",)) as db:
        await agents.lookup(db, aid, actor.id, management=True)
        if not await row(db, "SELECT 1 FROM users WHERE id=?", (uid,)):
            raise HTTPException(404, "User not found")
        if data.enabled:
            await db.execute("INSERT OR IGNORE INTO agent_access VALUES(?,?)", (aid, uid))
        else:
            await db.execute("DELETE FROM agent_access WHERE agent_id=? AND user_id=?", (aid, uid))
    if not data.enabled:
        await stop_runs(state, aid, uid)
    return {"saved": True}


@routes.put("/manage/{aid}/schedule")
async def configure_schedule(aid: str, data: ScheduleSettings, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    spec = json.dumps({"kind": "agent", "prompt": data.prompt, "use_tools": False})
    async with state.team.change(actor, "agent_schedule", aid, ("owner",)) as db:
        item = await agents.lookup(db, aid, actor.id, management=True)
        if item["archived"] and data.enabled:
            raise HTTPException(409, "Restore the agent before enabling a schedule")
        # Disable while moving the next deadline so the existing enqueue trigger cannot fire on editing.
        existing = await row(db, "SELECT id FROM job_schedules WHERE agent_id=?", (aid,))
        next_run = int(time.time()) + data.interval_seconds
        if existing:
            await db.execute("""UPDATE job_schedules SET enabled=0,spec=?,interval_seconds=?,next_run=?
                WHERE id=?""", (spec, data.interval_seconds, next_run, existing[0]))
            await db.execute("UPDATE job_schedules SET enabled=? WHERE id=?", (data.enabled, existing[0]))
        else:
            await db.execute("""INSERT INTO job_schedules(id,owner_id,spec,interval_seconds,next_run,enabled,agent_id)
                VALUES(?,?,?,?,?,?,?)""", (uuid4().hex, actor.id, spec, data.interval_seconds, next_run, data.enabled, aid))
    await stop_jobs(state, aid)
    return {"saved": True}


@routes.put("/manage/{aid}/state")
async def change_state(aid: str, data: StateChange, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    changes = {"pause": "paused=1", "resume": "paused=0", "stop": "paused=1",
               "archive": "archived=1,published=0", "restore": "archived=0"}
    async with state.team.change(actor, "agent_" + data.action, aid, ("owner",)) as db:
        await agents.lookup(db, aid, actor.id, management=True)
        if data.action in ("archive", "stop"):
            await cognitive_workspace.invalidate(db, aid)
        if data.action == "archive":
            await db.execute("UPDATE cognitive_policies SET mode='off' WHERE agent_id=?", (aid,))
            await db.execute("UPDATE job_schedules SET enabled=0 WHERE agent_id=?", (aid,))
            await db.execute("UPDATE agent_default SET agent_id=NULL WHERE agent_id=?", (aid,))
        await db.execute(f"UPDATE agents SET {changes[data.action]} WHERE id=?", (aid,))
    if data.action in ("pause", "stop", "archive"):
        await stop_runs(state, aid)
        await stop_jobs(state, aid)
        await state.cognition.interrupt(aid)
    return {"saved": True}


@routes.put("/manage/{aid}/default")
async def set_default(aid: str, data: Approval, request: Request, actor: Actor):
    actor.require("owner")
    async with request.app.state.team.change(actor, "default_agent", aid, ("owner",)) as db:
        if aid != agents.LEGACY:
            item = await agents.lookup(db, aid, actor.id, available=True)
            if not item["published"] or item["visibility"] != "public":
                raise HTTPException(422, "Publish the agent publicly before making it the platform default")
        await db.execute("UPDATE agent_default SET agent_id=?", (None if aid == agents.LEGACY else aid,))
    return {"saved": True}


@routes.delete("/manage/{aid}")
async def delete(aid: str, data: Approval, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    async with state.team.change(actor, "delete_agent", aid, ("owner",)) as db:
        await agents.lookup(db, aid, actor.id, management=True)
        await db.execute("UPDATE job_schedules SET enabled=0 WHERE agent_id=?", (aid,))
        await cognitive_workspace.invalidate(db, aid)
        if (await row(db, "SELECT 1 FROM conversations WHERE agent_id=? LIMIT 1", (aid,))
                or await row(db, "SELECT 1 FROM jobs WHERE agent_id=? LIMIT 1", (aid,))
                or await row(db, "SELECT 1 FROM cognitive_policies WHERE agent_id=?", (aid,))):
            await db.execute("UPDATE agents SET deleted=1,archived=1,published=0 WHERE id=?", (aid,))
            await db.execute("UPDATE agent_default SET agent_id=NULL WHERE agent_id=?", (aid,))
            await db.execute("DELETE FROM agent_access WHERE agent_id=?", (aid,))
        else:
            await db.execute("DELETE FROM job_schedules WHERE agent_id=?", (aid,))
            await db.execute("DELETE FROM agents WHERE id=?", (aid,))
    await stop_runs(state, aid)
    await stop_jobs(state, aid)
    await state.cognition.interrupt(aid)
    return {"deleted": True}


@routes.get("/{aid}/memories")
async def memories(aid: str, request: Request, response: Response, actor: Actor):
    response.headers["Cache-Control"] = "no-store"
    db = request.app.state.db
    await agents.lookup(db, aid, actor.id)
    return await agents.memory_entries(db, aid, actor.id)


@routes.delete("/{aid}/memories/{mid}")
async def forget(aid: str, mid: int, data: Approval, request: Request, actor: Actor):
    state = request.app.state
    async with state.team.change(actor, "forget_agent_memory", str(mid), ("owner", "admin", "member")) as db:
        await agents.lookup(db, aid, actor.id)
        cursor = await db.execute("DELETE FROM agent_memories WHERE id=? AND agent_id=? AND user_id=?",
                                  (mid, aid, actor.id))
        if not cursor.rowcount:
            raise HTTPException(404, "Private memory not found")
    return {"deleted": True}


class CapabilityGrant(Approval):
    kind: Literal["mcp","skill","http","executable"]
    name: str = Field(min_length=1,max_length=64)
    server: str = Field(default="",max_length=32)
    mode: Literal["read","review"] = "read"
    enabled: bool


@routes.get("/manage/{agent_id}/capabilities")
async def capability_catalog(agent_id: str, request: Request, actor: Actor):
    from app.tools import custom_http, local_execution, mcp, skills
    from app.tools.registry import ToolFailure

    actor.require("owner")
    state = request.app.state
    agent = await agents.lookup(state.db,agent_id,actor.id,management=True)
    available = {}
    if set(mcp.GRANTS.values()).intersection(agent["grants"]):
        async with state.db.execute("SELECT * FROM mcp_servers WHERE enabled=1 ORDER BY id") as cursor:
            columns = [column[0] for column in cursor.description]
            async for values in cursor:
                server = dict(zip(columns,values))
                for item in mcp.catalog(server)["tools"]:
                    for mode,permission in mcp.GRANTS.items():
                        if permission in agent["grants"] and mcp.grantable(item,mode):
                            available["mcp",server["id"],item["name"],mode] = mcp.definition_identity(server,item)
    if "skills.read" in agent["grants"]:
        for item in await skills.list_all(state.db):
            if item["enabled"] and set(item["permissions"]) <= set(agent["grants"]):
                available["skill","",item["id"],"read"] = skills.alias(item)
    if custom_http.PERMISSION in agent["grants"]:
        async with state.db.execute("SELECT id,revision,target,method FROM custom_http_tools WHERE enabled=1") as cursor:
            async for sid,revision,target,method in cursor:
                if custom_http.permitted(state.settings,{"target":target,"method":method}):
                    available["http","",sid,"read"] = revision
    if local_execution.PERMISSION in agent["grants"]:
        for name in state.settings.executable_profiles.keys() - local_execution.SOURCE_PROFILES.keys():
            try:
                profile = local_execution.profile(state.settings,name)
            except ToolFailure:
                continue
            available["executable","",name,"read"] = profile.version
    async with state.db.execute("""SELECT 'mcp',server_id,tool_name,mode,definition FROM agent_mcp_grants WHERE agent_id=?
        UNION ALL SELECT 'skill','',skill_id,'read',definition FROM agent_skill_grants WHERE agent_id=?
        UNION ALL SELECT 'http','',name,'read',definition FROM agent_http_grants WHERE agent_id=?
        UNION ALL SELECT 'executable','',name,'read',definition FROM agent_executable_grants WHERE agent_id=?""",(agent_id,agent_id,agent_id,agent_id)) as cursor:
        saved = {(kind,server,name,mode):definition for kind,server,name,mode,definition in await cursor.fetchall()}
    return [{"kind":kind,"server":server,"name":name,"mode":mode,"grant":key in saved,
             "eligible":key in available,"current":key in available and saved.get(key)==available[key]}
            for key in sorted(available.keys() | saved.keys()) for kind,server,name,mode in (key,)]


@routes.put("/manage/{agent_id}/capabilities")
async def capability_grant(agent_id: str, data: CapabilityGrant, request: Request, actor: Actor):
    from app.tools import custom_http, local_execution, mcp, skills
    from app.tools.registry import ToolFailure
    from app.workers.queue import one

    actor.require("owner")
    state = request.app.state
    if bool(data.server) != (data.kind == "mcp") or (data.kind != "mcp" and data.mode != "read"):
        raise HTTPException(422,"Supply a server only for an MCP grant.")
    async with state.team.change(actor,"agent_capability",agent_id,("owner",)) as db:
        agent = await agents.lookup(db,agent_id,actor.id,management=True)
        if data.kind == "mcp":
            table,columns,keys = "agent_mcp_grants","agent_id,server_id,tool_name",(agent_id,data.server,data.name)
            if data.enabled:
                server = await one(db,"SELECT * FROM mcp_servers WHERE id=? AND enabled=1",(data.server,))
                item = next((item for item in mcp.catalog(server)["tools"] if item["name"]==data.name
                             and mcp.grantable(item,data.mode)),None) if server else None
                if not item or mcp.GRANTS[data.mode] not in agent["grants"]:
                    raise HTTPException(409,"Enable the matching MCP permission and select a supported tool.")
                definition = mcp.definition_identity(server,item)
        elif data.kind == "skill":
            table,columns,keys = "agent_skill_grants","agent_id,skill_id",(agent_id,data.name)
            if data.enabled:
                item = await skills.read(db,data.name)
                required = {"skills.read",*(item["permissions"] if item else [])}
                if not item or not item["enabled"] or not required <= set(agent["grants"]):
                    raise HTTPException(409,"Enable the skill and its required permissions on this agent.")
                definition = skills.alias(item)
        else:
            table,columns,keys = agent_capabilities.TABLES[data.kind],"agent_id,name",(agent_id,data.name)
            if data.enabled and data.kind == "http":
                tool = await one(db,"SELECT revision,target,method FROM custom_http_tools WHERE id=? AND enabled=1",(data.name,))
                if custom_http.PERMISSION not in agent["grants"] or not tool or not custom_http.permitted(state.settings,tool):
                    raise HTTPException(409,"Enable custom HTTP on the agent and select an approved tool.")
                definition = tool["revision"]
            if data.enabled and data.kind == "executable":
                if local_execution.PERMISSION not in agent["grants"] or data.name in local_execution.SOURCE_PROFILES:
                    raise HTTPException(409,"Enable approved executables on the agent first.")
                try:
                    definition = local_execution.profile(state.settings,data.name).version
                except ToolFailure as exc:
                    raise HTTPException(409,str(exc)) from None
        if not data.enabled:
            where = " AND ".join(column+"=?" for column in columns.split(","))
            if data.kind == "mcp":
                where += " AND mode=?"
                keys = (*keys,data.mode)
            await db.execute(f"DELETE FROM {table} WHERE {where}",keys)
        else:
            placeholders = ",".join("?" for _ in keys)
            if data.kind == "mcp":
                await db.execute("""INSERT INTO agent_mcp_grants(agent_id,server_id,tool_name,definition,epoch,mode)
                    VALUES(?,?,?,?,?,?) ON CONFLICT(agent_id,server_id,tool_name) DO UPDATE SET
                    definition=excluded.definition,epoch=excluded.epoch,mode=excluded.mode
                    WHERE definition!=excluded.definition OR mode!=excluded.mode""",(*keys,definition,uuid4().hex,data.mode))
            else:
                await db.execute(f"""INSERT INTO {table}({columns},definition,epoch) VALUES({placeholders},?,?)
                    ON CONFLICT({columns}) DO UPDATE SET definition=excluded.definition,epoch=excluded.epoch
                    WHERE definition!=excluded.definition""",(*keys,definition,uuid4().hex))
    return {"saved":True}
