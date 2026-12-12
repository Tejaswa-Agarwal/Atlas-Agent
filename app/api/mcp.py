"""Owner administration for explicit MCP endpoints and scoped tool grants."""
import json
import re
import time
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import Field, SecretStr

from app.api.team import Actor, Approval
from app.tools import mcp, mcp_transport as transport
from app.tools.registry import ToolFailure
from app.workers.queue import one

routes = APIRouter(prefix="/v1/integrations/mcp", tags=["MCP"])
MAX_SERVERS = 12


class Server(Approval):
    transport: Literal["http", "stdio"]
    target: str = Field(min_length=1,max_length=480)
    enabled: bool = False
    connect_seconds: int = Field(8,ge=1,le=20)
    execution_seconds: int = Field(15,ge=1,le=60)
    credentials: dict[str, SecretStr] | None = None
    auth_kind: Literal["static","oauth"] = "static"
    http_mode: Literal["streamable","sse"] = "streamable"


class Import(Approval):
    configuration: str = Field(min_length=1,max_length=16000)


class Grant(Approval):
    scope: Literal["personal","project"]
    subject: str = Field(min_length=1,max_length=64)
    tool: str = Field(min_length=1,max_length=64)
    mode: Literal["read","review"] = "read"
    allow_reuse: bool = False
    enabled: bool


def validate(state, data):
    token_url = None
    sse_post = None
    try:
        if data.transport == "http":
            transport.endpoint(state.settings,data.target)
            keys = None
            if data.http_mode == "sse":
                sse_post = str(transport.sse_endpoint(state.settings,data.target))
            if data.auth_kind == "oauth":
                token_url = transport.oauth_endpoint(state.settings,data.target)
        else:
            if data.http_mode != "streamable":
                raise transport.ConnectionError("Legacy SSE is only available for remote HTTP servers.")
            if data.auth_kind != "static":
                raise transport.ConnectionError("OAuth is available for remote HTTP MCP servers.")
            *_, keys = transport.profile(state.settings,data.target)
    except transport.ConnectionError as exc:
        raise HTTPException(422,str(exc)) from None
    if data.credentials is None:
        return None,sse_post
    values = {name: val.get_secret_value() for name,val in data.credentials.items()}
    if (len(values)>12 or any(not value or len(value)>1024 or any(ord(char)<32 or ord(char)>126 for char in value)
                              for value in values.values()) or len(values)!=len({name.lower() for name in values})):
        raise HTTPException(422,"Invalid MCP credential names or values for this endpoint.")
    if token_url:
        if (not {"client_id","client_secret"} <= values.keys() or values.keys()-{"client_id","client_secret","scope"}
                or ":" in values["client_id"]):
            raise HTTPException(422,"Supply client_id, client_secret and optional scope for OAuth.")
        values["token_endpoint"] = str(token_url)
    elif ((keys is None and any(not re.fullmatch(r"(?i:Authorization|X-[a-zA-Z0-9-]{1,48})",name) for name in values))
          or (keys is not None and not values.keys() <= set(keys))):
        raise HTTPException(422,"Invalid MCP credential names or values for this endpoint.")
    controller_secrets = [state.settings.token, state.settings.worker_token, state.settings.discord_token,
                          *(provider.config.key for provider in state.router.providers)]
    if any(value in mcp.sensitive(values) for secret in controller_secrets if secret
           if (value := secret.get_secret_value())):
        raise HTTPException(422,"Use credentials dedicated to this MCP server.")
    return values,sse_post


def public(server):
    return {key:server[key] for key in ("id","transport","target","enabled","connect_seconds","execution_seconds","auth_kind",
                                        "checked_at","last_error")} | {
        "has_credentials": bool(server["encrypted_credentials"]), "http_mode":"sse" if server["sse_post"] else "streamable", "catalog":mcp.catalog(server),
    }


async def get_server(state, server_id):
    item = await one(state.db,"SELECT * FROM mcp_servers WHERE id=?",(server_id,))
    if not item:
        raise HTTPException(404,"MCP server not found.")
    return item


