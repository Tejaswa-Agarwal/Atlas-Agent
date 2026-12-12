import asyncio

import httpx
from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import Field, SecretStr

from app.api.team import Actor, Approval
from app.core.discord_connection import MessageMode, configuration
from app.core.tool_policy import tool_policy
from app.tools.capability_inventory import inventory
from app.tools.integrations import Repository, Search, SearchUnavailable, repository, search_with_fallback

routes = APIRouter(prefix="/v1/integrations", tags=["Integrations"])
ROLES = ("owner", "admin")


@routes.get("/capabilities")
async def capabilities(request: Request, response: Response, actor: Actor,
                       user_id: str | None = Query(None,max_length=64),
                       project_id: str | None = Query(None,max_length=64)):
    actor.require("owner")
    state = request.app.state
    subject = await state.team.access(user_id or actor.id,project_id)
    response.headers["Cache-Control"] = "no-store"
    return {"user":subject.id,"project":project_id,"capabilities":await inventory(state,subject,project_id)}


class DiscordSettings(Approval):
    enabled: bool
    message_mode: MessageMode | None = None
    token: SecretStr | None = Field(default=None, min_length=1, max_length=1024)


@routes.get("/discord")
async def status(request: Request, response: Response, actor: Actor):
    actor.require(*ROLES)
    response.headers["Cache-Control"] = "no-store"
    return request.app.state.discord.snapshot()


@routes.put("/discord")
async def save(data: DiscordSettings, request: Request, actor: Actor):
    actor.require(*ROLES)
    state = request.app.state
    async with state.discord.lock:
        _, current, _, _, current_mode = await configuration(state)
        if data.enabled and not (data.token or current):
            raise HTTPException(422, "Enter a Discord bot token to enable the integration")
        encrypted = None
        if data.token:
            if data.token in (state.settings.token, state.settings.worker_token):
                raise HTTPException(422, "Use a dedicated Discord bot token")
            token = data.token.get_secret_value()
            if not all(33 <= ord(char) <= 126 for char in token):
                raise HTTPException(422, "Enter a printable Discord bot token without spaces")
            encrypted = state.vault.encrypt(token.encode())
        async with state.team.change(actor, "configure_discord", "discord", ROLES) as db:
            await db.execute("""INSERT INTO discord_integration(id,enabled,encrypted_token,message_mode) VALUES(1,?,?,?)
                ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled,
                encrypted_token=coalesce(excluded.encrypted_token,discord_integration.encrypted_token),
                message_mode=excluded.message_mode""",
                (data.enabled, encrypted, data.message_mode or current_mode))
        await state.discord.reload(await configuration(state))
    return state.discord.snapshot()


@routes.post("/discord/reconnect")
async def reconnect(data: Approval, request: Request, actor: Actor):
    actor.require(*ROLES)
    state = request.app.state
    async with state.discord.lock:
        config = await configuration(state)
        if not config[0]:
            raise HTTPException(409, "Enable Discord before reconnecting")
        async with state.team.change(actor, "reconnect_discord", "discord", ROLES):
            pass
        await state.discord.reload(config)
    return state.discord.snapshot()


@routes.delete("/discord")
async def reset(data: Approval, request: Request, actor: Actor):
    actor.require(*ROLES)
    state = request.app.state
    async with state.discord.lock:
        async with state.team.change(actor, "reset_discord", "discord", ROLES) as db:
            await db.execute("DELETE FROM discord_integration WHERE id=1")
        await state.discord.reload(await configuration(state))
    return state.discord.snapshot()


@routes.post("/github/test")
async def test_github(data: Approval, request: Request, response: Response, actor: Actor):
    actor.require(*ROLES)
    state = request.app.state
    policy = await tool_policy(state.db, state.settings, actor.role)
    if policy["github.read"]:
        raise HTTPException(409, "GitHub metadata is blocked by installation policy")
    try:
        async with asyncio.timeout(10):
            await repository(state.tool_client, Repository(owner="github", repo="docs"))
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 429 or (
            error.response.status_code == 403 and error.response.headers.get("x-ratelimit-remaining") == "0"
        ):
            raise HTTPException(429, "GitHub public API rate limit reached") from None
        raise HTTPException(502, "GitHub public metadata check failed") from None
    except (httpx.HTTPError, TimeoutError, ValueError, KeyError, TypeError):
        raise HTTPException(502, "GitHub public metadata check failed") from None
    response.headers["Cache-Control"] = "no-store"
    return {"reachable": True}


@routes.post("/searxng/test")
async def test_searxng(data: Approval, request: Request, response: Response, actor: Actor):
    actor.require(*ROLES)
    state = request.app.state
    if not state.settings.search_url:
        raise HTTPException(409, "Configure ATLAS_SEARCH_URL on the controller first")
    policy = await tool_policy(state.db, state.settings, actor.role)
    if policy["web.search"]:
        raise HTTPException(409, "Web search is blocked by installation policy")
    try:
        _, primary_issue = await search_with_fallback(state.tool_client,state.settings,Search(query="weather"))
    except SearchUnavailable as error:
        raise HTTPException(error.status, str(error)) from None
    response.headers["Cache-Control"] = "no-store"
    return {"reachable":True,"fallback":True,"primary_issue":primary_issue} if primary_issue else {"reachable":True}
