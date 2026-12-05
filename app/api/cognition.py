"""Owner controls and observed activity for Atlas cognitive workers."""
import json
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field

from app.api.team import Actor, Approval
from app.api.workspace import validate_name
from app.core import agents, cognition as brain, cognitive_workspace as workspace
from app.core import self_directed
from app.tools.workspace import NAME

routes = APIRouter(prefix="/v1/agents/manage/{aid}/cognition", tags=["Cognition"])


class Configuration(Approval, brain.Settings):
    pass


class Profile(Approval):
    interests: str = Field(default="", max_length=200)
    learned_guidance: str = Field(default="", max_length=350)


class Mode(Approval):
    mode: Literal["off", "paused", "active", "stop"]


class Goal(Approval):
    objective: str = Field(min_length=1, max_length=360)
    criterion: str = Field(min_length=1, max_length=360)
    priority: int = Field(default=3, ge=1, le=5)
    depends_on: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")
    workspace_target: str | None = Field(default=None, pattern=NAME)


class GoalMode(Approval):
    status: Literal["active", "paused", "abandoned"]


class WriteDecision(Approval):
    approve: bool


class RemoveWorkspaceFile(Approval):
    revision: str = Field(pattern=r"^[0-9a-f]{32}$")


class Signal(Approval):
    evidence: str = Field(min_length=1, max_length=500)


def check_content(*values):
    if any(brain.SECRET.search(value) for value in values):
        raise HTTPException(422, "Cognitive input appears to contain credentials")


async def get_goal(db, aid, gid):
    goal = await brain.one(db, "SELECT * FROM cognitive_goals WHERE agent_id=? AND id=? AND origin!='planner'", (aid, gid))
    if goal is None:
        raise HTTPException(404, "Goal not found")
    return goal


async def check_dependency(db, aid, dependency, gid=None):
    if dependency is None:
        return
    await get_goal(db, aid, dependency)
    if gid and await brain.one(db, """WITH RECURSIVE chain(id) AS (
        SELECT ? UNION SELECT g.depends_on FROM cognitive_goals g JOIN chain c ON g.id=c.id
    ) SELECT 1 FROM chain WHERE id=?""", (dependency, gid)):
        raise HTTPException(422, "Goal dependency would create a cycle")


async def initialize(db, aid):
    await db.execute("INSERT OR IGNORE INTO cognitive_policies VALUES(?,'off',?)",
                     (aid, brain.Settings().model_dump_json()))