@routes.get("")
async def status(request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    async with state.db.execute("SELECT * FROM mcp_servers ORDER BY id") as cursor:
        keys = [name[0] for name in cursor.description]
        servers = [public(dict(zip(keys,row))) for row in await cursor.fetchall()]
    return {"available":transport.available(),"servers":servers,"http_targets":state.settings.mcp_http_endpoints,
            "local_targets":sorted(state.settings.mcp_local_profiles),"oauth_targets":sorted(state.settings.mcp_oauth_endpoints),
            "sse_targets":sorted(state.settings.mcp_sse_endpoints)}


async def save(state, actor, entries, *, importing=False):
    prepared = [(sid,data,validate(state,data)) for sid,data in entries]
    async with state.team.change(actor,"import_mcp" if importing else "configure_mcp","installation",("owner",)) as db:
        for sid,data,(credentials,sse_post) in prepared:
            if not mcp.IDENTIFIER.fullmatch(sid):
                raise HTTPException(422,"Use a lowercase MCP identifier with letters, numbers, dashes or underscores.")
            prior = await one(db,"SELECT * FROM mcp_servers WHERE id=?",(sid,))
            if importing and prior:
                raise HTTPException(409,"An MCP server with this identifier already exists.")
            if not prior and (await one(db,"SELECT count(*) AS n FROM mcp_servers"))["n"] >= MAX_SERVERS:
                raise HTTPException(409,"The MCP server limit has been reached.")
            same = prior and (prior["transport"],prior["target"],prior["auth_kind"],prior["sse_post"]) == (data.transport,data.target,data.auth_kind,sse_post)
            if credentials is None:
                encrypted = prior["encrypted_credentials"] if same else None
            else:
                encrypted = state.vault.encrypt(json.dumps([sid,data.transport,data.target,credentials]).encode()) if credentials else None
            if data.auth_kind == "oauth" and not encrypted:
                raise HTTPException(422,"Save dedicated OAuth client credentials for this endpoint.")
            if prior and (not same or credentials is not None):
                await db.execute("DELETE FROM mcp_grants WHERE server_id=?",(sid,))
            await db.execute("""INSERT INTO mcp_servers(id,transport,target,encrypted_credentials,enabled,connect_seconds,execution_seconds,auth_kind,sse_post)
                VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET transport=excluded.transport,target=excluded.target,
                encrypted_credentials=excluded.encrypted_credentials,enabled=excluded.enabled,connect_seconds=excluded.connect_seconds,
                execution_seconds=excluded.execution_seconds,auth_kind=excluded.auth_kind,sse_post=excluded.sse_post,revision=revision+1,
                catalog=CASE WHEN ? THEN catalog ELSE NULL END,checked_at=CASE WHEN ? THEN checked_at ELSE NULL END,last_error=NULL""",
                (sid,data.transport,data.target,encrypted,data.enabled,data.connect_seconds,data.execution_seconds,data.auth_kind,sse_post,
                 bool(same and credentials is None),bool(same and credentials is None)))


@routes.post("/import")
async def import_servers(data: Import, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    try:
        content = json.loads(data.configuration)
        mapping = content["mcpServers"]
        if not isinstance(mapping,dict) or not 1 <= len(mapping) <= MAX_SERVERS:
            raise ValueError
        entries = []
        for sid,item in mapping.items():
            if not isinstance(item,dict) or set(item) - {"command","args","url","env","headers","type"}:
                raise ValueError
            if "url" in item and not set(item) & {"command","args","env"} and item.get("type","http") in {"http","streamable-http","sse"}:
                entries.append((sid,Server(confirm=True,transport="http",target=item["url"],credentials=item.get("headers"),
                                           http_mode="sse" if item.get("type")=="sse" else "streamable")))
            elif "command" in item and not set(item) & {"url","headers"} and item.get("type","stdio") == "stdio":
                target = next(key for key,spec in state.settings.mcp_local_profiles.items()
                              if isinstance(spec,dict) and spec.get("command")==item["command"] and spec.get("args",[])==item.get("args",[]))
                entries.append((sid,Server(confirm=True,transport="stdio",target=target,credentials=item.get("env"))))
            else:
                raise ValueError
    except (ValueError, TypeError, KeyError, StopIteration, RecursionError):
        raise HTTPException(422,"Import requires supported MCP configuration and deployment-approved commands or endpoints.") from None
    await save(state,actor,entries,importing=True)
    return {"imported":len(entries)}


@routes.put("/{server_id}")
async def put(server_id: str, data: Server, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    await save(state,actor,[(server_id,data)])
    return public(await get_server(state,server_id))


@routes.delete("/{server_id}")
async def delete(server_id: str, data: Approval, request: Request, actor: Actor):
    actor.require("owner")
    async with request.app.state.team.change(actor,"remove_mcp",server_id,("owner",)) as db:
        if not (await db.execute("DELETE FROM mcp_servers WHERE id=?",(server_id,))).rowcount:
            raise HTTPException(404,"MCP server not found.")
    return {"removed":True}


@routes.post("/{server_id}/refresh")
async def refresh(server_id: str, data: Approval, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    initial = await get_server(state,server_id)
    try:
        catalog = await mcp.discover(state,initial)
    except ToolFailure as exc:
        await state.db.execute("UPDATE mcp_servers SET last_error=? WHERE id=? AND revision=?",(str(exc),server_id,initial["revision"]))
        raise HTTPException(502,str(exc)) from None
    previous = {item["name"]:item for item in mcp.catalog(initial)["tools"]}
    current = {item["name"]:item for item in catalog["tools"]}
    async with state.team.change(actor,"refresh_mcp",server_id,("owner",)) as db:
        changed = await db.execute("""UPDATE mcp_servers SET catalog=?, checked_at=?,last_error=NULL
            WHERE id=? AND revision=? AND catalog IS ?""",(json.dumps(catalog),int(time.time()),server_id,initial["revision"],initial["catalog"]))
        if not changed.rowcount:
            raise HTTPException(409,"Server configuration changed during discovery.")
        for name, old in previous.items():
            if old != current.get(name):
                await db.execute("DELETE FROM mcp_grants WHERE server_id=? AND tool_name=?",(server_id,name))
    return public(await get_server(state,server_id))


@routes.get("/{server_id}/grants")
async def grants(server_id: str, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    await get_server(state,server_id)
    async with state.db.execute("SELECT scope,subject,tool_name,mode,allow_reuse FROM mcp_grants WHERE server_id=? ORDER BY scope,subject,tool_name",(server_id,)) as cursor:
        return [{"scope":scope,"subject":subject,"tool":tool,"mode":mode,"allow_reuse":bool(reuse)} for scope,subject,tool,mode,reuse in await cursor.fetchall()]


@routes.put("/{server_id}/grants")
async def grant(server_id: str, data: Grant, request: Request, actor: Actor):
    actor.require("owner")
    async with request.app.state.team.change(actor,"set_mcp_grant",server_id,("owner",)) as db:
        server = await one(db,"SELECT * FROM mcp_servers WHERE id=?",(server_id,))
        if not server:
            raise HTTPException(404,"MCP server not found.")
        if data.enabled:
            subjects = "projects" if data.scope == "project" else "users"
            if not await one(db,f"SELECT id FROM {subjects} WHERE id=?",(data.subject,)):
                raise HTTPException(422,"Choose an existing user or project ID.")
            item = next((item for item in mcp.catalog(server)["tools"] if item["name"] == data.tool), None)
            if not server["enabled"] or not item or not mcp.grantable(item,data.mode):
                raise HTTPException(409,"Choose a discovered tool with a supported schema and a compatible approval policy.")
            if data.allow_reuse and (data.scope != "personal" or data.mode != "review" or not item["read_only"]):
                raise HTTPException(422,"Reusable approval requires a personal, reviewed grant for a verified read-only tool.")
            if (await one(db,"SELECT count(*) AS n FROM mcp_grants WHERE server_id=?",(server_id,)))["n"] >= 100:
                raise HTTPException(409,"The server grant limit has been reached.")
            await db.execute("""INSERT INTO mcp_grants(server_id,tool_name,scope,subject,mode,epoch,allow_reuse)
                VALUES(?,?,?,?,?,?,?) ON CONFLICT(server_id,tool_name,scope,subject) DO UPDATE
                SET mode=excluded.mode,epoch=excluded.epoch,allow_reuse=excluded.allow_reuse
                WHERE mcp_grants.mode!=excluded.mode OR mcp_grants.allow_reuse!=excluded.allow_reuse""",
                (server_id,data.tool,data.scope,data.subject,data.mode,uuid4().hex,data.allow_reuse))
        else:
            await db.execute("DELETE FROM mcp_grants WHERE server_id=? AND tool_name=? AND scope=? AND subject=?",
                             (server_id,data.tool,data.scope,data.subject))
    return {"saved":True}


@routes.get("/{server_id}/activity")
async def activity(server_id: str, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    await get_server(state,server_id)
    async with state.db.execute("""SELECT action,outcome,duration_ms,created_at FROM mcp_activity
        WHERE server_id=? ORDER BY id DESC LIMIT 50""",(server_id,)) as cursor:
        return [dict(zip(("action","outcome","duration_ms","created_at"), item)) for item in await cursor.fetchall()]


class Inspection(Approval):
    prompt_name: str | None = Field(None,max_length=64)
    arguments: dict[str,str] = Field(default_factory=dict,max_length=8)


@routes.post("/{server_id}/inspect/{kind}/{index}")
async def inspect(server_id: str, kind: Literal["resources","prompts"], index: int, data: Inspection, request: Request, actor: Actor):
    actor.require("owner")
    state = request.app.state
    server = await get_server(state,server_id)
    items = mcp.catalog(server)[kind]
    if not 0 <= index < len(items):
        raise HTTPException(404,"MCP capability not found.")
    if kind == "resources":
        if data.arguments or data.prompt_name:
            raise HTTPException(422,"Resources do not accept prompt arguments.")
    else:
        name = items[index]
        if data.prompt_name is not None and data.prompt_name != name:
            raise HTTPException(409,"The prompt list changed. Refresh the MCP catalog.")
        fields = mcp.catalog(server).get("prompt_arguments",{}).get(name,[])
        if (set(data.arguments)-{item["name"] for item in fields}
                or {item["name"] for item in fields if item["required"]}-set(data.arguments)
                or any(len(value)>400 for value in data.arguments.values())):
            raise HTTPException(422,"Supply the prompt's required arguments and keep each value under 400 characters.")
    try:
        async with mcp.connection(state,server,"inspect:"+kind) as (client,info,values):
            from pydantic import AnyUrl
            if kind == "resources":
                resource = await client.read_resource(AnyUrl(items[index]["uri"]))
                content = "\n".join(item.text for item in resource.contents if hasattr(item,"text"))
            else:
                advertised, _ = await mcp.catalog_pages(client.list_prompts,"prompts")
                current = [mcp.prompt_arguments(entry,values) for entry in advertised if entry.name == name]
                if current != [fields]:
                    raise ToolFailure("The MCP prompt arguments changed. Refresh the catalog.")
                if any(value != mcp.redact(value,values) for value in data.arguments.values()):
                    raise ToolFailure("MCP credentials cannot be submitted as prompt arguments.")
                prompt = await client.get_prompt(name,arguments=data.arguments or None)
                content = "\n".join(message.content.text for message in prompt.messages if message.content.type == "text")
    except ToolFailure as exc:
        raise HTTPException(502,str(exc)) from None
    live = await get_server(state,server_id)
    if live["revision"] != server["revision"] or live["catalog"] != server["catalog"]:
        raise HTTPException(409,"MCP configuration changed during the operation.")
    return {"text":mcp.redact(content,values)[:8000]}
