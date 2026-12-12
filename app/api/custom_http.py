"""Owner management for approval-bound deployment-approved HTTP tools."""
import json
import re
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field, SecretStr

from app.api.team import Actor, Approval
from app.tools import custom_http as tools
from app.tools.mcp_transport import ConnectionError
from app.workers.queue import one

routes = APIRouter(prefix="/v1/integrations/http-tools", tags=["Custom HTTP tools"])


class Definition(Approval):
    method: Literal["GET","POST","PUT","PATCH","DELETE"] = "POST"
    target: str = Field(min_length=1, max_length=480)
    description: str = Field(min_length=1, max_length=240)
    timeout_seconds: int = Field(10, ge=1, le=30)
    enabled: bool = False
    input_schema: dict
    output_schema: dict
    authorization: SecretStr | None = None


class Grant(Approval):
    scope: Literal["personal","project"]
    subject: str = Field(min_length=1, max_length=64)
    enabled: bool


async def records(db, sql, params=()):
    async with db.execute(sql, params) as cursor:
        keys = [column[0] for column in cursor.description]
        return [dict(zip(keys, row)) for row in await cursor.fetchall()]


def public(row):
    return {key: row[key] for key in ("id","target","description","enabled","timeout_seconds")} | {
        "has_authorization": bool(row["credential"]), "method": row["method"], "approval": "automatic" if row["method"] == "GET" else "always",
        "input_schema": json.loads(row["input_schema"]), "output_schema": json.loads(row["output_schema"]),
    }


@routes.get("")
async def status(request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    return {"targets": state.settings.custom_http_endpoints, "methods":tools.approved_methods(state.settings),
            "tools": [public(row) for row in await records(state.db,"SELECT * FROM custom_http_tools ORDER BY id")]}


@routes.put("/{sid}")
async def save(sid: str, data: Definition, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    if not tools.IDENTIFIER.fullmatch(sid) or not data.description.strip():
        raise HTTPException(422,"Enter an identifier and a description for the HTTP tool.")
    try:
        tools.endpoint(state.settings,data.target,data.method)
        input_schema = tools.normalize_schema(data.input_schema)
        output_schema = tools.normalize_schema(data.output_schema)
        if data.method == "GET" and input_schema["properties"]:
            raise ValueError("Read-only GET tools use an empty input schema and a fixed URL.")
    except (ConnectionError, ValueError) as exc:
        raise HTTPException(422,str(exc)) from None
    credentials = data.authorization.get_secret_value() if data.authorization is not None else None
    if credentials:
        if not re.fullmatch(r"(?:Bearer|Basic) [A-Za-z0-9._~+/-]{8,1000}={0,8}", credentials):
            raise HTTPException(422,"Supply a dedicated Bearer or Basic authorization value.")
        protected = [state.settings.token, state.settings.worker_token, state.settings.discord_token,
                     *(provider.config.key for provider in state.router.providers)]
        prior_secrets = {secret.get_secret_value() for secret in protected if secret}
        if any(tools.contains_secret(credentials, secret) for secret in prior_secrets):
            raise HTTPException(422,"Supply credentials dedicated to this HTTP tool.")
    async with state.team.change(actor,"configure_http_tool",sid,("owner",)) as db:
        prior = await one(db,"SELECT target,method,credential FROM custom_http_tools WHERE id=?",(sid,))
        if not prior and (await one(db,"SELECT count(*) AS n FROM custom_http_tools"))["n"] >= 12:
            raise HTTPException(409,"The installation HTTP tool limit has been reached.")
        if credentials is None:
            encrypted = prior["credential"] if prior and (prior["target"],prior["method"]) == (data.target,data.method) else None
        else:
            encrypted = state.vault.encrypt(tools.encode([[sid,data.method,data.target],credentials]).encode()) if credentials else None
        if prior:
            await db.execute("DELETE FROM custom_http_grants WHERE tool_id=?",(sid,))
        await db.execute("""INSERT INTO custom_http_tools
            (id,revision,target,description,enabled,timeout_seconds,input_schema,output_schema,credential,method)
            VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET revision=excluded.revision,target=excluded.target,
            description=excluded.description,enabled=excluded.enabled,timeout_seconds=excluded.timeout_seconds,
            input_schema=excluded.input_schema,output_schema=excluded.output_schema,credential=excluded.credential,method=excluded.method""",
            (sid,uuid4().hex,data.target,data.description.strip(),data.enabled,data.timeout_seconds,
             tools.encode(input_schema),tools.encode(output_schema),encrypted,data.method))
    return {"saved":True}


@routes.get("/{sid}")
async def details(sid: str, request: Request, actor: Actor):
    actor.require("owner")
    db = request.app.state.db
    tool = await one(db,"SELECT * FROM custom_http_tools WHERE id=?",(sid,))
    if not tool:
        raise HTTPException(404,"HTTP tool not found.")
    return public(tool) | {
        "grants": await records(db,"SELECT scope,subject FROM custom_http_grants WHERE tool_id=? ORDER BY scope,subject",(sid,)),
        "activity": await records(db,"""SELECT outcome,duration_ms,created_at FROM custom_http_activity
                                WHERE tool_id=? ORDER BY id DESC LIMIT 50""",(sid,)),
    }


@routes.put("/{sid}/grants")
async def grant(sid: str, data: Grant, request: Request, actor: Actor):
    actor.require("owner")
    async with request.app.state.team.change(actor,"grant_http_tool",sid,("owner",)) as db:
        tool = await one(db,"SELECT enabled,target,method FROM custom_http_tools WHERE id=?",(sid,))
        if not tool:
            raise HTTPException(404,"HTTP tool not found.")
        if data.enabled:
            table = "users" if data.scope == "personal" else "projects"
            if (not tool["enabled"] or not tools.permitted(request.app.state.settings,tool)
                    or not await one(db,f"SELECT id FROM {table} WHERE id=?",(data.subject,))):
                raise HTTPException(409,"Enable the HTTP tool and select an existing recipient.")
            if (await one(db,"SELECT count(*) AS n FROM custom_http_grants WHERE tool_id=?",(sid,)))["n"] >= 100:
                raise HTTPException(409,"The HTTP tool grant limit has been reached.")
            await db.execute("INSERT OR IGNORE INTO custom_http_grants VALUES(?,?,?,?)",
                             (sid,data.scope,data.subject,uuid4().hex))
        else:
            await db.execute("DELETE FROM custom_http_grants WHERE tool_id=? AND scope=? AND subject=?",
                             (sid,data.scope,data.subject))
    return {"saved":True}


@routes.delete("/{sid}")
async def remove(sid: str, data: Approval, request: Request, actor: Actor):
    actor.require("owner")
    async with request.app.state.team.change(actor,"remove_http_tool",sid,("owner",)) as db:
        if not (await db.execute("DELETE FROM custom_http_tools WHERE id=?",(sid,))).rowcount:
            raise HTTPException(404,"HTTP tool not found.")
    return {"removed":True}
