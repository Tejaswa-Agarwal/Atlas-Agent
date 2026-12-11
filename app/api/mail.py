from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field, SecretStr

from app.api.team import Actor, Approval
from app.core import account_mail as mail
from app.core.team import row

routes=APIRouter(prefix="/v1/admin/account-mail",tags=["Account mail"])


class Relay(Approval):
    host: str = Field(min_length=1,max_length=253)
    mode: Literal["tls","starttls"]
    sender: str = Field(max_length=254)
    username: str = Field(min_length=1,max_length=254,pattern=r"^[!-~]+$")
    password: SecretStr = Field(default=SecretStr(""),max_length=512)
    public_origin: str = Field(max_length=300)


class TestMessage(Approval):
    recipient: str = Field(max_length=254)


@routes.get("")
async def read(request: Request, response: Response, actor: Actor):
    actor.require("owner")
    response.headers["Cache-Control"]="no-store"
    state=request.app.state
    relay=await mail.settings(state)
    return {"hosts":state.settings.smtp_hosts,"relay":dict(zip(
        ("host","mode","sender","username","public_origin"),(*relay[:4],relay[5]))) if relay else None}


@routes.put("")
async def save(data: Relay, request: Request, actor: Actor):
    actor.require("owner")
    state=request.app.state
    host=data.host.lower()
    if host not in state.settings.smtp_hosts:
        raise HTTPException(422,"Choose a deployment-approved SMTP relay.")
    try:
        sender=mail.normalize_address(data.sender)
        url=urlsplit(data.public_origin)
        if (not url.hostname or url.username is not None or url.password is not None
                or url.path not in ("","/") or url.query or url.fragment or
                url.scheme!="https" and not (url.scheme=="http" and url.hostname in ("127.0.0.1","::1","localhost"))
                or "\\" in data.public_origin or any(not char.isascii() or char.isspace() or ord(char)<32 for char in data.public_origin)
                or url.port==0):
            raise ValueError()
    except ValueError:
        raise HTTPException(422,"Enter a valid sender and a trusted HTTPS origin.") from None
    password=data.password.get_secret_value()
    async with state.team.change(actor,"account_mail_configured","installation",("owner",)) as db:
        previous=await row(db,"SELECT host,mode,username,encrypted_password FROM account_mail WHERE id=1")
        identity=(host,data.mode,data.username)
        if not password and (not previous or identity!=previous[:3]):
            raise HTTPException(422,"Enter the app password for this relay and login.")
        encrypted=state.vault.encrypt(password.encode()) if password else previous[3]
        await db.execute("INSERT OR REPLACE INTO account_mail VALUES(1,?,?,?,?,?,?)",
                         (host,data.mode,sender,data.username,encrypted,data.public_origin.rstrip("/")))
    return {"saved":True}


@routes.delete("")
async def remove(data: Approval, request: Request, actor: Actor):
    async with request.app.state.team.change(actor,"account_mail_removed","installation",("owner",)) as db:
        await db.execute("DELETE FROM account_mail")
        await db.execute("DELETE FROM registration_requests")
        await db.execute("UPDATE registration_policy SET enabled=0 WHERE id=1")
    return {"removed":True}


@routes.post("/test")
async def test_relay(data: TestMessage, request: Request, actor: Actor):
    actor.require("owner")
    state=request.app.state
    relay=await mail.settings(state)
    if not relay:
        raise HTTPException(409,"Configure an SMTP relay first.")
    try:
        recipient=mail.normalize_address(data.recipient)
    except ValueError as error:
        raise HTTPException(422,str(error)) from None
    async with state.team.change(actor,"account_mail_test_requested","installation",("owner",)):
        pass
    try:
        await mail.deliver(state,relay,recipient,"Atlas email test","The Atlas installation reached its configured SMTP relay.")
    except mail.DeliveryError as error:
        raise HTTPException(502,str(error)) from None
    return {"accepted":True}
