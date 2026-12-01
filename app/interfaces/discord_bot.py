"""Discord slash command adapter. Guild replies are visible only to the caller."""
import asyncio
import logging
from contextlib import asynccontextmanager
from functools import partial

import discord
from discord import app_commands
from fastapi import HTTPException

from app.api.chat import generate
from app.api.jobs import Task, enqueue
from app.core.team import principal, row

logger = logging.getLogger("uvicorn.error.atlas.discord")


async def scope(state, discord_id, channel_id, in_guild):
    user = await principal(state.db, "discord", str(discord_id))
    pid = None
    if in_guild:
        project = await row(state.db, "SELECT id FROM projects WHERE discord_channel=?", (str(channel_id),))
        if not project:
            raise HTTPException(404, "This channel is not linked to an Atlas project.")
        pid = project[0]
    return user, pid


async def ask(state, discord_id, channel_id, in_guild, prompt, tools):
    user, pid = await scope(state,discord_id,channel_id,in_guild)
    if not prompt.strip() or len(prompt) > 16000:
        raise HTTPException(422, "Enter a prompt of 1 to 16,000 characters.")
    answer = await state.team.converse(user, pid, prompt.strip(), tools, partial(generate, state, user=user, pid=pid))
    if answer.write_proposals:
        return answer.reply + "\nReview file proposals in Atlas: " + ", ".join(answer.write_proposals)
    return answer.reply


class AtlasBot(discord.Client):
    def __init__(self, state):
        super().__init__(intents=discord.Intents.none(), allowed_mentions=discord.AllowedMentions.none())
        self.tree = app_commands.CommandTree(self)

        @self.tree.command(name="atlas", description="Ask Atlas privately or in a linked project channel")
        @app_commands.allowed_contexts(guilds=True, dms=True, private_channels=False)
        async def atlas(interaction: discord.Interaction, prompt: str, use_tools: bool = False):
            if interaction.guild_id is None and not isinstance(interaction.channel, discord.DMChannel):
                await interaction.response.send_message("Use a direct message or a linked project channel.", ephemeral=True)
                return
            private_reply = interaction.guild_id is not None
            await interaction.response.defer(ephemeral=private_reply, thinking=True)
            try:
                reply = await ask(state, interaction.user.id, interaction.channel_id, private_reply,
                                  prompt, use_tools)
            except HTTPException as exc:
                reply = str(exc.detail)
            except Exception:
                logger.error("Discord command failed")
                reply = "Atlas could not complete this request."
            for start in range(0, len(reply), 1900):
                await interaction.followup.send(reply[start:start+1900], ephemeral=private_reply,
                                               suppress_embeds=True)

        @self.tree.command(name="atlas_job", description="Queue a background task and DM me its status")
        @app_commands.allowed_contexts(guilds=True, dms=True, private_channels=False)
        async def atlas_job(interaction: discord.Interaction, prompt: str, use_tools: bool = False):
            guild = interaction.guild_id is not None
            if not guild and not isinstance(interaction.channel, discord.DMChannel):
                await interaction.response.send_message("Use a DM or a linked project channel.", ephemeral=True)
                return
            await interaction.response.defer(ephemeral=guild, thinking=True)
            try:
                user, pid = await scope(state, interaction.user.id, interaction.channel_id, guild)
                if not 1 <= len(prompt.strip()) <= 16000:
                    raise HTTPException(422, "Enter a prompt of 1 to 16,000 characters.")
                record = await enqueue(state,user,Task(prompt=prompt,project_id=pid,use_tools=use_tools,notify_discord=True))
                reply = f"Queued job {record['id']}. Atlas will DM you when it needs review or finishes."
            except HTTPException as exc:
                reply = str(exc.detail)
            await interaction.followup.send(reply,ephemeral=guild)

    async def setup_hook(self):
        await self.tree.sync()


@asynccontextmanager
async def connected(state, token):
    async with AtlasBot(state) as bot:
        await bot.login(token.get_secret_value())
        async def gateway():
            try:
                await bot.connect(reconnect=True)
            except Exception:
                logger.error("Discord gateway stopped. Check credentials and restart the controller.")

        task = asyncio.create_task(gateway())
        state.discord_bot = bot
        try:
            yield
        finally:
            await bot.close()
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
