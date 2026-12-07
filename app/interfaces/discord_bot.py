"""Discord commands and opt-in text conversations with private replies."""
import logging
import re
from functools import partial

import discord
from discord import app_commands
from fastapi import HTTPException

from app.api.chat import generate
from app.api.jobs import Task, enqueue
from app.core.team import principal, row
from app.core.discord_identity import redeem
from app.core.discord_connection import CommandSyncError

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


async def may_deliver(state, discord_id, channel_id, in_guild, uid, pid):
    try:
        mapped, current_project = await scope(state, discord_id, channel_id, in_guild)
        if mapped.id != uid or current_project != pid:
            return False
        current = await state.team.access(uid, pid)
        current.require("owner", "admin", "member")
        return True
    except HTTPException:
        return False


async def ask_scoped(state, user, pid, prompt, tools):
    if not prompt.strip() or len(prompt) > 16000:
        raise HTTPException(422, "Enter a prompt of 1 to 16,000 characters.")
    answer = await state.team.converse(user, pid, prompt.strip(), tools, partial(generate, state, user=user, pid=pid),
                                       model_limit=state.execution.input_tokens, timeout=state.execution.interactive_timeout)
    if answer.write_proposals:
        return answer.reply + "\nReview file proposals in Atlas: " + ", ".join(answer.write_proposals)
    return answer.reply


def reply_chunks(reply):
    # Count UTF-16 units while keeping whole Unicode characters.
    while reply:
        end = 0
        size = 0
        while end < len(reply):
            size += 2 if ord(reply[end]) > 0xFFFF else 1
            if size > 1900:
                break
            end += 1
        if end < len(reply):
            line_break = reply.rfind("\n", 950, end)
            word_break = reply.rfind(" ", 950, end)
            if line_break >= 0:
                end = line_break + 1
            elif word_break >= 0:
                end = word_break + 1
        yield reply[:end]
        reply = reply[end:]


class AtlasBot(discord.Client):
    def __init__(self, state):
        self.connection = state.discord
        self.atlas_state = state
        self.message_mode = self.connection.message_mode
        intents = discord.Intents.none()
        intents.dm_messages = self.message_mode != "slash"
        intents.guilds = intents.guild_messages = self.message_mode == "mentions"
        super().__init__(intents=intents, allowed_mentions=discord.AllowedMentions.none())
        self.tree = app_commands.CommandTree(self)

        @self.tree.command(name="atlas", description="Ask Atlas privately or in a linked project channel")
        @app_commands.allowed_contexts(guilds=True, dms=True, private_channels=False)
        async def atlas(interaction: discord.Interaction, prompt: str, use_tools: bool = False):
            if interaction.guild_id is None and not isinstance(interaction.channel, discord.DMChannel):
                await interaction.response.send_message("Use a direct message or a linked project channel.", ephemeral=True)
                return
            private_reply = interaction.guild_id is not None
            await interaction.response.defer(ephemeral=private_reply, thinking=True)
            identity = None
            try:
                user, pid = await scope(state, interaction.user.id, interaction.channel_id, private_reply)
                reply = await ask_scoped(state, user, pid, prompt, use_tools)
                identity = (user.id, pid)
            except HTTPException as exc:
                reply = str(exc.detail)
            except Exception:
                logger.error("Discord command failed")
                reply = "Atlas could not complete this request."
            for chunk in reply_chunks(reply):
                if identity and not await may_deliver(state, interaction.user.id, interaction.channel_id,
                                                      private_reply, *identity):
                    return
                await interaction.followup.send(chunk, ephemeral=private_reply,
                                               suppress_embeds=True)

        @self.tree.command(name="atlas_link", description="Verify a Discord link code from your Atlas account")
        @app_commands.allowed_contexts(guilds=False, dms=True, private_channels=False)
        async def atlas_link(interaction: discord.Interaction, code: str):
            if interaction.guild_id is not None or not isinstance(interaction.channel, discord.DMChannel):
                await interaction.response.send_message("Use a direct message with the Atlas bot.", ephemeral=True)
                return
            await interaction.response.defer(thinking=True)
            try:
                await redeem(state.team, str(interaction.user.id), code.strip())
            except HTTPException as error:
                await interaction.followup.send(str(error.detail), suppress_embeds=True)
                return
            await interaction.followup.send("Discord linked. Return to Atlas and refresh your link status.", suppress_embeds=True)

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

    async def on_message(self, message):
        if self.message_mode == "slash" or message.author.bot or message.webhook_id or message.is_system():
            return
        in_guild = message.guild is not None
        prompt = message.content.strip()
        if in_guild:
            if (self.message_mode != "mentions" or not isinstance(message.channel, discord.TextChannel)
                    or self.user is None or all(user.id != self.user.id for user in message.mentions)):
                return
            prompt = re.sub(rf"<@!?{self.user.id}>", "", prompt).strip()
        elif not isinstance(message.channel, discord.DMChannel):
            return

        author_id = message.author.id
        if not self.connection.begin_message(message.id, author_id):
            return
        try:
            await self.respond_to_message(message, prompt, in_guild)
        except discord.Forbidden:
            # A closed DM channel must never cause a public fallback.
            logger.info("Discord message reply unavailable")
        except discord.HTTPException:
            logger.warning("Discord message delivery failed")
        finally:
            self.connection.message_tasks.pop(author_id, None)

    async def respond_to_message(self, message, prompt, in_guild):
        state = self.atlas_state
        author_id = message.author.id
        channel_id = message.channel.id
        try:
            user, pid = await scope(state, author_id, channel_id, in_guild)
            current = await state.team.access(user.id, pid)
            current.require("owner", "admin", "member")
        except HTTPException:
            if not in_guild:
                await message.channel.send("Ask your Atlas administrator to link your Discord account and verify your access.")
            return

        destination = await message.author.create_dm() if in_guild else message.channel
        if not prompt or len(prompt) > 16000:
            await destination.send("Send a text prompt of 1 to 16,000 characters.")
            return

        try:
            async with destination.typing():
                reply = await ask_scoped(state, user, pid, prompt, False)
        except HTTPException as error:
            reply = str(error.detail)
        except Exception:
            logger.warning("Discord message inference failed")
            reply = "Atlas could not complete this request."

        for chunk in reply_chunks(reply):
            # Mapping, project binding and membership may change during inference or delivery.
            if not await may_deliver(state, author_id, channel_id, in_guild, user.id, pid):
                return
            await destination.send(chunk, suppress_embeds=True)

    async def setup_hook(self):
        self.connection.status = "synchronizing"
        try:
            await self.tree.sync()
        except Exception as error:
            raise CommandSyncError from error
