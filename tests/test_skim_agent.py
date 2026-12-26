import asyncio
import io
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import aiohttp

from yukinoshita_bot import skim_agent as skim


def observation(**changes) -> skim.Observation:
    values = dict(
        item_id=1, kolase="kiri_besar", besar="zoom", kecil_1="depan", kecil_2="belakang",
        latar_sama=True, figure=True, besar_utuh=False, kecil_1_utuh=True, kecil_2_utuh=True, tempelan=False,
        siluet=False, placeholder=False, hitam_putih=False, nama="cocok", keyakinan=0.9, catatan="",
    )
    return skim.Observation(**{**values, **changes})


def card(item_id: int = 1, **changes) -> dict:
    return {
        "itemId": item_id, "name": "Figure", "path": f"/items/{item_id}/figure",
        "imageUrl": "https://kyoucdn.id/thumbnail/items/1.jpg", "imageCount": 3,
        "category": "Prize Figure", "marked": False, **changes,
    }


class FigureLeniencyTests(unittest.TestCase):
    """Keputusan pemilik dan hasil uji 22 Des 2026: kasus yang diserahkan ke manusia."""

    def status(self, facts: skim.ImageFacts = skim.ImageFacts(), name: str = "Figure", **changes) -> str:
        return skim.decide(skim.parse_item(card(name=name)), observation(**changes), facts).status

    def test_single_photo(self) -> None:
        paper = skim.ImageFacts(paper=True)
        self.assertEqual(self.status(kolase="tidak"), "revision")
        self.assertEqual(self.status(paper, kolase="tidak"), "ragu")
        self.assertEqual(self.status(paper, kecil_1="lain", kecil_2="lain", figure=False), "ragu")
        self.assertEqual(self.status(paper, kolase="tidak", placeholder=True), "revision")
        self.assertEqual(self.status(name="Mini Bust PVC Figure Garuda", kolase="tidak", hitam_putih=True), "ragu")
        self.assertEqual(self.status(name="Petite World Memories Mini Figure", kolase="tidak"), "ragu")
        self.assertEqual(self.status(name="Robust Figure", kolase="tidak"), "revision")

    def test_only_first_small_panel_is_unsure(self) -> None:
        self.assertEqual(self.status(kecil_1="zoom", kecil_1_utuh=False), "ragu")
        self.assertEqual(self.status(tempelan=True), "ragu")
        self.assertEqual(self.status(kecil_1="zoom", kecil_2="zoom"), "revision")
        self.assertEqual(self.status(kecil_1="zoom", siluet=True), "revision")
        # Dugaan nama dari gambar figure lebih sering salah, jadi diserahkan ke pemilik (uji 23 Des).
        self.assertEqual(self.status(nama="tidak"), "ragu")
        self.assertEqual(self.status(kolase="tidak", nama="tidak"), "revision")

    def test_plain_paper_covers_every_edge(self) -> None:
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow tidak terpasang")

        def photo(floor=(225, 95, 20), noise=0):
            image = Image.new("RGB", (200, 200), (230, 100, 20))
            image.paste(floor, (0, 140, 200, 200))
            if noise:
                for x in range(0, 200, 4):
                    image.paste((230 - noise, 100 - noise, 20), (x, 0, x + 2, 200))
            buffer = io.BytesIO()
            image.save(buffer, "PNG")
            return buffer.getvalue()

        self.assertTrue(skim.is_plain_paper(photo()))
        self.assertFalse(skim.is_plain_paper(photo(floor=(230, 230, 230))))
        self.assertFalse(skim.is_plain_paper(photo(noise=30)))
        self.assertFalse(skim.is_plain_paper(b"bukan gambar"))


