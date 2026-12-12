import os
from secrets import compare_digest, token_urlsafe
import sqlite3
import time
from uuid import uuid4

import aiosqlite
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from pydantic import Field, SecretStr

from app.api.registration import available as registration_available
from app.api.team import Actor, Input, Registration
from app.core import account_mail as mail
from app.core.team import User, digest, principal, row
from app.core.web_identity import COOKIE, cookie_user, csrf_value, issue, limit_login_attempts, origin_check, verifier

routes=APIRouter(prefix="/v1/browser",tags=["Browser access"])


class Account(Input):
    login: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{2,63}$")
    password: SecretStr = Field(min_length=12,max_length=256)
    code: SecretStr = Field(min_length=20,max_length=256)


class Login(Input):
    login: str = Field(default="",max_length=64)
    password: SecretStr = Field(default=SecretStr(""),max_length=256)
    token: SecretStr = Field(default=SecretStr(""),max_length=512)
    remember: bool = False
    factor: SecretStr = Field(default=SecretStr(""),max_length=32)


@routes.get("/state")
async def state(request:Request,response:Response):
    response.headers["Cache-Control"]="no-store"
    mode, = await row(request.app.state.db,"SELECT state FROM installation")
    try:
        user=await cookie_user(request)
    except HTTPException:
        result={"setup":mode=="unclaimed","user":None}
        if mode!="unclaimed" and await registration_available(request.app.state.db):
            result["registration"]=True
        return result
    return {"setup":False,"user":{"id":user.id,"role":user.role},"csrf":csrf_value(request.cookies[COOKIE]),
            "version":request.app.version}


@routes.post("/login")
async def login(data:Login,request:Request,response:Response):
    origin_check(request)
    limit_login_attempts(request)
    state=request.app.state
    token=data.token.get_secret_value()
    password_proof = bearer_proof = None
    if token:
        if compare_digest(token.encode(),state.settings.token.get_secret_value().encode()):
            user=User("owner","owner")
        else:
            bearer_proof = digest(token)
            user=await principal(state.db,"token",bearer_proof)
    else:
        saved=await row(state.db,"""SELECT u.id,u.role,a.salt,a.verifier FROM web_accounts a JOIN users u
            ON u.id=a.user_id WHERE a.login=? AND u.suspended_at IS NULL""",(data.login,))
        calculated=await verifier(state,data.password.get_secret_value(),saved[2] if saved else bytes(16))
        if not saved or not compare_digest(calculated,saved[3]):
            raise HTTPException(401,"Invalid login")
        user=User(*saved[:2])
        password_proof = (data.login,*saved[2:])
    return await issue(request,response,user,remember=data.remember,deployment=bool(token and not bearer_proof),password_proof=password_proof,bearer_proof=bearer_proof,factor=data.factor.get_secret_value().strip())


@routes.post("/logout")
async def logout(request:Request,response:Response):
    await cookie_user(request)
    await request.app.state.db.execute("DELETE FROM web_sessions WHERE digest=?",(digest(request.cookies[COOKIE]),))
    response.delete_cookie(COOKIE,path="/")
    return {"signed_out":True}


class Invitation(Registration):
    email: str | None = Field(default=None,max_length=254)


@routes.post("/invitations",status_code=201)
async def invite(data:Invitation,request:Request,actor:Actor,response:Response):
    state=request.app.state
    try:
        email=mail.normalize_address(data.email) if data.email else None
    except ValueError as error:
        raise HTTPException(422,str(error)) from None
    relay=await mail.settings(state) if email else None
    if email and not relay:
        raise HTTPException(409,"Configure the account email relay before sending an invitation.")
    uid=uuid4().hex
    code=token_urlsafe(32)
    async with request.app.state.team.change(actor,"invite",uid,("admin","owner")) as db:
        if data.role=="admin" and actor.role!="owner":
            raise HTTPException(403,"Owner permission required")
        await db.execute("INSERT INTO users(id,name,role,discord_id) VALUES(?,?,?,?)",(uid,data.name,data.role,data.discord_id))
        await db.execute("INSERT INTO invitations VALUES(?,?,?)",(digest(code),uid,int(time.time())+86400))
    response.headers["Cache-Control"]="no-store"
    result={"code":code,"id":uid}
    if email:
        try:
            await mail.deliver(state,relay,email,"Atlas workspace invitation",
                               "Accept your invitation within 24 hours.\n"+mail.link(relay[5],"invite",code))
            result["email_status"]="The relay accepted the invitation."
        except mail.DeliveryError as error:
            result["email_status"]=str(error)
    return result


