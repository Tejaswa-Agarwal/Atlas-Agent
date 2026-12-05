import asyncio
import base64
from types import SimpleNamespace
from app.core import agents, attachments, image_preview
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
from app.tools import artifact_batch
from app.tools.document_sections import bind_documents
from app.tools.integrations import search_tool
from app.core.executor import execute, ExecutionLimit
from app.tools.scoped import bind
from app.tools.registry import TOOLS

routes = APIRouter(prefix="/v1/runs", tags=["Conversation runs"])


@asynccontextmanager
async def running(state):
    state.run_tasks = {}
    await state.db.execute("UPDATE chat_runs SET status='interrupted' WHERE status='running'")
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
        (SELECT value FROM chat_events WHERE run_id=chat_runs.id AND kind IN ('limit','image_route','provider_error') ORDER BY id DESC LIMIT 1)
        FROM chat_runs WHERE project_id IS ? AND conversation_id IS ?
        AND (project_id IS NOT NULL OR author=?) ORDER BY rowid DESC LIMIT 1""",
        (project_id, conversation_id, actor.id)) as cur:
        return [dict(id=i, status=s, prompt=p if s=="running" else None, **({"error": error} if error else {}))
                for i, s, p, error in await cur.fetchall()]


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
        await state.db.execute("UPDATE chat_runs SET status='cancelled' WHERE id=? AND status='running'", (rid,))
    return {"id": rid}


class RunPrompt(Prompt):
    route: RoutePreference | None = None
    source_turn: int | None = Field(None, ge=1)
    file_id: str | None = Field(None, max_length=64)
    wait_for_approval: bool = False


class ImageRouteUnavailable(Exception):
    pass


class AgentBudgetExceeded(Exception):
    pass


async def select_providers(state, cid, *, image=False, agent=None, route=None):
    providers = agents.providers_for(state.router, agent) if agent else state.router.providers
    preferred = None
    if route is not None:
        preferred = (route.provider, route.model)
    elif cid and not agent:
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
    inserted = await state.db.execute("""INSERT INTO chat_runs(id,author,project_id,conversation_id,prompt,source_turn,file_id)
        SELECT ?,?,?,?,?,?,? WHERE (SELECT count(*) FROM chat_runs WHERE status='running') +
        (SELECT count(*) FROM jobs WHERE agent_id IS NOT NULL AND status='running') < 16
        AND NOT EXISTS (SELECT 1 FROM chat_runs WHERE status='running' AND project_id IS ?
        AND conversation_id IS ? AND (project_id IS NOT NULL OR author=?))
        AND (? IS NULL OR (SELECT count(*) FROM chat_runs r JOIN conversations c ON c.id=r.conversation_id
            WHERE c.agent_id=? AND r.status='running') +
        (SELECT count(*) FROM jobs WHERE agent_id=? AND status='running') <
        (SELECT concurrency FROM agents WHERE id=?))""",
        (rid,actor.id,data.project_id,data.conversation_id,data.prompt,data.source_turn,data.file_id,data.project_id,data.conversation_id,actor.id,agent_id,agent_id,agent_id,agent_id))
    if not inserted.rowcount:
        raise HTTPException(409, "A generation is already active or the controller is busy")
    state.cognition.prioritize_chat()
    task = asyncio.create_task(produce(state, rid, actor, data))
    state.run_tasks[rid] = task
    task.add_done_callback(lambda _: state.run_tasks.pop(rid, None))
    return {"id": rid}


async def produce(state, rid, actor, data):
    staged = artifact_batch.Batch(state.settings.database.parent, state.settings.artifact_limit_bytes)
    agent = None
    horde_failure = None
    configs = []

    async def effective_grants():
        live = await current_grants(state, actor, data.project_id)
        if agent:
            fresh = await agents.lookup(state.db, agent["id"], actor.id, available=True)
            return live.intersection(fresh["grants"])
        return live

    async def effective_limits():
        if agent:
            fresh = await agents.lookup(state.db, agent["id"], actor.id, available=True)
            return await current_limits(state.db, actor.id, data.project_id, (fresh["turns"], fresh["calls"]))
        return await current_limits(state.db, actor.id, data.project_id)

    async def finalize(db):
        if not staged.files:
            return
        role, = await row(db, "SELECT role FROM users WHERE id=?", (actor.id,))
        policy = await tool_policy(db, state.settings, role, actor.id, data.project_id)
        if not policy["files.propose"]:
            await staged.persist(db, rid, state.settings.artifact_storage_bytes)

    async def event(kind, value):
        await state.db.execute("INSERT INTO chat_events(run_id,kind,value) VALUES(?,?,?)", (rid,kind,value))

    prepared = None

    async def route(history, request_id, definitions):
        nonlocal prepared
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
                last["content"] += "\n\nAttached file " + name + ":\n" + content
            else:
                url = "data:" + mime + ";base64," + base64.b64encode(content).decode("ascii")
                last["content"] = [{"type": "text", "text": last["content"]},
                                   {"type": "image_url", "image_url": {"url": url}}]
        providers = await select_providers(state, data.conversation_id, image=mime is not None, agent=agent, route=data.route)

        async def complete(provider):
            nonlocal horde_failure
            horde_failure = None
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
                timeout = None if provider.name == "aihorde" else provider.config.timeout_seconds
                async with asyncio.timeout(timeout), aclosing(provider.stream(history, definitions)) as stream:
                    async for delta in stream:
                        if isinstance(delta, AssistantTurn):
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
                await event("attempt_failed", exc.kind)
                if provider.name == "aihorde":
                    horde_failure = exc.kind
                if parts and exc.kind in {"network", "server", "timeout"}:
                    raise ProviderError("interrupted", exc.retry_after) from None
                raise exc

        return await state.router.chat(history, request_id, definitions, providers=providers, complete=complete)

    async def generate(messages, _, *, introduction=None):
        if introduction is not None:
            await event("text", introduction)
            return ChatResponse.introduction(rid, introduction)
        proposals = []
        grants = (await effective_grants() if agent else state.settings.tool_permissions) if data.use_tools else frozenset()
        if agent:
            tools = {name: tool for name, tool in TOOLS.items() if tool.permission in grants}
            if "web.search" in grants and (search := search_tool(state)):
                tools[search.name] = search
        else:
            tools = bind(state, actor, data.project_id, rid, proposals, interactive_review=data.wait_for_approval) if grants else {}
        if "files.read" in grants and data.conversation_id:
            tools.update(bind_documents(state, actor, data.project_id, data.conversation_id, data.file_id))
        if "files.propose" in grants:
            tools.update(staged.tools())
            if "files.read" in grants and data.conversation_id:
                copy = staged.copy_tool(state, actor, data.project_id, data.conversation_id)
                tools[copy.name] = copy
                export = staged.export_tool(state, actor, data.project_id, data.conversation_id)
                tools[export.name] = export
        async def tool_event(name, outcome):
            await event("tool", name + " · " + outcome)
        provider, reply = await execute(SimpleNamespace(chat=route), messages, rid, grants, tools, tool_event=tool_event,
                                        current_grants=effective_grants, current_limits=effective_limits,
                                        max_turns=agent["turns"] if agent else None,
                                        max_calls=agent["calls"] if agent else None)
        return ChatResponse(request_id=rid,provider=provider.name,model=provider.model,reply=reply,write_proposals=proposals)

    status = "failed"
    started = monotonic()
    answer = None
    try:
        agent = await agents.conversation_agent(state.db, data.conversation_id, actor.id, available=True)
        configs = await select_providers(state, data.conversation_id, agent=agent, route=data.route)
        document_access = not agent and data.use_tools and "files.read" in await effective_grants()
        answer = await state.team.converse(actor,data.project_id,data.prompt,False,generate,cid=data.conversation_id,before=data.source_turn,run_id=rid,has_attachment=data.file_id is not None,finalize=finalize,
                                           model_limit=route_budget(provider.config for provider in configs),
                                           document_access=document_access, managed_agent=agent["id"] if agent else None)
        status = "completed"
    except asyncio.CancelledError:
        status = "cancelled"
    except (ExecutionLimit, TimeoutError):
        await event("limit", "Execution limit reached.")
    except AgentBudgetExceeded:
        await event("limit", "This agent's daily output-token budget has been reached.")
    except artifact_batch.StorageLimit:
        await event("limit", "Generated-file storage quota reached. Remove unneeded conversation files before retrying.")
    except (ImageRouteUnavailable, image_preview.ImagePreparationError) as exc:
        await event("image_route", str(exc))
    except (ProviderError, HTTPException, Unavailable):
        if horde_failure or (len(configs) == 1 and configs[0].name == "aihorde"):
            await event("provider_error", horde_chat_error(horde_failure))
    finally:
        staged.close()
        await state.db.execute("UPDATE chat_runs SET status=? WHERE id=? AND status='running'", (status,rid))
        await state.db.execute("INSERT INTO chat_requests(id,outcome,provider,model,duration_ms) VALUES(?,?,?,?,?)",
            (rid,"success" if answer else "unavailable",answer.provider if answer else None,
             answer.model if answer else None,round((monotonic()-started)*1000)))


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
            await asyncio.sleep(.15)

    return StreamingResponse(frames(),media_type="text/event-stream",
                             headers={"Cache-Control":"no-store","X-Accel-Buffering":"no"})
