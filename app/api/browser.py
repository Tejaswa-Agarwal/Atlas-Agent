import os
from secrets import compare_digest, token_urlsafe
import sqlite3
import time
from uuid import uuid4

import aiosqlite
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field, SecretStr

from app.api.team import Actor, Input, Registration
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


@routes.get("/state")
async def state(request:Request,response:Response):
    response.headers["Cache-Control"]="no-store"
    mode, = await row(request.app.state.db,"SELECT state FROM installation")
    try:
        user=await cookie_user(request)
    except HTTPException:
        return {"setup":mode=="unclaimed","user":None}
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
    return await issue(request,response,user,remember=data.remember,password_proof=password_proof,bearer_proof=bearer_proof)


@routes.post("/logout")
async def logout(request:Request,response:Response):
    await cookie_user(request)
    await request.app.state.db.execute("DELETE FROM web_sessions WHERE digest=?",(digest(request.cookies[COOKIE]),))
    response.delete_cookie(COOKIE,path="/")
    return {"signed_out":True}


@routes.post("/invitations",status_code=201)
async def invite(data:Registration,request:Request,actor:Actor,response:Response):
    uid=uuid4().hex
    code=token_urlsafe(32)
    async with request.app.state.team.change(actor,"invite",uid,("admin","owner")) as db:
        if data.role=="admin" and actor.id!="owner":
            raise HTTPException(403,"Owner permission required")
        await db.execute("INSERT INTO users(id,name,role,discord_id) VALUES(?,?,?,?)",(uid,data.name,data.role,data.discord_id))
        await db.execute("INSERT INTO invitations VALUES(?,?,?)",(digest(code),uid,int(time.time())+86400))
    response.headers["Cache-Control"]="no-store"
    return {"code":code,"id":uid}


@routes.post("/claim")
async def claim(data:Account,request:Request,response:Response):
    return await activate(data,request,response,owner=True)


@routes.post("/accept")
async def accept(data:Account,request:Request,response:Response):
    return await activate(data,request,response,owner=False)


async def activate(data,request,response,owner):
    origin_check(request)
    limit_login_attempts(request)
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
async def reset_password(data: PasswordReset, request: Request, response: Response):
    origin_check(request)
    limit_login_attempts(request)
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
    async with state.team.change(User(uid,"member"),"account_recovered",uid,("owner","admin","member","viewer")) as db:
        if not await row(db,match+" AND r.user_id=?",(key,int(time.time()),uid)):
            raise HTTPException(400,"Invalid or expired recovery link")
        await db.execute("UPDATE web_accounts SET salt=?,verifier=? WHERE user_id=?",(salt,derived,uid))
        await db.execute("DELETE FROM account_recovery WHERE user_id=?",(uid,))
        await db.execute("DELETE FROM web_sessions WHERE user_id=?",(uid,))
    response.delete_cookie(COOKIE,path="/")
    response.headers["Cache-Control"]="no-store"
    return {"updated":True}
