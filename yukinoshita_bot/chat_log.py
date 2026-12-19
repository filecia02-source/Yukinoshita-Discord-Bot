from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

import discord

BotId = Literal["rea", "yukinoshita"]
LogRole = Literal["user", "assistant"]
LogSource = Literal["live", "discord_history", "saved_history"]


@dataclass(frozen=True, slots=True)
class ChatLogMessage:
    bot_id: BotId
    guild_id: str
    guild_name: str
    channel_id: str
    channel_name: str
    author_id: str
    author_name: str
    role: LogRole
    content: str
    created_at: int
    discord_message_id: str | None = None
    source: LogSource = "live"


def _database_path() -> Path:
    configured = os.environ.get("REA_CHAT_LOG_DB", "").strip()
    if configured:
        return Path(configured)
    data_directory = os.environ.get("REA_DATA_DIR", "").strip()
    if data_directory:
        return Path(data_directory) / "rea-quickchat.sqlite3"
    app_data = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    return app_data / "Rea Quick Chat" / "rea-quickchat.sqlite3"


class ChatLogStore:
    def __init__(self) -> None:
        path = _database_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        self._connection = sqlite3.connect(path, timeout=15)
        self._connection.execute("PRAGMA busy_timeout = 15000")
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.execute(
            """
            CREATE TABLE IF NOT EXISTS bot_chat_logs (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              bot_id TEXT NOT NULL CHECK (bot_id IN ('rea', 'yukinoshita')),
              guild_id TEXT NOT NULL DEFAULT '',
              guild_name TEXT NOT NULL DEFAULT '',
              channel_id TEXT NOT NULL,
              channel_name TEXT NOT NULL DEFAULT '',
              author_id TEXT NOT NULL DEFAULT '',
              author_name TEXT NOT NULL DEFAULT '',
              role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
              content TEXT NOT NULL,
              created_at INTEGER NOT NULL,
              discord_message_id TEXT,
              source TEXT NOT NULL CHECK (
                source IN ('live', 'discord_history', 'saved_history')
              )
            )
            """
        )
        self._connection.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS bot_chat_logs_discord_message_idx
            ON bot_chat_logs (bot_id, discord_message_id)
            WHERE discord_message_id IS NOT NULL
            """
        )
        self._connection.execute(
            """
            CREATE INDEX IF NOT EXISTS bot_chat_logs_bot_created_idx
            ON bot_chat_logs (bot_id, created_at DESC, id DESC)
            """
        )

    def add_many(self, messages: Iterable[ChatLogMessage]) -> int:
        rows = [
            (
                item.bot_id,
                item.guild_id,
                item.guild_name,
                item.channel_id,
                item.channel_name,
                item.author_id,
                item.author_name,
                item.role,
                item.content,
                item.created_at,
                item.discord_message_id,
                item.source,
            )
            for item in messages
            if item.content.strip()
        ]
        if not rows:
            return 0
        before = self._connection.total_changes
        with self._connection:
            self._connection.executemany(
                """
                INSERT OR IGNORE INTO bot_chat_logs (
                  bot_id, guild_id, guild_name, channel_id, channel_name,
                  author_id, author_name, role, content, created_at,
                  discord_message_id, source
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        return self._connection.total_changes - before

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> ChatLogStore:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def _as_log_message(
    message: discord.Message,
    bot_user_id: int,
    *,
    source: LogSource,
) -> ChatLogMessage:
    guild = message.guild
    author = message.author
    return ChatLogMessage(
        bot_id="yukinoshita",
        guild_id=str(guild.id) if guild else "",
        guild_name=guild.name if guild else "DM",
        channel_id=str(message.channel.id),
        channel_name=getattr(message.channel, "name", "Direct Message"),
        author_id=str(author.id),
        author_name=getattr(author, "display_name", author.name),
        role="assistant" if author.id == bot_user_id else "user",
        content=message.content,
        created_at=int(message.created_at.timestamp() * 1000),
        discord_message_id=str(message.id),
        source=source,
    )


async def import_discord_history(client: discord.Client) -> tuple[int, int]:
    if client.user is None:
        raise RuntimeError("Bot belum terhubung ke Discord.")

    channels: dict[int, object] = {}
    inaccessible = 0
    for guild in client.guilds:
        for channel in guild.channels:
            if hasattr(channel, "history"):
                channels[channel.id] = channel
            archived_threads = getattr(channel, "archived_threads", None)
            if not callable(archived_threads):
                continue
            for options in (
                {"limit": None},
                {"limit": None, "private": True, "joined": True},
            ):
                try:
                    async for thread in archived_threads(**options):
                        channels[thread.id] = thread
                except discord.Forbidden:
                    imported += store.add_many(pending)
                    inaccessible += 1
                except discord.HTTPException:
                    imported += store.add_many(pending)
                    inaccessible += 1
        for thread in guild.threads:
            channels[thread.id] = thread
    for channel in client.private_channels:
        if hasattr(channel, "history"):
            channels[channel.id] = channel

    imported = 0
    with ChatLogStore() as store:
        for channel in channels.values():
            history = getattr(channel, "history", None)
            if not callable(history):
                continue
            bot_message_ids: set[int] = set()
            triggered_message_ids: set[int] = set()
            conversation_active = False
            last_triggered_at: datetime | None = None
            pending: list[ChatLogMessage] = []
            try:
                async for message in history(limit=None, oldest_first=True):
                    if message.author.id == client.user.id:
                        bot_message_ids.add(message.id)
                        within_reply_window = (
                            conversation_active
                            and last_triggered_at is not None
                            and (message.created_at - last_triggered_at).total_seconds()
                            <= 300
                        )
                        is_command_reply = (
                            getattr(message, "interaction_metadata", None) is not None
                        )
                        if (
                            within_reply_window
                            or is_command_reply
                            or (
                                message.reference is not None
                                and message.reference.message_id
                                in triggered_message_ids
                            )
                        ):
                            pending.append(
                                _as_log_message(
                                    message,
                                    client.user.id,
                                    source="discord_history",
                                )
                            )
                        continue

                    reference_id = (
                        message.reference.message_id
                        if message.reference is not None
                        else None
                    )
                    is_dm = isinstance(message.channel, discord.DMChannel)
                    is_trigger = (
                        is_dm
                        or client.user.id in message.raw_mentions
                        or reference_id in bot_message_ids
                    )
                    conversation_active = is_trigger
                    if is_trigger:
                        last_triggered_at = message.created_at
                        triggered_message_ids.add(message.id)
                        pending.append(
                            _as_log_message(
                                message,
                                client.user.id,
                                source="discord_history",
                            )
                        )
                    if len(pending) >= 500:
                        imported += store.add_many(pending)
                        pending.clear()
                imported += store.add_many(pending)
            except discord.Forbidden:
                inaccessible += 1
            except discord.HTTPException:
                inaccessible += 1
    return imported, inaccessible


def import_saved_histories(
    histories: dict[tuple[int, int], list[dict[str, str]]],
    bot_user: discord.ClientUser | None,
    client: discord.Client,
) -> int:
    if bot_user is None:
        raise RuntimeError("Bot belum terhubung ke Discord.")

    messages: list[ChatLogMessage] = []
    for (channel_id, user_id), turns in histories.items():
        channel = client.get_channel(channel_id)
        guild = getattr(channel, "guild", None)
        author = client.get_user(user_id)
        for index, turn in enumerate(turns):
            role = "assistant" if turn.get("role") == "model" else "user"
            messages.append(
                ChatLogMessage(
                    bot_id="yukinoshita",
                    guild_id=str(guild.id) if guild else "",
                    guild_name=guild.name if guild else "DM",
                    channel_id=str(channel_id),
                    channel_name=getattr(channel, "name", "Channel lama"),
                    author_id=str(bot_user.id if role == "assistant" else user_id),
                    author_name=(
                        bot_user.display_name
                        if role == "assistant"
                        else getattr(author, "display_name", f"User {user_id}")
                    ),
                    role=role,
                    content=turn.get("text", ""),
                    created_at=0,
                    discord_message_id=f"saved:{channel_id}:{user_id}:{index}",
                    source="saved_history",
                )
            )
    with ChatLogStore() as store:
        return store.add_many(messages)
