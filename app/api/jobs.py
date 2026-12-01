import json
from secrets import compare_digest
import time
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import Field

from app.api.chat import bearer
from app.api.team import Actor, Input
from app.workers.queue import ACCESS, one

routes = APIRouter(prefix="/v1",tags=["Jobs"])
VISIBLE = """owner_id=? AND (project_id IS NULL OR EXISTS
    (SELECT 1 FROM project_members m WHERE m.user_id=owner_id AND m.project_id=jobs.project_id))"""


class Task(Input):
    prompt: str = Field(min_length=1,max_length=16000)
    kind: Literal["agent","text_stats"] = "agent"
    project_id: str | None = Field(default=None,min_length=1,max_length=64)
    use_tools: bool = False
    notify_discord: bool = False
    run_at: int = Field(default=0,ge=0,le=253402300799)


class Schedule(Task):
    interval_seconds: int = Field(ge=60,le=31536000)


async def validate(state, actor, task):
    user = await state.team.access(actor.id, task.project_id)
    user.require("owner","admin","member")
    if task.kind == "text_stats":
        if not state.settings.worker_token:
            raise HTTPException(503, "Remote worker access is not configured")
        if task.use_tools:
            raise HTTPException(422, "Text statistics accepts text only")
    if task.notify_discord:
        linked = await one(state.db, "SELECT discord_id FROM users WHERE id=?", (actor.id,))
        if not linked["discord_id"] or not state.settings.discord_token:
            raise HTTPException(422, "Discord delivery requires a linked user and configured bot")
    return json.dumps(task.model_dump(include={"kind","prompt","use_tools","notify_discord"}))


@routes.post("/jobs",status_code=202)
async def submit(data: Task, request: Request, actor: Actor):
    return await enqueue(request.app.state,actor,data)


async def enqueue(state, actor, data):
    spec = await validate(state,actor,data)
    jid = uuid4().hex
    await state.db.execute("""INSERT INTO jobs(id,owner_id,project_id,kind,spec,run_at)
        VALUES(?,?,?,?,?,?)""",(jid,actor.id,data.project_id,data.kind,spec,data.run_at or int(time.time())))
    return {"id":jid,"status":"queued"}


@routes.get("/jobs")
async def jobs(request: Request, actor: Actor):
    async with request.app.state.db.execute(f"""SELECT id,status,kind,run_at,progress FROM jobs
            WHERE {VISIBLE} ORDER BY rowid DESC LIMIT 100""",(actor.id,)) as cursor:
        names = [c[0] for c in cursor.description]
        return [dict(zip(names,r)) for r in await cursor.fetchall()]


@routes.get("/jobs/{jid}")
async def job(jid: str, request: Request, actor: Actor):
    db = request.app.state.db
    item = await one(db, f"""SELECT id,project_id,schedule_id,kind,status,run_at,turns,calls,progress,
        attempts,finished_at,error,result,notify_after,notify_attempts FROM jobs WHERE id=? AND {VISIBLE}""",
        (jid,actor.id))
    if not item:
        raise HTTPException(404,"Job not found")
    if item["result"]:
        item["result"] = json.loads(item["result"])
    async with db.execute("SELECT id,status FROM write_proposals WHERE request_id=? AND owner_id=?",
                          (jid,actor.id)) as cursor:
        item["write_proposals"] = [{"id": k,"status": s} for k,s in await cursor.fetchall()]
    return item


@routes.post("/jobs/{jid}/cancel")
async def cancel(jid: str, request: Request, actor: Actor):
    state = request.app.state
    changed = await one(state.db, f"""UPDATE jobs SET status='cancelled',progress='Cancelled',finished_at=?
        WHERE id=? AND {VISIBLE} AND status IN ('running','queued','waiting_approval') RETURNING id""",
        (int(time.time()),jid,actor.id))
    if not changed:
        existing = await job(jid,request,actor)
        if existing["status"] != "cancelled":
            raise HTTPException(409,"Job already finished")
    queue = state.jobs
    if queue.active_id == jid and queue.task:
        queue.task.cancel()
    return {"status":"cancelled"}


@routes.post("/job-schedules",status_code=201)
async def schedule(data: Schedule, request: Request, actor: Actor):
    state = request.app.state
    spec = await validate(state,actor,data)
    sid = uuid4().hex
    await state.db.execute("""INSERT INTO job_schedules(id,owner_id,project_id,spec,interval_seconds,next_run)
        VALUES(?,?,?,?,?,?)""",(sid,actor.id,data.project_id,spec,data.interval_seconds,data.run_at or int(time.time())))
    return {"id":sid}


@routes.get("/job-schedules")
async def schedules(request: Request, actor: Actor):
    async with request.app.state.db.execute("""SELECT id,project_id,interval_seconds,next_run,enabled
        FROM job_schedules s WHERE owner_id=? AND (project_id IS NULL OR EXISTS
        (SELECT 1 FROM project_members WHERE user_id=s.owner_id AND project_id=s.project_id))
        ORDER BY rowid DESC LIMIT 100""",(actor.id,)) as cursor:
        names = [c[0] for c in cursor.description]
        return [dict(zip(names,r)) for r in await cursor.fetchall()]


@routes.post("/job-schedules/{sid}/stop")
async def stop(sid: str, request: Request, actor: Actor):
    changed = await one(request.app.state.db, """UPDATE job_schedules SET enabled=0 WHERE id=? AND owner_id=?
        RETURNING id""",(sid,actor.id))
    if not changed:
        raise HTTPException(404,"Schedule not found")
    return {"enabled":False}


async def worker_auth(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    token = request.app.state.settings.worker_token
    if not token or not credentials or not compare_digest(token.get_secret_value().encode(),credentials.credentials.encode()):
        raise HTTPException(401,"Invalid worker credential")


internal = APIRouter(prefix="/internal/worker",dependencies=[Depends(worker_auth)],tags=["Internal worker"])


@internal.post("/claim")
async def claim(request: Request):
    job = await request.app.state.jobs.claim("text_stats")
    if not job:
        return Response(status_code=204)
    return {"id":job["id"],"lease":job["lease"],"text":json.loads(job["spec"])["prompt"]}


class Counts(Input):
    words: int = Field(ge=0,le=16000)
    characters: int = Field(ge=0,le=16000)
    lines: int = Field(ge=0,le=16001)


class Report(Input):
    lease: str = Field(min_length=32,max_length=32)
    result: Counts


@internal.post("/{jid}/complete")
async def complete(jid: str, data: Report, request: Request):
    state = request.app.state
    payload = data.result.model_dump_json()
    changed = await state.jobs.finish({"id":jid,"lease":data.lease,"kind":"text_stats"},payload)
    if not changed:
        same = await one(state.db, f"""SELECT id FROM jobs WHERE id=? AND lease=? AND kind='text_stats'
            AND status='succeeded' AND result=? AND {ACCESS}""",(jid,data.lease,payload))
        if not same:
            raise HTTPException(409,"Lease is no longer active")
    return {"status":"succeeded"}


@routes.get("/job-events")
async def job_events(request: Request, actor: Actor, after: int = 0):
    async with request.app.state.db.execute(f"""SELECT e.id,jobs.id,e.description FROM job_events e
            JOIN jobs ON jobs.id=e.job_id WHERE {VISIBLE} AND e.id>? ORDER BY e.id LIMIT 50""",
            (actor.id,after)) as cur:
        return [dict(id=i,job=j,description=d) for i,j,d in await cur.fetchall()]
