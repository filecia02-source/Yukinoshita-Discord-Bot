import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from yukinoshita_bot import bot as yukinoshita


class CustomReminderTests(unittest.TestCase):
    def test_parses_relative_and_wib_clock_times(self) -> None:
        base = datetime(2026, 12, 5, 10, 0, 0, tzinfo=yukinoshita.WIB)
        self.assertEqual(
            yukinoshita.parse_reminder_time("30m", now=base),
            base + timedelta(minutes=30),
        )
        self.assertEqual(
            yukinoshita.parse_reminder_time("1j30m", now=base),
            base + timedelta(hours=1, minutes=30),
        )
        self.assertEqual(
            yukinoshita.parse_reminder_time("21:15", now=base),
            datetime(2026, 12, 5, 21, 15, 0, tzinfo=yukinoshita.WIB),
        )
        # Past clock time rolls over to next day
        self.assertEqual(
            yukinoshita.parse_reminder_time("08:00", now=base),
            datetime(2026, 12, 6, 8, 0, 0, tzinfo=yukinoshita.WIB),
        )
        self.assertIsNone(yukinoshita.parse_reminder_time("besok pagi", now=base))

    def test_persists_and_pops_due_reminders(self) -> None:
        base = datetime(2026, 12, 5, 10, 0, 0, tzinfo=yukinoshita.WIB)
        with tempfile.TemporaryDirectory() as tmpdir:
            rem_file = Path(tmpdir) / "custom_reminders.json"
            with patch.object(yukinoshita, "CUSTOM_REMINDERS_FILE", rem_file):
                yukinoshita.add_custom_reminder(
                    user_id=123,
                    channel_id=456,
                    guild_id=789,
                    due_at=base + timedelta(minutes=5),
                    message="Cek build",
                )
                yukinoshita.add_custom_reminder(
                    user_id=123,
                    channel_id=456,
                    guild_id=789,
                    due_at=base + timedelta(hours=2),
                    message="Meeting",
                )
                due = yukinoshita.pop_due_custom_reminders(now=base + timedelta(minutes=10))
                self.assertEqual(len(due), 1)
                self.assertEqual(due[0]["message"], "Cek build")
                # Second pop at same time returns empty
                self.assertEqual(
                    yukinoshita.pop_due_custom_reminders(now=base + timedelta(minutes=10)),
                    [],
                )


class ActiveServerMentionTests(unittest.TestCase):
    def test_unwraps_backticks_and_resolves_member_names(self) -> None:
        guild = SimpleNamespace(
            members=[
                SimpleNamespace(
                    id=635446150236995595,
                    display_name="ShinW",
                    global_name="ShinW",
                    name="shinw",
                )
            ]
        )
        txt1, am1 = yukinoshita._prepare_server_mentions("Halo `<@635446150236995595>`", guild)
        self.assertEqual(txt1, "Halo <@635446150236995595>")
        self.assertEqual([u.id for u in am1.users], [635446150236995595])
        self.assertFalse(am1.everyone)
        self.assertFalse(am1.roles)

        txt2, am2 = yukinoshita._prepare_server_mentions("Panggil @ShinW ya", guild)
        self.assertEqual(txt2, "Panggil <@635446150236995595> ya")
        self.assertEqual([u.id for u in am2.users], [635446150236995595])


if __name__ == "__main__":
    unittest.main()