class DecideTests(unittest.TestCase):
    def verdict(self, count: int = 3, **changes) -> skim.Verdict:
        return skim.decide(skim.parse_item(card(imageCount=count)), observation(**changes))

    def test_standard_collage_is_checked(self) -> None:
        self.assertEqual(self.verdict().status, "checked")

    def test_swapped_front_and_back_is_unsure(self) -> None:
        verdict = self.verdict(kecil_1="belakang", kecil_2="depan")
        self.assertEqual((verdict.status, verdict.reasons), ("ragu", ()))

    def test_side_or_other_full_body_pose_may_replace_back(self) -> None:
        self.assertEqual(self.verdict(kecil_2="samping").status, "checked")
        self.assertEqual(self.verdict(kecil_2="depan").status, "ragu")

    def test_small_panels_must_be_full_body(self) -> None:
        self.assertEqual(self.verdict(kecil_1="zoom").status, "ragu")
        self.assertEqual(self.verdict(kecil_2="zoom").reasons, (skim.BAD_MAIN,))
        self.assertEqual(self.verdict(kecil_2="lain").reasons, (skim.BAD_MAIN,))

    def test_wide_figure_layout_is_accepted(self) -> None:
        wide = dict(kolase="atas_besar", besar="depan", besar_utuh=True)
        self.assertEqual(self.verdict(**wide).status, "checked")
        self.assertEqual(self.verdict(**wide, kecil_2="depan").status, "ragu")

    def test_big_panel_may_show_whole_body_but_not_back(self) -> None:
        self.assertEqual(self.verdict(besar="depan").status, "checked")
        self.assertEqual(self.verdict(besar="belakang").status, "revision")

    def test_bars_and_pasted_images_are_revision(self) -> None:
        item = skim.parse_item(card())
        self.assertEqual(skim.decide(item, observation(), skim.ImageFacts(bars=True)).reasons, (skim.BAD_MAIN,))
        self.assertEqual(self.verdict(tempelan=True).status, "ragu")

    def test_cropped_second_panel_is_revision_first_is_unsure(self) -> None:
        self.assertEqual(self.verdict(kecil_1_utuh=False).status, "ragu")
        self.assertEqual(self.verdict(kecil_2="zoom", kecil_2_utuh=False).status, "revision")
        # Terpotong tapi bukan zoom: jawaban AI bertentangan sendiri.
        self.assertEqual(self.verdict(kecil_2_utuh=False).status, "ragu")

    def test_big_panel_without_zoom_is_left_to_human(self) -> None:
        self.assertEqual(self.verdict(besar_utuh=True).status, "ragu")

    def test_divider_layout(self) -> None:
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow tidak terpasang")
        left = Image.new("RGB", (600, 600), "#777777")
        left.paste("white", (400, 0, 403, 600))
        left.paste("white", (400, 299, 600, 302))

        def encode(image) -> bytes:
            buffer = io.BytesIO()
            image.save(buffer, "PNG")
            return buffer.getvalue()

        self.assertEqual(skim.divider_layout(encode(left)), "kiri_besar")
        self.assertEqual(skim.divider_layout(encode(left.transpose(Image.Transpose.TRANSPOSE))), "atas_besar")
        self.assertIsNone(skim.divider_layout(encode(Image.new("RGB", (600, 600), "white"))))
        self.assertEqual(skim.correct_layout(observation(), "atas_besar").kolase, "atas_besar")
        self.assertEqual(skim.correct_layout(observation(kolase="tidak"), "kiri_besar").kolase, "tidak")

    def test_plain_backdrop_detection(self) -> None:
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow tidak terpasang")

        def collage(big: str, small: str) -> bytes:
            image = Image.new("RGB", (600, 600), big)
            image.paste(small, (402, 0, 600, 600))
            buffer = io.BytesIO()
            image.save(buffer, "PNG")
            return buffer.getvalue()

        self.assertEqual(skim.measure_backdrop(collage("white", "#aaaaaa")), (True, True))
        self.assertEqual(skim.measure_backdrop(collage("white", "#f5f5f5")), (False, True))
        plain = skim.ImageFacts(plain_backdrop=True)
        item = skim.parse_item(card())
        self.assertEqual(skim.decide(item, observation(kecil_2="samping"), plain).status, "ragu")
        self.assertEqual(skim.decide(item, observation(), plain).status, "checked")
        item = skim.parse_item(card())
        self.assertEqual(
            skim.decide(item, observation(), skim.ImageFacts(backdrop_differs=True)).reasons,
            (skim.BAD_MAIN,),
        )

    def test_different_background_is_revision(self) -> None:
        # Hanya AI yang melihatnya beda: ragu. Kalau pengukuran warna sepakat: Revision.
        self.assertEqual(self.verdict(latar_sama=False).status, "ragu")
        measured = skim.decide(skim.parse_item(card()), observation(latar_sama=False), skim.ImageFacts(backdrop_differs=True))
        self.assertEqual(measured.reasons, (skim.BAD_MAIN,))

    def test_black_bar_detection(self) -> None:
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow tidak terpasang")

        def encode(color: str, inner: tuple[int, int, int, int]) -> bytes:
            image = Image.new("RGB", (200, 200), "black")
            image.paste(color, inner)
            buffer = io.BytesIO()
            image.save(buffer, "PNG")
            return buffer.getvalue()

        self.assertTrue(skim.has_black_bars(encode("pink", (0, 20, 200, 180))))
        self.assertFalse(skim.has_black_bars(encode("pink", (0, 0, 200, 200))))

    def test_non_figure_is_left_to_human(self) -> None:
        self.assertEqual(self.verdict(figure=False, kolase="tidak").status, "ragu")

    def test_not_collage_and_placeholder_are_revision(self) -> None:
        self.assertEqual(self.verdict(kolase="tidak").reasons, (skim.BAD_MAIN,))
        self.assertEqual(self.verdict(placeholder=True).reasons, (skim.BAD_MAIN,))

    def test_single_image_is_always_revision(self) -> None:
        self.assertEqual(self.verdict(count=1).reasons, (skim.ONLY_ONE,))
        item = skim.parse_item(card(imageCount=1))
        self.assertEqual(skim.decide(item, None).status, "revision")

    def test_uncertain_or_missing_image_is_never_checked(self) -> None:
        self.assertEqual(self.verdict(kecil_1="ragu").status, "ragu")
        self.assertEqual(self.verdict(keyakinan=0.3).status, "ragu")
        self.assertEqual(skim.decide(skim.parse_item(card()), None).status, "ragu")


class ParseTests(unittest.TestCase):
    def test_rejects_foreign_image_hosts_and_categories(self) -> None:
        self.assertIsNotNone(skim.parse_item(card()))
        self.assertIsNone(skim.parse_item(card(imageUrl="https://evil.test/a.jpg")))
        self.assertIsNone(skim.parse_item(card(imageUrl="http://127.0.0.1/a.jpg")))
        self.assertIsNone(skim.parse_item(card(category="Poster")))
        self.assertIsNone(skim.parse_item(card(path="//evil.test")))

    def test_duplicate_ids_from_model_are_dropped(self) -> None:
        one = observation().model_dump_json()
        self.assertEqual(skim._parse_observations(f"[{one},{one}]", {1}), {})
        self.assertEqual(list(skim._parse_observations(f"[{one}]", {1})), [1])


class AgentTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = skim.SkimStore(Path(self.tmp.name) / "skim.sqlite3")
        self.batches: list[int] = []
        self.error: Exception | None = None

        async def judge(items):
            if self.error:
                raise self.error
            self.batches.append(len(items))
            return {i.item_id: observation(item_id=i.item_id) for i in items}, "model-uji"

        self.port = patch.multiple(skim, PORT=47899, BATCH_WAIT_SECONDS=0.5, SUGGEST_WAIT_SECONDS=0.2, RETRY_WAIT_SECONDS=0.3)
        self.port.start()
        self.agent = skim.SkimAgent(self.store, judge, "t" * 32)
        await self.agent.start()
        self.http = aiohttp.ClientSession(headers={"X-Skim-Token": "t" * 32})

    async def asyncTearDown(self) -> None:
        await self.http.close()
        await self.agent.close()
        self.port.stop()
        self.tmp.cleanup()

    async def post(self, route: str, body: dict) -> int:
        async with self.http.post(f"http://127.0.0.1:47899/skim/{route}", json=body) as response:
            return response.status

    async def wait_stopped(self) -> None:
        for _ in range(60):
            if not self.agent.active:
                return
            await asyncio.sleep(0.1)
        self.fail("sesi tidak berhenti")

    async def test_category_session_target_pending_and_stop(self) -> None:
        self.agent.start_session(limit=50, include_marked=False, mode="bayangan", category="Keychain")
        async with self.http.get("http://127.0.0.1:47899/skim/status") as response:
            state = await response.json()
        self.assertEqual(state["targetCategory"], "Keychain")
        self.assertEqual(
            state["targetUrl"],
            "https://kyou.id/search?page=1%2C40&category=Merchandise+-+Keychain&ordertype=ready&sort=newest&sold=false&showcast=false",
        )
        await self.post("items", {"items": [card(1, category="Keychain"), card(2, category="Keychain")]})
        async with self.http.post("http://127.0.0.1:47899/skim/suggestions", json={"ids": [1, 2, 3]}) as response:
            reply = await response.json()
        self.assertEqual(reply["suggestions"], {})  # mode bayangan
        self.assertEqual(sorted(reply["pending"]), [1, 2])
        # Bayangan hanya mengamati, jadi extension tidak bisa menghentikannya.
        await self.post("stop", {"sessionId": self.agent.session_id, "reason": "tab Yukinoshita ditutup"})
        self.assertTrue(self.agent.active)
        self.agent.start_session(limit=50, include_marked=False, mode="saran", category="Keychain")
        await self.post("stop", {"sessionId": "salah", "reason": "x"})
        self.assertTrue(self.agent.active)
        await self.post("stop", {"sessionId": self.agent.session_id, "reason": "tab Yukinoshita ditutup"})
        self.assertFalse(self.agent.active)
        self.assertEqual(self.agent.message, "tab Yukinoshita ditutup")

    async def test_last_page_finishes_queue_even_when_ai_was_busy(self) -> None:
        self.error = skim.ModelsBusy("sibuk")
        self.agent.start_session(limit=50, include_marked=False, mode="saran")
        await self.post("items", {"items": [card(i) for i in range(1, 15)]})
        await asyncio.sleep(0.1)
        stop = {"sessionId": self.agent.session_id, "reason": "selesai, tidak ada item lagi", "drain": True}
        await self.post("stop", stop)
        await self.post("stop", stop)  # tab mengirim ulang tiap beberapa detik
        self.assertTrue(self.agent.active)
        self.error = None
        await self.wait_stopped()
        self.assertEqual((self.agent.judged, self.agent.accepted), (14, 14))
        self.assertEqual(self.agent.message, "selesai, tidak ada item lagi")
        self.agent.start_session(limit=50, include_marked=False, mode="saran")
        await self.post("stop", {**stop, "sessionId": self.agent.session_id})
        self.assertFalse(self.agent.active)  # tidak ada antrean, langsung berhenti

    async def test_shadow_mode_judges_items_marked_before_they_were_read(self) -> None:
        self.store.save_label(1, "revision", ["image_count"], "sendiri")
        self.store.save_label(2, "revision", ["image_count"], "saran")
        cards = [card(i, marked=True) for i in (1, 2, 3)]
        self.agent.start_session(limit=50, include_marked=False, mode="saran")
        await self.post("items", {"items": cards})
        self.assertEqual(self.agent.accepted, 0)
        self.agent.start_session(limit=1, include_marked=False, mode="bayangan")
        await self.post("items", {"items": cards})
        await self.wait_stopped()
        self.assertEqual([h["itemId"] for h in self.store.history()], [1])

    async def test_dismissed_suggestion_leaves_queue_and_counts_in_report(self) -> None:
        item = skim.parse_item(card(7))
        self.store.save_prediction(item, skim.Verdict("revision", (skim.BAD_MAIN,)), observation(item_id=7), "m")
        self.assertFalse(self.store.history()[0]["dismissed"])
        self.assertEqual(await self.post("dismiss", {"itemId": 7}), 200)
        self.assertTrue(self.store.history()[0]["dismissed"])
        self.assertIn("kamu tolak di riwayat: **1 item**", skim.build_report(self.store))
        await self.post("dismiss", {"itemId": 7, "dismissed": False})
        self.assertFalse(self.store.history()[0]["dismissed"])
        self.assertEqual(await self.post("dismiss", {"itemId": "7"}), 400)

    async def test_full_shadow_session(self) -> None:
        self.assertEqual(await self.post("items", {"items": [card(99)]}), 200)
        self.assertEqual(self.agent.accepted, 0)  # sesi belum dimulai
        self.agent.start_session(limit=12, include_marked=False)
        cards = [card(50, marked=True)] + [card(i) for i in range(1, 21)]
        await self.post("items", {"items": cards})
        await self.wait_stopped()
        self.assertEqual(self.batches, [10, 2])
        await self.post("label", {"itemId": 1, "status": "checked", "reasons": []})
        await self.post("label", {"itemId": 2, "status": "revision", "reasons": ["front_image"]})
        report = skim.build_report(self.store)
        self.assertIn("dibandingkan: **2 item**", report)
        self.assertIn("**1 dari 2** = 50.0%", report)

    async def test_learning_mode_records_marks_of_any_category_without_judging(self) -> None:
        self.agent.start_session(limit=3, include_marked=False, mode="belajar")
        def sample(item_id, status, **extra):
            extra = {"category": "Keychain", **extra}
            return card(item_id, marked=bool(status), markStatus=status, markDetail=f"{status} | x", **extra)
        await self.post("items", {"items": [sample(1, "checked"), sample(2, ""), sample(3, "checked", category="")]})
        self.assertEqual(self.agent.accepted, 1)
        await self.post("items", {"items": [sample(1, "revision")]})  # tanda diubah, bukan contoh baru
        self.assertEqual(self.agent.accepted, 1)
        self.assertIn("**Contoh Keychain:** 0 Checked, 1 Revision", self.agent.status_text())
        await self.post("items", {"items": [sample(i, "checked") for i in range(4, 9)]})
        self.assertFalse(self.agent.active)
        self.assertEqual([tuple(r) for r in self.store.sample_counts()], [("Keychain", 2, 1)])
        self.assertEqual(self.batches, [])

    async def test_quota_stops_without_saving_guesses(self) -> None:
        self.error = skim.QuotaExhausted("limit")
        self.agent.start_session(limit=10, include_marked=False)
        await self.post("items", {"items": [card(1)]})
        await self.wait_stopped()
        self.assertIn("limit", self.agent.message)
        self.assertFalse(self.store.has_prediction(skim.parse_item(card(1))))

    async def test_suggestions_only_visible_in_suggest_mode(self) -> None:
        async def ask() -> dict:
            url = "http://127.0.0.1:47899/skim/suggestions"
            async with self.http.post(url, json={"ids": [1, 2]}) as response:
                return (await response.json())["suggestions"]

        self.agent.start_session(limit=1, include_marked=False, mode="saran")
        await self.post("items", {"items": [card(1, imageCount=1)]})
        await self.wait_stopped()
        found = await ask()
        self.assertEqual(list(found), ["1"])
        self.assertEqual(found["1"]["reasons"], [skim.ONLY_ONE])
        self.agent.start_session(limit=1, include_marked=False)
        self.assertEqual(await ask(), {})

    async def test_approved_suggestions_do_not_inflate_accuracy(self) -> None:
        self.agent.start_session(limit=1, include_marked=False, mode="saran")
        await self.post("items", {"items": [card(1, imageCount=1)]})
        await self.wait_stopped()
        await self.post("label", {"itemId": 1, "status": "revision", "reasons": [], "approved": True})
        report = skim.build_report(self.store)
        self.assertIn("setujui: **1 item**", report)
        self.assertIn("Belum ada item", report)

    async def test_history_lists_judged_items_with_marks(self) -> None:
        self.assertEqual(skim.history_messages(self.store)[1], "")
        self.agent.start_session(limit=2, include_marked=False)
        await self.post("items", {"items": [card(1, name="=BAHAYA()"), card(2)]})
        await self.wait_stopped()
        await self.post("label", {"itemId": 2, "status": "checked", "reasons": []})
        async with self.http.get("http://127.0.0.1:47899/skim/history") as response:
            items = {i["itemId"]: i for i in (await response.json())["items"]}
        self.assertEqual((items[1]["mark"], items[2]["mark"]), (None, "checked"))
        text, table = skim.history_messages(self.store)
        self.assertIn("2 item", text)
        self.assertIn("'=BAHAYA()", table)

    async def test_busy_model_is_retried(self) -> None:
        self.error = skim.ModelsBusy("penuh")
        self.agent.start_session(limit=1, include_marked=False)
        await self.post("items", {"items": [card(1)]})
        for _ in range(30):
            if "sibuk" in self.agent.message:
                break
            await asyncio.sleep(0.05)
        self.assertIn("sibuk", self.agent.message)
        self.error = None
        await self.wait_stopped()
        self.assertEqual(self.agent.judged, 1)

    async def test_wrong_token_and_bad_label_are_rejected(self) -> None:
        async with aiohttp.ClientSession() as anonymous:
            async with anonymous.get("http://127.0.0.1:47899/skim/status") as response:
                self.assertEqual(response.status, 403)
        self.assertEqual(await self.post("label", {"itemId": "1", "status": "hapus"}), 400)

    async def test_late_mark_keeps_its_time(self) -> None:
        when = (datetime.now(skim.WIB) - timedelta(hours=2)).isoformat(timespec="seconds")
        self.assertEqual(await self.post("label", {"itemId": 5, "status": "checked", "markedAt": when}), 200)
        self.assertEqual(self.store.count_marks("2000", when)["checked"], 1)
        for bad in ("2099-01-01T00:00:00Z", "tadi"):
            self.assertEqual(await self.post("label", {"itemId": 5, "status": "checked", "markedAt": bad}), 400)

    async def test_dashboard_numbers_are_stored(self) -> None:
        page = "Hari ini · Screening 89% dari target hari ini Barang ditandai 576 · target ±721"
        self.assertEqual(await self.post("dashboard", {"text": page, "ageSeconds": 3.5}), 200)
        self.assertIn('"marked": 576', self.store.get_meta("dashboard_kpi"))
        self.assertEqual(await self.post("dashboard", {"text": "memuat", "ageSeconds": 0}), 422)
        self.assertEqual(await self.post("dashboard", {"text": page, "ageSeconds": "x"}), 400)


