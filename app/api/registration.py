"""Verified enrollment for deployments that explicitly enable public registration."""
import os
import sqlite3
from secrets import token_urlsafe
from time import time
from uuid import uuid4

import aiosqlite
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from pydantic import Field, SecretStr

from app.api.team import Actor, Approval, Input, Name
from app.core import account_mail as mail
from app.core.team import User, digest, row
from app.core.web_identity import issue, limit_login_attempts, origin_check, verifier

routes=APIRouter(tags=["Public registration"])


class Policy(Approval):
    enabled: bool
    account_limit: int = Field(ge=2,le=10000)


class RegistrationRequest(Input):
    email: str = Field(max_length=254)


class Register(Input):
    code: SecretStr = Field(min_length=20,max_length=256)
    name: Name
    login: str = Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{2,63}$")
    password: SecretStr = Field(min_length=12,max_length=256)


async def available(db):
    return await row(db,"""SELECT 1 FROM registration_policy p JOIN installation i ON i.id=1
        WHERE p.id=1 AND p.enabled=1 AND i.state!='unclaimed'
        AND EXISTS(SELECT 1 FROM account_mail WHERE id=1)
        AND (SELECT count(*) FROM users u WHERE NOT EXISTS(SELECT 1 FROM account_deletions d WHERE d.user_id=u.id))<p.account_limit""")


@routes.get("/v1/admin/registration")
async def policy(request:Request,response:Response,actor:Actor):
    actor.require("owner")
    state=request.app.state
    enabled, limit=await row(state.db,"SELECT enabled,account_limit FROM registration_policy WHERE id=1")
    response.headers["Cache-Control"]="no-store"
    return {"enabled":bool(enabled),"account_limit":limit,"mail_ready":bool(await mail.settings(state))}


@routes.put("/v1/admin/registration")
async def update(data:Policy,request:Request,actor:Actor):
    state=request.app.state
    async with state.team.change(actor,"registration_policy","installation",("owner",)) as db:
        if data.enabled and not await row(db,"SELECT 1 FROM account_mail WHERE id=1"):
            raise HTTPException(409,"Configure the account email relay first.")
        await db.execute("UPDATE registration_policy SET enabled=?,account_limit=? WHERE id=1",(data.enabled,data.account_limit))
        if not data.enabled:
            await db.execute("DELETE FROM registration_requests")
    return {"updated":True}


async def send_registration(state,email):
    relay=await mail.settings(state)
    if not relay or state.mail_slot.locked():
        return
    code=token_urlsafe(32)
    key=digest(code)
    now=int(time())
    async with aiosqlite.connect(state.settings.database) as db:
        await db.execute("BEGIN IMMEDIATE")
        if (not await available(db)
                or await row(db,"SELECT 1 FROM account_emails WHERE email=?",(email,))
                or await row(db,"SELECT 1 FROM registration_requests WHERE email=? AND expires>?",(email,now))):
            return
        await db.execute("DELETE FROM registration_requests WHERE expires<=?",(now,))
        existing,=await row(db,"SELECT count(*) FROM registration_requests")
        if existing>=250:
            return
        await db.execute("""INSERT INTO registration_requests VALUES(?,?,?)
            ON CONFLICT(email) DO UPDATE SET digest=excluded.digest,expires=excluded.expires""",(email,key,now+1800))
        await db.commit()
    try:
        await mail.deliver(state,relay,email,"Join your Atlas workspace",
                           "Finish registration within 30 minutes.\n"+mail.link(relay[5],"register",code))
    except mail.DeliveryError:
        await state.db.execute("DELETE FROM registration_requests WHERE email=? AND digest=?",(email,key))


@routes.post("/v1/browser/register-request",status_code=202)
async def request_registration(data:RegistrationRequest,request:Request,background:BackgroundTasks):
    origin_check(request)
    limit_login_attempts(request,purpose="registration")
    state=request.app.state
    try:
        email=mail.normalize_address(data.email)
    except ValueError:
        pass
    else:
        background.add_task(send_registration,state,email)
    return {"accepted":True}


@routes.post("/v1/browser/register")
async def register(data:Register,request:Request,response:Response):
    origin_check(request)
    limit_login_attempts(request,purpose="registration")
    state=request.app.state
    key=digest(data.code.get_secret_value())
    match="SELECT email FROM registration_requests WHERE digest=? AND expires>?"
    if not await available(state.db) or not await row(state.db,match,(key,int(time()))):
        raise HTTPException(400,"Invalid or expired registration link")
    salt=os.urandom(16)
    derived=await verifier(state,data.password.get_secret_value(),salt)
    uid=uuid4().hex
    async with aiosqlite.connect(state.settings.database) as db:
        await db.execute("PRAGMA foreign_keys=ON")
        await db.execute("BEGIN IMMEDIATE")
        record=await row(db,match,(key,int(time())))
        if not record or not await available(db):
            raise HTTPException(400,"Invalid or expired registration link")
        try:
            await db.execute("INSERT INTO users(id,name,role) VALUES(?,?,'member')",(uid,data.name))
            await db.execute("INSERT INTO web_accounts(user_id,login,salt,verifier) VALUES(?,?,?,?)",(uid,data.login,salt,derived))
            await db.execute("INSERT INTO account_emails VALUES(?,?,?)",(uid,record[0],int(time())))
        except sqlite3.IntegrityError:
            raise HTTPException(409,"Unable to create this account. Choose an available username.") from None
        await db.execute("DELETE FROM registration_requests WHERE digest=?",(key,))
        await db.execute("INSERT INTO team_audit(actor,action,subject) VALUES(?,'public_registration',?)",(uid,uid))
        await db.commit()
    return await issue(request,response,User(uid,"member"),password_proof=(data.login,salt,derived))
