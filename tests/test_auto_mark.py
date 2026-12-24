import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from yukinoshita_bot import auto_mark
from yukinoshita_bot import bot as bot_module
from yukinoshita_bot import skim_agent as skim

from tests.test_skim_agent import card, merch_seen, observation

SS_STOCK = {"rows": [{"source": "SS", "qty": 1, "rack": "1A-05"}, {"source": "BETA", "qty": 2, "rack": ""}], "total": 3}
FAR_STOCK = {"rows": [{"source": "DELTA", "qty": 2, "rack": "1B-3"}], "total": 2}


class Judge:
    engine = "haiku"
    orange = "studio"

    def __init__(self) -> None:
        self.names_ok: set[int] = set(range(1, 1000))
        self.facts: dict = {}
        self.answers: dict[int, dict] = {}
        self.error: Exception | None = None
        self.asked: list[int] = []

    async def __call__(self, items):
        if self.error:
            raise self.error
        self.asked += [i.item_id for i in items]
        for i in items:
            self.facts[i.item_id] = skim.ImageFacts(orange=self.orange)
        return {i.item_id: self.seen(i) for i in items}, "uji"

    def seen(self, item):
        changes = self.answers.get(item.item_id, {})
        if item.kind == "merch":
            return merch_seen(item_id=item.item_id, **changes)
        return observation(item_id=item.item_id, **changes)


class AutoMarkTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        rule = patch.object(skim, "LOCATION_RULE", True)
        rule.start()
        self.addCleanup(rule.stop)
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.store = skim.SkimStore(Path(self.tmp.name) / "s.db")
        self.judge, self.second = Judge(), Judge()
        self.agent = skim.SkimAgent(self.store, self.judge, "t" * 32)
        self.agent.second_judges = {"haiku": self.judge, "gemini": self.second}
        self.wait = patch.multiple(skim, SECOND_WAIT_SECONDS=0, SECOND_RETRIES=1)
        self.wait.start()

    async def asyncTearDown(self) -> None:
        self.wait.stop()
        self.tmp.cleanup()

    async def post(self, handler, body: dict) -> dict:
        async def read():
            return body
        return json.loads((await handler(SimpleNamespace(json=read))).text)

    async def skim(self, *cards, auto="checked", category="Keychain") -> dict:
        self.agent.start_session(500, True, "saran", category, "", auto)
        await self.post(self.agent._handle_items, {"items": [card(category=category, **c) for c in cards]})
        while self.agent._queue:
            await self.agent._judge_batch(self.agent._take(10))
        if self.agent._second_task:
            await self.agent._second_task
        return self.agent._state()

    def states(self) -> dict:
        return {r["itemId"]: r["auto"] for r in self.store.history()}

    async def finish(self, item_id: int, **result) -> dict:
        if result.get("ok"):
            await self.post(self.agent._handle_label, {"itemId": item_id, "status": "checked", "approved": True, "auto": True})
        return await self.post(self.agent._handle_auto, {"itemId": item_id, **result})

    async def test_only_clean_checked_is_marked(self) -> None:
        self.judge.answers = {2: {"placeholder": True}, 3: {"kualitas": "ragu"}}
        self.judge.names_ok.discard(4)
        state = await self.skim(
            {"item_id": 1}, {"item_id": 2}, {"item_id": 3}, {"item_id": 4}, {"item_id": 5, "imageCount": 1},
            {"item_id": 6, "marked": True, "markStatus": "revision"},
        )
        self.assertEqual({i for i, s in self.states().items() if s}, {1})
        self.assertEqual(state["autoMark"]["itemId"], 1)
        state = await self.finish(1, ok=True)
        self.assertIsNone(state["autoMark"])
        row = next(r for r in self.store.history() if r["itemId"] == 1)
        self.assertEqual((row["mark"], row["markSource"], row["auto"]), ("checked", "otomatis", "ditandai"))

    async def test_dark_studio_paper_waits_for_approval(self) -> None:
        self.judge.orange = "redup"
        for auto in ("checked", "uji"):
            state = await self.skim({"item_id": 1}, auto=auto)
            self.assertIsNone(state["autoMark"])
            row = next(r for r in self.store.history() if r["itemId"] == 1)
            self.assertEqual((row["status"], row["auto"], row["mark"]), ("checked", None, None))

    async def test_old_site_mark_found_while_approving_is_recorded(self) -> None:
        self.judge.answers = {1: {"placeholder": True}}
        await self.skim({"item_id": 1}, auto="")
        await self.post(self.agent._handle_auto, {"itemId": 1, "ok": True, "mark": "revision"})
        row = next(r for r in self.store.history() if r["itemId"] == 1)
        self.assertEqual((row["status"], row["siteMark"], row["mark"], row["auto"]), ("ragu", "revision", None, None))
        await self.post(self.agent._handle_auto, {"itemId": 1, "ok": True, "mark": "lain"})
        self.assertEqual(self.store.history()[0]["siteMark"], "revision")

    async def test_off_by_default_and_not_for_other_categories(self) -> None:
        self.assertIsNone((await self.skim({"item_id": 1}, auto=""))["autoMark"])
        for category in ("Japanese Manga", "Plush", "Nendoroid"):
            self.agent.start_session(10, False, "saran", category, "", "checked")
            self.assertEqual(self.agent.auto, "")
        self.agent.start_session(10, False, "bayangan", "Keychain", "", "checked")
        self.assertEqual(self.agent.auto, "")

    async def test_dry_run_marks_nothing(self) -> None:
        state = await self.skim({"item_id": 1}, auto="uji")
        self.assertIsNone(state["autoMark"])
        self.assertEqual(self.states(), {1: "uji"})

    async def test_figure_needs_both_engines(self) -> None:
        self.second.answers = {2: {"kecil_2": "zoom"}, 3: {"besar_utuh": True}}
        await self.skim({"item_id": 1}, {"item_id": 2}, {"item_id": 3}, category="Prize Figure")
        self.assertEqual(self.states(), {1: "antre", 2: None, 3: None})
        self.second.error = skim.QuotaExhausted("habis")
        await self.skim({"item_id": 4}, category="Prize Figure")
        self.second.error = skim.ModelsBusy("sibuk")
        await self.skim({"item_id": 5}, category="Prize Figure")
        self.assertEqual((self.states()[4], self.states()[5]), (None, None))

    async def test_figure_waits_for_other_images(self) -> None:
        self.judge.view_gallery = lambda *a: asyncio.sleep(0, ("samping", ["depan", "belakang"]))
        for judge in (self.judge, self.second):
            judge.answers = {1: {"kecil_2": "samping"}}
        await self.skim({"item_id": 1}, category="Prize Figure")
        self.assertEqual(self.states(), {1: None})
        images = [f"https://kyoucdn.id/items/{n}-a.jpg" for n in (8, 9)]
        await self.post(self.agent._handle_gallery, {"itemId": 1, "images": images})
        await asyncio.gather(*self.agent._gallery_tasks)
        self.assertEqual((self.store.history()[0]["status"], self.states()), ("revision", {1: None}))

    async def test_stop_and_restart_drop_the_queue(self) -> None:
        await self.skim({"item_id": 1}, {"item_id": 2})
        self.agent.stop_auto("dihentikan")
        self.assertIsNone(self.agent._state()["autoMark"])
        self.assertEqual(self.states(), {1: "batal", 2: "batal"})

    async def test_wrong_one_turns_it_off(self) -> None:
        await self.skim({"item_id": 1}, {"item_id": 2}, {"item_id": 3})
        await self.finish(1, ok=True)
        state = await self.post(self.agent._handle_label, {"itemId": 1, "status": "revision", "reasons": ["Bad Main Image"]})
        self.assertEqual((state["auto"], state["autoMark"]), ("", None))

        await self.skim({"item_id": 4}, {"item_id": 5})
        await self.finish(4, ok=True)
        state = await self.post(self.agent._handle_review, {"itemIds": [4], "ok": False})
        self.assertEqual((state["auto"], state["autoMark"]), ("", None))

    async def test_any_wrong_one_in_a_review_turns_it_off(self) -> None:
        await self.skim({"item_id": 1}, {"item_id": 2}, {"item_id": 3})
        await self.finish(2, ok=True)
        # Item 1 belum ditandai, jadi yang membuktikan salah adalah item kedua di daftar.
        state = await self.post(self.agent._handle_review, {"itemIds": [1, 2], "ok": False})
        self.assertEqual((state["auto"], state["autoMark"]), ("", None))

    async def test_stop_while_waiting_does_not_ask_the_second_engine(self) -> None:
        second = self.agent.second_judges["gemini"] = AsyncMock(return_value=({}, "uji"))
        self.agent.start_session(10, True, "saran", "Prize Figure", "", "checked")
        self.agent._second.append((skim.SkimItem(1, "n", "u", "g", 3, "Prize Figure"), None))
        task = asyncio.create_task(self.agent._second_opinion())
        await asyncio.sleep(0)
        self.agent.stop_auto("dihentikan")
        await task
        second.assert_not_called()

    async def test_failures_and_existing_marks(self) -> None:
        await self.skim(*({"item_id": n} for n in range(1, 7)))
        state = await self.finish(1, ok=True)
        # Ternyata sudah ditandai orang lain: tidak diubah, dan tidak dihitung gagal.
        state = await self.post(self.agent._handle_auto, {"itemId": 2, "ok": True, "mark": "revision"})
        row = next(r for r in self.store.history() if r["itemId"] == 2)
        self.assertEqual((row["mark"], row["siteMark"], row["auto"]), (None, "revision", "batal"))
        for number in (3, 4, 5):
            self.assertEqual(state["autoMark"]["itemId"], number)
            state = await self.finish(number, ok=False, message="tidak dikonfirmasi")
        self.assertEqual((state["auto"], state["autoMark"]), ("", None))

        await self.skim({"item_id": 11}, {"item_id": 12})
        self.assertIsNone((await self.finish(11, ok=False, closed=True))["autoMark"])

    async def test_daily_limit(self) -> None:
        with patch.object(auto_mark, "DAILY_LIMIT", 2):
            await self.skim({"item_id": 1}, {"item_id": 2}, {"item_id": 3})
        self.assertEqual(self.states(), {1: "antre", 2: "antre", 3: None})

    async def test_dry_run_must_pass_before_marking(self) -> None:
        problem = lambda auto="checked", mode="saran", category="Keychain": bot_module.auto_problem(
            self.agent, auto, mode, category, "haiku")
        self.assertIn("belum lulus uji kering", problem())
        self.assertEqual(problem("uji"), "")
        self.assertIn("mode Saran", problem("uji", mode="bayangan"))
        self.assertIn("baru untuk", problem("uji", category="Plush"))
        marked = [{"item_id": n, "marked": True, "markStatus": "checked"} for n in range(1, 25)]
        self.agent.auto_marks._now = lambda: "2026-12-23T10:00:00+07:00"
        await self.skim({"item_id": 90, "marked": True, "markStatus": "revision"}, auto="uji")
        self.agent.auto_marks._now = lambda: "2026-12-23T10:00:01+07:00"
        await self.skim(*marked, auto="uji")
        self.assertEqual(self.agent.auto_marks.proof("Keychain"), (24, 25))
        self.assertIn("baru 24 terakhir cocok", problem())
        await self.skim({"item_id": 91, "marked": True, "markStatus": "checked"}, auto="uji")
        # Semua pembandingnya Checked tidak cukup: harus ada Revision yang memang tidak disarankan Checked.
        self.assertEqual(self.agent.auto_marks.revision_proof("Keychain"), (0, 1))
        self.assertIn("item Revision", problem())
        self.judge.answers = {n: {"placeholder": True} for n in range(200, 210)}
        self.agent.auto_marks._now = lambda: "2026-12-23T10:00:02+07:00"
        await self.skim(*({"item_id": n, "marked": True, "markStatus": "revision"} for n in range(200, 209)), auto="uji")
        self.assertIn("baru 9 item Revision", problem())
        await self.skim({"item_id": 209, "marked": True, "markStatus": "revision"}, auto="uji")
        self.assertEqual(problem(), "")
        self.assertIn("Uji kering Keychain: lulus", self.agent.status_text())
        # Revision lama yang di kyou.id sudah jadi Checked mengikuti tanda terbaru.
        await self.post(self.agent._handle_label, {"itemId": 91, "status": "revision", "reasons": ["Bad Main Image"]})
        self.assertIn("baru 0 item Revision", problem())
        self.agent.auto_marks._now = lambda: "2099-01-01T00:00:00+07:00"
        self.agent.auto_marks.set_site_mark(91, "checked")
        self.assertEqual(problem(), "")
        self.agent.second_judges = {}
        self.assertIn("Gemini dan Haiku", problem("uji", category="Prize Figure"))

    async def test_categories_run_one_after_another(self) -> None:
        text = bot_module.start_group(self.agent, "4 merch berurutan", 50, True, "saran", "haiku", "uji")
        self.assertIn("Keychain, Badge, Acrylic Stand, Miscellaneous", text)
        first = self.agent.session_id
        self.agent.accepted = self.agent.judged = self.agent.limit = 1
        await self.post(self.agent._handle_stop, {"sessionId": first, "drain": True, "reason": "selesai"})
        await self.agent._next_task
        state = self.agent._state()
        self.assertEqual((state["targetCategory"], state["follows"], state["auto"]), ("Badge", first, "uji"))
        self.assertEqual((state["upcoming"], state["limit"], state["includeMarked"]), (["Acrylic Stand", "Miscellaneous"], 50, True))
        # Jendelanya ditutup: tidak lanjut ke kategori lain.
        await self.post(self.agent._handle_stop, {"sessionId": self.agent.session_id, "reason": "tab ditutup"})
        self.assertEqual((self.agent.active, self.agent.upcoming), (False, []))
        self.assertIn("Belum ada kategori", bot_module.start_group(self.agent, "4 merch berurutan", 1, True, "saran", "haiku", "checked"))
        self.assertIn("mode Saran", bot_module.start_group(self.agent, "4 merch berurutan", 1, True, "bayangan", "haiku", "uji"))

    async def test_next_category_waits_for_pending_checks(self) -> None:
        self.agent.start_sessions(["Prize Figure", "Scale Figure"], 5, False, "uji")
        self.agent._gallery[1] = (0, None)
        with patch.object(skim, "NEXT_CATEGORY_WAIT", 30):
            self.agent._finish_session("selesai")
            await asyncio.sleep(0.05)
            self.assertFalse(self.agent.active)
            self.agent.clear_gallery()
            await self.agent._next_task
            self.assertEqual(self.agent.target_category, "Scale Figure")
            self.agent.upcoming = ["Badge"]
            self.agent._gallery[1] = (0, None)
            self.agent._finish_session("selesai")
            self.agent.stop_auto("dihentikan")
            self.agent.clear_gallery()
            await self.agent._next_task
        self.assertFalse(self.agent.active)

    async def test_official_main_image_depends_on_the_other_images(self) -> None:
        images = [f"https://kyoucdn.id/items/{n}-a.jpg" for n in (8, 9)]
        answers = {
            1: ["fisik_kurang", "resmi"], 2: ["fisik_kurang", "fisik_jelas"], 3: ["resmi", "resmi"],
            4: ["fisik_kurang", "ragu"], 5: None,
        }
        self.judge.view_gallery = None

        async def view(urls, item):
            return answers[item.item_id]

        self.judge.view_merch_gallery = view
        self.judge.answers = {n: {"foto": "resmi", "latar": "lain"} for n in range(1, 8)}
        self.judge.orange = "bukan"
        await self.skim(*({"item_id": n} for n in range(1, 6)), {"item_id": 6, "imageCount": 1})
        self.assertEqual(set(self.agent._gallery), {*answers, 6})  # yang gambarnya satu dibuka untuk melihat stoknya
        self.assertTrue(self.agent._state()["gallery"]["stock"])
        for number in (*answers, 6):
            await self.post(self.agent._handle_gallery, {"itemId": number, "images": images, "stock": SS_STOCK})
        await asyncio.gather(*self.agent._gallery_tasks)
        rows = {r["itemId"]: r for r in self.store.history()}
        both = [skim.NEEDS_PHOTO, skim.BAD_MAIN]
        self.assertEqual((rows[1]["status"], rows[1]["reasons"]), ("checked", []))
        self.assertEqual((rows[2]["status"], rows[2]["reasons"]), ("revision", [skim.BAD_MAIN]))
        self.assertEqual((rows[3]["reasons"], rows[4]["reasons"], rows[5]["reasons"]), (both, both, both))
        self.assertIn("belum dicek", rows[4]["note"])
        self.assertEqual(rows[6]["reasons"], [skim.ONLY_ONE, *both])
        self.assertEqual((rows[3]["photo"], rows[3]["stock"][0]), ("bisa", {"source": "SS", "qty": 1, "rack": "1A-05"}))
        # Tidak pernah ikut Checked otomatis.
        self.assertEqual({r["auto"] for r in rows.values()}, {None})

    async def test_old_official_suggestions_are_judged_once_more(self) -> None:
        old = skim.Verdict("revision", (skim.BAD_MAIN,), skim.OLD_OFFICIAL_NOTE + "; Banner")
        make = lambda n, **k: skim.parse_item(card(category="Keychain", item_id=n, **k))
        for item in (make(1), make(2), make(3, imageCount=1)):
            self.store.save_prediction(item, old, None, "uji")
        await self.post(self.agent._handle_label, {"itemId": 2, "status": "revision", "reasons": ["Bad Main Image"]})
        self.assertEqual([self.store.has_prediction(make(n)) for n in (1, 2)], [False, True])
        self.assertTrue(self.store.has_prediction(make(3, imageCount=1)))
        self.store.save_prediction(make(1), skim.Verdict("revision", (), "masih gambar resmi, gambar lain belum dicek"), None, "uji")
        self.assertTrue(self.store.has_prediction(make(1)))

    async def test_item_in_another_store_is_still_revision(self) -> None:
        self.judge.view_gallery = None
        self.judge.answers = {n: {"latar": "oranye_kain"} for n in (1, 2, 3)}
        self.judge.orange = "redup"
        cards = [{"item_id": n} for n in (1, 2, 3)]
        await self.skim(*cards)
        self.assertEqual({r["status"] for r in self.store.history()}, {"ragu"})
        await self.post(self.agent._handle_gallery, {"itemId": 1, "images": [], "stock": FAR_STOCK})
        await self.post(self.agent._handle_gallery, {"itemId": 2, "images": [], "stock": None})
        await self.post(self.agent._handle_gallery, {"itemId": 3, "images": []})  # halamannya gagal dibuka
        await asyncio.gather(*self.agent._gallery_tasks)
        rows = {r["itemId"]: r for r in self.store.history()}
        self.assertEqual((rows[1]["status"], rows[1]["photo"], rows[1]["auto"]), ("revision", "tidak", None))
        self.assertIn("cuma di DELTA", rows[1]["note"])
        self.assertEqual([rows[n]["status"] for n in (2, 3)], ["ragu", "ragu"])
        self.assertIn("stok tidak terbaca", rows[2]["note"])

    async def test_photo_list_for_revision_mode(self) -> None:
        make = lambda n, c="Badge": skim.parse_item(card(category=c, item_id=n))
        official = skim.Verdict("revision", (skim.NEEDS_PHOTO, skim.BAD_MAIN), "")
        for n in range(1, 8):
            self.store.save_prediction(make(n, "Prize Figure" if n == 6 else "Badge"), official, None, "uji")
        mark = lambda n, *codes: self.store.save_label(n, "revision", list(codes), at="2026-12-24T09:00:00+07:00")
        for n in (1, 2, 3, 6):
            mark(n, "physical_photo", "front_image")
        mark(4, "front_image")  # alasannya bukan foto fisik
        self.agent.auto_marks.set_site_mark(5, "revision")  # tanpa kode alasan: ikut sarannya
        self.store.save_stock(1, skim.parse_stock(SS_STOCK))
        self.store.save_stock(2, skim.parse_stock(FAR_STOCK))
        rows = {r["itemId"]: r for r in self.store.photo_list()}
        self.assertEqual({n: (r["photo"], r["stale"]) for n, r in rows.items()},
                         {1: ("bisa", False), 2: ("tidak", False), 3: ("", True), 5: ("", True), 6: ("", True)})  # 7 belum ditandai
        self.assertEqual(rows[1]["reasons"], ["Perlu Foto Fisik", "Bad Main Image"])
        self.assertEqual(rows[1]["stock"][0]["rack"], "1A-05")

        await self.post(self.agent._handle_photo_done, {"itemId": 1, "done": True})
        await self.post(self.agent._handle_photo_done, {"itemId": 5, "done": True})
        done = lambda: {r["itemId"] for r in self.store.photo_list() if r["done"]}
        self.assertEqual(done(), {1, 5})
        self.store.save_label(1, "revision", ["physical_photo"], at="2099-01-01T00:00:00+07:00")
        self.assertEqual(done(), {5})  # ditandai Revision lagi: perlu difoto lagi
        await self.post(self.agent._handle_photo_done, {"itemId": 5, "done": False})
        self.assertEqual(done(), set())
        self.assertIn("error", await self.post(self.agent._handle_photo_done, {"itemId": "x", "done": True}))

        before = [(r["itemId"], r["status"], r["mark"], r["note"]) for r in self.store.history()]
        state = await self.post(self.agent._handle_locate, {})
        self.assertTrue(state["gallery"]["survey"])
        self.assertEqual(set(self.agent._survey), {3, 5, 6})
        await self.post(self.agent._handle_gallery, {"itemId": 3, "images": [], "stock": SS_STOCK, "raw": {}})
        self.assertEqual({r["itemId"]: r["photo"] for r in self.store.photo_list()}[3], "bisa")
        self.assertFalse((Path(self.tmp.name) / skim.SURVEY_LOG).exists())  # teks mentah hanya untuk uji
        await self.post(self.agent._handle_locate, {"stop": True})
        self.assertIsNone(self.agent._state()["gallery"])
        self.assertEqual(before, [(r["itemId"], r["status"], r["mark"], r["note"]) for r in self.store.history()])
        self.store.save_stock(1, skim.parse_stock({"rows": [{"source": "SS", "qty": 1, "rack": ""}], "total": 1}))
        with patch.object(skim, "RACK_RETRY_HOURS", 0):
            self.assertTrue({r["itemId"]: r["stale"] for r in self.store.photo_list()}[1])  # raknya dicoba lagi

    async def test_location_survey_only_reads_stock(self) -> None:
        make = lambda n: skim.parse_item(card(category="Badge", item_id=n))
        old = skim.Verdict("revision", (skim.NEEDS_PHOTO, skim.BAD_MAIN), "masih gambar resmi")
        for n in (1, 2, 3, 4):
            self.store.save_prediction(make(n), old, None, "uji")
        self.agent.auto_marks.set_site_mark(1, "checked")
        await self.post(self.agent._handle_dismiss, {"itemId": 2, "dismissed": True})
        await self.post(self.agent._handle_label, {"itemId": 3, "status": "revision", "reasons": ["Bad Main Image"]})
        before = [(r["itemId"], r["status"], r["reasons"], r["note"], r["mark"]) for r in self.store.history()]
        self.assertEqual(self.agent.start_survey(), 3)  # nomor 4 belum kamu putuskan
        for n, place in ((1, FAR_STOCK), (2, None), (3, SS_STOCK)):
            wanted = self.agent._state()["gallery"]
            self.assertTrue(wanted["survey"])
            self.assertIn(wanted["itemId"], (1, 2, 3))
            await self.post(self.agent._handle_gallery, {"itemId": n, "images": [], "stock": place, "raw": {"tables": [["SOURCE"]]}})
        self.assertIsNone(self.agent._state()["gallery"])
        log = (Path(self.tmp.name) / skim.SURVEY_LOG).read_text(encoding="utf-8").splitlines()
        self.assertEqual([json.loads(line)["raw"]["tables"] for line in log], [[["SOURCE"]]] * 3)
        after = [(r["itemId"], r["status"], r["reasons"], r["note"], r["mark"]) for r in self.store.history()]
        self.assertEqual(before, after)
        text = self.agent.status_text()
        self.assertIn("meleset: 2/2 terbaca. SS/Omega/RPO BDE 0, Alpha 0, toko lain 1, stok tidak jelas 1", text)
        self.assertIn("setujui: 1/1 terbaca. SS/Omega/RPO BDE 1", text)
        self.agent.start_survey()
        await self.post(self.agent._handle_gallery, {"itemId": 1, "images": [], "stock": None})
        self.assertIsNone(self.agent._state()["gallery"])
        self.assertIn("extension di Chrome masih versi lama", self.agent.status_text())
        self.agent.start_survey()
        await self.post(self.agent._handle_gallery, {"itemId": 1, "images": [], "stock": None, "raw": {}})
        self.assertEqual(self.store.stock_state(1), "lengkap")
        self.assertEqual(self.agent.start_survey(2), 2)
        self.assertEqual({self.store.stock_state(n) for n in self.agent._survey}, {"kosong", "lengkap"})  # satu dari tiap jenis
        await self.post(self.agent._handle_gallery, {"itemId": 0, "images": [], "stopSurvey": True})
        self.assertIsNone(self.agent._state()["gallery"])

    async def test_old_reshoot_suggestions_get_their_location(self) -> None:
        make = lambda n: skim.parse_item(card(category="Keychain", item_id=n))
        old = skim.Verdict("revision", (skim.NEEDS_PHOTO, skim.BAD_MAIN), "masih gambar resmi, tidak ada foto fisik di gambar lain")
        for n in (1, 2, 3):
            self.store.save_prediction(make(n), old, None, "uji")
        self.store.save_stock(2, skim.parse_stock(SS_STOCK))
        await self.post(self.agent._handle_label, {"itemId": 3, "status": "revision", "reasons": ["Bad Main Image"]})
        self.assertEqual([self.store.has_prediction(make(n)) for n in (1, 2, 3)], [False, True, True])
        self.store.save_prediction(make(1), skim.Verdict("ragu", (), skim.LOCATION_PENDING), None, "uji")
        self.assertFalse(self.store.has_prediction(make(1)))

    async def test_unreviewed_marks_do_not_raise_accuracy(self) -> None:
        await self.skim({"item_id": 1}, {"item_id": 2}, {"item_id": 3})
        for number in (1, 2, 3):
            await self.finish(number, ok=True)
        self.assertEqual(self.agent.auto_marks.sample(), {1, 2, 3})
        await self.post(self.agent._handle_review, {"itemIds": [1], "ok": True})
        await self.post(self.agent._handle_review, {"itemIds": [2], "ok": False})
        found = self.store.weekly_accuracy("2000", "2100")["Keychain"]
        self.assertEqual((found["match"], found["wrong"], found["unread"]), (1, 1, 1))
        self.assertEqual(self.store.d2d_counts()["checked"], 3)
        self.assertIn("Checked otomatis: **3 item**", skim.build_report(self.store))


if __name__ == "__main__":
    unittest.main()
