from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yukinoshita_bot.bot_telemetry import BotTelemetry


class BotTelemetryTests(unittest.TestCase):
    def test_writes_aggregated_usage_and_key_labels_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with patch.dict(
                os.environ,
                {"APPDATA": directory, "REA_DATA_DIR": ""},
                clear=False,
            ):
                telemetry = BotTelemetry(
                    bot="yukinoshita",
                    provider="Gemini",
                    model="model-a",
                    api_key_count=3,
                )
                telemetry.record_request(
                    success=True,
                    model="model-b",
                    key_index=2,
                    usage={"input_tokens": 25, "output_tokens": 9},
                    online=True,
                    discord_connected=True,
                )

                path = (
                    Path(directory)
                    / "Rea Quick Chat"
                    / "bot-status"
                    / "yukinoshita.json"
                )
                document = json.loads(path.read_text(encoding="utf-8"))
                self.assertEqual(document["model"], "model-b")
                self.assertEqual(document["api_key_count"], 3)
                self.assertEqual(document["active_key_index"], 2)
                self.assertEqual(document["input_tokens"], 25)
                self.assertEqual(document["output_tokens"], 9)
                self.assertNotIn("api_key", document)


if __name__ == "__main__":
    unittest.main()
