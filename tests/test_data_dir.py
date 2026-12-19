import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yukinoshita_bot import bot as yukinoshita


class PrepareDataDirTests(unittest.TestCase):
    def test_moves_legacy_files_without_overwriting_new_ones(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            base = Path(tmpdir)
            data = base / "data"
            data.mkdir()
            (base / "daily_plans.json").write_text("lama", encoding="utf-8")
            (base / "chat_history.json").write_text("lama", encoding="utf-8")
            (data / "chat_history.json").write_text("baru", encoding="utf-8")
            with (
                patch.object(yukinoshita, "BASE_DIR", base),
                patch.object(yukinoshita, "DATA_DIR", data),
                patch.object(yukinoshita, "PLANS_FILE", data / "daily_plans.json"),
                patch.object(yukinoshita, "CHAT_HISTORY_FILE", data / "chat_history.json"),
                patch.object(yukinoshita, "MEMORY_FILE", data / "long_term_memory.json"),
                patch.object(yukinoshita, "SERVER_MEMORY_FILE", data / "server_memories.json"),
                patch.object(yukinoshita, "CUSTOM_REMINDERS_FILE", data / "custom_reminders.json"),
            ):
                yukinoshita.prepare_data_dir()

            self.assertEqual((data / "daily_plans.json").read_text(encoding="utf-8"), "lama")
            self.assertFalse((base / "daily_plans.json").exists())
            self.assertEqual((data / "chat_history.json").read_text(encoding="utf-8"), "baru")


if __name__ == "__main__":
    unittest.main()
