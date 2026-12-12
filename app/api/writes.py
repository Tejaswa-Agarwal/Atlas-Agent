import asyncio
from uuid import uuid4

import aiosqlite
from fastapi import APIRouter, HTTPException, Query, Request

from app.api.team import Actor, Approval
from app.core import agents
from app.core.execution_limits import current_limits
from app.core.tool_policy import tool_policy
from app.tools import custom_http, local_execution, mcp
from app.tools.workspace import directory, publish

routes = APIRouter(prefix="/v1/write-proposals", tags=["File approvals"])
VISIBLE = """owner_id=? AND (project_id IS NULL OR EXISTS
    (SELECT 1 FROM project_members WHERE user_id=owner_id AND project_id=write_proposals.project_id))"""
INTERACTIVE = """EXISTS(SELECT 1 FROM chat_events WHERE run_id=write_proposals.request_id
    AND kind='approval_wait' AND value=write_proposals.id)"""
ACTIVE = """EXISTS(SELECT 1 FROM chat_runs WHERE id=write_proposals.request_id AND status='running')"""


class Decision(Approval):
    approve: bool
    remember: bool = False


@routes.get("")
async def pending(request: Request, actor: Actor, request_id: str | None = Query(None, max_length=64)):
    async with request.app.state.db.execute(f"""
        SELECT id,request_id,project_id,name,expires,kind FROM write_proposals
        WHERE {VISIBLE} AND (? IS NULL OR request_id=?) AND status='pending'
        AND (NOT {INTERACTIVE} OR {ACTIVE}) AND expires>CAST(strftime('%s','now') AS INTEGER)
        ORDER BY rowid DESC LIMIT 50
    """, (actor.id, request_id, request_id)) as cursor:
        keys = [c[0] for c in cursor.description]
        return [dict(zip(keys, row)) for row in await cursor.fetchall()]


@routes.get("/reusable")
async def reusable_reviews(request: Request, actor: Actor):
    async with request.app.state.db.execute("""SELECT id,owner_id,label,expires FROM reusable_tool_reviews
        WHERE (?='owner' OR owner_id=?) AND expires>CAST(strftime('%s','now') AS INTEGER)
        ORDER BY expires DESC LIMIT 100""",(actor.role,actor.id)) as cursor:
        return [dict(zip(("id","user","label","expires"),item)) for item in await cursor.fetchall()]


@routes.delete("/reusable/{review_id}")
async def revoke_reusable(review_id: str, data: Approval, request: Request, actor: Actor):
    async with request.app.state.team.change(actor,"revoke_tool_review",review_id,("owner","admin","member")) as db:
        deleted = await db.execute("DELETE FROM reusable_tool_reviews WHERE id=? AND (?='owner' OR owner_id=?)",
                                   (review_id,actor.role,actor.id))
        if not deleted.rowcount:
            raise HTTPException(404,"Reusable approval not found.")
    return {"revoked":True}


@routes.get("/{proposal_id}")
async def review(proposal_id: str, request: Request, actor: Actor):
    async with request.app.state.db.execute(f"""
        SELECT id,name,content,original_content,project_id,status,expires,kind,reusable_digest IS NOT NULL AS reusable FROM write_proposals WHERE id=? AND {VISIBLE}
    """, (proposal_id,actor.id)) as cursor:
        item = await cursor.fetchone()
        if not item:
            raise HTTPException(404, "Proposal not found")
        return dict(zip([c[0] for c in cursor.description], item))