@routes.get("")
async def overview(aid: str, request: Request, response: Response, actor: Actor):
    actor.require("owner")
    state = request.app.state
    db = state.db
    agent = await agents.lookup(db, aid, actor.id, management=True)
    response.headers["Cache-Control"] = "no-store"
    policy = await brain.one(db, "SELECT mode,settings FROM cognitive_policies WHERE agent_id=?", (aid,))
    settings = brain.Settings.model_validate_json(policy["settings"]) if policy else brain.Settings()
    goals = await brain.rows(db, """SELECT g.id,g.parent_id,g.depends_on,g.objective,g.criterion,g.priority,g.status,
        g.progress,g.used_steps,g.failures,g.next_run,g.updated_at,g.lease IS NOT NULL AS running,
        g.pending IS NOT NULL AS checkpoint,g.workspace_target,g.origin,g.topic,g.no_progress,g.replans,g.recovery
        FROM cognitive_goals g WHERE g.agent_id=? AND g.origin!='planner'
        ORDER BY g.status!='active',g.priority DESC,g.updated_at DESC LIMIT ?""", (aid, brain.MAX_GOALS))
    timeline = await brain.rows(db, """SELECT id,goal_id,phase,summary,provider,model,created_at
        FROM cognitive_activity WHERE agent_id=? ORDER BY id DESC LIMIT 40""", (aid,))
    evidence = await brain.rows(db, """SELECT e.id,e.goal_id,e.kind,e.content,e.created_at FROM cognitive_evidence e
        JOIN cognitive_goals g ON g.id=e.goal_id WHERE g.agent_id=? ORDER BY e.id DESC LIMIT 30""", (aid,))
    usage = await brain.one(db, """SELECT attempts,reserved_tokens,reported_attempts,input_tokens,output_tokens FROM cognitive_usage WHERE agent_id=?
        AND day=date('now')""", (aid,))
    goal = next((g for g in goals if g["running"]), None) or next((g for g in goals if g["status"] == "active"), None)
    history = [entry for entry in evidence if goal and entry["goal_id"] == goal["id"]]
    profile = await brain.one(db, "SELECT interests,learned_guidance FROM cognitive_profiles WHERE agent_id=?", (aid,))
    drafts = await workspace.proposals(db, aid)
    files = await brain.rows(db, """SELECT name,revision,updated_at FROM cognitive_workspace_files
        WHERE agent_id=? ORDER BY name""", (aid,))
    exploration = await brain.one(db, """SELECT progress,next_run,lease IS NOT NULL AS running,recovery
        FROM cognitive_goals WHERE agent_id=? AND origin='planner'""", (aid,))
    discoveries = await brain.rows(db, """SELECT d.goal_id,d.topic,d.sources,d.created_at,l.insight FROM cognitive_discoveries d
        JOIN cognitive_goals g ON g.id=d.goal_id LEFT JOIN cognitive_lessons l ON l.goal_id=g.id
        WHERE g.agent_id=? ORDER BY d.created_at DESC LIMIT 12""", (aid,))
    for discovery in discoveries:
        discovery["sources"] = json.loads(discovery["sources"])
    lessons = await brain.rows(db, """SELECT l.goal_id,l.insight,l.created_at FROM cognitive_lessons l
        JOIN cognitive_goals g ON g.id=l.goal_id WHERE g.agent_id=? ORDER BY l.created_at DESC LIMIT 12""", (aid,))
    research_usage = await brain.one(db, "SELECT requests FROM cognitive_research_usage WHERE agent_id=? AND day=?",
                                     (aid, brain.now() // 86400))
    reliability = await brain.rows(db, """SELECT provider,model,attempts,responses,validated,actions,
        invalid_streak,cooldown_until,last_latency_ms,last_actual_model,last_finish_reason
        FROM cognitive_route_reliability WHERE agent_id=? ORDER BY attempts DESC LIMIT 20""", (aid,))
    return {"proposals": drafts, "files": files, "profile": profile or {"interests": "", "learned_guidance": ""}, "mode": policy["mode"] if policy else "off", "settings": settings, "goals": goals,
            "experimental": self_directed.experimental(agent), "exploration": exploration if settings.self_goals else None,
            "discoveries": discoveries, "lessons": lessons, "research_requests": research_usage["requests"] if research_usage else 0,
            "reliability": reliability,
            "agent_paused": agent["paused"] or agent["archived"], "timeline": timeline,
            "evidence": evidence, "motivations": brain.motivations(settings, history, goal),
            "usage": usage or {"attempts": 0, "reserved_tokens": 0, "reported_attempts": 0,
                               "input_tokens": 0, "output_tokens": 0}, "estimated_cost": None,
            "routes": [[p.name, p.model] for p in agents.providers_for(state.router, agent)]}


@routes.put("/settings")
async def configure(aid: str, data: Configuration, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    settings = brain.Settings.model_validate(data.model_dump(exclude={"confirm"}))
    async with state.team.change(actor, "cognition_configure", aid, ("owner",)) as db:
        agent = await agents.lookup(db, aid, actor.id, management=True)
        if not self_directed.experimental(agent) and any((settings.self_goals, settings.independent_notes,
                                                           settings.autonomous_research, settings.learn_from_evidence)):
            raise HTTPException(422, "Independent capabilities require a private experimental agent")
        routes = [[p.name, p.model] for p in agents.providers_for(state.router, agent)]
        if any(route and route not in routes for route in (settings.light_route, settings.advanced_route)):
            raise HTTPException(422, "Select available routes from this agent's configured chain")
        await initialize(db, aid)
        await db.execute("UPDATE cognitive_policies SET settings=? WHERE agent_id=?", (settings.model_dump_json(), aid))
        await db.execute("""UPDATE cognitive_goals SET lease=NULL,next_run=CASE WHEN recovery IS NOT NULL
            AND status='active' THEN ? ELSE next_run END WHERE agent_id=?""", (brain.now(), aid))
        if not settings.self_goals:
            await db.execute("""UPDATE cognitive_goals SET status='paused',pending=NULL,next_run=NULL,
                recovery=NULL,progress='Owner disabled independent goals.',updated_at=?
                WHERE agent_id=? AND origin='autonomous' AND status='active'""", (brain.now(), aid))
        await self_directed.schedule_planner(db, agent, settings)
        if not settings.workspace_writes or not settings.initiative:
            await workspace.invalidate(db, aid)
            await db.execute("""UPDATE cognitive_goals SET pending=NULL WHERE agent_id=?
                AND json_extract(pending,'$.action')='propose_file'""", (aid,))
        await brain.activity(db, aid, None, "policy", "Cognitive settings saved.")
    await state.cognition.interrupt(aid)
    return {"saved": True}


@routes.put("/profile")
async def update_profile(aid: str, data: Profile, request: Request, actor: Actor):
    actor.require("owner")
    check_content(data.interests, data.learned_guidance)
    state = request.app.state
    async with state.team.change(actor, "cognition_profile", aid, ("owner",)) as db:
        agent = await agents.lookup(db, aid, actor.id, management=True)
        await initialize(db, aid)
        await db.execute("""INSERT INTO cognitive_profiles VALUES(?,?,?) ON CONFLICT(agent_id) DO UPDATE SET
            interests=excluded.interests,learned_guidance=excluded.learned_guidance""",
            (aid, data.interests, data.learned_guidance))
        await db.execute("UPDATE cognitive_goals SET pending=NULL,lease=NULL WHERE agent_id=?", (aid,))
        policy = await brain.one(db, "SELECT settings FROM cognitive_policies WHERE agent_id=?", (aid,))
        await self_directed.schedule_planner(db, agent, brain.Settings.model_validate_json(policy["settings"]))
        await brain.activity(db, aid, None, "learn", "Owner approved changes to the learned profile.")
    await state.cognition.interrupt(aid)
    return {"saved": True}


@routes.put("/mode")
async def set_mode(aid: str, data: Mode, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    async with state.team.change(actor, "cognition_" + data.mode, aid, ("owner",)) as db:
        agent = await agents.lookup(db, aid, actor.id, available=data.mode == "active")
        await initialize(db, aid)
        mode = "off" if data.mode == "stop" else data.mode
        await db.execute("UPDATE cognitive_policies SET mode=? WHERE agent_id=?", (mode, aid))
        if mode == "off":
            await workspace.invalidate(db, aid)
        if data.mode == "stop":
            await db.execute("""UPDATE cognitive_goals SET status='paused',pending=NULL,next_run=NULL,lease=NULL,
                recovery=NULL,progress='Emergency stop applied.',updated_at=? WHERE agent_id=? AND status='active'""",
                (brain.now(), aid))
        else:
            await db.execute("""UPDATE cognitive_goals SET lease=NULL,
                pending=CASE WHEN ?='off' THEN NULL ELSE pending END WHERE agent_id=?""", (mode, aid))
        if mode == "active":
            policy = await brain.one(db, "SELECT settings FROM cognitive_policies WHERE agent_id=?", (aid,))
            await self_directed.schedule_planner(db, agent, brain.Settings.model_validate_json(policy["settings"]))
        await brain.activity(db, aid, None, "policy", "Emergency stop applied." if data.mode == "stop" else
                             f"Cognitive mode set to {mode}.")
    await state.cognition.interrupt(aid)
    return {"mode": mode}


@routes.post("/goals", status_code=201)
async def create_goal(aid: str, data: Goal, request: Request, actor: Actor):
    actor.require("owner")
    check_content(data.objective, data.criterion)
    state = request.app.state
    gid = uuid4().hex
    async with state.team.change(actor, "cognition_create_goal", gid, ("owner",)) as db:
        await agents.lookup(db, aid, actor.id, management=True)
        await initialize(db, aid)
        count = await brain.one(db, "SELECT count(*) AS n FROM cognitive_goals WHERE agent_id=? AND origin!='planner'", (aid,))
        if count["n"] >= brain.MAX_GOALS:
            raise HTTPException(409, "Goal storage limit reached. Delete a finished goal first.")
        await check_dependency(db, aid, data.depends_on)
        await db.execute("""INSERT INTO cognitive_goals(id,agent_id,objective,criterion,priority,
            depends_on,workspace_target,status,next_run,updated_at) VALUES(?,?,?,?,?,?,?,'active',?,?)""",
            (gid, aid, data.objective, data.criterion, data.priority, data.depends_on,
             data.workspace_target, brain.now(), brain.now()))
        await brain.activity(db, aid, gid, "observe", "Owner authorized a goal.")
    state.cognition.ready.set()
    return {"id": gid}


@routes.put("/goals/{gid}")
async def revise(aid: str, gid: str, data: Goal, request: Request, actor: Actor):
    actor.require("owner")
    check_content(data.objective, data.criterion)
    state = request.app.state
    async with state.team.change(actor, "cognition_revise_goal", gid, ("owner",)) as db:
        await agents.lookup(db, aid, actor.id, management=True)
        goal = await get_goal(db, aid, gid)
        if goal["status"] in ("complete", "abandoned"):
            raise HTTPException(409, "Only an active or paused goal can be revised")
        await check_dependency(db, aid, data.depends_on, gid)
        if data.depends_on and await brain.one(db, "SELECT 1 FROM cognitive_goals WHERE id=? AND parent_id=?",
                                             (data.depends_on, gid)):
            raise HTTPException(422, "A revised goal cannot depend on its previous subgoal")
        await workspace.invalidate(db, aid, gid)
        for child in await brain.rows(db, "SELECT id FROM cognitive_goals WHERE parent_id=? AND status IN ('active','paused')", (gid,)):
            await workspace.invalidate(db, aid, child["id"])
            await db.execute("""UPDATE cognitive_goals SET status='abandoned',lease=NULL,pending=NULL,
                next_run=NULL WHERE id=?""", (child["id"],))
        await db.execute("""UPDATE cognitive_goals SET objective=?,criterion=?,priority=?,depends_on=?,workspace_target=?,progress='',
            pending=NULL,lease=NULL,used_steps=0,failures=0,no_progress=0,replans=0,last_action=NULL,reflected_at=0,
            recovery=NULL,next_run=?,updated_at=? WHERE id=?""",
            (data.objective, data.criterion, data.priority, data.depends_on, data.workspace_target, brain.now(), brain.now(), gid))
        # Previous evidence may be outside the revised authorization.
        await db.execute("DELETE FROM cognitive_evidence WHERE goal_id=?", (gid,))
        await db.execute("DELETE FROM cognitive_lessons WHERE goal_id=?", (gid,))
        await db.execute("DELETE FROM cognitive_discoveries WHERE goal_id=?", (gid,))
        await brain.activity(db, aid, gid, "observe", "Owner revised goal scope and completion criteria.")
    await state.cognition.interrupt(aid)
    return {"saved": True}


@routes.put("/goals/{gid}/status")
async def goal_status(aid: str, gid: str, data: GoalMode, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    async with state.team.change(actor, "cognition_goal_" + data.status, gid, ("owner",)) as db:
        agent = await agents.lookup(db, aid, actor.id, management=True)
        goal = await get_goal(db, aid, gid)
        if goal["status"] in ("complete", "abandoned"):
            raise HTTPException(409, "Goal has already ended")
        if data.status == "active" and goal["origin"] == "autonomous":
            policy = await brain.one(db, "SELECT settings FROM cognitive_policies WHERE agent_id=?", (aid,))
            settings = brain.Settings.model_validate_json(policy["settings"])
            if not self_directed.experimental(agent) or not settings.self_goals or goal["topic"] not in settings.research_topics:
                raise HTTPException(409, "Enable independent goals and approve this topic before resuming")
        await db.execute("""UPDATE cognitive_goals SET status=?,lease=NULL,updated_at=?,progress=?,recovery=NULL,
            pending=CASE WHEN ?='abandoned' THEN NULL ELSE pending END WHERE id=?""",
            (data.status, brain.now(), "" if data.status == "active" else f"Owner set goal to {data.status}.", data.status, gid))
        if data.status == "active":
            await db.execute("""UPDATE cognitive_goals SET next_run=?,failures=0,no_progress=0,replans=0,last_action=NULL,
                used_steps=CASE WHEN used_steps>=? THEN 0 ELSE used_steps END WHERE id=?""",
                (brain.now(), brain.MAX_STEPS, gid))
        if data.status == "abandoned":
            await workspace.invalidate(db, aid, gid)
            for child in await brain.rows(db, "SELECT id FROM cognitive_goals WHERE parent_id=?", (gid,)):
                await workspace.invalidate(db, aid, child["id"])
            await db.execute("""UPDATE cognitive_goals SET status='abandoned',pending=NULL,lease=NULL,next_run=NULL
                WHERE parent_id=? AND status IN ('active','paused')""", (gid,))
        await brain.activity(db, aid, gid, "policy", f"Owner set goal to {data.status}.")
    await state.cognition.interrupt(aid)
    return {"status": data.status}


@routes.post("/goals/{gid}/signal")
async def signal(aid: str, gid: str, data: Signal, request: Request, actor: Actor):
    actor.require("owner")
    check_content(data.evidence)
    state = request.app.state
    async with state.team.change(actor, "cognition_signal", gid, ("owner",)) as db:
        await agents.lookup(db, aid, actor.id, management=True)
        goal = await get_goal(db, aid, gid)
        if goal["status"] not in ("active", "paused") or goal["used_steps"] >= brain.MAX_STEPS:
            raise HTTPException(409, "Goal cannot accept further events. Revise its scope to continue.")
        added = await brain.evidence(db, gid, "owner", data.evidence)
        if added:
            await brain.wake(db, gid)
            await brain.activity(db, aid, gid, "observe", "Received new owner evidence.")
    if added:
        await state.cognition.interrupt(aid, gid)
    return {"accepted": added}


@routes.delete("/goals/{gid}")
async def delete_goal(aid: str, gid: str, data: Approval, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    async with state.team.change(actor, "cognition_delete_goal", gid, ("owner",)) as db:
        await agents.lookup(db, aid, actor.id, management=True)
        goal = await get_goal(db, aid, gid)
        if goal["status"] not in ("complete", "abandoned"):
            raise HTTPException(409, "End the goal before deleting it")
        if await brain.one(db, """SELECT 1 FROM cognitive_goals WHERE (parent_id=? OR depends_on=?)
            AND status IN ('active','paused')""", (gid, gid)):
            raise HTTPException(409, "Remove active or paused dependencies before deleting the goal")
        await db.execute("UPDATE cognitive_goals SET depends_on=NULL WHERE depends_on=?", (gid,))
        await db.execute("UPDATE cognitive_goals SET parent_id=NULL WHERE parent_id=?", (gid,))
        await db.execute("DELETE FROM cognitive_goals WHERE id=?", (gid,))
    return {"deleted": True}


@routes.get("/write-proposals/{pid}")
async def review_write(aid: str, pid: str, request: Request, response: Response, actor: Actor):
    actor.require("owner")
    db = request.app.state.db
    await agents.lookup(db, aid, actor.id, management=True)
    response.headers["Cache-Control"] = "no-store"
    return await workspace.proposal(db, aid, pid)


@routes.post("/write-proposals/{pid}/decision")
async def decide_write(aid: str, pid: str, data: WriteDecision, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    async with state.team.change(actor, "cognition_write_review", pid, ("owner",)) as db:
        agent = await agents.lookup(db, aid, actor.id, management=True)
        result = await workspace.resolve(db, state.settings, agent, pid, data.approve)
    state.cognition.ready.set()
    return result


@routes.get("/workspace/{name}")
async def read_workspace(aid: str, name: str, request: Request, response: Response, actor: Actor,
                         download: bool = False):
    actor.require("owner")
    validate_name(name)
    db = request.app.state.db
    await agents.lookup(db, aid, actor.id, management=True)
    item = await workspace.file(db, aid, name)
    if item is None:
        raise HTTPException(404, "Workspace file not found")
    response.headers["Cache-Control"] = "no-store"
    if download:
        return Response(item["content"], media_type="application/octet-stream", headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store",
        })
    return item


@routes.delete("/workspace/{name}")
async def remove_workspace(aid: str, name: str, data: RemoveWorkspaceFile, request: Request, actor: Actor):
    actor.require("owner")
    validate_name(name)
    state = request.app.state
    async with state.team.change(actor, "cognition_workspace_remove", aid, ("owner",)) as db:
        await agents.lookup(db, aid, actor.id, management=True)
        result = await db.execute("DELETE FROM cognitive_workspace_files WHERE agent_id=? AND name=? AND revision=?",
                                  (aid, name, data.revision))
        if not result.rowcount:
            raise HTTPException(409, "Workspace file changed or is missing")
    return {"deleted": True}
