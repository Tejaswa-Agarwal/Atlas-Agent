"""Administrative revocation and one-time owner-assisted recovery."""
from secrets import token_urlsafe
from time import time
from typing import Literal

from fastapi import APIRouter, HTTPException, Request, Response

from app.api.team import Actor, Approval
from app.core.team import digest, row

routes = APIRouter(prefix="/v1/admin/users", tags=["Account administration"])


async def manageable(db, actor, uid):
    record = await row(db,"SELECT role,suspended_at FROM users WHERE id=?",(uid,))
    if not record:
        raise HTTPException(404,"Account not found")
    role, suspended = record
    # The installation identity is also used for non-browser administration.
    if role=="owner" or (role=="admin" and actor.id!="owner"):
        raise HTTPException(403,"This account is protected")
    return suspended


@routes.post("/{uid}/{action}")
async def manage_user(uid: str, action: Literal["suspend","reactivate","revoke-sessions","revoke-token","recover"],
                      data: Approval, request: Request, response: Response, actor: Actor):
    state = request.app.state
    now = int(time())
    result = {"updated":True}
    stopped = []
    async with state.team.change(actor,"account_"+action,uid,("owner",) if action=="recover" else ("owner","admin")) as db:
        suspended = await manageable(db,actor,uid)
        if action=="suspend":
            await db.execute("UPDATE users SET suspended_at=?,token_hash=NULL,discord_id=NULL WHERE id=?",(suspended or now,uid))
            for table in ("web_sessions","invitations","discord_link_challenges","account_recovery","account_email_challenges","reusable_tool_reviews"):
                key = "owner_id" if table=="reusable_tool_reviews" else "user_id"
                await db.execute(f"DELETE FROM {table} WHERE {key}=?",(uid,))
            await db.execute("UPDATE job_schedules SET enabled=0 WHERE owner_id=?",(uid,))
            await db.execute("""UPDATE jobs SET status='cancelled',progress='Cancelled',finished_at=?,lease=NULL
                WHERE owner_id=? AND status IN ('queued','running','waiting_approval')""",(now,uid))
            await db.execute("UPDATE write_proposals SET status='declined' WHERE owner_id=? AND status='pending'",(uid,))
            async with db.execute("UPDATE chat_runs SET status='cancelled' WHERE author=? AND status='running' RETURNING id",(uid,)) as cursor:
                stopped = [rid async for rid, in cursor]
        elif action=="reactivate":
            await db.execute("UPDATE users SET suspended_at=NULL WHERE id=?",(uid,))
        elif action=="revoke-sessions":
            await db.execute("DELETE FROM web_sessions WHERE user_id=?",(uid,))
        elif action=="revoke-token":
            await db.execute("UPDATE users SET token_hash=NULL WHERE id=?",(uid,))
        else:
            if suspended or not await row(db,"SELECT 1 FROM web_accounts WHERE user_id=?",(uid,)):
                raise HTTPException(409,"Recovery requires an active password account")
            code = token_urlsafe(32)
            expires = now+900
            await db.execute("""INSERT INTO account_recovery(user_id,digest,expires) VALUES(?,?,?)
                ON CONFLICT(user_id) DO UPDATE SET digest=excluded.digest,expires=excluded.expires""",(uid,digest(code),expires))
            result = {"code":code,"expires_at":expires}
    for rid in stopped:
        if task := state.run_tasks.get(rid):
            task.cancel()
    response.headers["Cache-Control"]="no-store"
    return result