@routes.post("/{proposal_id}/decision")
async def decide(proposal_id: str, decision: Decision, request: Request, actor: Actor):
    config = request.app.state.settings
    async with aiosqlite.connect(config.database) as db:
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(f"""
            SELECT name,content,original_content,project_id,status,expires<=CAST(strftime('%s','now') AS INTEGER),
                   (SELECT role FROM users WHERE id=owner_id), {INTERACTIVE}, {ACTIVE}, kind, permission, reusable_digest
            FROM write_proposals WHERE id=? AND {VISIBLE}
        """, (proposal_id, actor.id)) as cursor:
            item = await cursor.fetchone()
        if not item:
            raise HTTPException(404, "Proposal not found")
        name, content, original, pid, status, expired, role, interactive, active_run, kind, permission, digest = item
        if decision.remember and (not decision.approve or kind != "tool" or permission != mcp.PROTECTED or not digest or pid):
            raise HTTPException(422,"This operation does not support reusable approval.")
        target = "applied" if decision.approve else "declined"
        if status == target:
            return {"status": status}
        if status != "pending" or expired:
            raise HTTPException(409, "Proposal expired or already decided")
        if interactive and not active_run:
            raise HTTPException(409, "The conversation run is no longer active")
        if decision.approve:
            async with db.execute("""SELECT j.turns,j.calls,
                j.status IN ('running','waiting_approval','queued') AND j.paused=0 AND
                (j.deadline>CAST(strftime('%s','now') AS INTEGER) OR j.active_remaining>0),
                c.agent_id,json_extract(j.spec,'$.skill_id')
                FROM jobs j JOIN write_proposals p ON p.request_id=j.id
                LEFT JOIN chat_runs r ON r.id=j.chat_run LEFT JOIN conversations c ON c.id=r.conversation_id
                WHERE p.id=?""", (proposal_id,)) as cursor:
                job_budget = await cursor.fetchone()
            if job_budget:
                turns, calls, active, agent_id, skill_id = job_budget
                if not active:
                    raise HTTPException(409, "The background job is no longer active")
                ceiling = request.app.state.execution.background
                if agent_id:
                    agent = await agents.lookup(db,agent_id,actor.id,available=True)
                    ceiling = (min(ceiling[0],agent["turns"]),min(ceiling[1],agent["calls"]))
                turn_limit, call_limit = await current_limits(db, actor.id, pid, ceiling)
                if turns >= turn_limit or calls > call_limit:
                    raise HTTPException(409, "The background job reached its execution limit")
            if kind == "tool":
                if not job_budget or (await tool_policy(db, config, role, actor.id, pid)).get(permission, ["unknown"]):
                    raise HTTPException(403, "Tool permission changed")
                if permission == custom_http.PERMISSION and not await custom_http.approval_active(db, config, actor.id, pid, name, agent_id=agent_id):
                    raise HTTPException(403, "HTTP tool grant or definition changed")
                if permission == mcp.PROTECTED and not await mcp.approval_active(db, config, actor.id, pid, name, agent_id=agent_id, reusable=decision.remember):
                    raise HTTPException(403, "MCP tool grant or definition changed")
                if permission == local_execution.PERMISSION and (pid or
                        not await local_execution.approval_active(db,request.app.state,actor,name,skill_id,agent_id=agent_id)):
                    raise HTTPException(403,"Source sandbox access changed")
                if decision.remember:
                    await db.execute("DELETE FROM reusable_tool_reviews WHERE expires<=CAST(strftime('%s','now') AS INTEGER)")
                    async with db.execute("SELECT count(*) FROM reusable_tool_reviews WHERE owner_id=?",(actor.id,)) as cursor:
                        count, = await cursor.fetchone()
                    if count >= 20:
                        raise HTTPException(409,"Revoke a saved approval before adding another.")
                    await db.execute("""INSERT INTO reusable_tool_reviews(id,owner_id,tool_name,argument_digest,label,expires)
                        VALUES(?,?,?,?,?,CAST(strftime('%s','now') AS INTEGER)+86400)
                        ON CONFLICT(owner_id,tool_name,argument_digest) DO UPDATE SET expires=excluded.expires""",
                        (uuid4().hex,actor.id,name,digest,content.splitlines()[0][:120]))
                await db.execute("UPDATE write_proposals SET status=? WHERE id=?", (target,proposal_id))
                await db.commit()
                return {"status": target}
            if (await tool_policy(db, config, role, actor.id, pid))["files.propose"]:
                raise HTTPException(403, "File creation denied")

            def write():
                with directory(config.database, actor.id, pid) as fd:
                    publish(fd, proposal_id, name, content, original)
            # Keep the transaction until the bounded filesystem operation has finished.
            job = asyncio.create_task(asyncio.to_thread(write))
            try:
                await asyncio.shield(job)
            except asyncio.CancelledError:
                await job
                raise
            except (OSError, ValueError):
                raise HTTPException(409, "File is unavailable, conflicts with the proposal, or changed since review") from None
        await db.execute("UPDATE write_proposals SET status=? WHERE id=?", (target,proposal_id))
        await db.commit()
        return {"status": target}
