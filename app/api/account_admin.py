"""Administrative revocation and one-time owner-assisted recovery."""
from secrets import token_urlsafe
from time import time
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response

from app.api.team import Actor, Approval
from app.core.team import digest, row
from app.core.account_data import delete_private, erase_pending, retire_access, stop_runs

routes = APIRouter(prefix="/v1/admin/users", tags=["Account administration"])


async def manageable(db, actor, uid):
    record = await row(db,"SELECT role,suspended_at FROM users WHERE id=? AND NOT EXISTS(SELECT 1 FROM account_deletions WHERE user_id=users.id)",(uid,))
    if not record:
        raise HTTPException(404,"Account not found")
    role, suspended = record
    # The installation identity is also used for non-browser administration.
    if role=="owner" or (role=="admin" and actor.role!="owner"):
        raise HTTPException(403,"This account is protected")
    return suspended


@routes.post("/{uid}/{action}")
async def manage_user(uid: str, action: Literal["suspend","reactivate","revoke-sessions","revoke-token","recover","delete"],
                      data: Approval, request: Request, response: Response, actor: Actor, background: BackgroundTasks):
    state = request.app.state
    now = int(time())
    result = {"updated":True}
    stopped = []
    async with state.team.change(actor,"account_"+action,uid,("owner",) if action=="recover" else ("owner","admin")) as db:
        suspended = await manageable(db,actor,uid)
        if action=="suspend":
            stopped=await retire_access(db,uid,now)
        elif action=="delete":
            stopped=await delete_private(db,uid)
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
    stop_runs(state,stopped)
    if action=="delete":
        background.add_task(erase_pending,state)
    response.headers["Cache-Control"]="no-store"
    return result
