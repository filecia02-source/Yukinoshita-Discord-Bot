import json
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

    def test_other_users_untouched(self) -> None:
        self.assertEqual(yukinoshita.d2d_done_lines(7, {"mode": "", "tasks": []}), [])

    def test_skim_and_revisi_are_both_reported_in_any_mode(self) -> None:
        self.store.set_photo_done(10, True, images=True)
        self.store.set_photo_done(10, True)  # diupload dan difoto: tetap satu item
        self.store.set_photo_done(11, True)
        self.store.set_photo_done(12, True)
        self.store.set_photo_done(12, False)  # dikembalikan ke daftar
        lines = ["Screening (2 item)", "Skim Image (1 item)", "Audit DB (2 item)"]
        for mode in ("", "full_skim", "full_revisi"):
            self.assertEqual(yukinoshita.d2d_done_lines(42, {"mode": mode, "tasks": []}), lines)
        audit = {"name": "Audit DB", "done": False, "detail": "", "skipped": False}
        self.assertEqual(yukinoshita.d2d_done_lines(42, {"mode": "full_revisi", "tasks": [audit]}), lines)
        typed = {**audit, "done": True, "detail": "106 item"}
        self.assertEqual(yukinoshita.d2d_done_lines(42, {"mode": "full_revisi", "tasks": [typed]})[-1], "Audit DB (106 item)")
        yukinoshita.mark_d2d_reported(42)
        self.assertEqual(yukinoshita.d2d_done_lines(42, {"mode": "full_revisi", "tasks": [audit]}), [])
        self.assertEqual(yukinoshita.d2d_done_lines(42, {"mode": "full_revisi", "tasks": [{**audit, "done": True}]}), ["Audit DB"])

    def test_asking_for_data_is_not_a_progress_report(self) -> None:
        with patch.object(yukinoshita, "apply_plan_commands") as apply:
            for text in ("screening berapa item hari ini", "minta data screening terbaru", "skim image kemarin mana aja"):
                self.assertIsNone(yukinoshita.try_instant_plan_update(42, text))
                self.assertFalse(yukinoshita.wants_plan_update(42, text))
            apply.assert_not_called()
        self.assertTrue(yukinoshita.wants_plan_update(42, "screening 69 item 1 jam"))

    def test_chat_gets_work_data_for_owner_only(self) -> None:
        self.assertEqual(yukinoshita.work_context_for(7, "data screening"), "")
        self.assertEqual(yukinoshita.work_context_for(None, "data screening"), "")
        with patch.object(yukinoshita, "format_plan_display", return_value="PLAN"):
            context = yukinoshita.work_context_for(42, "data screening")
        self.assertIn("Screening 2, Skim Image 1", context)
        self.assertIn("/skim", context)
        self.assertNotIn("/riset", context)
        self.assertIn(context, yukinoshita.build_system_prompt(user_id=42, include_private_context=False, work_context=context))

    def test_work_talk_only_for_owner_and_db_image_members(self) -> None:
        with patch.object(yukinoshita, "format_plan_display", return_value="PLAN"):
            self.assertNotEqual(yukinoshita.work_context_for(42, "tagih sate ke sanshitsu"), "")
            self.assertEqual(yukinoshita.work_context_for(7, "kpi hari ini"), "")
            with patch.dict("os.environ", {"DB_IMAGE_USER_IDS": "7, 8"}):
                self.assertNotEqual(yukinoshita.work_context_for(7, "kpi hari ini"), "")
        self.assertIn("jangan sangkutkan ke orang lain", yukinoshita.build_system_prompt(user_id=42, include_private_context=False))
        other = yukinoshita.build_system_prompt(user_id=9, include_private_context=False)
        self.assertIn("jangan menyinggung KPI", other)

    def test_marks_after_report_go_to_next_report(self) -> None:
        yukinoshita.mark_d2d_reported(42)
        self.assertEqual(self.store.d2d_counts(), {"checked": 0, "revision": 0, "missed": 0})
        self.store.set_meta(skim.D2D_LAST_REPORT_KEY, "2000-01-01T00:00:00+07:00")
        self.assertEqual(self.store.d2d_counts(), {"checked": 1, "revision": 2, "missed": 0})

    def test_reported_marks_are_not_carried_to_tomorrow(self) -> None:
        yukinoshita.mark_d2d_reported(42)
        record = {"mode": "full_skim", "tasks": []}
        self.assertEqual(yukinoshita.d2d_done_lines(42, record), [])

    def fill_day(self, since: str, checked: int, revision: int) -> dict:
        """Kemarin malam 1 tanda, hari ini 2 terekam sebelum jam 16:00 dan 1 sesudahnya. Hasil hitungan jam 19:00."""
        with self.store._connect() as db:
            db.execute("DELETE FROM labels")
        self.store.set_meta(skim.D2D_LAST_REPORT_KEY, since)
        for item_id, status, at in (
            (1, "revision", "2026-12-21T20:00:00+07:00"), (2, "revision", "2026-12-22T10:00:00+07:00"),
            (3, "checked", "2026-12-22T11:00:00+07:00"), (4, "checked", "2026-12-22T17:00:00+07:00"),
        ):
            self.store.save_label(item_id, status, [], at=at)
        kpi = {"work": "Screening", "checked": checked, "revision": revision, "at": "2026-12-22T16:00:00+07:00"}
        self.store.save_kpi_day("2026-12-22", "Screening", json.dumps(kpi))
        with patch.object(skim, "_now", return_value="2026-12-22T19:00:00+07:00"):
            return self.store.d2d_counts()

    def test_marks_missed_while_bot_was_off_come_from_image_review(self) -> None:
        counts = self.fill_day("2026-12-21T19:10:00+07:00", 4, 1)
        self.assertEqual(counts, {"checked": 5, "revision": 2, "missed": 3})

    def test_image_review_not_used_after_a_report_today_or_when_behind(self) -> None:
        counts = self.fill_day("2026-12-22T12:00:00+07:00", 4, 1)
        self.assertEqual(counts, {"checked": 1, "revision": 0, "missed": 0})
        counts = self.fill_day("2026-12-21T19:10:00+07:00", 0, 0)
        self.assertEqual(counts, {"checked": 2, "revision": 2, "missed": 0})

    def test_audit_db_comes_from_image_review(self) -> None:
        """Revisi kelar di Image Review jam 16:00 = 111. Catatan extension: 2 item sebelum jam itu, 1 sesudahnya."""
        with self.store._connect() as db:
            db.execute("DELETE FROM labels")
        self.store.set_meta(skim.D2D_LAST_REPORT_KEY, "2026-12-21T19:10:00+07:00")
        for item_id, at in ((10, "10:00"), (11, "11:00"), (12, "17:00")):
            with patch.object(skim, "_now", return_value=f"2026-12-22T{at}:00+07:00"):
                self.store.set_photo_done(item_id, True, images=True)
        kpi = {"work": "Screening", "revised": 111, "revised_target": 125, "at": "2026-12-22T16:00:00+07:00"}
        self.store.save_kpi_day("2026-12-22", "Screening", json.dumps(kpi))
        with patch.object(skim, "_now", return_value="2026-12-22T19:00:00+07:00"):
            self.assertEqual(self.store.d2d_revised(), 112)
            self.assertEqual(yukinoshita.d2d_done_lines(42, {"mode": "full_revisi", "tasks": []}), ["Audit DB (112 item)"])
            # Sudah ada laporan hari ini: angka harian Image Review tidak bisa dipotong per jam.
            self.store.set_meta(skim.D2D_LAST_REPORT_KEY, "2026-12-22T12:00:00+07:00")
            self.assertEqual(self.store.d2d_revised(), 1)

    def test_late_mark_does_not_replace_newer_one(self) -> None:
        self.store.save_label(1, "checked", [], at="2020-01-01T00:00:00+07:00")
        self.assertEqual(self.store.count_marks("2000", "9999"), {"checked": 1, "revision": 2})
