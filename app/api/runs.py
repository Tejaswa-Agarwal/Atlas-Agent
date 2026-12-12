import asyncio
import base64
import math
import json
import re
import time
from typing import Literal
from types import SimpleNamespace
from app.core import agents, attachments, controller_limits, image_preview
from app.memory.context import route_budget
from pydantic import Field
from contextlib import aclosing, asynccontextmanager
from time import monotonic
from uuid import uuid4
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse

from app.api.chat import ChatResponse
from app.api.conversations import RoutePreference
from app.api.team import Actor, Prompt
from app.providers.ai_horde import chat_error as horde_chat_error
from app.providers.base import AssistantTurn, ProviderError
from app.providers.router import Unavailable
from app.core.execution_limits import current_limits
from app.core.tool_policy import current_grants, tool_policy
from app.core.team import row
from app.tools import artifact_batch, custom_http, job_documents, local_execution, mcp, skills
from app.tools.document_sections import bind_documents
from app.tools.integrations import search_tool
from app.tools import web_fetch
from app.core.executor import authorize_checkpoint, execute, ExecutionLimit
from app.tools.scoped import bind
from app.tools.registry import ApprovalPending, TOOLS
from app.workers.queue import ACCESS, one

routes = APIRouter(prefix="/v1/runs", tags=["Conversation runs"])