@routes.post("/claim")
async def claim(data:Account,request:Request,response:Response):
    return await activate(data,request,response,owner=True)


@routes.post("/accept")
async def accept(data:Account,request:Request,response:Response):
    return await activate(data,request,response,owner=False)


async def activate(data,request,response,owner):
    origin_check(request)
    limit_login_attempts(request,purpose="invitation")
    state=request.app.state
    code=data.code.get_secret_value()
    if owner:
        try:
            proof=state.claim_path.read_bytes().strip()
        except FileNotFoundError:
            raise HTTPException(409,"Installation already claimed") from None
        if not compare_digest(code.encode(),proof):
            raise HTTPException(403,"Invalid setup code")
    salt=os.urandom(16)
    derived=await verifier(state,data.password.get_secret_value(),salt)
    async with aiosqlite.connect(state.settings.database) as db:
        await db.execute("BEGIN IMMEDIATE")
        if owner:
            cur=await db.execute("UPDATE installation SET state='claimed' WHERE state='unclaimed'")
            if cur.rowcount!=1:
                raise HTTPException(409,"Installation already claimed")
            user=User("owner","owner")
        else:
            record=await row(db,"""SELECT u.id,u.role FROM invitations i JOIN users u ON u.id=i.user_id
                WHERE i.digest=? AND i.expires>? AND u.suspended_at IS NULL""",(digest(code),int(time.time())))
            if not record:
                raise HTTPException(403,"Invalid or expired invitation")
            user=User(*record)
            await db.execute("DELETE FROM invitations WHERE digest=?",(digest(code),))
        try:
            await db.execute("INSERT INTO web_accounts VALUES(?,?,?,?)",(user.id,data.login,salt,derived))
        except sqlite3.IntegrityError:
            raise HTTPException(409,"Login unavailable") from None
        await db.execute("INSERT INTO team_audit(actor,action,subject) VALUES(?,?,?)",
                         (user.id,"claim_owner" if owner else "accept_invitation",user.id))
        await db.commit()
    if owner:
        state.claim_path.unlink(missing_ok=True)
    return await issue(request,response,user)


class PasswordReset(Input):
    code: SecretStr = Field(min_length=20,max_length=256)
    password: SecretStr = Field(min_length=12,max_length=256)


@routes.post("/reset")
async def reset_password(data: PasswordReset, request: Request, response: Response, background: BackgroundTasks):
    origin_check(request)
    limit_login_attempts(request,purpose="recovery")
    state = request.app.state
    key = digest(data.code.get_secret_value())
    match = """SELECT r.user_id FROM account_recovery r JOIN users u ON u.id=r.user_id
        WHERE r.digest=? AND r.expires>? AND u.suspended_at IS NULL"""
    found = await row(state.db,match,(key,int(time.time())))
    if not found:
        raise HTTPException(400,"Invalid or expired recovery link")
    uid, = found
    salt = os.urandom(16)
    derived = await verifier(state,data.password.get_secret_value(),salt)
    async with state.team.change(await state.team.access(uid,None),"account_recovered",uid,("owner","admin","member","viewer")) as db:
        if not await row(db,match+" AND r.user_id=?",(key,int(time.time()),uid)):
            raise HTTPException(400,"Invalid or expired recovery link")
        await db.execute("UPDATE web_accounts SET salt=?,verifier=? WHERE user_id=?",(salt,derived,uid))
        await db.execute("DELETE FROM account_recovery WHERE user_id=?",(uid,))
        await db.execute("DELETE FROM account_email_challenges WHERE user_id=?",(uid,))
        await db.execute("DELETE FROM account_totp WHERE user_id=? AND enabled=0",(uid,))
        await db.execute("DELETE FROM web_sessions WHERE user_id=?",(uid,))
    response.delete_cookie(COOKIE,path="/")
    response.headers["Cache-Control"]="no-store"
    background.add_task(mail.password_notice,state,uid)
    return {"updated":True}


