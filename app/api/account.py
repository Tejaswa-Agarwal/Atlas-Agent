"""Cookie-authenticated personal account settings."""
from base64 import b32encode
import os
from secrets import compare_digest, token_hex, token_urlsafe
import time

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from pydantic import Field, SecretStr

from app.api.team import Approval, Input, Name
from app.core import account_factor, account_mail as mail
from app.core.team import digest, row
from app.core.web_identity import COOKIE, cookie_user, limit_login_attempts, require_current_session, session_digest, verifier

routes = APIRouter(prefix="/v1/account", tags=["Account"])
ALL_ROLES = ("owner", "admin", "member", "viewer")


class Profile(Input):
    name: Name
    login: str | None = Field(default=None, pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{2,63}$")
    password: SecretStr = Field(default=SecretStr(""), max_length=256)


class Password(Input):
    current: SecretStr = Field(max_length=256)
    password: SecretStr = Field(min_length=12,max_length=256)


async def verify_password(state, uid, password):
    saved = await row(state.db,"SELECT salt,verifier FROM web_accounts WHERE user_id=?",(uid,))
    calculated = await verifier(state,password,saved[0] if saved else bytes(16))
    if not saved or not compare_digest(calculated,saved[1]):
        raise HTTPException(403,"Current password is incorrect")
    return saved


async def keep_password(db, uid, saved):
    if saved != await row(db,"SELECT salt,verifier FROM web_accounts WHERE user_id=?",(uid,)):
        raise HTTPException(409,"The account password changed. Sign in again.")


@routes.get("")
async def profile(request: Request, response: Response):
    user = await cookie_user(request)
    name, login, has_avatar = await row(request.app.state.db, """SELECT u.name,a.login,
        EXISTS(SELECT 1 FROM account_avatars image WHERE image.user_id=u.id) FROM users u
        LEFT JOIN web_accounts a ON u.id=a.user_id WHERE u.id=?""",(user.id,))
    response.headers["Cache-Control"]="no-store"
    return {"name":name,"login":login,"role":user.role,"has_avatar":bool(has_avatar)}


class EmailChange(Input):
    email: str = Field(max_length=254)
    password: SecretStr = Field(max_length=256)


@routes.get("/email")
async def email_status(request: Request, response: Response):
    user = await cookie_user(request)
    state = request.app.state
    current = await row(state.db,"SELECT email FROM account_emails WHERE user_id=?",(user.id,))
    pending = await row(state.db,"SELECT address FROM account_email_challenges WHERE user_id=? AND expires>?",
                        (user.id,int(time.time())))
    account = await row(state.db,"SELECT 1 FROM web_accounts WHERE user_id=?",(user.id,))
    response.headers["Cache-Control"]="no-store"
    return {"email":current[0] if current else None,"pending":pending[0] if pending else None,
            "available":bool(account and await mail.settings(state))}


@routes.put("/email")
async def change_email(data: EmailChange, request: Request):
    user = await cookie_user(request)
    state = request.app.state
    limit_login_attempts(request,purpose="settings")
    try:
        address=mail.normalize_address(data.email)
    except ValueError as error:
        raise HTTPException(422,str(error)) from None
    relay=await mail.settings(state)
    if not relay:
        raise HTTPException(409,"The installation has no configured account mail relay.")
    saved=await verify_password(state,user.id,data.password.get_secret_value())
    code=token_urlsafe(32)
    hashed=digest(code)
    async with state.team.change(user,"account_email_requested",user.id,ALL_ROLES) as db:
        await require_current_session(db,request,user.id)
        await keep_password(db,user.id,saved)
        await db.execute("""INSERT INTO account_email_challenges VALUES(?,?,?,?)
            ON CONFLICT(user_id) DO UPDATE SET address=excluded.address,digest=excluded.digest,expires=excluded.expires""",
            (user.id,address,hashed,int(time.time())+1800))
    try:
        await mail.deliver(state,relay,address,"Verify your Atlas email address",
                           "Confirm this address within 30 minutes.\n"+mail.link(relay[5],"verify",code))
    except mail.DeliveryError as error:
        await state.db.execute("DELETE FROM account_email_challenges WHERE user_id=? AND digest=?",(user.id,hashed))
        raise HTTPException(502,str(error)) from None
    return {"accepted":True}



@routes.put("")
async def change_profile(data: Profile, request: Request):
    user = await cookie_user(request)
    state = request.app.state
    if data.login is not None:
        limit_login_attempts(request,purpose="settings")
    saved = await verify_password(state,user.id,data.password.get_secret_value()) if data.login is not None else None
    async with state.team.change(user,"account_profile",user.id,ALL_ROLES) as db:
        await require_current_session(db,request,user.id)
        if data.login is not None:
            await keep_password(db,user.id,saved)
            await db.execute("UPDATE web_accounts SET login=? WHERE user_id=?",(data.login,user.id))
        await db.execute("UPDATE users SET name=? WHERE id=?",(data.name,user.id))
    return {"updated":True}


@routes.put("/password")
async def change_password(data: Password, request: Request, response: Response, background: BackgroundTasks):
    user = await cookie_user(request)
    state = request.app.state
    limit_login_attempts(request,purpose="settings")
    saved = await verify_password(state,user.id,data.current.get_secret_value())
    salt = os.urandom(16)
    replacement = await verifier(state,data.password.get_secret_value(),salt)
    async with state.team.change(user,"account_password",user.id,ALL_ROLES) as db:
        await require_current_session(db,request,user.id)
        await keep_password(db,user.id,saved)
        await db.execute("UPDATE web_accounts SET salt=?,verifier=? WHERE user_id=?",(salt,replacement,user.id))
        await db.execute("DELETE FROM web_sessions WHERE user_id=?",(user.id,))
        await db.execute("DELETE FROM account_recovery WHERE user_id=?",(user.id,))
        await db.execute("DELETE FROM account_email_challenges WHERE user_id=?",(user.id,))
        await db.execute("DELETE FROM account_totp WHERE user_id=? AND enabled=0",(user.id,))
    response.delete_cookie(COOKIE,path="/")
    response.headers["Cache-Control"]="no-store"
    background.add_task(mail.password_notice,state,user.id)
    return {"signed_out":True}


@routes.get("/sessions")
async def sessions(request: Request, response: Response):
    user = await cookie_user(request)
    response.headers["Cache-Control"]="no-store"
    current = session_digest(request)
    async with request.app.state.db.execute("""SELECT public_id,device,issued_at,expires,digest=? FROM web_sessions
        WHERE user_id=? AND expires>? ORDER BY (digest=?) DESC,issued_at DESC LIMIT 100""",
        (current,user.id,int(time.time()),current)) as cursor:
        return [{"id":sid,"device":device,"issued_at":issued,"expires":expires,"current":bool(is_current)}
                async for sid,device,issued,expires,is_current in cursor]


@routes.delete("/sessions")
@routes.delete("/sessions/{session_id}")
async def revoke_sessions(data: Approval, request: Request, response: Response, session_id: str | None = None):
    user = await cookie_user(request)
    async with request.app.state.team.change(user,"account_revoke_sessions",user.id,ALL_ROLES) as db:
        await require_current_session(db,request,user.id)
        if session_id is None:
            await db.execute("DELETE FROM web_sessions WHERE user_id=?",(user.id,))
        else:
            cursor = await db.execute("DELETE FROM web_sessions WHERE public_id=? AND user_id=?",(session_id,user.id))
            if cursor.rowcount != 1:
                raise HTTPException(404,"Session not found")
        signed_out = not await row(db,"SELECT 1 FROM web_sessions WHERE digest=? AND user_id=?",(session_digest(request),user.id))
    if signed_out:
        response.delete_cookie(COOKIE,path="/")
    return {"signed_out":signed_out}


class FactorPassword(Input):
    password: SecretStr = Field(max_length=256)


class FactorProof(FactorPassword):
    code: SecretStr = Field(min_length=6,max_length=32)


@routes.get("/factor")
async def factor_status(request: Request, response: Response):
    user=await cookie_user(request)
    db=request.app.state.db
    enabled=await row(db,"SELECT 1 FROM account_totp WHERE user_id=? AND enabled=1",(user.id,))
    account=await row(db,"SELECT 1 FROM web_accounts WHERE user_id=?",(user.id,))
    response.headers["Cache-Control"]="no-store"
    return {"enabled":bool(enabled),"available":bool(account)}


@routes.post("/factor/setup")
async def start_factor(data: FactorPassword, request: Request, response: Response):
    user=await cookie_user(request)
    state=request.app.state
    limit_login_attempts(request,purpose="settings")
    saved=await verify_password(state,user.id,data.password.get_secret_value())
    secret=os.urandom(20)
    async with state.team.change(user,"account_totp_setup",user.id,ALL_ROLES) as db:
        await require_current_session(db,request,user.id)
        await keep_password(db,user.id,saved)
        if await row(db,"SELECT 1 FROM account_totp WHERE user_id=? AND enabled=1",(user.id,)):
            raise HTTPException(409,"Two-factor authentication is already enabled")
        await db.execute("""INSERT INTO account_totp(user_id,encrypted_secret,enabled,expires) VALUES(?,?,0,?)
            ON CONFLICT(user_id) DO UPDATE SET encrypted_secret=excluded.encrypted_secret,expires=excluded.expires""",
            (user.id,state.vault.encrypt(secret),int(time.time())+600))
    response.headers["Cache-Control"]="no-store"
    return {"secret":b32encode(secret).decode("ascii")}


@routes.post("/factor/enable")
async def enable_factor(data: FactorProof, request: Request, response: Response):
    user=await cookie_user(request)
    state=request.app.state
    limit_login_attempts(request,purpose="settings")
    saved=await verify_password(state,user.id,data.password.get_secret_value())
    codes=[token_hex(9) for _ in range(8)]
    async with state.team.change(user,"account_totp_enabled",user.id,ALL_ROLES) as db:
        await require_current_session(db,request,user.id)
        await keep_password(db,user.id,saved)
        pending=await row(db,"SELECT encrypted_secret FROM account_totp WHERE user_id=? AND enabled=0 AND expires>?",
                          (user.id,int(time.time())))
        if not pending:
            raise HTTPException(409,"Start two-factor setup again")
        step=account_factor.matching_step(state.vault.decrypt(pending[0]),data.code.get_secret_value().strip())
        if step is None:
            raise HTTPException(403,"Two-factor code invalid")
        await db.execute("UPDATE account_totp SET enabled=1,expires=NULL,last_step=? WHERE user_id=?",(step,user.id))
        await db.executemany("INSERT INTO account_recovery_codes VALUES(?,?)",
                             [(user.id,digest("atlas/recovery-code/"+code)) for code in codes])
        await db.execute("UPDATE users SET token_hash=NULL WHERE id=?",(user.id,))
        await db.execute("DELETE FROM web_sessions WHERE user_id=? AND digest!=?",(user.id,session_digest(request)))
    response.headers["Cache-Control"]="no-store"
    return {"recovery_codes":codes}


@routes.delete("/factor")
async def disable_factor(data: FactorProof, request: Request):
    user=await cookie_user(request)
    state=request.app.state
    limit_login_attempts(request,purpose="settings")
    saved=await verify_password(state,user.id,data.password.get_secret_value())
    async with state.team.change(user,"account_totp_disabled",user.id,ALL_ROLES) as db:
        await require_current_session(db,request,user.id)
        await keep_password(db,user.id,saved)
        await account_factor.require(db,state.vault,user.id,data.code.get_secret_value().strip(),enrolled=True)
        await db.execute("DELETE FROM account_totp WHERE user_id=?",(user.id,))
        await db.execute("DELETE FROM account_recovery_codes WHERE user_id=?",(user.id,))
        await db.execute("DELETE FROM web_sessions WHERE user_id=? AND digest!=?",(user.id,session_digest(request)))
    return {"disabled":True}


class Transfer(Approval):
    password: SecretStr = Field(min_length=1, max_length=512)
    code: SecretStr = Field(default=SecretStr(""), max_length=32)


class Offer(Transfer):
    login: str = Field(min_length=3, max_length=64)


async def active_offer(db):
    return await row(db, """SELECT u.id,t.recipient,a.login,t.expires FROM ownership_offer t
        JOIN web_sessions s ON s.digest=t.session_digest
        JOIN users u ON u.id=s.user_id AND u.role='owner'
        JOIN web_accounts a ON a.user_id=t.recipient
        JOIN users r ON r.id=t.recipient AND r.suspended_at IS NULL
        WHERE min(t.expires,s.expires)>?""",(int(time.time()),))


@routes.get("/ownership")
async def ownership(request: Request, response: Response):
    user = await cookie_user(request)
    response.headers["Cache-Control"]="no-store"
    offer = await active_offer(request.app.state.db)
    if not offer or user.id not in offer[:2]:
        return {"pending":False}
    return {"pending":True,"login":offer[2],"expires":offer[3]}


@routes.post("/ownership")
async def offer_ownership(data: Offer, request: Request):
    user = await cookie_user(request)
    user.require("owner")
    state = request.app.state
    limit_login_attempts(request,purpose="ownership")
    password = data.password.get_secret_value()
    saved = None
    if await row(state.db,"SELECT 1 FROM web_accounts WHERE user_id=?",(user.id,)):
        saved = await verify_password(state,user.id,password)
    elif not compare_digest(password.encode(),state.settings.token.get_secret_value().encode()):
        raise HTTPException(403,"Invalid deployment token")
    lookup = """SELECT u.id FROM web_accounts a JOIN users u ON u.id=a.user_id
        WHERE a.login=? AND u.suspended_at IS NULL AND u.role!='owner'"""
    target = await row(state.db,lookup,(data.login,))
    if not target:
        raise HTTPException(409,"Choose an active password account by username.")
    async with state.team.change(user,"ownership_offer",target[0],("owner",)) as db:
        await require_current_session(db,request,user.id)
        if saved:
            await keep_password(db,user.id,saved)
        elif not await row(db,"SELECT 1 FROM installation WHERE state='legacy' AND token_retired=0"):
            raise HTTPException(403,"Password account required")
        await account_factor.require(db,state.vault,user.id,data.code.get_secret_value().strip())
        if target != await row(db,lookup,(data.login,)) or await active_offer(db):
            raise HTTPException(409,"Check the recipient username and any pending transfer.")
        await db.execute("INSERT OR REPLACE INTO ownership_offer VALUES(1,?,?,?)",
                         (session_digest(request),target[0],int(time.time())+900))
    return {"pending":True}


@routes.delete("/ownership")
async def cancel_ownership(data: Approval, request: Request):
    user = await cookie_user(request)
    async with request.app.state.team.change(user,"ownership_cancel",user.id,ALL_ROLES) as db:
        await require_current_session(db,request,user.id)
        offer = await active_offer(db)
        if not offer or user.id not in offer[:2]:
            raise HTTPException(404,"No active ownership offer")
        await db.execute("DELETE FROM ownership_offer")
    return {"pending":False}


@routes.post("/ownership/accept")
async def accept_ownership(data: Transfer, request: Request, response: Response):
    user = await cookie_user(request)
    state = request.app.state
    limit_login_attempts(request,purpose="ownership")
    saved = await verify_password(state,user.id,data.password.get_secret_value())
    async with state.team.change(user,"ownership_accepted",user.id,("admin","member","viewer")) as db:
        await require_current_session(db,request,user.id)
        await keep_password(db,user.id,saved)
        offer = await active_offer(db)
        if not offer or offer[1]!=user.id:
            raise HTTPException(404,"No active ownership offer")
        await account_factor.require(db,state.vault,user.id,data.code.get_secret_value().strip())
        await db.execute("DELETE FROM ownership_offer")
        # Jobs admitted before promotion must never inherit the new authority.
        if await row(db,"""SELECT 1 FROM jobs WHERE owner_id=? AND status IN ('queued','running','waiting_approval')
                UNION ALL SELECT 1 FROM chat_runs WHERE author=? AND status='running' LIMIT 1""",(user.id,user.id)):
            raise HTTPException(409,"Finish or cancel active chats and jobs before accepting ownership.")
        await db.execute("UPDATE job_schedules SET enabled=0 WHERE owner_id=?",(user.id,))
        await db.execute("DELETE FROM reusable_tool_reviews WHERE owner_id IN (?,?)",offer[:2])
        for table in ("web_sessions","account_recovery","account_email_challenges","invitations",
                      "discord_link_challenges"):
            await db.execute(f"DELETE FROM {table} WHERE user_id IN (?,?)",offer[:2])
        await db.execute("UPDATE installation SET token_retired=1,state='claimed'")
        await db.execute("UPDATE users SET role='member',token_hash=NULL,discord_id=NULL WHERE id=?",(offer[0],))
        await db.execute("UPDATE users SET role='owner',token_hash=NULL,discord_id=NULL WHERE id=?",(user.id,))
    response.delete_cookie(COOKIE,path="/")
    return {"signed_out":True}