if __name__ == "__main__":
    unittest.main()


FIXTURES = Path(__file__).parent / "fixtures" / "skim"


def merch_seen(**changes) -> skim.MerchObservation:
    values = dict(item_id=1, foto="fisik", latar="oranye_studio", kualitas="bagus",
                  placeholder=False, tertulis="", jilid=0, nama="cocok", keyakinan=0.9, catatan="")
    return skim.MerchObservation(**{**values, **changes})


def stock(*rows, total=None) -> skim.Stock:
    raw = [{"source": s, "qty": q, "rack": r} for s, q, r in rows]
    return skim.parse_stock({"rows": raw, "total": sum(r["qty"] for r in raw) if total is None else total})


IN_SS = stock(("SS", 1, "1A-05"), ("BETA", 2, "1A-ML2"))


class MerchTests(unittest.TestCase):
    def setUp(self) -> None:
        rule = patch.object(skim, "LOCATION_RULE", True)
        rule.start()
        self.addCleanup(rule.stop)

    def verdict(self, orange: str = "studio", count: int = 3, place=IN_SS, **changes) -> skim.Verdict:
        item = skim.parse_item(card(imageCount=count, category="Keychain"))
        return skim.decide(item, merch_seen(**changes), skim.ImageFacts(orange=orange), stock=place)

    def test_category_kinds(self) -> None:
        self.assertEqual(skim.category_kind("Keychain"), "merch")
        self.assertEqual(skim.category_kind("acrylic stand, Badge"), "merch")
        self.assertEqual(skim.category_kind("Japanese Manga"), "merch")
        self.assertEqual(skim.category_kind("Nendoroid"), "mini")
        self.assertEqual(skim.category_kind("Prize Figure,Scale Figure"), "figure")
        self.assertIsNone(skim.category_kind("Prize Figure,Keychain"))
        self.assertIsNone(skim.category_kind("Poster"))

    def test_studio_photo_is_checked(self) -> None:
        self.assertEqual(self.verdict().status, "checked")

    def test_only_one_image_still_revision(self) -> None:
        self.assertEqual(self.verdict(count=1).reasons, (skim.ONLY_ONE,))

    def test_official_image_needs_photo(self) -> None:
        verdict = self.verdict(orange="bukan", foto="resmi", latar="lain")
        self.assertEqual(verdict.reasons, (skim.NEEDS_PHOTO, skim.BAD_MAIN))
        both = self.verdict(orange="bukan", count=1, foto="resmi", latar="lain")
        self.assertEqual(both.reasons, (skim.ONLY_ONE, skim.NEEDS_PHOTO, skim.BAD_MAIN))

    def test_bad_physical_photo_is_bad_main(self) -> None:
        for latar, orange in (("oranye_kain", "bukan"), ("meja", "redup"), ("oranye_kain", "redup")):
            verdict = self.verdict(orange=orange, latar=latar)
            self.assertEqual(verdict.reasons, (skim.BAD_MAIN,), latar)
        self.assertEqual(self.verdict(kualitas="jelek").reasons, (skim.BAD_MAIN,))

    def test_measured_studio_paper_beats_official_guess(self) -> None:
        self.assertEqual(self.verdict(foto="resmi", latar="lain").status, "checked")
        self.assertEqual(self.verdict(foto="resmi").status, "checked")
        self.assertEqual(self.verdict(latar="lain").status, "checked")
        self.assertEqual(self.verdict(foto="resmi", placeholder=True).status, "revision")
        self.assertEqual(self.verdict(foto="resmi", count=1).reasons, (skim.ONLY_ONE,))

    def test_manga_volume_is_compared_by_code(self) -> None:
        self.assertEqual(skim.volume_in_name("Kadokawa Manga Hikaru ga Shinda Natsu 3 - Mokumokuren"), 3)
        self.assertEqual(skim.volume_in_name("Manga Kimi wa Meido-sama 1 -  Shotan"), 1)
        self.assertIsNone(skim.volume_in_name("Dengeki Manga 86 -Eighty Six- Official Comic Anthology"))

        def verdict(category="Japanese Manga", **changes):
            item = skim.parse_item(card(category=category, name="Manga Natsu 3 - Mokumokuren"))
            return skim.decide(item, merch_seen(**changes), skim.ImageFacts(orange="studio"))

        wrong = verdict(jilid=4)
        self.assertEqual(wrong.reasons, (skim.WRONG_NAME,))
        self.assertIn("sampul jilid 4, nama item jilid 3", wrong.note)
        self.assertEqual(verdict(jilid=3).status, "checked")
        self.assertEqual(verdict(jilid=0).status, "checked")
        self.assertEqual(verdict(jilid=3, nama="tidak").status, "ragu")
        self.assertEqual(verdict(jilid=0, nama="tidak").reasons, (skim.WRONG_NAME,))
        self.assertEqual(verdict(category="Badge", jilid=4).status, "checked")

    def test_smooth_reddish_paper_needs_ai_to_agree(self) -> None:
        self.assertEqual(self.verdict(orange="rata").status, "checked")
        self.assertEqual(self.verdict(orange="rata", foto="resmi").status, "checked")
        for latar in ("oranye_kain", "meja", "lain"):
            self.assertEqual(self.verdict(orange="rata", latar=latar).status, "ragu")
        self.assertEqual(self.verdict(orange="rata", foto="resmi", latar="lain").status, "ragu")

    def test_reddish_background_texture(self) -> None:
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow tidak terpasang")
        def measure(noise: int) -> str:
            image = Image.new("RGB", (200, 200))
            image.putdata([(235 + noise * ((x + y) % 2), 95 + noise * ((x + y) % 2), 45)
                           for y in range(200) for x in range(200)])
            data = io.BytesIO()
            image.save(data, "PNG")
            return skim.measure_orange(data.getvalue())
        self.assertEqual(measure(0), "rata")
        self.assertEqual(measure(12), "redup")

    def test_conflicts_go_to_human(self) -> None:
        self.assertEqual(self.verdict(latar="meja").status, "ragu")
        self.assertEqual(self.verdict(foto="resmi", latar="meja").status, "ragu")
        self.assertEqual(self.verdict(orange="bukan", foto="resmi").status, "ragu")  # kemasan menyentuh tepi
        self.assertEqual(self.verdict(orange="").status, "ragu")
        self.assertEqual(self.verdict(keyakinan=0.3, latar="meja", orange="redup").status, "ragu")

    def test_dark_studio_paper_is_checked_with_approval(self) -> None:
        def verdict(category: str, orange: str = "redup", count: int = 3, **changes) -> skim.Verdict:
            item = skim.parse_item(card(imageCount=count, category=category))
            return skim.decide(item, merch_seen(**changes), skim.ImageFacts(orange=orange))

        for category in ("Keychain", "Badge", "Acrylic Stand", "Miscellaneous"):
            for orange in ("redup", "bukan"):
                result = verdict(category, orange)
                self.assertEqual((result.status, result.manual), ("checked", True), category)
                self.assertIn("tidak oranye terang", result.note)
        for category in ("Japanese Manga", "Plush"):
            self.assertEqual(verdict(category).status, "ragu", category)
        self.assertEqual(verdict("Badge", latar="oranye_kain").status, "ragu")  # lokasinya belum dicek
        self.assertEqual(verdict("Badge", count=1).reasons, (skim.ONLY_ONE,))
        self.assertEqual(verdict("Badge", keyakinan=0.3).status, "ragu")
        self.assertEqual(verdict("Badge", kualitas="ragu").status, "ragu")
        self.assertFalse(verdict("Badge", orange="studio").manual)

    def test_stock_table_is_read_carefully(self) -> None:
        self.assertEqual((IN_SS.photo, IN_SS.complete), ("bisa", True))
        self.assertEqual(stock(("omega", 1, "")).photo, "bisa")
        self.assertEqual(stock(("ALPHA", 1, ""), ("BETA", 1, "")).photo, "mungkin")
        self.assertEqual(stock(("DELTA", 1, ""), ("LAMBDA", 2, "")).photo, "tidak")
        self.assertEqual(stock(("SS", 0, "1A-05"), ("BETA", 2, "")).photo, "tidak")  # stok SS habis
        self.assertEqual(stock(("BETA", 2, ""), total=5).photo, "")  # ada baris yang tidak terbaca
        self.assertEqual(stock(("SS", 1, ""), total=5).photo, "bisa")
        self.assertEqual(stock(("GAMMA", 1, ""), ("SIGMA", 2, "")).photo, "tidak")
        self.assertEqual(stock(("RPO BDE", 1, ""), ("DELTA", 1, "")).photo, "bisa")
        self.assertEqual(stock(("TOKO BARU", 1, "")).photo, "")
        for bad in (None, {}, {"rows": "x"}, {"rows": [None], "total": 0}, {"rows": [{"source": "BETA", "qty": "2"}], "total": 2}):
            self.assertEqual(skim.parse_stock(bad).photo, "")

    def test_location_rule_is_off_until_the_reader_is_proven(self) -> None:
        with patch.object(skim, "LOCATION_RULE", False):
            for place in (None, skim.Stock(), stock(("DELTA", 1, ""))):
                verdict = self.verdict(orange="bukan", foto="resmi", latar="lain", place=place)
                self.assertEqual((verdict.status, verdict.reasons), ("revision", (skim.NEEDS_PHOTO, skim.BAD_MAIN)))
                self.assertFalse(verdict.locate)

    def test_reshoot_depends_on_where_the_item_is(self) -> None:
        far, maybe, unread = stock(("DELTA", 1, ""), ("BETA", 2, "")), stock(("ALPHA", 1, "")), skim.Stock()
        seen_all = skim.Gallery(("resmi", "resmi"), True)
        item = lambda n: skim.parse_item(card(imageCount=n, category="Badge"))
        official = dict(foto="resmi", latar="lain")
        cloth = dict(latar="oranye_kain")

        def verdict(place, count=3, gallery=seen_all, **changes):
            return skim.decide(item(count), merch_seen(**changes), skim.ImageFacts(orange="bukan"), gallery, stock=place)

        for changes in (official, cloth):
            result = verdict(far, **changes)  # tetap Revision, dengan alasan yang sama seperti di SS
            self.assertEqual((result.status, result.reasons), ("revision", verdict(IN_SS, **changes).reasons))
            self.assertIn("DELTA, BETA", result.note)
            for place in (maybe, unread, None):
                self.assertEqual(verdict(place, **changes).status, "ragu")
            for place in (far, maybe, unread, None):  # gambarnya cuma satu: alasannya hanya itu
                self.assertEqual(verdict(place, 1, None, **changes).reasons, (skim.ONLY_ONE,))
        self.assertEqual(verdict(IN_SS, **official).reasons, (skim.NEEDS_PHOTO, skim.BAD_MAIN))
        self.assertEqual(verdict(IN_SS, **cloth).reasons, (skim.BAD_MAIN,))
        # Foto fisiknya sudah ada di gambar lain: tidak perlu difoto, jadi lokasinya tidak berpengaruh.
        ready = skim.Gallery(("fisik_jelas", "resmi"), True)
        self.assertEqual(verdict(far, gallery=ready, **official).reasons, (skim.BAD_MAIN,))
        self.assertEqual(verdict(far, **official, nama="tidak").reasons, (skim.NEEDS_PHOTO, skim.BAD_MAIN, skim.WRONG_NAME))
        self.assertNotIn("DELTA", verdict(far).note)  # fotonya sudah bagus: lokasinya tidak disebut
        self.assertTrue(verdict(None, **official).locate)
        self.assertFalse(verdict(unread, **official).locate)

    def test_figure_observation_for_merch_is_unsure(self) -> None:
        item = skim.parse_item(card(category="Badge"))
        self.assertEqual(skim.decide(item, observation()).status, "ragu")

    def test_orange_measurement_on_owner_examples(self) -> None:
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest("Pillow tidak terpasang")
        for path in sorted(FIXTURES.glob("*.jpg")):
            expected = "studio" if "_bagus" in path.stem and not path.stem.startswith("mini") else None
            found = skim.measure_orange(path.read_bytes())
            if expected:
                self.assertEqual(found, expected, path.stem)
            else:
                self.assertNotEqual(found, "studio", path.stem)