@asynccontextmanager
async def running(state):
    state.run_tasks = {}
    await state.db.execute("""UPDATE chat_runs SET status='interrupted' WHERE status='running' AND NOT EXISTS
        (SELECT 1 FROM jobs WHERE chat_run=chat_runs.id AND status IN ('queued','running','waiting_approval'))""")
    try:
        yield
    finally:
        tasks = list(state.run_tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def access(state, actor, pid, cid):
    await state.team.access(actor.id, pid)
    if cid:
        return await state.team.conversation(actor.id, pid, cid)


async def record(state, actor, rid):
    async with state.db.execute("SELECT author,project_id,conversation_id,status FROM chat_runs WHERE id=?", (rid,)) as cur:
        row = await cur.fetchone()
    if not row or (row[1] is None and row[0] != actor.id):
        raise HTTPException(404, "Run not found")
    await access(state, actor, row[1], row[2])
    return row


@routes.get("")
async def recent(request: Request, actor: Actor, project_id: str | None = None, conversation_id: str | None = None):
    state = request.app.state
    await access(state, actor, project_id, conversation_id)
    async with state.db.execute("""SELECT id,status,prompt,
        (SELECT value FROM chat_events WHERE run_id=chat_runs.id AND kind IN ('limit','image_route','provider_error','task_ended') ORDER BY id DESC LIMIT 1)
        , EXISTS(SELECT 1 FROM jobs WHERE chat_run=chat_runs.id)
        , EXISTS(SELECT 1 FROM chat_events WHERE run_id=chat_runs.id AND kind='warning')
        FROM chat_runs WHERE project_id IS ? AND conversation_id IS ?
        AND (project_id IS NOT NULL OR author=?) ORDER BY rowid DESC LIMIT 1""",
        (project_id, conversation_id, actor.id)) as cur:
        return [dict(id=i, status=s, prompt=p if s=="running" else None, **({"error": error} if error else {}),
                     **({"background": True} if background else {}), **({"warning": True} if warning else {}))
                for i, s, p, error, background, warning in await cur.fetchall()]


@routes.get("/{rid}")
async def events(rid: str, request: Request, actor: Actor, after: int = Query(0, ge=0, le=2**63-1)):
    state = request.app.state
    author, _, _, status = await record(state, actor, rid)
    async with state.db.execute("""SELECT id,kind,value FROM chat_events
        WHERE run_id=? AND id>? AND kind!='approval_wait' ORDER BY id LIMIT 128""",
                                (rid, after)) as cur:
        rows = await cur.fetchall()
    await record(state, actor, rid)
    return {"status": status, "can_stop": author == actor.id,
            "events": [dict(id=i,kind=k,value=v) for i,k,v in rows]}


RETRYABLE_FAILURES = {"Providers unavailable", "Provider output truncated", "Provider returned an invalid response",
                      "Provider rate limit reached", "Provider attempt timed out", "Provider interrupted the response"}
RUN_FAILURES = {"truncated": "Provider output truncated", "protocol": "Provider returned an invalid response",
                "empty": "Provider returned an invalid response", "rate_limit": "Provider rate limit reached",
                "timeout": "Provider attempt timed out", "interrupted": "Provider interrupted the response"}


@routes.get("/{rid}/task")
async def task_status(rid: str, request: Request, actor: Actor):
    state = request.app.state
    author, pid, cid, _ = await record(state, actor, rid)
    task = await one(state.db, """SELECT status,progress,paused,turns,calls,attempts,retries,error,
        active_remaining,deadline,run_at,(SELECT count(*) FROM job_drafts WHERE job_id=jobs.id) AS sections,
        (SELECT value FROM chat_events WHERE run_id=jobs.chat_run AND kind='attempt' ORDER BY id DESC LIMIT 1) AS model,
        EXISTS(SELECT 1 FROM chat_events WHERE run_id=jobs.chat_run AND kind='text') AS partial
        FROM jobs WHERE chat_run=?""", (rid,))
    if task:
        task["can_control"] = author == actor.id and actor.role != "viewer"
        ceiling = state.execution.background
        agent = await agents.conversation_agent(state.db,cid,actor.id)
        if agent:
            ceiling = (min(ceiling[0],agent["turns"]),min(ceiling[1],agent["calls"]))
        task["turn_limit"], task["call_limit"] = await current_limits(state.db, author, pid, ceiling)
        task["can_retry"] = (task["can_control"] and task["status"] == "failed" and task["error"] in RETRYABLE_FAILURES
                             and task["retries"] < state.execution.retries and task["turns"] < task["turn_limit"]
                             and task["calls"] <= task["call_limit"] and (task["deadline"] or 0) > time.time())
        task["timeout"] = state.execution.background_timeout
    return {"task": task}


@routes.post("/{rid}/task/{action}")
async def change_task(rid: str, action: Literal["pause", "resume", "retry"], request: Request, actor: Actor):
    state = request.app.state
    author, pid, cid, _ = await record(state, actor, rid)
    if author != actor.id:
        raise HTTPException(403, "Only the sender can control this task")
    now = int(time.time())
    async with state.team.change(actor, "chat_task_" + action, rid, ("owner", "admin", "member")) as db:
        task = await one(db, f"SELECT * FROM jobs WHERE chat_run=? AND {ACCESS}", (rid,))
        if not task:
            raise HTTPException(404, "Task not found")
        await agents.conversation_agent(db, cid, actor.id, available=True)
        if action == "pause" and task["status"] in {"running", "queued"} and not task["paused"]:
            await db.execute("""UPDATE jobs SET paused=1,status='queued',progress='Paused',
                active_remaining=coalesce(max(0,deadline-?),active_remaining),deadline=NULL WHERE chat_run=?""", (now,rid))
        elif action == "resume" and task["status"] == "queued" and task["paused"]:
            await db.execute("UPDATE jobs SET paused=0,progress='Queued',run_at=max(?,run_at) WHERE chat_run=?", (now,rid))
        elif action == "retry" and task["status"] == "failed" and task["error"] in RETRYABLE_FAILURES and task["retries"] < state.execution.retries:
            if await row(db, "SELECT 1 FROM chat_runs WHERE conversation_id=? AND status='running'", (cid,)):
                raise HTTPException(409, "Wait for the active run or stop it first")
            turns, calls = await current_limits(db, actor.id, pid, state.execution.background)
            if task["turns"] >= turns or task["calls"] > calls or not task["deadline"] or task["deadline"] <= now:
                raise HTTPException(409, "The task has no execution budget remaining")
            await db.execute("UPDATE chat_runs SET status='running' WHERE id=? AND result_turn IS NULL", (rid,))
            await db.execute("""UPDATE jobs SET status='queued',progress='Retry queued',retries=retries+1,
                error=NULL,finished_at=NULL,run_at=? WHERE chat_run=?""", (now,rid))
        else:
            raise HTTPException(409, "That action is unavailable in the current task state")
    if action == "pause" and state.jobs.active_id == rid and state.jobs.task:
        state.jobs.task.cancel()
    return {"updated": True}


@routes.get("/{rid}/task/draft")
async def download_draft(rid: str, request: Request, actor: Actor):
    state = request.app.state
    await record(state, actor, rid)
    async with state.db.execute("""SELECT content FROM job_drafts d JOIN jobs j ON j.id=d.job_id
        WHERE j.chat_run=? ORDER BY position""", (rid,)) as cursor:
        sections = [content for content, in await cursor.fetchall()]
    if not sections:
        raise HTTPException(404, "No saved document sections")
    await record(state, actor, rid)
    return Response("\n\n".join(sections), media_type="text/plain", headers={
        "Content-Disposition": 'attachment; filename="task-draft.txt"',
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    })


@routes.get("/{rid}/artifacts/{artifact_id}")
async def download_artifact(rid: str, artifact_id: str, request: Request, actor: Actor):
    state = request.app.state
    await record(state, actor, rid)
    item = await row(state.db, """SELECT a.name,a.size FROM chat_artifacts a
        JOIN chat_runs r ON r.id=a.run_id AND r.status='completed' WHERE a.run_id=? AND a.id=?""", (rid, artifact_id))
    if not item:
        raise HTTPException(404, "Generated file not found")
    name, size = item
    headers = {
        "Content-Disposition": "attachment; filename*=UTF-8''" + quote(name),
        "X-Content-Type-Options": "nosniff", "Cache-Control": "no-store",
    }
    if size is None:
        legacy = await row(state.db, "SELECT content FROM chat_artifacts WHERE id=? AND run_id=?", (artifact_id, rid))
        if legacy is None:
            raise HTTPException(404, "Generated file not found")
        await record(state, actor, rid)
        return Response(legacy[0], media_type="application/octet-stream", headers=headers)
    await record(state, actor, rid)
    headers["Content-Length"] = str(size)
    return StreamingResponse(artifact_batch.stream(state.db, artifact_id, size, lambda: record(state, actor, rid)),
                             media_type="application/octet-stream", headers=headers)


@routes.delete("/{rid}")
async def stop(rid: str, request: Request, actor: Actor):
    state = request.app.state
    author, _, _, _ = await record(state, actor, rid)
    if actor.id != author:
        raise HTTPException(403, "Only the sender can stop this run")
    task = state.run_tasks.get(rid)
    if task:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    task_row = await one(state.db, """UPDATE jobs SET status='cancelled',progress='Cancelled',finished_at=?
        WHERE chat_run=? AND status IN ('queued','running','waiting_approval') RETURNING id""", (int(time.time()),rid))
    if task_row and state.jobs.active_id == rid and state.jobs.task:
        state.jobs.task.cancel()
    if task:
        await state.db.execute("UPDATE chat_runs SET status='cancelled' WHERE id=? AND status='running'", (rid,))
    return {"id": rid}


class RunPrompt(Prompt):
    route: RoutePreference | None = None
    source_turn: int | None = Field(None, ge=1)
    file_id: str | None = Field(None, max_length=64)
    wait_for_approval: bool = False
    skill_id: str | None = Field(None, pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")
    execution: Literal["interactive", "auto", "background"] = "interactive"


def background_requested(data):
    if data.execution == "background":
        return True
    return data.execution == "auto" and long_document(data.prompt)


def long_document(prompt):
    return bool(re.search(r"\b(?:[5-9]|[1-9][0-9]|ten|twelve|twenty)[ -]+pages?\b", prompt, re.I)
                and re.search(r"\b(?:pdf|docx|word document)\b", prompt, re.I))


class ImageRouteUnavailable(Exception):
    pass


class AgentBudgetExceeded(Exception):
    pass


class RunPromoted(Exception):
    pass


async def queue_has_capacity(db, author):
    return not await row(db, """SELECT 1 WHERE (SELECT count(*) FROM jobs WHERE chat_run IS NOT NULL
        AND status IN ('queued','running','waiting_approval'))>=32 OR (SELECT count(*) FROM jobs WHERE chat_run IS NOT NULL
        AND owner_id=? AND status IN ('queued','running','waiting_approval'))>=4""", (author,))


async def pinned_prompt(db, data, agent):
    if data.route is not None or agent:
        return data
    preferred = await row(db, "SELECT preferred_provider,preferred_model FROM conversations WHERE id=?",
                          (data.conversation_id,))
    if preferred and all(preferred):
        return data.model_copy(update={"route": RoutePreference(provider=preferred[0],model=preferred[1])})
    return data


async def select_providers(state, cid, *, image=False, agent=None, route=None, inherit_preference=True):
    providers = agents.providers_for(state.router, agent) if agent else state.router.providers
    preferred = None
    if route is not None:
        preferred = (route.provider, route.model)
    elif cid and not agent and inherit_preference:
        async with state.db.execute("SELECT preferred_provider,preferred_model FROM conversations WHERE id=?", (cid,)) as cur:
            preferred = await cur.fetchone()
    selected = bool(preferred and any(preferred))
    if selected:
        base = next((provider for provider in providers if provider.name == preferred[0]), None)
        chosen = await state.chat_catalog.select(base, preferred[1], managed=bool(agent)) if base else None
        providers = [chosen] if chosen else []
        if not chosen and route is not None:
            raise HTTPException(422, "Select an enabled route for this conversation")
    if not image:
        return providers

    capable = []
    unknown = []
    for provider in providers:
        support = state.chat_catalog.image_support(base if selected else provider, provider.model)
        if support is True:
            capable.append(provider)
        elif support is None:
            unknown.append(provider)
    if capable or unknown:
        if agent:
            allowed = {provider.name for provider in capable + unknown}
            return [provider for provider in providers if provider.name in allowed]
        return capable + unknown
    if selected:
        if providers:
            raise ImageRouteUnavailable("The selected model cannot accept images. Choose another model or remove the image.")
        raise ImageRouteUnavailable("The selected route is unavailable. Choose another model or remove the image.")
    raise ImageRouteUnavailable("No enabled route can accept this image. Enable an image-capable model or remove the image.")


@routes.post("", status_code=202)
async def start(data: RunPrompt, request: Request, actor: Actor):
    state = request.app.state
    actor.require("owner","admin","member")
    detail = await access(state, actor, data.project_id, data.conversation_id)
    if detail and detail["archived"]:
        raise HTTPException(409, "Conversation is archived")
    agent = await agents.conversation_agent(state.db, data.conversation_id, actor.id, available=True)
    agent_id = agent["id"] if agent else None
    if data.skill_id:
        if not data.use_tools:
            raise HTTPException(422, "Skill selection requires enabled tools")
        if not await skills.select(state, actor, data.project_id, data.skill_id, agent_id=agent_id):
            raise HTTPException(404, "Skill unavailable in this chat")
    if data.route is not None:
        await select_providers(state, data.conversation_id, agent=agent, route=data.route)
    if data.source_turn:
        async with state.db.execute("""SELECT 1 FROM session_turns WHERE id=? AND author=?
                AND project_id IS ? AND conversation_id IS ?""",
                (data.source_turn,actor.id,data.project_id,data.conversation_id)) as cur:
            if not await cur.fetchone():
                raise HTTPException(404, "Source turn not found")
    if data.file_id:
        async with state.db.execute(f"SELECT name,{attachments.FILE_SIZE} FROM chat_files WHERE id=? AND conversation_id=?",
                                    (data.file_id,data.conversation_id)) as cur:
            attachment = await cur.fetchone()
        if not attachment:
            raise HTTPException(404, "Attachment not found")
        if attachments.image_mime(attachment[0]):
            if attachment[1] > attachments.IMAGE_CONTEXT and not image_preview.available():
                raise HTTPException(422, "Use an image up to 1 MiB for model analysis")
            try:
                await select_providers(state, data.conversation_id, image=True, agent=agent, route=data.route)
            except ImageRouteUnavailable as exc:
                raise HTTPException(422, str(exc)) from None
    rid = uuid4().hex
    background = background_requested(data)
    if background and not data.conversation_id:
        raise HTTPException(422, "Open a conversation before starting a background task")
    if background:
        data = await pinned_prompt(state.db, data, agent)
    sql = f"""INSERT INTO chat_runs(id,author,project_id,conversation_id,prompt,source_turn,file_id)
        SELECT ?,?,?,?,?,?,? WHERE (? OR {controller_limits.ACTIVE_EXECUTIONS} < ?)
        AND NOT EXISTS (SELECT 1 FROM chat_runs WHERE status='running' AND project_id IS ?
        AND conversation_id IS ? AND (project_id IS NOT NULL OR author=?))
        AND (? IS NULL OR (SELECT count(*) FROM chat_runs r JOIN conversations c ON c.id=r.conversation_id
            WHERE c.agent_id=? AND r.status='running') +
        (SELECT count(*) FROM jobs WHERE agent_id=? AND status='running') <
        (SELECT concurrency FROM agents WHERE id=?))"""
    async with state.execution_admission, state.team.change(actor, "queue_chat_task" if background else "start_chat_run", rid,
                                 ("owner", "admin", "member")) as db:
        if background and not await queue_has_capacity(db, actor.id):
            raise HTTPException(409, "The background chat queue is full")
        inserted = await db.execute(sql, (rid,actor.id,data.project_id,data.conversation_id,data.prompt,data.source_turn,data.file_id,background,
            state.execution.concurrency-state.direct_executions,data.project_id,data.conversation_id,actor.id,agent_id,agent_id,agent_id,agent_id))
        if not inserted.rowcount:
            raise HTTPException(409, "A generation is already active or the controller is busy")
        if background:
            await db.execute("""INSERT INTO jobs(id,owner_id,project_id,kind,spec,run_at,chat_run)
                VALUES(?,?,?,'agent',?,?,?)""", (rid,actor.id,data.project_id,data.model_dump_json(),int(time.time()),rid))
    state.cognition.prioritize_chat()
    if background:
        return {"id": rid, "background": True}
    task = asyncio.create_task(produce(state, rid, actor, data))
    state.run_tasks[rid] = task
    task.add_done_callback(lambda _: state.run_tasks.pop(rid, None))
    return {"id": rid}


async def durable(state, queue, job, actor, spec):
    await produce(state, job["chat_run"], actor, RunPrompt.model_validate(spec), queue=queue, job=job)


async def produce(state, rid, actor, data, *, queue=None, job=None):
    staged = artifact_batch.Batch(state.settings.database.parent, state.settings.artifact_limit_bytes)
    agent = None
    horde_failure = None
    last_failure = None
    configs = []
    policy = state.execution
    ceiling = policy.background if job else policy.interactive
    timeout = max(0.01, job["deadline"] - time.time()) if job else policy.interactive_timeout
    warnings = set()
    answer_history = []
    answer_tools = {}
    original_grants = set(json.loads(job["permission_checkpoint"])) if job and job["permission_checkpoint"] else None
    admitted = monotonic()

    async def ensure_writable(db):
        role = await row(db, "SELECT role FROM users WHERE id=?", (actor.id,))
        if not role or (await tool_policy(db, state.settings, role[0], actor.id, data.project_id))["files.propose"]:
            raise HTTPException(403, "Generated file permissions changed")
        if data.project_id and not await row(db, "SELECT 1 FROM project_members WHERE project_id=? AND user_id=?",
                                             (data.project_id,actor.id)):
            raise HTTPException(403, "Project access changed")
        if agent and "files.propose" not in (await agents.lookup(db, agent["id"], actor.id, available=True))["grants"]:
            raise HTTPException(403, "Managed agent file permissions changed")

    async def effective_grants(db=None):
        live = await current_grants(state, actor, data.project_id, db=db)
        if agent:
            fresh = await agents.lookup(state.db if db is None else db, agent["id"], actor.id, available=True)
            return live.intersection(fresh["grants"])
        return live

    async def effective_limits():
        limit = state.execution.background if job else state.execution.interactive
        if agent:
            fresh = await agents.lookup(state.db, agent["id"], actor.id, available=True)
            limit = (min(limit[0], fresh["turns"]), min(limit[1], fresh["calls"]))
        return await current_limits(state.db, actor.id, data.project_id, limit)

    async def finalize(db):
        await authorize_checkpoint(answer_history, answer_tools, await effective_grants(db), db=db)
        if job:
            changed = await row(db, f"""UPDATE jobs SET status='succeeded',progress=?,finished_at=?,result=answer_checkpoint
                WHERE id=? AND status='running' AND lease=? AND deadline>? AND {ACCESS} RETURNING id""",
                ("Completed with warnings" if warnings else "Completed", int(time.time()), job["id"], job["lease"], int(time.time())))
            if not changed:
                raise HTTPException(409, "The task stopped before publication")
        if staged.files:
            if job:
                await ensure_writable(db)
                await staged.persist(db, rid, state.settings.artifact_storage_bytes)
            else:
                role, = await row(db, "SELECT role FROM users WHERE id=?", (actor.id,))
                if not (await tool_policy(db, state.settings, role, actor.id, data.project_id))["files.propose"]:
                    await staged.persist(db, rid, state.settings.artifact_storage_bytes)
        if warnings:
            await db.execute("INSERT INTO chat_events(run_id,kind,value) VALUES(?,'warning',?)",
                             (rid, "Some tools or document exports could not complete."))

    async def event(kind, value):
        await state.db.execute("INSERT INTO chat_events(run_id,kind,value) VALUES(?,?,?)", (rid,kind,value))

    async def maybe_promote(history, turn, turns):
        if job or data.execution != "auto" or not data.conversation_id or not data.use_tools:
            return
        calls = len(turn.tool_calls)
        duration = monotonic() - admitted
        if calls < 3 and duration < timeout / 2:
            return
        # Promotion occurs before dispatching the first batch. The queue must expose every pending tool.
        if any(call.function.name in {"append_chat_file", "zip_chat_files",
                                      "copy_chat_text", "export_chat_document_text"} for call in turn.tool_calls):
            return
        cap = state.execution.background
        if agent:
            cap = (min(cap[0],agent["turns"]), min(cap[1],agent["calls"]))
        turn_limit, call_limit = await current_limits(state.db, actor.id, data.project_id, cap)
        remaining = state.execution.background_timeout - math.ceil(duration)
        if turns >= turn_limit or calls > call_limit or remaining <= 0:
            return
        grants = await effective_grants()
        saved = [*history, {"role": "assistant", **turn.model_dump()}]
        async with state.team.change(actor, "promote_chat_task", rid, ("owner", "admin", "member")) as db:
            if not await queue_has_capacity(db, actor.id):
                return
            if not await row(db, "SELECT 1 FROM chat_runs WHERE id=? AND status='running'", (rid,)):
                return
            spec = await pinned_prompt(db, data, agent)
            await db.execute("""INSERT INTO jobs(id,owner_id,project_id,kind,spec,run_at,chat_run,
                active_remaining,turns,calls,checkpoint,permission_checkpoint,progress)
                VALUES(?,?,?,'agent',?,?,?,?,?,?,?,?,'Continuing in background')""",
                (rid,actor.id,data.project_id,spec.model_dump_json(),int(time.time()),rid,remaining,turns,calls,
                 json.dumps(saved),json.dumps(sorted(grants))))
            await db.execute("INSERT INTO chat_events(run_id,kind,value) VALUES(?,'background','Continuing in background')", (rid,))
        raise RunPromoted

    prepared = None

    async def route(history, request_id, definitions):
        nonlocal prepared
        if original_grants is not None and not original_grants <= await effective_grants():
            raise HTTPException(403, "Tool access changed since the task checkpoint")
        mime = None
        if data.file_id:
            if prepared is None:
                prepared = await attachments.model_input(
                    state.db, data.file_id, data.conversation_id, directory=state.settings.database.parent,
                    gate=state.document_processing,
                )
            name, mime, content = prepared
            history = [dict(item) for item in history]
            last = next(item for item in reversed(history) if item["role"] == "user")
            if mime is None:
                excerpt = content if state.execution.input_tokens >= 131072 else content[:state.execution.input_tokens // 4]
                last["content"] += "\n\nAttached file " + name + ":\n" + excerpt
            else:
                url = "data:" + mime + ";base64," + base64.b64encode(content).decode("ascii")
                last["content"] = [{"type": "text", "text": last["content"]},
                                   {"type": "image_url", "image_url": {"url": url}}]
        controller_limits.check_input(history, state.execution.input_tokens)
        providers = await select_providers(state, data.conversation_id, image=mime is not None, agent=agent, route=data.route,
                                           inherit_preference=job is None)

        async def complete(provider):
            nonlocal horde_failure, last_failure
            horde_failure = None
            provider = controller_limits.cap_provider(provider, state.execution)
            (await state.team.access(actor.id, data.project_id)).require("owner", "admin", "member")
            if agent:
                await agents.lookup(state.db, agent["id"], actor.id, available=True)
                if not await agents.reserve(state.db, agent["id"], provider.config.max_tokens):
                    raise AgentBudgetExceeded
            await event("attempt", provider.name + " / " + provider.model)
            parts = []
            size = 0
            try:
                # The queued adapter owns its deadline and cancels timed-out jobs.
                attempt_timeout = None if provider.name == "aihorde" else provider.config.timeout_seconds
                async with asyncio.timeout(attempt_timeout), aclosing(provider.stream(history, definitions)) as stream:
                    async for delta in stream:
                        if isinstance(delta, AssistantTurn):
                            if delta.truncated:
                                raise ProviderError("truncated")
                            return delta
                        size += len(delta)
                        if size > 64000:
                            raise ProviderError("protocol")
                        parts.append(delta)
                        await event("text", delta)
                reply = "".join(parts)
                if not reply.strip():
                    raise ProviderError("protocol")
                return AssistantTurn(content=reply)
            except (ProviderError, TimeoutError) as error:
                exc = error if isinstance(error, ProviderError) else ProviderError("timeout")
                last_failure = exc
                await event("attempt_failed", exc.kind)
                if provider.name == "aihorde":
                    horde_failure = exc.kind
                if parts and exc.kind in {"network", "server", "timeout"}:
                    raise ProviderError("interrupted", exc.retry_after) from None
                raise exc

        return await state.router.chat(history, request_id, definitions, providers=providers, complete=complete,
                                       max_retries=state.execution.retries)

    async def generate(messages, _, *, introduction=None):
        nonlocal original_grants, answer_history, answer_tools
        if original_grants is not None and not original_grants <= await effective_grants():
            raise HTTPException(403, "Tool access changed since the task checkpoint")
        if introduction is not None:
            await event("text", introduction)
            reply = ChatResponse.introduction(rid, introduction)
            if job:
                await queue.checkpoint(job, answer=reply.model_dump_json())
            return reply
        proposals = []
        grants = (await effective_grants() if agent else state.settings.tool_permissions) if data.use_tools else frozenset()
        if job and not data.use_tools and long_document(data.prompt):
            grants = frozenset({"files.propose"}) & await effective_grants()
        if agent:
            tools = {name: tool for name, tool in TOOLS.items() if tool.permission in grants}
            if "web.search" in grants and (search := search_tool(state)):
                tools[search.name] = search
        else:
            tools = bind(state, actor, data.project_id, rid, proposals, durable=job is not None,
                         interactive_review=job is None and data.wait_for_approval,
                         personal_create=job is not None) if grants and data.use_tools else {}
        agent_id = agent["id"] if agent else None
        if data.use_tools and web_fetch.PERMISSION in grants:
            if page_tool := web_fetch.tool(state,actor,data.project_id,agent_id=agent_id):
                tools[page_tool.name] = page_tool
        if data.use_tools and custom_http.PERMISSION in grants:
            tools.update(await custom_http.bind(state,actor,data.project_id,data.prompt,protected=job is not None,agent_id=agent_id))
        if data.use_tools and {"mcp.read", "mcp.call"} & grants:
            tools.update(await mcp.bind(state,actor,data.project_id,data.prompt,protected=job is not None,agent_id=agent_id))
        if data.skill_id:
            selected = await skills.select(state, actor, data.project_id, data.skill_id, agent_id=agent_id)
            if not selected:
                raise ExecutionLimit("The selected skill is no longer available.")
            tool = skills.extension(state,actor,data.project_id,selected,agent_id=agent_id)
            tools[tool.name] = tool
        elif data.use_tools and "skills.read" in grants:
            tools.update(await skills.bind(state,actor,data.project_id,data.prompt,agent_id=agent_id))
        if "files.read" in grants and data.conversation_id:
            tools.update(bind_documents(state, actor, data.project_id, data.conversation_id, data.file_id))
        if "files.propose" in grants and job:
            tools.update(job_documents.tools(state, job, actor, ensure_writable, long_only=long_document(data.prompt)))
        if data.use_tools and local_execution.PERMISSION in grants:
            file_tool = tools.get("create_chat_file") if job and not data.project_id else None
            tools.update(await local_execution.bind(state,actor,data.project_id,data.prompt,agent_id=agent_id,
                                                   protected=job is not None,capture=file_tool.handler if file_tool else None,skill_id=data.skill_id,
                                                   conversation=data.conversation_id,file_id=data.file_id if "files.read" in grants else None))
        if "files.propose" in grants and not job:
            tools.update(staged.tools())
            if "files.read" in grants and data.conversation_id:
                copy = staged.copy_tool(state, actor, data.project_id, data.conversation_id)
                tools[copy.name] = copy
                export = staged.export_tool(state, actor, data.project_id, data.conversation_id)
                tools[export.name] = export
        if job and job["answer_checkpoint"]:
            answer_history = json.loads(job["checkpoint"] or "[]")
            answer_tools = tools
            await authorize_checkpoint(answer_history, answer_tools, await effective_grants())
            saved = json.loads(job["answer_checkpoint"])
            warnings.update(saved.get("warnings", []))
            await stage_document()
            return ChatResponse(request_id=rid, **{key: saved[key] for key in ("provider", "model", "reply")})
        async def tool_event(name, outcome):
            await event("tool", name + " · " + outcome)

        async def capture_answer(history):
            nonlocal answer_history, answer_tools
            answer_history, answer_tools = history, tools
        durable_options = {}
        if job:
            from dataclasses import replace
            if original_grants is None:
                original_grants = set(grants) & await effective_grants()
                await queue.checkpoint(job, permissions=sorted(original_grants))
            tools = {name: replace(tool, handler=queue.journaled(job, tool, chat=True)) for name, tool in tools.items()}
            durable_options = dict(
                used_turns=job["turns"], used_calls=job["calls"],
                saved_history=json.loads(job["checkpoint"]) if job["checkpoint"] else None,
                checkpoint=lambda history,calls: queue.checkpoint(job, history=history, calls=calls),
                progress=lambda turns,calls: queue.checkpoint(job, turns=turns, calls=calls),
            )
        provider, reply = await execute(SimpleNamespace(chat=route), messages, rid, grants, tools, tool_event=tool_event,
                                        current_grants=effective_grants, current_limits=effective_limits,
                                        max_turns=ceiling[0], max_calls=ceiling[1], timeout=timeout,
                                        tool_timeout=policy.tool_timeout, strict_output=True, tool_warnings=warnings,
                                        before_batch=maybe_promote, before_answer=capture_answer,
                                        **durable_options)
        answer = ChatResponse(request_id=rid,provider=provider.name,model=provider.model,reply=reply,write_proposals=proposals)
        if job:
            async with state.db.execute("""SELECT value FROM chat_events WHERE run_id=? AND kind='tool'
                AND substr(value,instr(value,' · ')+3) NOT IN ('success','reused','started')""", (rid,)) as cursor:
                warnings.update(value.split(' · ',1)[0] for value, in await cursor.fetchall())
            await stage_document()
            await queue.checkpoint(job, answer=json.dumps({**answer.model_dump(), "warnings": sorted(warnings)}))
        return answer

    async def stage_document():
        if not await row(state.db, """SELECT 1 WHERE EXISTS(SELECT 1 FROM job_drafts WHERE job_id=?)
            OR EXISTS(SELECT 1 FROM job_artifact_sources WHERE job_id=?)""", (rid,rid)):
            return
        if "files.propose" not in await effective_grants():
            raise HTTPException(403, "Generated file permissions changed")
        warnings.update(await job_documents.stage(state.db, rid, staged))

    status = "failed"
    started = monotonic()
    answer = None
    try:
        agent = await agents.conversation_agent(state.db, data.conversation_id, actor.id, available=True)
        configs = await select_providers(state, data.conversation_id, agent=agent, route=data.route, inherit_preference=job is None)
        document_access = not agent and data.use_tools and "files.read" in await effective_grants()
        answer = await state.team.converse(actor,data.project_id,data.prompt,False,generate,cid=data.conversation_id,before=data.source_turn,run_id=rid,has_attachment=data.file_id is not None,finalize=finalize,
                                           model_limit=min(policy.input_tokens, route_budget(provider.config for provider in configs) or policy.input_tokens),
                                           document_access=document_access, managed_agent=agent["id"] if agent else None, timeout=timeout)
        status = "completed"
    except RunPromoted:
        return
    except ApprovalPending as wait:
        if job:
            await queue.await_review(job, wait.proposal_id)
        return
    except asyncio.CancelledError:
        if job:
            raise
        status = "cancelled"
    except (ExecutionLimit, TimeoutError) as exc:
        await event("limit", str(exc) or "Execution limit reached.")
        if job:
            await queue.fail_chat(job, str(exc) or "Execution budget exhausted")
    except AgentBudgetExceeded:
        await event("limit", "This agent's daily output-token budget has been reached.")
        if job:
            await queue.fail_chat(job, "Agent output budget exhausted")
    except artifact_batch.StorageLimit:
        await event("limit", "Generated-file storage quota reached. Remove unneeded conversation files before retrying.")
        if job:
            await queue.fail_chat(job, "Generated-file storage quota reached")
    except (ImageRouteUnavailable, image_preview.ImagePreparationError) as exc:
        await event("image_route", str(exc))
        if job:
            await queue.fail_chat(job, str(exc))
    except (ProviderError, HTTPException, Unavailable) as exc:
        error = exc if isinstance(exc, ProviderError) else last_failure
        kind = error.kind if error else None
        if horde_failure or (len(configs) == 1 and configs[0].name == "aihorde"):
            await event("provider_error", horde_chat_error(horde_failure))
        elif kind in RUN_FAILURES:
            await event("provider_error", RUN_FAILURES[kind])
        elif isinstance(exc, HTTPException) and exc.status_code == 504:
            await event("limit", "Execution deadline reached")
        if job:
            if isinstance(exc, HTTPException):
                await queue.fail_chat(job, "Execution deadline reached" if exc.status_code == 504 else "Task access or route changed")
            elif not await queue.retry_chat(job, configs, error):
                await queue.fail_chat(job, RUN_FAILURES.get(kind, "Providers unavailable"))
    finally:
        staged.close()
        promoted = not job and data.execution == "auto" and await row(state.db, "SELECT 1 FROM jobs WHERE chat_run=?", (rid,))
        if not job and not promoted:
            await state.db.execute("UPDATE chat_runs SET status=? WHERE id=? AND status='running'", (status,rid))
        terminal = (await row(state.db, "SELECT status FROM chat_runs WHERE id=?", (rid,))) if not promoted else None
        if terminal and terminal[0] != "running":
            if answer:
                provider, model = answer.provider, answer.model
            else:
                attempted = await row(state.db, "SELECT value FROM chat_events WHERE run_id=? AND kind='attempt' ORDER BY id DESC LIMIT 1", (rid,))
                provider, _, model = attempted[0].partition(" / ") if attempted else (None,None,None)
            await state.db.execute("""INSERT INTO chat_requests(id,outcome,provider,model,duration_ms) VALUES(?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET outcome=excluded.outcome,provider=excluded.provider,model=excluded.model,
                duration_ms=chat_requests.duration_ms+excluded.duration_ms""",
                (rid,"success" if answer else "unavailable",provider,model,round((monotonic()-started)*1000)))


@routes.get("/{rid}/stream")
async def subscribe(rid: str, request: Request, actor: Actor, after: int = Query(0, ge=0, le=2**63-1)):
    """A browser reconnects with Last-Event-ID. Each page revalidates the session and scope."""
    import json
    from app.api.chat import authenticate, bearer

    try:
        cursor = max(after, int(request.headers.get("last-event-id","0")))
        if cursor >= 2**63:
            raise ValueError
    except ValueError:
        raise HTTPException(422,"Invalid event cursor")
    await record(request.app.state,actor,rid)
    credentials = await bearer(request)

    async def frames():
        nonlocal cursor
        heartbeat = monotonic()
        while True:
            try:
                current = await authenticate(request,credentials)
                page = await events(rid,request,current,cursor)
            except HTTPException:
                yield 'event: revoked\ndata: {}\n\n'
                return
            for item in page["events"]:
                cursor = item["id"]
                yield f"id: {cursor}\nevent: update\ndata: {json.dumps(item)}\n\n"
            if len(page["events"]) == 128:
                continue
            if page["status"] != "running":
                yield "event: terminal\ndata: "+json.dumps(page["status"])+"\n\n"
                return
            if monotonic()-heartbeat >= 10:
                yield ": keep-alive\n\n"
                heartbeat = monotonic()
            await asyncio.sleep(.25)

    return StreamingResponse(frames(),media_type="text/event-stream",
                             headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})


@routes.get("/{rid}/artifacts/{artifact_id}/preview")
async def preview_artifact(rid: str, artifact_id: str, request: Request, response: Response, actor: Actor):
    from app.core.document_preview import preview
    state = request.app.state
    result = await preview(state,response,await download_artifact(rid,artifact_id,request,actor))
    await record(state,actor,rid)
    return result
