import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from yukinoshita_bot import bot as bot_module
from yukinoshita_bot import dashboard, work_data
from yukinoshita_bot import skim_agent as skim

from tests.test_skim_agent import card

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


ARRIVAL_PAGE = """Image Review
Arrival Mode
0j 00m di mode ini
Pause
Ganti mode
Barang dateng yang belum beres
Semua batch yang diabsen gudang (Arrival, atau DMPJ yang belum masuk Convert) sejak KPI Arrival mulai. Belum dipilah: 3 · Perlu fofis belum difoto: 32.
PL 1001 PL 1002 + MK1 PL 1003 · CN · diabsen 21 Des 2026, 17.00 · 22 barang
udah 2 hari kerja · foto ≤ 3 hari kerja
Hijikata Toshiro Iridescent Brushed Badge - Gintama
#253058 · 1 gambar
Perlu fofis · belum difoto
Image Manager
Sakata Gintoki Umbrella - Gintama
#253084 · 1 gambar
Perlu fofis
Nggak perlu
PL 1004 · JP · diabsen 23 Des 2026, 09.00 · 1 barang
udah 0 hari kerja · dipilah ≤ 1 hari kerja
Characters' Keyboard Deskmat - Gintama
#253092 · 1 gambar
Belum dipilah
"""


class ArrivalTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = skim.SkimStore(Path(self.tmp.name) / "s.db")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_only_unsorted_items_are_kept(self) -> None:
        found = dashboard.parse_arrival(ARRIVAL_PAGE)
        self.assertEqual(found["unsorted"], 3)
        self.assertEqual([i["id"] for i in found["items"]], [253084, 253092])
        self.assertEqual(found["items"][1], {
            "id": 253092, "name": "Characters' Keyboard Deskmat - Gintama",
            "batch": "PL 1004 (JP), diabsen 23 Des 2026, 09.00"})

    def test_separators_on_their_own_line(self) -> None:
        found = dashboard.parse_arrival(ARRIVAL_PAGE.replace(" · ", "\n·\n"))
        self.assertEqual(found, dashboard.parse_arrival(ARRIVAL_PAGE))

    def test_other_mode_keeps_both_kinds_of_data(self) -> None:
        self.assertTrue(dashboard.save(self.store, PAGE, 0, NOW))
        self.assertEqual(dashboard.arrival(self.store, NOW), "")
        self.assertTrue(dashboard.save(self.store, ARRIVAL_PAGE, 0, NOW))
        self.assertIn("576", dashboard.summary(self.store, NOW))
        text = dashboard.arrival(self.store, NOW, items=60)
        self.assertIn("3 barang belum dipilah", text)
        self.assertIn("253092 Characters", text)
        self.assertNotIn("Hijikata", text)
        self.assertNotIn("253092", dashboard.arrival(self.store, NOW))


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

    def test_revisi_kelar_is_read(self) -> None:
        page = PAGE.replace("PACE\n", "REVISI KELAR\n100%\ndari target\n111 revisi kelar · target ±125\nPACE\n")
        found = dashboard.parse(page)
        self.assertEqual((found["revised"], found["revised_target"]), (111, 125))
        self.assertEqual(dashboard.parse(page.replace("111 revisi", "1.111 revisi"))["revised"], 1111)
        self.assertNotIn("revised", dashboard.parse(PAGE))

    def test_revision_mode_page(self) -> None:
        page = """Image Review
Revision Mode
0j 00m efektif
Gudang udah absen 2 batch · 4 barang belum dipilah
REVISI KELAR
8% dari target

10 revisi kelar · target ±125

PACE
0 revisi / jam efektif
"""
        found = dashboard.parse(page)
        self.assertEqual((found["work"], found["percent"], found["marked"], found["target"]), ("Revisi", "8", 10, 125))
        self.assertEqual((found["revised"], found["mode"], found["arrival_items"]), (10, "Revision", 4))
        self.assertTrue(dashboard.save(self.store, page, 0, NOW))
        self.assertIn("Progress Revisi", dashboard.summary(self.store, NOW))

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

    def page(self, marked=576, target=721, pace=268, needed=37) -> str:
        return (PAGE.replace("576 · target ±721", f"{marked} · target ±{target}")
                .replace("\n268\n", f"\n{pace}\n").replace("±37 barang", f"±{needed} barang"))

    def remind(self, now=NOW) -> str:
        text, marks = dashboard.due_reminder(self.store, now)
        for key, value in marks.items():
            self.store.set_meta(key, value)
        return text

    def test_pace_reminder_repeats_after_two_hours(self) -> None:
        start = NOW.replace(hour=11)
        dashboard.save(self.store, self.page(pace=20), 0, start)
        self.assertIn("Pace Screening 20", self.remind(start))
        for minutes, expected in ((60, False), (121, True)):
            later = start + timedelta(minutes=minutes)
            dashboard.save(self.store, self.page(pace=20), 0, later)
            self.assertEqual("Pace" in self.remind(later), expected, minutes)

    def test_arrival_reminder_only_when_new_or_growing(self) -> None:
        dashboard.save(self.store, PAGE, 0, NOW)
        text = self.remind()
        self.assertIn("158 barang", text)
        self.assertNotIn("Pace", text)
        self.assertEqual(self.remind(), "")
        dashboard.save(self.store, PAGE.replace("158 barang", "200 barang"), 0, NOW)
        self.assertIn("200 barang", self.remind())

    def test_no_reminder_when_stale_off_or_after_hours(self) -> None:
        dashboard.save(self.store, PAGE, 1900, NOW)
        self.assertEqual(self.remind(), "")
        dashboard.save(self.store, PAGE, 600, NOW)
        self.assertIn("jam 15:45", dashboard.due_reminder(self.store, NOW)[0])
        night = NOW.replace(hour=20)
        dashboard.save(self.store, PAGE, 0, night)
        self.assertEqual(self.remind(night), "")
        dashboard.save(self.store, PAGE, 0, NOW)
        self.store.set_meta(dashboard.REMINDERS_KEY, "mati")
        self.assertEqual(self.remind(), "")

    def test_reminder_goes_only_to_work_channel(self) -> None:
        def channel(name, allowed=True):
            return SimpleNamespace(name=name, permissions_for=lambda _: SimpleNamespace(send_messages=allowed))

        def find(*channels):
            guild = SimpleNamespace(me=object(), text_channels=channels)
            client = SimpleNamespace(get_guild=lambda gid: guild if gid == bot_module.MIRIA_SS_GUILD_ID else None)
            return bot_module.YukinoshitaBot.find_kpi_reminder_channel(client)

        self.assertEqual(find(channel("general"), channel("Work")).name, "Work")
        self.assertIsNone(find(channel("general"), channel("work", allowed=False)))

    def test_daily_history_keeps_last_value_per_work(self) -> None:
        monday = NOW - timedelta(days=1)
        dashboard.save(self.store, self.page(marked=300), 0, monday)
        dashboard.save(self.store, self.page(marked=800), 0, monday)
        dashboard.save(self.store, PAGE, 0, NOW)
        dashboard.save(self.store, PAGE.replace("HARI INI · SCREENING", "HARI INI · ARRIVAL"), 0, NOW)
        text = dashboard.history(self.store, NOW)
        self.assertIn("Minggu ini, Screening: target tercapai 1 dari 1 hari", text)
        self.assertIn("2026-12-21 Screening: 89%, 800 dari ±721, ✅", text)
        self.assertIn("2026-12-22 Screening: 89%, 576 dari ±721, ⏳", text)
        self.assertIn("2026-12-22 Arrival", text)
        self.assertNotIn("300 dari", text)
        self.assertIn("1 dari 2 hari", dashboard.history(self.store, NOW.replace(hour=19)))


