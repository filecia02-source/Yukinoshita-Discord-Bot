import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from yukinoshita_bot import bot as yukinoshita
from yukinoshita_bot import skim_agent as skim


class D2DSkimTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "skim.sqlite3"
        self.store = skim.SkimStore(self.db)
        for item_id, status in ((1, "revision"), (2, "revision"), (3, "checked")):
            self.store.save_label(item_id, status, [])
        self.patches = [
            patch.object(yukinoshita, "SKIM_DB_FILE", self.db),
            patch.object(yukinoshita, "get_configured_owner_id", lambda: 42),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self) -> None:
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_counts_fill_screening_and_skim_image(self) -> None:
        record = {"mode": "full_skim", "tasks": [
            {"name": "Screening", "done": False, "detail": "", "skipped": False},
            {"name": "Skim Image", "done": False, "detail": "", "skipped": False},
            {"name": "Arrival EMS", "done": True, "detail": "7 item", "skipped": False},
        ]}
        self.assertEqual(
            yukinoshita.d2d_done_lines(42, record),
            ["Screening (2 item)", "Skim Image (1 item)", "Arrival EMS (7 item)"],
        )

    def test_manual_count_wins_and_no_plan_still_reports(self) -> None:
        record = {"mode": "full_skim", "tasks": [
            {"name": "Screening", "done": True, "detail": "10 item", "skipped": False},
        ]}
        self.assertEqual(yukinoshita.d2d_done_lines(42, record), ["Skim Image (1 item)", "Screening (10 item)"])
        self.assertEqual(yukinoshita.d2d_done_lines(42, {"mode": "", "tasks": []}),
                         ["Screening (2 item)", "Skim Image (1 item)"])

    def test_other_users_and_full_revisi_untouched(self) -> None:
        self.assertEqual(yukinoshita.d2d_done_lines(7, {"mode": "", "tasks": []}), [])
        self.assertEqual(yukinoshita.d2d_done_lines(42, {"mode": "full_revisi", "tasks": []}), [])

    def test_marks_after_report_go_to_next_report(self) -> None:
        yukinoshita.mark_d2d_reported(42)
        self.assertEqual(self.store.count_marks(*self.store.d2d_window()), {"checked": 0, "revision": 0})
        self.store.set_meta(skim.D2D_LAST_REPORT_KEY, "2000-01-01T00:00:00+07:00")
        self.assertEqual(self.store.count_marks(*self.store.d2d_window()), {"checked": 1, "revision": 2})

    def test_full_revisi_day_does_not_carry_marks_to_tomorrow(self) -> None:
        # Loop jam 19:00 memanggil mark_d2d_reported untuk hari Full Revisi walau tidak ada laporan.
        yukinoshita.mark_d2d_reported(42)
        record = {"mode": "full_skim", "tasks": []}
        self.assertEqual(yukinoshita.d2d_done_lines(42, record), [])
