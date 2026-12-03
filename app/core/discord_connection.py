"""Manage the optional Discord client independently of controller startup."""
import asyncio
import logging
from pathlib import Path
import random
import shlex
import socket
import ssl
import sys
from contextlib import asynccontextmanager

from pydantic import SecretStr

from app.core.team import row

logger = logging.getLogger("uvicorn.error.atlas.discord")


async def configuration(state):
    saved = await row(state.db, "SELECT enabled,encrypted_token FROM discord_integration WHERE id=1")
    fallback = state.settings.discord_token
    if not saved:
        return bool(fallback), fallback, False, "environment" if fallback else "none"
    enabled, encrypted = saved
    token = SecretStr(state.vault.decrypt(encrypted).decode()) if encrypted else fallback
    return bool(enabled and token), token, True, "saved" if encrypted else "environment" if fallback else "none"


@asynccontextmanager
async def open_bot(state):
    # Keep the optional dependency out of API-only startup.
    from app.interfaces.discord_bot import AtlasBot
    async with AtlasBot(state) as bot:
        yield bot


class CommandSyncError(Exception):
    pass


def diagnose(error):
    import aiohttp
    import discord

    if isinstance(error, discord.LoginFailure) or getattr(error, "code", None) == 4004:
        return "invalid_token", "Replace the Discord bot token in Integrations.", False
    if isinstance(error, discord.PrivilegedIntentsRequired) or getattr(error, "code", None) in {4013, 4014}:
        return "gateway_intents", "Review the bot’s gateway intents in the Discord Developer Portal.", False
    cause = error.__cause__ if isinstance(error, CommandSyncError) else error
    if isinstance(cause, discord.RateLimited) or getattr(cause, "status", None) == 429:
        return "rate_limit", "Discord rate limited the request. Wait before reconnecting.", True
    if isinstance(error, CommandSyncError):
        return "command_sync", "Command synchronization failed. Check the bot application and command permissions.", False
    if isinstance(error, TimeoutError):
        return "timeout", "Discord timed out. Check controller connectivity to Discord.", True
    network_error = getattr(error, "os_error", error)
    if isinstance(network_error, socket.gaierror):
        return "dns", "DNS lookup for Discord failed. Check the controller’s resolver.", True
    if isinstance(network_error, ssl.SSLError) or isinstance(error, aiohttp.ClientSSLError):
        return "tls", "TLS verification or negotiation failed. Check the controller clock and CA trust.", False
    if isinstance(error, discord.ConnectionClosed):
        return "disconnected", "The Discord gateway closed the connection.", True
    if isinstance(error, (aiohttp.ClientError, OSError, discord.GatewayNotFound)) or (
        isinstance(error, discord.HTTPException) and error.status >= 500
    ):
        return "network", "Discord is unreachable. Check outbound connectivity from the controller.", True
    return "connection_failed", "Discord connection failed. Review the bot configuration and retry.", False


class DiscordConnection:
    def __init__(self, state):
        self.state = state
        self.lock = asyncio.Lock()
        self.enabled = False
        self.has_token = False
        self.overridden = False
        self.source = "none"
        self.task = None
        self.status = "not_configured"
        self.error = None
        state.discord_bot = None

    def snapshot(self):
        bot = self.state.discord_bot
        return {
            "enabled": self.enabled, "has_token": self.has_token, "overridden": self.overridden,
            "source": self.source, "status": "ready" if bot and bot.is_ready() else self.status,
            "error": self.error,
            "install_command": (shlex.join([sys.executable, "-m", "pip", "install", "-r",
                str(Path(__file__).resolve().parents[2] / "requirements-discord.txt")])
                if self.status == "dependency_missing" else None),
        }

    async def close(self):
        task, self.task = self.task, None
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.state.discord_bot = None

    async def reload(self, config):
        await self.close()
        self.enabled, token, self.overridden, self.source = config
        self.has_token = bool(token)
        self.error = None
        self.status = "connecting" if self.enabled else "disabled" if self.has_token else "not_configured"
        if self.enabled:
            self.task = asyncio.create_task(self.run(token))

    async def connect(self, bot):
        gateway = asyncio.create_task(bot.connect(reconnect=False))
        ready = asyncio.create_task(bot.wait_until_ready())
        try:
            async with asyncio.timeout(30):
                await asyncio.wait((gateway, ready), return_when=asyncio.FIRST_COMPLETED)
                if ready.done():
                    ready.result()
            await gateway
        finally:
            for task in (gateway, ready):
                if not task.done():
                    task.cancel()
            await asyncio.gather(gateway, ready, return_exceptions=True)

    async def run(self, token):
        for attempt in range(4):
            self.error = None
            self.status = "authenticating"
            try:
                async with open_bot(self.state) as bot:
                    async with asyncio.timeout(30):
                        await bot.login(token.get_secret_value())
                    self.state.discord_bot = bot
                    self.status = "connecting"
                    await self.connect(bot)
                code, message, retry = "disconnected", "The Discord gateway closed the connection.", True
            except ImportError:
                self.status = "dependency_missing"
                self.error = "Install the optional Discord dependencies and restart the Atlas controller."
                return
            except Exception as error:
                code, message, retry = diagnose(error)
            finally:
                self.state.discord_bot = None

            self.error = message
            logger.warning("Discord connection issue [%s]", code)
            if not retry or attempt == 3:
                self.status = "failed"
                return
            self.status = "reconnecting"
            await asyncio.sleep(2 ** attempt * random.uniform(1, 1.5))
