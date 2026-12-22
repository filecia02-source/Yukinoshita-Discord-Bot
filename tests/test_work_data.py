import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from yukinoshita_bot import skim_agent as skim
from yukinoshita_bot import work_data

from tests.test_skim_agent import card

NOW = datetime(2026, 12, 22, 15, 0, tzinfo=skim.WIB)


def item(item_id: int, name: str, category: str) -> skim.SkimItem:
    return skim.parse_item(card(item_id, name=name, category=category))


class WorkDataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = skim.SkimStore(Path(self.tmp.name) / "s.db")
        self.at("2026-12-21T10:00:00+07:00", item(1001, "Badge Miku", "Badge"), "revision", ["front_image"])
        self.at("2026-12-22T10:00:00+07:00", item(1002, "Keychain Zenitsu", "Keychain"), "revision", ["image_count"])
        self.at("2026-12-22T11:00:00+07:00", item(1003, "Badge Rin", "Badge"), "checked", [])
        self.at("2026-12-22T12:00:00+07:00", item(1004, "Figure Garuda", "Prize Figure"), None, [], "ragu")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def at(self, when, thing, mark, reasons, status="revision") -> None:
        with patch.object(skim, "_now", return_value=when):
            self.store.save_prediction(thing, skim.Verdict(status, (), "catatan"), None, "m")
            if mark:
                self.store.save_label(thing.item_id, mark, reasons)

    def matched(self, prompt: str) -> str:
        return work_data._matching(work_data._rows(self.store), prompt, NOW)

    def test_summary_has_days_and_waiting_items(self) -> None:
        text = work_data.build(self.store, "halo", NOW)
        self.assertIn("- 2026-12-22: 1 Revision, 1 Checked", text)
        self.assertIn("- 2026-12-21: 1 Revision, 0 Checked", text)
        self.assertIn("0 saran Revision, 0 saran Checked, 1 ragu", text)

    def test_status_day_category_and_reason_filters(self) -> None:
        text = self.matched("data screening kemarin")
        self.assertIn("1001", text)
        self.assertNotIn("1002", text)
        text = self.matched("revision keychain hari ini")
        self.assertIn("1002", text)
        self.assertIn("Image only 1", text)
        self.assertNotIn("1003", text)
        self.assertIn("1001", self.matched("yang bad main image apa aja"))
        self.assertIn("1004", self.matched("item ragu mana"))
        self.assertIn("Tidak ada item", self.matched("screening 1 desember"))

    def test_item_by_id_and_name(self) -> None:
        self.assertIn("Badge Rin", self.matched("item 1003 kenapa"))
        self.assertIn("1002", self.matched("zenitsu gimana"))
        self.assertEqual(self.matched("selamat pagi"), "")

    def test_marked_without_prediction_is_counted(self) -> None:
        self.store.save_label(1009, "checked", [])
        self.assertIn("nama tidak tercatat", self.matched("item 1009"))

    def test_long_list_is_cut_with_total(self) -> None:
        for n in range(60):
            self.at("2026-12-20T10:00:00+07:00", item(2000 + n, f"Plush {n}", "Plush"), "revision", [])
        text = self.matched("revision plush")
        self.assertIn("Total 60 item, 25 terbaru", text)
        self.assertEqual(text.count("\n- ["), 25)

    def test_dates(self) -> None:
        for text, day in (("20/12", "2026-12-20"), ("19 desember", "2026-12-19"), ("30/12", "2025-12-30"),
                          ("40/40", None), ("3 item", None)):
            self.assertEqual(work_data._asked_day(text, NOW), day, text)


if __name__ == "__main__":
    unittest.main()