def mini_seen(**changes) -> skim.MiniObservation:
    values = dict(item_id=1, kolase="kiri_besar", besar="seluruh_badan", kecil_1="seluruh_badan",
                  kecil_2="seluruh_badan", pose_kembar=False, siluet=False, tempelan=False,
                  placeholder=False, hitam_putih=False, nama="cocok", keyakinan=0.9, catatan="")
    return skim.MiniObservation(**{**values, **changes})


class MiniFigureTests(unittest.TestCase):
    def verdict(self, count: int = 3, **changes) -> skim.Verdict:
        item = skim.parse_item(card(imageCount=count, category="Nendoroid"))
        return skim.decide(item, mini_seen(**changes))

    def test_full_body_collage_is_checked_even_all_front(self) -> None:
        self.assertEqual(self.verdict().status, "checked")

    def test_zoomed_panel_is_bad_main(self) -> None:
        self.assertEqual(self.verdict(besar="setengah_badan").reasons, (skim.BAD_MAIN,))
        self.assertEqual(self.verdict(kecil_1="wajah").reasons, (skim.BAD_MAIN,))
        both = self.verdict(besar="setengah_badan", kecil_1="setengah_badan")
        self.assertEqual(both.reasons, (skim.BAD_MAIN,))

    def test_half_body_only_in_small_panels_is_unsure(self) -> None:
        self.assertEqual(self.verdict(kecil_1="setengah_badan", kecil_2="setengah_badan").status, "ragu")
        self.assertEqual(self.verdict(kecil_1="setengah_badan", pose_kembar=True).status, "revision")

    def test_single_photo_or_twin_pose_is_bad_main(self) -> None:
        self.assertEqual(self.verdict(kolase="tidak").reasons, (skim.BAD_MAIN,))
        self.assertEqual(self.verdict(pose_kembar=True).reasons, (skim.BAD_MAIN,))

    def test_unclear_panel_goes_to_human(self) -> None:
        self.assertEqual(self.verdict(kecil_2="ragu").status, "ragu")

    def test_figure_observation_is_not_used_for_mini(self) -> None:
        item = skim.parse_item(card(category="Mini Figure"))
        self.assertEqual(skim.decide(item, observation()).status, "ragu")

    def test_old_mini_prediction_is_judged_again(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = skim.SkimStore(Path(folder) / "s.db")
            item = skim.parse_item(card(category="Nendoroid"))
            store.save_prediction(item, skim.Verdict("ragu"), observation(), "m")
            self.assertFalse(store.has_prediction(item))
            store.save_prediction(item, skim.Verdict("checked"), mini_seen(), "m")
            self.assertTrue(store.has_prediction(item))


class MerchIntakeTests(unittest.IsolatedAsyncioTestCase):
    async def test_preorder_merch_skipped_and_batches_not_mixed(self) -> None:
        batches: list[list[int]] = []

        async def judge(items):
            batches.append([i.item_id for i in items])
            return {}, "-"

        with tempfile.TemporaryDirectory() as folder:
            agent = skim.SkimAgent(skim.SkimStore(Path(folder) / "s.db"), judge, "t" * 32)
            agent.start_session(10, False)
            raws = [card(1, category="Keychain", preorder=True), card(2, category="Keychain"),
                    card(3), card(4, category="Badge"), card(5, category="Nendoroid")]
            for raw in raws:
                item = skim.parse_item(raw)
                if item.preorder and item.kind == "merch":
                    continue
                agent._queue.append(item)
            first = agent._take(10)
            second = agent._take(10)
            third = agent._take(10)
        self.assertEqual([i.item_id for i in first], [2, 4])
        self.assertEqual([i.item_id for i in second], [3])
        self.assertEqual([i.item_id for i in third], [5])
        self.assertTrue(skim.parse_item(raws[0]).preorder)


class MerchStockTests(unittest.TestCase):
    def test_merch_only_from_ready_filter(self) -> None:
        merch = "Merchandise - Acrylic Stand"
        for stock in ("semua", "PO", "ready,PO"):
            self.assertTrue(skim.parse_item(card(category=merch, stock=stock)).preorder, stock)
        self.assertFalse(skim.parse_item(card(category=merch, stock="ready")).preorder)
        self.assertFalse(skim.parse_item(card(category="Prize Figure", stock="semua")).preorder)


class SearchUrlTests(unittest.TestCase):
    def test_default_engine_is_haiku(self) -> None:
        self.assertEqual(skim.default_engine({"gemini": [], "haiku": []}), "haiku")
        self.assertEqual(skim.default_engine({"gemini": []}), "gemini")

    def test_urls_and_default_stock(self) -> None:
        self.assertEqual(skim.default_stock("Badge"), "ready")
        self.assertEqual(skim.default_stock("Prize Figure"), "semua")
        self.assertEqual(skim.default_stock("Nendoroid"), "semua")
        self.assertIn("page=1%2C40&category=Prize+Figure&sort=", skim.search_url("Prize Figure", "semua"))
        self.assertIn("ordertype=PO", skim.search_url("Scale Figure", "po"))
        for name in skim.CATEGORY_NAMES:
            self.assertIsNotNone(skim.category_kind(name), name)

    def test_category_with_group_prefix(self) -> None:
        url = skim.search_url("Keychain", "ready")
        self.assertIn("category=Merchandise+-+Keychain&ordertype=ready", url)
        for name, value in {
            "Badge": "Merchandise+-+Badge",
            "Plush": "Merchandise+-+Plush",
            "Acrylic Stand": "Merchandise+-+Acrylic+Stand",
            "Miscellaneous": "Merchandise+-+Miscellaneous",
            "Japanese Manga": "Japanese+Manga",
        }.items():
            self.assertIn(f"category={value}&ordertype=ready", skim.search_url(name, "ready"))
        self.assertEqual(skim.category_kind("Merchandise - Keychain"), "merch")
        self.assertIsNone(skim.category_kind("Merchandise - Poster"))
        raw = {
            "itemId": 1, "imageCount": 2, "name": "x", "path": "/items/1/x",
            "imageUrl": "https://kyoucdn.id/a.jpg", "category": "Merchandise - Keychain",
        }
        self.assertEqual(skim.parse_item(raw).category, "Keychain")
        raw["category"] = "Merchandise - Poster"
        self.assertIsNone(skim.parse_item(raw))
        self.assertEqual(skim.parse_item(raw, any_category=True).category, "Merchandise - Poster")


class PreorderPlushTests(unittest.IsolatedAsyncioTestCase):
    """Permintaan pemilik 24 Des: Plush PO dinilai, yang penting gambar utama 1:1."""

    def test_square_rule(self) -> None:
        self.assertEqual(skim.decide_po((720, 720)).status, "checked")
        self.assertTrue(skim.decide_po((720, 720)).manual)
        self.assertEqual(skim.decide_po((720, 722)).status, "checked")
        wide = skim.decide_po((666, 1000))
        self.assertEqual((wide.status, wide.reasons), ("revision", (skim.BAD_MAIN,)))
        self.assertIn("666x1000", wide.note)
        self.assertEqual(skim.decide_po(None).status, "ragu")
        self.assertIsNone(skim.image_size(b"bukan gambar"))
        single = skim.decide_po((720, 720), 1)
        self.assertEqual((single.status, single.reasons), ("revision", (skim.ONLY_ONE,)))
        both = skim.decide_po((600, 900), 1)
        self.assertEqual(both.reasons, (skim.BAD_MAIN, skim.ONLY_ONE))
        self.assertEqual(skim.decide_po(None, 1).status, "revision")

    def test_only_plush_po_is_judged(self) -> None:
        plush_po = skim.parse_item(card(category="Merchandise - Plush", stock="PO"))
        plush_ready = skim.parse_item(card(category="Merchandise - Plush", stock="ready"))
        keychain_po = skim.parse_item(card(category="Merchandise - Keychain", stock="PO"))
        manga_po = skim.parse_item(card(category="Japanese Manga", stock="PO"))
        self.assertTrue(skim.judged_as_po(plush_po))
        self.assertFalse(skim.judged_as_po(plush_ready))
        self.assertTrue(skim.judged_as_po(keychain_po))
        self.assertFalse(skim.judged_as_po(manga_po))
        self.assertTrue(skim.po_allowed("Plush"))
        self.assertTrue(skim.po_allowed("Plush, Keychain"))
        self.assertFalse(skim.po_allowed("Plush, Japanese Manga"))

    async def test_po_batch_skips_ai(self) -> None:
        from PIL import Image

        def jpeg(size):
            buffer = io.BytesIO()
            Image.new("RGB", size).save(buffer, "JPEG")
            return buffer.getvalue()

        calls: list[list[int]] = []

        async def judge(items):
            calls.append([i.item_id for i in items])
            return {}, "-"

        sizes = {1: (720, 720), 2: (550, 1012)}

        async def fake_read(url):
            return jpeg(sizes[int(url.rsplit("/", 1)[1].split(".")[0])]) if "/thumbnail/" not in url else None

        with tempfile.TemporaryDirectory() as folder:
            store = skim.SkimStore(Path(folder) / "s.db")
            agent = skim.SkimAgent(store, judge, "t" * 32)
            agent.start_session(10, False, "saran", "Plush", "po")
            items = [
                skim.parse_item(card(i, category="Merchandise - Plush", stock="PO",
                                     imageUrl=f"https://kyoucdn.id/thumbnail/items/{i}.jpg"))
                for i in (1, 2)
            ]
            with patch.object(skim, "read_full_image", lambda url: fake_read(url.replace("/thumbnail/", "/", 1))):
                await agent._judge_batch(items)
            with store._connect() as db:
                rows = dict(db.execute("SELECT item_id, status FROM predictions").fetchall())
        self.assertEqual(calls, [])
        self.assertEqual(rows, {1: "checked", 2: "revision"})
        self.assertEqual(agent.judged, 2)


class SquareImageTests(unittest.IsolatedAsyncioTestCase):
    """Halaman Revisi: gambar PO yang bukan 1:1 dijadikan 1:1 dengan latar putih, tanpa dipotong."""

    @staticmethod
    def png(size, color=(200, 0, 0, 255)):
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGBA", size, color).save(buffer, "PNG")
        return buffer.getvalue()

    def open(self, data):
        from PIL import Image

        return Image.open(io.BytesIO(data))

    def test_tall_and_wide_get_white_sides(self) -> None:
        tall = self.open(skim.make_square(self.png((666, 1000))))
        self.assertEqual(tall.size, (1000, 1000))
        self.assertEqual(tall.getpixel((0, 500))[:3], (255, 255, 255))
        self.assertEqual(tall.getpixel((500, 0))[:3], (200, 0, 0))
        self.assertEqual(tall.getpixel((500, 999))[:3], (200, 0, 0))
        wide = self.open(skim.make_square(self.png((1000, 600))))
        self.assertEqual(wide.size, (1000, 1000))
        self.assertEqual(wide.getpixel((500, 0))[:3], (255, 255, 255))
        self.assertEqual(wide.getpixel((0, 500))[:3], (200, 0, 0))

    def test_transparent_becomes_white_and_square_or_broken_is_skipped(self) -> None:
        clear = self.open(skim.make_square(self.png((400, 600), (0, 0, 0, 0))))
        self.assertEqual(clear.getpixel((200, 300))[:3], (255, 255, 255))
        self.assertIsNone(skim.make_square(self.png((720, 720))))
        self.assertIsNone(skim.make_square(b"rusak"))

    async def test_square_list_and_saving(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = skim.SkimStore(Path(folder) / "s.db")
            agent = skim.SkimAgent(store, None, "t" * 32)
            item = skim.parse_item(card(7, category="Merchandise - Plush", stock="PO"))
            store.save_prediction(item, skim.decide_po((550, 1012)), None, skim.PO_MODEL)
            single = skim.parse_item(card(9, category="Merchandise - Plush", stock="PO", imageCount=1))
            store.save_prediction(single, skim.decide_po((720, 720), 1), None, skim.PO_MODEL)
            other = skim.parse_item(card(8, category="Merchandise - Plush"))
            store.save_prediction(other, skim.Verdict("revision", (skim.BAD_MAIN,)), None, "haiku")
            for item_id in (10, 11):
                wide = skim.parse_item(card(item_id, category="Merchandise - Plush", stock="PO"))
                store.save_prediction(wide, skim.decide_po((550, 1012)), None, skim.PO_MODEL)
            photos = Path(folder) / "foto"
            # Hanya yang sudah kamu tandai Revision: saran yang belum ditandai dan yang kamu Checked tidak masuk.
            self.assertEqual(store.square_list(photos), [])
            store.save_label(7, "revision", [skim.BAD_MAIN])
            store.save_label(11, "checked", [])
            self.assertEqual([i["itemId"] for i in store.square_list(photos)], [7])

            async def fake_read(url):
                return self.png((550, 1012))

            class Request:
                async def json(self):
                    return {"itemId": 7}

            with patch.dict("os.environ", {"YUKINOSHITA_PHOTO_DIR": str(photos)}), \
                    patch.object(skim, "read_full_image", fake_read):
                reply = await agent._handle_square(Request())
            import json as _json

            body = _json.loads(reply.text)
            self.assertEqual((body["from"], body["to"]), ("550x1012", "1012x1012"))
            self.assertTrue(Path(body["path"]).name.startswith("7-1x1"))
            self.assertEqual(self.open(Path(body["path"]).read_bytes()).size, (1012, 1012))
            listed = store.square_list(photos)[0]
            self.assertTrue(listed["done"])

            # Gambar utama di kyou.id diganti: masih bukan 1:1 tetap di daftar, sudah 1:1 keluar.
            class Check:
                def __init__(self, item_id, url):
                    self.body = {"itemId": item_id, "imageUrl": url}

                async def json(self):
                    return self.body

            sizes = iter([(550, 1012), (1012, 1012)])

            async def new_image(url):
                return self.png(next(sizes))

            with patch.dict("os.environ", {"YUKINOSHITA_PHOTO_DIR": str(photos)}), \
                    patch.object(skim, "read_full_image", new_image):
                bad = await agent._handle_square_check(Check(7, "https://evil.example/a.jpg"))
                self.assertEqual(bad.status, 400)
                still = _json.loads((await agent._handle_square_check(Check(7, "https://kyoucdn.id/items/a.jpg"))).text)
                self.assertEqual(still, {"fixed": False, "size": "550x1012"})
                self.assertEqual([i["itemId"] for i in store.square_list(photos)], [7])
                done = _json.loads((await agent._handle_square_check(Check(7, "https://kyoucdn.id/items/b.jpg"))).text)
                self.assertEqual(done, {"fixed": True, "size": "1012x1012"})
                self.assertEqual(store.square_list(photos), [])


class PreorderNameTests(unittest.IsolatedAsyncioTestCase):
    async def test_po_uses_name_check(self) -> None:
        from PIL import Image

        buffer = io.BytesIO()
        Image.new("RGB", (720, 720)).save(buffer, "JPEG")

        async def judge(items):
            raise AssertionError("PO tidak boleh memanggil AI penilai gambar")

        async def fake_read(url):
            return buffer.getvalue()

        with tempfile.TemporaryDirectory() as folder:
            store = skim.SkimStore(Path(folder) / "s.db")
            agent = skim.SkimAgent(store, judge, "t" * 32)
            agent.start_session(10, False, "saran", "Keychain", "po")
            item = skim.parse_item(card(3, category="Merchandise - Keychain", stock="PO"))
            done = asyncio.get_running_loop().create_future()
            done.set_result({3: skim.item_names.NameIssue("Keychainn", "Keychain", True)})
            agent._name_tasks[3] = done
            with patch.object(skim, "read_full_image", fake_read):
                await agent._judge_batch([item])
            with store._connect() as db:
                status, reasons = db.execute("SELECT status, reasons FROM predictions").fetchone()
        self.assertEqual(status, "revision")
        self.assertIn(skim.WRONG_NAME, reasons)
