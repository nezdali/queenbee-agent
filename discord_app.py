"""Discord slash-command adapter for Queen Bee."""

import asyncio
import logging
import os

import discord
from discord import app_commands

from services.messaging_channels import PersonalChat, parse_user_map

logger = logging.getLogger(__name__)
MAX_REPLY_LENGTH = 1900


def _required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise ValueError(f"{name} must be configured")
    return value


def _split_reply(text: str) -> list[str]:
    parts = []
    while len(text) > MAX_REPLY_LENGTH:
        split_at = text.rfind("\n", 0, MAX_REPLY_LENGTH + 1)
        if split_at < MAX_REPLY_LENGTH // 2:
            split_at = MAX_REPLY_LENGTH
        parts.append(text[:split_at])
        text = text[split_at:].lstrip("\n")
    if text:
        parts.append(text)
    return parts or ["Queen Bee returned an empty response."]


class QueenBeeDiscordClient(discord.Client):
    def __init__(self, *, intents: discord.Intents, guild_id: int | None):
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)
        self.guild_id = guild_id

    async def setup_hook(self) -> None:
        if self.guild_id is not None:
            guild = discord.Object(id=self.guild_id)
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
        else:
            await self.tree.sync()

    async def on_ready(self) -> None:
        logger.info("Discord adapter ready as %s", self.user)


async def respond(interaction: discord.Interaction, chat: PersonalChat, text: str) -> None:
    user_key = str(interaction.user.id)
    if user_key not in chat.users:
        await interaction.response.send_message(
            "You are not authorized to use this bot.", ephemeral=True,
        )
        return
    await interaction.response.defer(ephemeral=True, thinking=True)
    try:
        reply = await chat.reply(user_key, text)
    except Exception:
        logger.exception("Queen Bee failed to process a Discord command")
        await interaction.followup.send(
            "Queen Bee could not process that request. Check the service logs.",
            ephemeral=True,
        )
        return
    for part in _split_reply(reply or "No response was produced."):
        await interaction.followup.send(part, ephemeral=True)


def create_client() -> tuple[QueenBeeDiscordClient, str]:
    token = _required("DISCORD_BOT_TOKEN")
    _required("OPENAI_API_KEY")
    users = parse_user_map(_required("DISCORD_USER_MAP"))
    intents = discord.Intents.none()
    intents.guilds = True
    guild_id = os.getenv("DISCORD_GUILD_ID", "").strip()
    if guild_id and (not guild_id.isascii() or not guild_id.isdecimal() or int(guild_id) <= 0):
        raise ValueError("DISCORD_GUILD_ID must be a positive numeric ID")
    client = QueenBeeDiscordClient(
        intents=intents, guild_id=int(guild_id) if guild_id else None,
    )
    chat = PersonalChat("discord", users)

    @client.tree.command(name="chat", description="Chat with Queen Bee.")
    @app_commands.describe(message="Your message or a >> tool request")
    async def chat_command(interaction: discord.Interaction, message: str) -> None:
        await respond(interaction, chat, message)

    @client.tree.command(name="help", description="Show Queen Bee commands.")
    async def help_command(interaction: discord.Interaction) -> None:
        await respond(interaction, chat, "/help")

    @client.tree.command(name="clear", description="Clear your Queen Bee conversation.")
    async def clear_command(interaction: discord.Interaction) -> None:
        await respond(interaction, chat, "/clear")

    @client.tree.command(name="qbcode", description="Inspect your pending generated tool.")
    async def qbcode_command(interaction: discord.Interaction) -> None:
        await respond(interaction, chat, "/qbcode")

    @client.tree.command(name="qbsave", description="Register a reviewed pending tool.")
    @app_commands.describe(sha256="Full SHA-256 shown when the tool was generated")
    async def qbsave_command(interaction: discord.Interaction, sha256: str) -> None:
        await respond(interaction, chat, f"/qbsave {sha256}")

    @client.tree.command(name="qbdiscard", description="Discard your pending generated tool.")
    async def qbdiscard_command(interaction: discord.Interaction) -> None:
        await respond(interaction, chat, "/qbdiscard")

    return client, token


async def run() -> None:
    client, token = create_client()
    await client.start(token)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run())