class EmailProof(Input):
    code: SecretStr = Field(min_length=20,max_length=256)


@routes.post("/verify-email")
async def verify_email(data: EmailProof, request: Request):
    origin_check(request)
    limit_login_attempts(request,purpose="verify-email")
    state=request.app.state
    key=digest(data.code.get_secret_value())
    match="""SELECT c.user_id,c.address FROM account_email_challenges c JOIN users u ON u.id=c.user_id
        WHERE c.digest=? AND c.expires>? AND u.suspended_at IS NULL"""
    record=await row(state.db,match,(key,int(time.time())))
    if not record:
        raise HTTPException(400,"Invalid or expired verification link")
    uid,address=record
    async with state.team.change(await state.team.access(uid,None),"account_email_verified",uid,("owner","admin","member","viewer")) as db:
        if record!=await row(db,match,(key,int(time.time()))):
            raise HTTPException(400,"Invalid or expired verification link")
        await db.execute("""INSERT INTO account_emails VALUES(?,?,?)
            ON CONFLICT(user_id) DO UPDATE SET email=excluded.email,verified_at=excluded.verified_at""",(uid,address,int(time.time())))
        await db.execute("DELETE FROM account_email_challenges WHERE user_id=?",(uid,))
        await db.execute("DELETE FROM account_recovery WHERE user_id=?",(uid,))
    return {"verified":True}


class ForgotPassword(Input):
    email: str = Field(max_length=254)


async def send_recovery(state, email):
    relay=await mail.settings(state)
    if not relay or state.mail_slot.locked():
        return
    match="""SELECT e.user_id FROM account_emails e JOIN users u ON u.id=e.user_id
        JOIN web_accounts a ON a.user_id=u.id WHERE e.email=? AND u.suspended_at IS NULL"""
    found=await row(state.db,match,(email,))
    if not found:
        return
    uid,=found
    code=token_urlsafe(32)
    key=digest(code)
    try:
        async with state.team.change(await state.team.access(uid,None),"account_recovery_requested",uid,("owner","admin","member","viewer")) as db:
            if found!=await row(db,match,(email,)):
                return
            existing=await row(db,"SELECT expires FROM account_recovery WHERE user_id=?",(uid,))
            if existing and existing[0]>int(time.time()):
                return
            await db.execute("""INSERT INTO account_recovery VALUES(?,?,?)
                ON CONFLICT(user_id) DO UPDATE SET digest=excluded.digest,expires=excluded.expires""",
                (uid,key,int(time.time())+900))
        await mail.deliver(state,relay,email,"Reset your Atlas password",
                           "Reset your password within 15 minutes.\n"+mail.link(relay[5],"reset",code))
    except mail.DeliveryError:
        await state.db.execute("DELETE FROM account_recovery WHERE user_id=? AND digest=?",(uid,key))
    except HTTPException:
        return


@routes.post("/forgot-password",status_code=202)
async def forgot_password(data: ForgotPassword, request: Request, background: BackgroundTasks):
    origin_check(request)
    limit_login_attempts(request,purpose="recovery")
    try:
        email=mail.normalize_address(data.email)
    except ValueError:
        pass
    else:
        background.add_task(send_recovery,request.app.state,email)
    return {"accepted":True}
