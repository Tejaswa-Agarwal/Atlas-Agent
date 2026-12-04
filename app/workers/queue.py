"""Single-controller durable queue; every state transition is a conditional SQL write."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
import json
import logging
import time
from uuid import uuid4

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import HTTPException

from app.core import agents, cognition
from app.core.execution_limits import current_limits
from app.core.agent_settings import identity_reply, resolve
from app.memory import automatic, context
from app.core.tool_policy import current_grants
from app.core.executor import ExecutionLimit, execute
from app.providers.base import ProviderError
from app.providers.router import Unavailable
from app.tools.registry import ApprovalPending
from app.tools.scoped import bind, proposal_key

log = logging.getLogger("uvicorn.error.atlas.jobs")
ACCESS = """EXISTS (SELECT 1 FROM users u WHERE u.id=owner_id AND u.role!='viewer'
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
        scheduler = AsyncIOScheduler(timezone="UTC")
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
        now = int(time.time())
        await self.db.execute("""UPDATE job_schedules SET enabled=0 WHERE enabled=1 AND
            (EXISTS(SELECT 1 FROM users WHERE id=owner_id AND role='viewer') OR
            (project_id IS NOT NULL AND NOT EXISTS(SELECT 1 FROM project_members m WHERE
            m.user_id=owner_id AND m.project_id=job_schedules.project_id)))""")
        await self.db.execute("""UPDATE jobs SET status='queued', progress='Resuming after review'
            WHERE status='waiting_approval' AND EXISTS(SELECT 1 FROM write_proposals p WHERE
            p.id=waiting_for AND (p.status!='pending' OR p.expires<=?))""",(now,))
        await self.db.execute("""UPDATE job_schedules SET next_run=next_run+
            ((?-next_run)/interval_seconds+1)*interval_seconds WHERE enabled=1 AND next_run<=? AND (agent_id IS NULL OR EXISTS(
            SELECT 1 FROM agents WHERE id=agent_id AND paused=0 AND archived=0 AND deleted=0))""", (now,now))
        await self.db.execute("""UPDATE jobs SET status='failed',error='Job deadline or retry limit reached',
            progress='Failed',finished_at=? WHERE status IN ('queued','running','waiting_approval') AND
            (deadline<=? OR (kind='text_stats' AND lease_until<=? AND attempts>=3))""", (now,now,now))
        await self.db.execute(f"""UPDATE jobs SET status='failed',error='Access revoked',progress='Failed',
            finished_at=? WHERE status IN ('queued','running','waiting_approval') AND NOT {ACCESS}""", (now,))
        if self.task is None or self.task.done():
            job = await self.claim("agent")
            if job:
                self.active_id = job["id"]
                self.task = asyncio.create_task(self.agent(job))
        bot = getattr(self.state, "discord_bot", None)
        if bot and bot.is_ready() and (self.delivery is None or self.delivery.done()):
            self.delivery = asyncio.create_task(self.notify())

    async def claim(self, kind):
        now = int(time.time())
        return await one(self.db, f"""UPDATE jobs SET status='running',attempts=attempts+1,
            progress='Starting',deadline=coalesce(deadline,?),lease=?,lease_until=?
            WHERE id=(SELECT id FROM jobs WHERE kind=? AND run_at<=? AND
            (deadline IS NULL OR deadline>?) AND {ACCESS} AND (status='queued' OR
            (kind='text_stats' AND status='running' AND lease_until<=? AND attempts<3))
            AND (kind!='agent' OR NOT EXISTS (SELECT 1 FROM cognitive_goals WHERE lease IS NOT NULL))
            AND (agent_id IS NULL OR (
                NOT EXISTS (SELECT 1 FROM chat_runs WHERE status='running')
                AND EXISTS (SELECT 1 FROM agents a WHERE a.id=jobs.agent_id AND a.paused=0
                            AND a.archived=0 AND a.deleted=0)
            )) ORDER BY agent_id IS NOT NULL,run_at,rowid LIMIT 1) RETURNING *""",
            (now+self.state.settings.job_timeout,uuid4().hex,now+30,kind,now,now,now))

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
        cfg = self.state.settings
        try:
            user = await self.state.team.access(job["owner_id"],job["project_id"])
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
            permissions = cfg.tool_permissions if spec["use_tools"] else frozenset()
            tools = bind(self.state, user, job["project_id"], jid, [], durable=True) if permissions else {}
            tools = {name: replace(tool, handler=self.journaled(jid, tool)) for name,tool in tools.items()}

            async def progress(turns, calls):
                changed = await one(self.db, f"""UPDATE jobs SET turns=turns+?,calls=calls+?,
                    progress=? WHERE id=? AND status='running' AND {ACCESS} AND
                    turns+?<=? AND calls+?<=? RETURNING id""",
                    (turns,calls,"Calling provider" if turns else "Executing tools",jid,
                     turns,cfg.job_turns,calls,cfg.job_calls))
                if not changed:
                    raise ExecutionLimit

            async def checkpoint(history):
                updated = await one(self.db, """UPDATE jobs SET checkpoint=? WHERE id=? AND
                    status='running' AND lease=? RETURNING id""",(json.dumps(history),jid,job["lease"]))
                if not updated:
                    raise ExecutionLimit

            saved_history = json.loads(job["checkpoint"]) if job["checkpoint"] else None
            messages = []
            if saved_history is None:
                values = (await resolve(self.db, user.id, job["project_id"]))["effective"]
                introduction = identity_reply(spec["prompt"], values)
                if introduction is not None:
                    await self.finish(job, json.dumps({"provider": "atlas", "model": "identity", "reply": introduction}))
                    return
                budget = context.route_budget(provider.config for provider in self.state.router.providers)
                document_access = spec["use_tools"] and "files.read" in await current_grants(
                    self.state, user, job["project_id"])
                messages = await context.build(self.db, user.id, job["project_id"], values, spec["prompt"],
                                               model_limit=budget, document_access=document_access)
            remaining = job["deadline"] - time.time()
            if remaining <= 0:
                raise TimeoutError
            provider, result = await execute(self.state.router, tuple(messages),
                jid, permissions, tools, max_turns=cfg.job_turns, max_calls=cfg.job_calls,
                used_turns=job["turns"], used_calls=job["calls"],
                timeout=remaining, progress=progress, checkpoint=checkpoint,
                current_grants=lambda: current_grants(self.state, user, job["project_id"]),
                current_limits=lambda: current_limits(self.db, user.id, job["project_id"], (cfg.job_turns, cfg.job_calls)),
                saved_history=saved_history)
            await self.finish(job, json.dumps({"provider":provider.name,"model":provider.model,"reply":result}))
        except ApprovalPending as wait:
            await self.db.execute("""UPDATE jobs SET status='waiting_approval',progress='Awaiting file review',
                waiting_for=? WHERE id=? AND status='running' AND lease=?""",(wait.proposal_id,jid,job["lease"]))
        except (Unavailable, ProviderError, ExecutionLimit, TimeoutError, HTTPException) as exc:
            await self.finish(job, error=type(exc).__name__)
        except Exception:
            log.exception("Job %s failed", jid)
            await self.finish(job, error="Internal job error")

    def journaled(self, jid, tool):
        async def run(args):
            key = (jid, tool.name, json.dumps(args.model_dump(mode="json"),sort_keys=True))
            claimed = await one(self.db, f"""INSERT INTO job_tool_calls(job_id,name,arguments)
                SELECT ?,?,? WHERE EXISTS (SELECT 1 FROM jobs WHERE id=? AND status='running' AND {ACCESS})
                ON CONFLICT DO NOTHING RETURNING job_id""", (*key,jid))
            if tool.name == "file_write":
                if claimed:
                    await tool.handler(args)
                proposal_id = proposal_key(jid,args)
                proposal = await one(self.db,"SELECT status,expires FROM write_proposals WHERE id=?",(proposal_id,))
                if not proposal:
                    raise RuntimeError("Write proposal outcome unknown")
                if proposal["status"] == "pending" and proposal["expires"] > time.time():
                    raise ApprovalPending(proposal_id)
                return "File review: " + ("expired" if proposal["status"] == "pending" else proposal["status"])
            if not claimed:
                saved = await one(self.db, """SELECT result FROM job_tool_calls WHERE job_id=? AND name=?
                                 AND arguments=?""",key)
                if not saved or saved["result"] is None:
                    raise RuntimeError("Tool outcome unknown")
                return saved["result"]
            result = await tool.handler(args)
            await self.db.execute("UPDATE job_tool_calls SET result=? WHERE job_id=? AND name=? AND arguments=?",
                                  (result,*key))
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
                await recipient.send(f"Atlas job {job['id']} needs your review of file proposal {job['waiting_for']}.")
                await self.db.execute("UPDATE jobs SET notified_proposal=?,notify_after=0,notify_attempts=0 WHERE id=? AND status='waiting_approval'",
                                      (job["waiting_for"],job["id"]))
            else:
                await recipient.send(f"Atlas job {job['id']} is {job['status']}.")
                await self.db.execute("UPDATE jobs SET notify_after=-1 WHERE id=?",(job["id"],))
        except Exception:
            await self.db.execute("UPDATE jobs SET notify_after=?,notify_attempts=notify_attempts+1 WHERE id=?",
                                  (now+60, job["id"]))
            log.warning("Discord notification deferred for job %s", job["id"])
