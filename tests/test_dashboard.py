import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from yukinoshita_bot import dashboard, work_data
from yukinoshita_bot import skim_agent as skim

NOW = datetime(2026, 12, 22, 15, 55, tzinfo=skim.WIB)
PAGE = """Image Review
Screening Mode
2j 24m efektif
Pause
Ganti mode
Gudang udah absen 2 batch · 158 barang belum dipilah
Barang dateng dipilah ≤ 1 hari kerja sejak absen. Mulai Arrival Mode buat nge-pause mode sekarang.
Mulai Arrival Mode
HARI INI · SCREENING
89%
dari target hari ini
Barang ditandai
576 · target ±721
Sisa waktu sampai 19:00
3j 05m
Dipotong Arrival + Pause
3j 36m
PACE
268
barang / jam efektif
Butuh buat kejar target
±37 barang / jam efektif
Proyeksi akhir hari
±168%
On track
Jam efektif 2,4 jam (dari jejak). Proyeksi pakai rasio jam efektif 69%.
SPLIT PER JAM
307
09
PORSI REVISION
42%
241 dari 576
Checked
335
Revision
241
Di luar kebiasaan (15–25%)
BARU AJA DITANDAI
PVC Figure Milim Nava
#142731
Checked
14:10
"""


class DashboardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = skim.SkimStore(Path(self.tmp.name) / "s.db")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_all_numbers_are_read(self) -> None:
        self.assertEqual(dashboard.parse(PAGE), {
            "work": "Screening", "percent": "89", "marked": 576, "target": 721,
            "mode": "Screening", "effective": "2j 24m", "until": "19:00", "left": "3j 05m", "cut": "3j 36m",
            "pace": "268", "needed": "37", "projection": "168", "verdict": "On track", "revision_percent": "42",
            "checked": 335, "revision": 241, "arrival_batches": 2, "arrival_items": 158,
        })

    def test_icons_and_thousands(self) -> None:
        page = PAGE.replace("Checked\n335\nRevision", "✓ Checked\n1.335\n⚠ Revision").replace("576 · target ±721", "1.576 · target ±1.721")
        found = dashboard.parse(page)
        self.assertEqual((found["checked"], found["marked"], found["target"]), (1335, 1576, 1721))

    def test_unreadable_page_keeps_last_data(self) -> None:
        self.assertTrue(dashboard.save(self.store, PAGE, 0, NOW))
        self.assertFalse(dashboard.save(self.store, "Barang ditandai memuat", 0, NOW))
        self.assertIn("576", dashboard.summary(self.store, NOW))
        self.assertNotIn("Milim", self.store.get_meta(dashboard.META_KEY))

    def test_age_is_shown(self) -> None:
        self.assertIn("Belum ada data KPI", dashboard.summary(self.store, NOW))
        dashboard.save(self.store, PAGE, 0, NOW)
        text = dashboard.summary(self.store, NOW)
        self.assertIn("kurang 145", text)
        self.assertNotIn("⚠️", text)
        dashboard.save(self.store, PAGE, 1800, NOW)
        self.assertIn("Data terakhir jam 15:25", dashboard.summary(self.store, NOW))
        self.assertIn("bukan hari ini", dashboard.summary(self.store, NOW + timedelta(days=1)))

    def test_chat_gets_kpi_and_question_is_not_a_plan_report(self) -> None:
        dashboard.save(self.store, PAGE, 0, NOW)
        self.assertIn("89% dari target", work_data.build(self.store, "progress sudah berapa", NOW))
        for text in ("progress screening gimana", "progress sudah berapa banyak", "kpi screening"):
            self.assertTrue(work_data.is_data_question(text), text)
        self.assertFalse(work_data.is_data_question("screening 69 item 1 jam selesai"))


if __name__ == "__main__":
    unittest.main()
