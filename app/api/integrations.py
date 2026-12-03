from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import Field, SecretStr

from app.api.team import Actor, Approval
from app.core.discord_connection import configuration

routes = APIRouter(prefix="/v1/integrations/discord", tags=["Integrations"])
ROLES = ("owner", "admin")


class DiscordSettings(Approval):
    enabled: bool
    token: SecretStr | None = Field(default=None, min_length=1, max_length=1024)


@routes.get("")
async def status(request: Request, response: Response, actor: Actor):
    actor.require(*ROLES)
    response.headers["Cache-Control"] = "no-store"
    return request.app.state.discord.snapshot()


@routes.put("")
async def save(data: DiscordSettings, request: Request, actor: Actor):
    actor.require(*ROLES)
    state = request.app.state
    async with state.discord.lock:
        _, current, _, _ = await configuration(state)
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
            await db.execute("""INSERT INTO discord_integration VALUES(1,?,?)
                ON CONFLICT(id) DO UPDATE SET enabled=excluded.enabled,
                encrypted_token=coalesce(excluded.encrypted_token,discord_integration.encrypted_token)""",
                (data.enabled, encrypted))
        await state.discord.reload(await configuration(state))
    return state.discord.snapshot()


@routes.post("/reconnect")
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


@routes.delete("")
async def reset(data: Approval, request: Request, actor: Actor):
    actor.require(*ROLES)
    state = request.app.state
    async with state.discord.lock:
        async with state.team.change(actor, "reset_discord", "discord", ROLES) as db:
            await db.execute("DELETE FROM discord_integration WHERE id=1")
        await state.discord.reload(await configuration(state))
    return state.discord.snapshot()
