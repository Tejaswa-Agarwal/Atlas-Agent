"""Single-controller durable queue; every state transition is a conditional SQL write."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from hashlib import sha256
import json
import logging
import math
import sqlite3
import time
from uuid import NAMESPACE_URL, uuid4, uuid5

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import HTTPException

from app.core import agents, cognition, controller_limits
from app.core.account_data import erase_pending
from app.core.execution_limits import current_limits
from app.core.agent_settings import identity_reply, resolve
from app.memory import automatic, context
from app.core.tool_policy import current_grants
from app.core.executor import ExecutionLimit, execute
from app.providers.base import ProviderError
from app.providers.router import Unavailable
from app.tools.registry import ApprovalPending, ToolFailure
from app.tools.scoped import bind, proposal_key

log = logging.getLogger("uvicorn.error.atlas.jobs")
ACCESS = """EXISTS (SELECT 1 FROM users u WHERE u.id=owner_id AND u.role!='viewer' AND u.suspended_at IS NULL
    AND (project_id IS NULL OR EXISTS (SELECT 1 FROM project_members m WHERE m.user_id=u.id
    AND m.project_id=jobs.project_id)))"""


async def one(db, sql, args=()):
    async with db.execute(sql, args) as cursor:
        data = await cursor.fetchone()
        return dict(zip([c[0] for c in cursor.description], data)) if data is not None else None


class Queue:
    def __init__(self, state):
        self.state = state
        self.db = state.db
        self.task = None
        self.active_id = None
        self.delivery = None

    @asynccontextmanager
    async def running(self):
        await self.db.execute("""UPDATE jobs SET status='queued', progress='Recovering after restart'
                              WHERE kind='agent' AND status='running'""")
        await erase_pending(self.state)
        scheduler = AsyncIOScheduler(timezone="UTC")
        scheduler.add_job(erase_pending,"interval",seconds=30,args=(self.state,),max_instances=1,coalesce=True)
        scheduler.add_job(self.tick, "interval", seconds=1, max_instances=1, coalesce=True)
        scheduler.add_job(automatic.prune, "interval", minutes=10, args=(self.db,), max_instances=1, coalesce=True)
        scheduler.start()
        try:
            yield
        finally:
            scheduler.shutdown(wait=False)
            await asyncio.sleep(0)
            for task in (self.task, self.delivery):
                if task:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)

    async def tick(self):
        # A shared WAL reader may briefly pin an old snapshot across another
        # connection's commit. busy_timeout cannot resolve SQLITE_BUSY_SNAPSHOT.
        # Retry only this idempotent first statement, never a claim or delivery.
        revoke = """UPDATE job_schedules SET enabled=0 WHERE enabled=1 AND
            (EXISTS(SELECT 1 FROM users WHERE id=owner_id AND (role='viewer' OR suspended_at IS NOT NULL)) OR
            (project_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM project_members m WHERE
            m.user_id=owner_id AND m.project_id=job_schedules.project_id)))"""
        try:
            await self.db.execute(revoke)
        except sqlite3.OperationalError as exc:
            if getattr(exc, "sqlite_errorcode", None) != sqlite3.SQLITE_BUSY_SNAPSHOT:
                raise
            logging.getLogger(__name__).warning("Queue snapshot changed before scheduling, retrying once")
            await asyncio.sleep(0.05)
            await self.db.execute(revoke)
        now = int(time.time())
        await self.db.execute("""UPDATE jobs SET status='queued', progress='Resuming after review'
            WHERE status='waiting_approval' AND EXISTS(SELECT 1 FROM write_proposals p WHERE
            p.id=waiting_for AND (p.status!='pending' OR p.expires<=?))""",(now,))
        await self.db.execute("""UPDATE job_schedules SET next_run=next_run+
            ((?-next_run)/interval_seconds+1)*interval_seconds WHERE enabled=1 AND next_run<=? AND (agent_id IS NULL OR EXISTS(
            SELECT 1 FROM agents WHERE id=agent_id AND paused=0 AND archived=0 AND deleted=0))""", (now,now))
        await self.db.execute("""UPDATE jobs SET status='failed',error='Job deadline or retry limit reached',
            progress='Failed',finished_at=? WHERE status IN ('queued','running','waiting_approval') AND
            (deadline<=? OR active_remaining<=0 OR (kind='text_stats' AND lease_until<=? AND attempts>=3))""", (now,now,now))
        await self.db.execute(f"""UPDATE jobs SET status='failed',error='Access revoked',progress='Failed',
            finished_at=? WHERE status IN ('queued','running','waiting_approval') AND NOT {ACCESS}""", (now,))
        if self.task and not self.task.done() and self.active_id:
            live = await one(self.db, "SELECT status FROM jobs WHERE id=?", (self.active_id,))
            if not live or live["status"] in {"failed", "cancelled"}:
                self.task.cancel()
        if self.task is None or self.task.done():
            job = await self.claim("agent")
            if job:
                self.active_id = job["id"]
                if "library_batch" in json.loads(job["spec"]):
                    from app.workers.library import process
                    self.task = asyncio.create_task(process(self,job))
                else:
                    self.task = asyncio.create_task(self.agent(job))
        bot = getattr(self.state, "discord_bot", None)
        if bot and bot.is_ready() and (self.delivery is None or self.delivery.done()):
            self.delivery = asyncio.create_task(self.notify())

    async def claim(self, kind):
        async with self.state.execution_admission:
            return await self.claim_available(kind)

    async def claim_available(self, kind):
        now = int(time.time())
        policy = self.state.execution
        return await one(self.db, f"""UPDATE jobs SET status='running',attempts=attempts+1,
            progress='Starting',deadline=min(coalesce(deadline, ? + coalesce(active_remaining,?)),?+?),
            active_remaining=NULL,lease=?,lease_until=?
            WHERE id=(SELECT id FROM jobs WHERE kind=? AND run_at<=? AND
            (deadline IS NULL OR deadline>?) AND coalesce(active_remaining,1)>0 AND paused=0
            AND {ACCESS} AND (status='queued' OR
            (kind='text_stats' AND status='running' AND lease_until<=? AND attempts<3))
            AND (kind!='agent' OR NOT EXISTS (SELECT 1 FROM cognitive_goals WHERE lease IS NOT NULL))
            AND (kind!='agent' OR {controller_limits.ACTIVE_EXECUTIONS} < ?)
            AND (agent_id IS NULL OR (
                NOT EXISTS (SELECT 1 FROM chat_runs WHERE status='running')
                AND EXISTS (SELECT 1 FROM agents a WHERE a.id=jobs.agent_id AND a.paused=0
                            AND a.archived=0 AND a.deleted=0)
            )) ORDER BY agent_id IS NOT NULL,run_at,rowid LIMIT 1) RETURNING *""",
            (now,policy.background_timeout,now,policy.background_timeout,uuid4().hex,now+30,kind,now,now,now,
             policy.concurrency-self.state.direct_executions))

    async def finish(self, job, result=None, error=None):
        status = "failed" if error else "succeeded"
        sql = f"""UPDATE jobs SET status=?,progress=?,finished_at=?,result=?,error=?
            WHERE id=? AND lease=? AND status='running' AND {ACCESS} AND deadline>?
            AND kind=? AND (kind='agent' OR lease_until>?) RETURNING status"""
        now = int(time.time())
        args = (status, status.capitalize(), now, result, error, job["id"], job["lease"], now, job["kind"], now)
        if not job.get("agent_id"):
            return await one(self.db, sql, args)
        async with cognition.transaction(self.state.settings.database) as db:
            record = await one(db, sql, args)
            if record:
                await cognition.observe_job(db, job["agent_id"], job["id"], status)
        self.state.cognition.ready.set()
        return record

    async def agent(self, job):
        spec = json.loads(job["spec"])
        jid = job["id"]
        try:
            user = await self.state.team.access(job["owner_id"],job["project_id"])
            if job["chat_run"]:
                from app.api.runs import durable
                await durable(self.state, self, job, user, spec)
                return
            if job["agent_id"] is not None:
                user.require("owner")
                managed = await agents.lookup(self.db, job["agent_id"], user.id, available=True)
                provider, turn = await agents.complete_scheduled(
                    self.state, managed, jid, spec["prompt"], job["deadline"] - time.time())
                if not turn.content or turn.tool_calls:
                    raise ExecutionLimit
                await self.finish(job, json.dumps({"provider": provider.name, "model": provider.model,
                                                   "reply": turn.content}))
                return
            user.require("owner","admin","member")
            permissions = self.state.settings.tool_permissions if spec["use_tools"] else frozenset()
            tools = bind(self.state, user, job["project_id"], jid, [], durable=True) if permissions else {}
            if {"mcp.read", "mcp.call"} & permissions:
                from app.tools import mcp
                tools.update(await mcp.bind(self.state,user,job["project_id"],spec["prompt"], protected=True))
            if "skills.read" in permissions:
                from app.tools import skills
                tools.update(await skills.bind(self.state,user,job["project_id"],spec["prompt"]))
            tools = {name: replace(tool, handler=self.journaled(job, tool)) for name,tool in tools.items()}

            saved_history = json.loads(job["checkpoint"]) if job["checkpoint"] else None
            messages = []
            if saved_history is None:
                values = (await resolve(self.db, user.id, job["project_id"]))["effective"]
                introduction = identity_reply(spec["prompt"], values)
                if introduction is not None:
                    await self.finish(job, json.dumps({"provider": "atlas", "model": "identity", "reply": introduction}))
                    return
                budget = min(self.state.execution.input_tokens,
                             context.route_budget(provider.config for provider in self.state.router.providers) or self.state.execution.input_tokens)
                document_access = spec["use_tools"] and "files.read" in await current_grants(
                    self.state, user, job["project_id"])
                messages = await context.build(self.db, user.id, job["project_id"], values, spec["prompt"],
                                               model_limit=budget, document_access=document_access)
            remaining = job["deadline"] - time.time()
            if remaining <= 0:
                raise TimeoutError
            policy = self.state.execution
            from functools import partial
            from types import SimpleNamespace

            async def attempt(provider):
                await self.db.execute("INSERT INTO job_events(job_id,description) VALUES(?,?)",
                                      (jid, "Provider attempt · " + provider.name + " / " + provider.model))

            provider, result = await execute(SimpleNamespace(chat=partial(controller_limits.complete, self.state, on_attempt=attempt)), tuple(messages),
                jid, permissions, tools, max_turns=policy.background_turns, max_calls=policy.background_calls,
                used_turns=job["turns"], used_calls=job["calls"],
                timeout=remaining, progress=lambda turns, calls: self.checkpoint(job, turns=turns, calls=calls),
                checkpoint=lambda history, calls: self.checkpoint(job, history=history, calls=calls),
                current_grants=lambda: current_grants(self.state, user, job["project_id"]),
                current_limits=lambda: current_limits(self.db, user.id, job["project_id"], self.state.execution.background),
                saved_history=saved_history, tool_timeout=policy.tool_timeout, strict_output=True)
            await self.finish(job, json.dumps({"provider":provider.name,"model":provider.model,"reply":result}))
        except ApprovalPending as wait:
            await self.await_review(job, wait.proposal_id)
        except (Unavailable, ProviderError, ExecutionLimit, TimeoutError, HTTPException) as exc:
            await self.finish(job, error=type(exc).__name__)
        except Exception:
            log.exception("Job %s failed", jid)
            await self.finish(job, error="Internal job error")

    async def checkpoint(self, job, *, turns=0, calls=0, history=None, answer=None, permissions=None):
        policy = self.state.execution
        changed = await one(self.db, f"""UPDATE jobs SET turns=turns+?,calls=calls+?,
            progress=coalesce(?,progress), checkpoint=coalesce(?,checkpoint),
            answer_checkpoint=coalesce(?,answer_checkpoint),permission_checkpoint=coalesce(?,permission_checkpoint)
            WHERE id=? AND status='running'
            AND lease=? AND {ACCESS} AND turns+?<=? AND calls+?<=? RETURNING id""",
            (turns, calls, "Waiting for provider" if turns else "Executing tools" if calls else None,
             json.dumps(history) if history is not None else None, answer,
             json.dumps(permissions) if permissions is not None else None, job["id"], job["lease"],
             turns, policy.background_turns, calls, policy.background_calls))
        if not changed:
            raise ExecutionLimit("Task access, lease or execution budget changed")

    async def await_review(self, job, proposal):
        await self.db.execute("""UPDATE jobs SET status='waiting_approval',progress='Awaiting approval',
            active_remaining=max(0,deadline-?),deadline=NULL,waiting_for=?
            WHERE id=? AND status='running' AND lease=?""", (int(time.time()),proposal,job["id"],job["lease"]))

    async def fail_chat(self, job, error):
        await self.db.execute("""UPDATE jobs SET status='failed',progress='Failed',error=?,finished_at=?
            WHERE id=? AND status='running' AND lease=?""", (error,int(time.time()),job["id"],job["lease"]))

    async def retry_chat(self, job, providers, failure):
        if not providers or (failure and failure.kind not in {
            "network", "server", "timeout", "rate_limit", "interrupted", "queue_timeout", "worker_fault",
        }):
            return False
        delays = [max(0, self.state.router.cooldowns.get(provider.name, 0) - time.monotonic()) for provider in providers]
        delay = max(1, math.ceil(min(delays)), math.ceil(failure.retry_after) if failure else 0)
        policy = self.state.execution
        now = int(time.time())
        if delay > 3600:
            return False
        queued = await one(self.db, f"""UPDATE jobs SET status='queued',progress=?,run_at=?,
            active_remaining=max(0,deadline-?),deadline=NULL,retries=retries+1 WHERE id=? AND status='running'
            AND lease=? AND {ACCESS} AND retries<? AND turns<? AND deadline>? RETURNING id""",
            ("Rate limited" if failure and failure.kind == "rate_limit" else "Recovering after provider interruption",
             math.ceil(time.time())+delay,now,job["id"],job["lease"],policy.retries,policy.background_turns,now))
        return bool(queued)

    async def require_lease(self, job):
        live = await one(self.db, f"""SELECT id FROM jobs WHERE id=? AND lease=? AND status='running'
            AND deadline>CAST(strftime('%s','now') AS INTEGER) AND {ACCESS}""", (job["id"],job["lease"]))
        if not live:
            raise ToolFailure("The task stopped or its access changed.")

    async def tool_review(self, job, tool, args, arguments):
        identifier = uuid5(NAMESPACE_URL, json.dumps([job["id"], tool.name, tool.version, arguments])).hex
        existing = await one(self.db, "SELECT status,expires FROM write_proposals WHERE id=?", (identifier,))
        if not existing:
            summary = tool.review(args)
            if not isinstance(summary, str) or not summary.strip() or len(summary) > 3500:
                raise ToolFailure("This operation cannot be reviewed safely.")
            digest = sha256(arguments.encode()).hexdigest() if tool.reusable_review and not job["project_id"] else None
            if digest and await one(self.db,"""SELECT id FROM reusable_tool_reviews
                WHERE owner_id=? AND tool_name=? AND argument_digest=? AND expires>CAST(strftime('%s','now') AS INTEGER)""",
                (job["owner_id"],tool.name,digest)):
                return digest
            await self.db.execute("""INSERT OR IGNORE INTO write_proposals
                (id,request_id,owner_id,project_id,name,content,expires,kind,permission,reusable_digest)
                VALUES(?,?,?,?,?,?,CAST(strftime('%s','now') AS INTEGER)+600,'tool',?,?)""",
                (identifier,job["id"],job["owner_id"],job["project_id"],tool.name,summary,tool.permission,digest))
            raise ApprovalPending(identifier)
        if existing["expires"] <= time.time() or existing["status"] == "declined":
            raise ToolFailure("Tool approval was denied or expired.")
        if existing["status"] == "pending":
            raise ApprovalPending(identifier)

    def journaled(self, job, tool, *, chat=False):
        jid = job["id"]
        async def run(args):
            await self.require_lease(job)
            key = (jid, tool.receipt_name or tool.name, json.dumps(args.model_dump(mode="json"),sort_keys=True))
            reusable = await self.tool_review(job,tool,args,key[-1]) if tool.review else None
            claimed = await one(self.db, f"""INSERT INTO job_tool_calls(job_id,name,arguments)
                SELECT ?,?,? WHERE EXISTS (SELECT 1 FROM jobs WHERE id=? AND lease=? AND status='running'
                AND deadline>CAST(strftime('%s','now') AS INTEGER) AND {ACCESS}
                AND (? IS NULL OR EXISTS (SELECT 1 FROM reusable_tool_reviews WHERE owner_id=? AND tool_name=?
                    AND argument_digest=? AND expires>CAST(strftime('%s','now') AS INTEGER))))
                ON CONFLICT DO NOTHING RETURNING job_id""", (*key,jid,job["lease"],reusable,job["owner_id"],tool.name,reusable))
            await self.require_lease(job)
            if tool.name == "file_write":
                if claimed:
                    await tool.handler(args)
                proposal_id = proposal_key(jid,args)
                proposal = await one(self.db,"SELECT status,expires FROM write_proposals WHERE id=?",(proposal_id,))
                if not proposal:
                    raise RuntimeError("Write proposal outcome unknown")
                if proposal["status"] == "pending" and proposal["expires"] > time.time():
                    raise ApprovalPending(proposal_id)
                if chat and proposal["status"] != "applied":
                    raise ToolFailure("File review: " + ("expired" if proposal["status"] == "pending" else proposal["status"]))
                return "File review: " + ("expired" if proposal["status"] == "pending" else proposal["status"])
            if not claimed:
                saved = await one(self.db, """SELECT result FROM job_tool_calls WHERE job_id=? AND name=?
                                 AND arguments=?""",key)
                if saved and saved["result"] is not None:
                    if not tool.receipt_name:
                        return saved["result"]
                    stored = json.loads(saved["result"])
                    if stored["definition"] != tool.name:
                        raise ToolFailure("Atlas already performed this operation under an earlier grant.")
                    return stored["result"]
                if not saved or tool.name not in {"save_document_section", "export_task_document", "create_chat_file", "file_create"}:
                    raise ToolFailure("The prior tool outcome is unknown. Atlas did not repeat the operation.")
            result = await tool.handler(args)
            await self.require_lease(job)
            await self.db.execute("UPDATE job_tool_calls SET result=? WHERE job_id=? AND name=? AND arguments=?",
                                  (json.dumps({"definition":tool.name,"result":result}) if tool.receipt_name else result,*key))
            return result
        return run

    async def notify(self):
        # Only an explicit request enables a DM. Contents remain behind authenticated job access.
        now = int(time.time())
        job = await one(self.db, """SELECT j.id,j.owner_id,j.status,j.waiting_for,u.discord_id FROM jobs j JOIN users u ON u.id=j.owner_id
            WHERE (j.finished_at IS NOT NULL OR (j.status='waiting_approval' AND j.notified_proposal IS NOT j.waiting_for))
            AND json_extract(j.spec,'$.notify_discord')=1
            AND u.discord_id IS NOT NULL AND notify_attempts<4 AND notify_after>=0 AND notify_after<=?
            ORDER BY finished_at LIMIT 1""",(now,))
        if not job:
            return
        try:
            bot = self.state.discord_bot
            if not bot:
                return
            recipient = await bot.fetch_user(int(job["discord_id"]))
            current = await one(self.db, "SELECT discord_id FROM users WHERE id=?", (job["owner_id"],))
            if self.state.discord_bot is not bot or not current or current["discord_id"] != job["discord_id"]:
                return
            if job["status"] == "waiting_approval":
                await recipient.send(f"Atlas job {job['id']} needs your review of proposal {job['waiting_for']}.")
                await self.db.execute("UPDATE jobs SET notified_proposal=?,notify_after=0,notify_attempts=0 WHERE id=? AND status='waiting_approval'",
                                      (job["waiting_for"],job["id"]))
            else:
                await recipient.send(f"Atlas job {job['id']} is {job['status']}.")
                await self.db.execute("UPDATE jobs SET notify_after=-1 WHERE id=?",(job["id"],))
        except Exception:
            await self.db.execute("UPDATE jobs SET notify_after=?,notify_attempts=notify_attempts+1 WHERE id=?",
                                  (now+60, job["id"]))
            log.warning("Discord notification deferred for job %s", job["id"])
