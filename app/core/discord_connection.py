"""Manage the optional Discord client independently of controller startup."""
import asyncio
import logging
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


class DiscordConnection:
    def __init__(self, state):
        self.state = state
        self.lock = asyncio.Lock()
        self.enabled = False
        self.has_token = False
        self.overridden = False
        self.source = "none"
        self.task = None
        self.status = "disabled"
        state.discord_bot = None

    def snapshot(self):
        bot = self.state.discord_bot
        return {
            "enabled": self.enabled, "has_token": self.has_token, "overridden": self.overridden,
            "source": self.source, "status": "ready" if bot and bot.is_ready() else self.status,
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
        self.status = "connecting" if self.enabled else "disabled"
        if self.enabled:
            self.task = asyncio.create_task(self.run(token))

    async def run(self, token):
        try:
            async with open_bot(self.state) as bot:
                async with asyncio.timeout(30):
                    await bot.login(token.get_secret_value())
                self.state.discord_bot = bot
                self.status = "disconnected"
                await bot.connect(reconnect=True)
                self.status = "failed"
        except ImportError:
            self.status = "dependency_missing"
        except Exception:
            self.status = "failed"
            logger.warning("Discord connection failed")
        finally:
            self.state.discord_bot = None
