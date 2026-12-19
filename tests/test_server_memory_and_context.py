import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from yukinoshita_bot import bot as yukinoshita


class ServerGeneralMemoryTests(unittest.TestCase):
    def test_miria_ss_guild_is_excluded_from_general_server_memory(self) -> None:
        self.assertFalse(yukinoshita.is_general_server_memory_guild(None))
        self.assertFalse(
            yukinoshita.is_general_server_memory_guild(yukinoshita.MIRIA_SS_GUILD_ID)
        )
        self.assertTrue(yukinoshita.is_general_server_memory_guild(999888777666))

    def test_server_memories_are_isolated_per_guild_and_formatted(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            mem_file = Path(tmpdir) / "server_memories.json"
            with patch.object(yukinoshita, "SERVER_MEMORY_FILE", mem_file):
                yukinoshita.add_server_member_memories(
                    111, 10, "Budi", ["suka kopi", "main Valorant"]
                )
                yukinoshita.add_server_member_memories(
                    111, 20, "Sari", ["anak desain"]
                )
                yukinoshita.add_server_member_memories(
                    222, 30, "Andi", ["server lain"]
                )

                ctx_111 = yukinoshita.format_server_member_memories_context(
                    111, speaker_id=20
                )
                ctx_222 = yukinoshita.format_server_member_memories_context(222)

                self.assertIn("**Sari** (pembicara saat ini): anak desain", ctx_111)
                self.assertIn("**Budi**: suka kopi; main Valorant", ctx_111)
                self.assertNotIn("Andi", ctx_111)
                self.assertIn("**Andi**: server lain", ctx_222)
                self.assertNotIn("Budi", ctx_222)

                # Miria SS guild must never be stored
                added_miria = yukinoshita.add_server_member_memories(
                    yukinoshita.MIRIA_SS_GUILD_ID, 10, "Budi", ["should not save"]
                )
                self.assertEqual(added_miria, [])

    def test_extract_and_apply_tags_saves_and_strips_server_memory_tag(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            mem_file = Path(tmpdir) / "server_memories.json"
            with patch.object(yukinoshita, "SERVER_MEMORY_FILE", mem_file):
                raw = (
                    "Oke, salam kenal ya.\n"
                    "[SIMPAN_MEMORI_SERVER] suka anime slice of life | kuliah TI [/SIMPAN_MEMORI_SERVER]"
                )
                cleaned, _, _ = yukinoshita.extract_and_apply_tags(
                    user_id=55,
                    raw_text=raw,
                    guild_id=777,
                    user_display_name="Raka",
                )
                self.assertEqual(cleaned, "Oke, salam kenal ya.")
                stored = yukinoshita.get_server_member_memories(777)
                self.assertIn("55", stored)
                self.assertEqual(
                    stored["55"]["facts"],
                    ["suka anime slice of life", "kuliah TI"],
                )


class RecentChannelContextTests(unittest.IsolatedAsyncioTestCase):
    async def test_fetch_recent_channel_context_returns_chronological_messages(self) -> None:
        msgs = [
            SimpleNamespace(
                author=SimpleNamespace(display_name="Sari"),
                content="eh nanti malam jadi mabar?",
                attachments=[],
            ),
            SimpleNamespace(
                author=SimpleNamespace(display_name="Budi"),
                content="gas jam 8",
                attachments=[],
            ),
        ]

        class FakeChannel:
            async def history(self, limit=12, before=None):
                for m in msgs:
                    yield m

        ctx = await yukinoshita.fetch_recent_channel_context(
            FakeChannel(), before_message=SimpleNamespace(id=999), limit=12
        )
        self.assertEqual(
            ctx,
            "Budi: gas jam 8\nSari: eh nanti malam jadi mabar?",
        )


if __name__ == "__main__":
    unittest.main()