class WeeklyAccuracyTests(unittest.IsolatedAsyncioTestCase):
    MONDAY = datetime(2026, 12, 28, 9, 5, tzinfo=skim.WIB)

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = skim.SkimStore(Path(self.tmp.name) / "s.db")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def week(self, day: str, first: int, right: int, wrong: int) -> None:
        with patch.object(skim, "_now", return_value=f"{day}T10:00:00+07:00"):
            for n in range(right + wrong):
                thing = skim.parse_item(card(first + n, category="Badge"))
                self.store.save_prediction(thing, skim.Verdict("checked", (), ""), None, "m")
                if n < right:
                    self.store.save_label(thing.item_id, "checked", [])
                else:
                    self.store.set_dismissed(thing.item_id, True)

    def test_drop_is_flagged(self) -> None:
        self.week("2026-12-15", 1000, 20, 0)
        self.week("2026-12-22", 2000, 15, 5)
        text = skim.weekly_report(self.store, self.MONDAY)
        self.assertIn("21/12-27/12", text)
        self.assertIn("Badge: 15 dari 20 saran tepat (75%)", text)
        self.assertIn("turun 25 poin", text)
        self.assertEqual(skim.weekly_report(self.store, self.MONDAY + timedelta(days=28)), "")

    async def test_sent_once_and_only_on_monday(self) -> None:
        self.week("2026-12-22", 2000, 3, 0)
        channel = SimpleNamespace(send=AsyncMock())
        client = SimpleNamespace(find_kpi_reminder_channel=lambda: channel)
        send = bot_module.YukinoshitaBot.send_weekly_accuracy
        await send(client, self.store, self.MONDAY + timedelta(days=1))
        await send(client, self.store, self.MONDAY.replace(hour=8))
        channel.send.assert_not_awaited()
        await send(client, self.store, self.MONDAY)
        await send(client, self.store, self.MONDAY)
        channel.send.assert_awaited_once()


if __name__ == "__main__":
    unittest.main()
