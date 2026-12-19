import asyncio
import io
import tempfile
import unittest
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


class DecideTests(unittest.TestCase):
    def verdict(self, count: int = 3, **changes) -> skim.Verdict:
        return skim.decide(skim.parse_item(card(imageCount=count)), observation(**changes))

    def test_standard_collage_is_checked(self) -> None:
        self.assertEqual(self.verdict().status, "checked")

    def test_swapped_front_and_back_is_revision(self) -> None:
        verdict = self.verdict(kecil_1="belakang", kecil_2="depan")
        self.assertEqual((verdict.status, verdict.reasons), ("revision", (skim.BAD_MAIN,)))

    def test_side_or_other_full_body_pose_may_replace_back(self) -> None:
        self.assertEqual(self.verdict(kecil_2="samping").status, "checked")
        self.assertEqual(self.verdict(kecil_2="depan").status, "ragu")

    def test_small_panels_must_be_full_body(self) -> None:
        self.assertEqual(self.verdict(kecil_1="zoom").reasons, (skim.BAD_MAIN,))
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
        self.assertEqual(self.verdict(tempelan=True).reasons, (skim.BAD_MAIN,))

    def test_cropped_small_panel_is_revision(self) -> None:
        self.assertEqual(self.verdict(kecil_1_utuh=False).status, "revision")
        self.assertEqual(self.verdict(kecil_2_utuh=False).status, "revision")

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
        self.assertEqual(self.verdict(latar_sama=False).reasons, (skim.BAD_MAIN,))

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
        self.assertIsNone(skim.parse_item(card(category="Nendoroid")))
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


if __name__ == "__main__":
    unittest.main()
