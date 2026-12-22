import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import discord

from yukinoshita_bot import chat_log
from yukinoshita_bot.chat_log import ChatLogMessage, ChatLogStore
from yukinoshita_bot.bot import strip_source_footer


class ChatLogStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.previous_database = os.environ.get("YUKINOSHITA_CHAT_LOG_DB")
        os.environ["YUKINOSHITA_CHAT_LOG_DB"] = str(
            Path(self.directory.name) / "chat_log.sqlite3"
        )

    def tearDown(self) -> None:
        if self.previous_database is None:
            os.environ.pop("YUKINOSHITA_CHAT_LOG_DB", None)
        else:
            os.environ["YUKINOSHITA_CHAT_LOG_DB"] = self.previous_database
        self.directory.cleanup()

    def test_external_message_ids_make_discord_import_idempotent(self) -> None:
        answer = (
            "Jawaban utama.\n\n**Sumber Referensi:**\n"
            "• [Situs resmi](<https://example.com>)"
        )
        entry = ChatLogMessage(
            bot_id="yukinoshita",
            guild_id="1",
            guild_name="Server",
            channel_id="2",
            channel_name="general",
            author_id="3",
            author_name="Mir",
            role="user",
            content=answer,
            created_at=100,
            discord_message_id="message-1",
            source="discord_history",
        )

        with ChatLogStore() as store:
            self.assertEqual(store.add_many([entry]), 1)
            self.assertEqual(store.add_many([entry]), 0)

        database = sqlite3.connect(os.environ["YUKINOSHITA_CHAT_LOG_DB"])
        try:
            row = database.execute(
                "SELECT COUNT(*), content FROM bot_chat_logs WHERE discord_message_id = ?",
                ("message-1",),
            ).fetchone()
        finally:
            database.close()
        self.assertEqual(row[0], 1)
        self.assertEqual(row[1], answer)
        self.assertEqual(strip_source_footer(answer), "Jawaban utama.")


class ImportArchivedThreadTests(unittest.IsolatedAsyncioTestCase):
    async def test_forbidden_archive_does_not_stop_import(self) -> None:
        async def denied(**_):
            raise discord.Forbidden(MagicMock(status=403, reason="x"), "x")
            yield

        async def empty(**_):
            return
            yield

        channel = SimpleNamespace(id=1, history=empty, archived_threads=denied)
        guild = SimpleNamespace(channels=[channel], threads=[])
        client = SimpleNamespace(user=SimpleNamespace(id=9), guilds=[guild], private_channels=[])
        store = MagicMock()
        store.return_value.__enter__.return_value.add_many.return_value = 0
        with patch.object(chat_log, "ChatLogStore", store):
            self.assertEqual(await chat_log.import_discord_history(client), (0, 2))


if __name__ == "__main__":
    unittest.main()
