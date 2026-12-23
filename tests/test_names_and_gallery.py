import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from yukinoshita_bot import item_names
from yukinoshita_bot import skim_agent as skim

from tests.test_skim_agent import card, observation

URL = "https://kyoucdn.id/thumbnail/items/{}-x.jpg"
NAMES = [f"Badge {n} - Jujutsu Kaisen (6cm)" for n in range(3)]


class NameTests(unittest.TestCase):
    def claim(self, name, written, right):
        return item_names.check_claim(name, written, right, NAMES)

    def test_typo_accepted_and_variants_ignored(self) -> None:
        self.assertTrue(self.claim("Badge - Jujutsu Kaizen", "Jujutsu Kaizen", "Jujutsu Kaisen").sure)
        self.assertIsNone(self.claim("Badge - Bungo Stray Dogs", "Bungo Stray Dogs", "Bungou Stray Dogs"))
        self.assertIsNone(self.claim("Badge - HAIKYU", "HAIKYU", "Haikyu!!"))
        self.assertIsNone(self.claim("Badge - Demon Slayer", "Demon Slayer", "Kimetsu no Yaiba"))
        # AI menyebut tulisan yang tidak ada di nama.
        self.assertIsNone(self.claim("Badge - Naruto", "Jujutsu Kaizen", "Jujutsu Kaisen"))

    def test_two_letter_typo_without_support_is_unsure(self) -> None:
        self.assertFalse(self.claim("A - Hinowa ga Crush!", "Hinowa ga Crush!", "Hinowa ga CROSS!").sure)

    def test_near_known_title(self) -> None:
        known = item_names.known_series(NAMES + [f"A {n} - Honkai Impact 3rd" for n in range(3)])
        self.assertEqual(item_names.near_known("Plush - Jujutsu Kaisne (9cm)", known).right, "Jujutsu Kaisen")
        self.assertIsNone(item_names.near_known("Plush - Jujutsu Kaisen", known))
        self.assertIsNone(item_names.near_known("Plush - Honkai Impact 4rd", known))

    def test_bad_answer_is_ignored(self) -> None:
        for text in ("", "maaf", '[{"item_id": 9, "tertulis": "a", "benar": "b"}]', "[1]", '[{"item_id": 1}]'):
            self.assertEqual(item_names.parse_claims(text, {1: "x"}, []), {})

    def test_applies_to_every_category(self) -> None:
        sure = item_names.NameIssue("Jujutsu Kaizen", "Jujutsu Kaisen", True)
        for start in (skim.Verdict("checked"), skim.Verdict("ragu", (), "x"), skim.Verdict("revision", (skim.BAD_MAIN,))):
            verdict = skim.with_name_issue(start, sure)
            self.assertEqual((verdict.status, verdict.reasons), ("revision", (*start.reasons, skim.WRONG_NAME)))
        unsure = item_names.NameIssue("Crush", "Cross", False)
        self.assertEqual(skim.with_name_issue(skim.Verdict("checked"), unsure).status, "ragu")
        self.assertEqual(skim.with_name_issue(skim.Verdict("revision", (skim.BAD_MAIN,)), unsure).reasons, (skim.BAD_MAIN,))


class GalleryDecisionTests(unittest.TestCase):
    def verdict(self, gallery, facts=skim.ImageFacts(), **seen):
        return skim.decide(skim.parse_item(card()), observation(**seen), facts, gallery)

    def test_back_photo_elsewhere_means_revision(self) -> None:
        found = skim.Gallery(("depan", "belakang"), True)
        for view in ("samping", "depan"):
            verdict = self.verdict(found, kecil_2=view)
            self.assertEqual((verdict.status, verdict.reasons), ("revision", (skim.BAD_MAIN,)))
            self.assertIn("foto belakang di gambar lain", verdict.note)

    def test_angled_back_photo_is_left_to_the_owner(self) -> None:
        verdict = self.verdict(skim.Gallery(("serong_belakang",), True), kecil_2="samping")
        self.assertEqual(verdict.status, "ragu")
        self.assertIn("foto dari arah belakang di gambar lain", verdict.note)

    def test_no_back_photo_settles_the_side_view(self) -> None:
        plain = skim.ImageFacts(plain_backdrop=True)
        self.assertEqual(self.verdict(None, plain, kecil_2="samping").status, "ragu")
        self.assertEqual(self.verdict(skim.Gallery(("zoom",), True), plain, kecil_2="samping").status, "checked")
        self.assertEqual(self.verdict(skim.Gallery(("zoom",), True), kecil_2="depan").status, "ragu")

    def test_only_opened_when_it_matters(self) -> None:
        item = skim.parse_item(card())
        need = lambda i=item, **s: skim.needs_gallery(i, observation(**s), skim.ImageFacts())
        self.assertTrue(need(kecil_2="samping"))
        self.assertFalse(need(kecil_2="belakang"))
        self.assertFalse(need(kecil_1="belakang", kecil_2="depan"))
        self.assertFalse(need(skim.parse_item(card(imageCount=1)), kecil_2="samping"))
        self.assertFalse(need(skim.parse_item(card(category="Nendoroid")), kecil_2="samping"))
        self.assertTrue(need(skim.parse_item(card(name="Saber Bust")), kolase="tidak"))

    def test_answers_and_addresses_are_checked(self) -> None:
        self.assertEqual(skim.parse_gallery('[{"nomor":2,"isi":"zoom"},{"nomor":1,"isi":"depan"}]', 2), ["depan", "zoom"])
        for bad in ("", '[{"nomor":1,"isi":"depan"}]', '[{"nomor":1,"isi":"x"},{"nomor":2,"isi":"zoom"}]'):
            self.assertIsNone(skim.parse_gallery(bad, 2))
        urls = [URL.format(1), URL.format(2), "https://kyoucdn.id/items/2-x.jpg", "https://jahat.id/items/3-x.jpg",
                "http://kyoucdn.id/items/4-x.jpg", 5]
        self.assertEqual(skim.clean_gallery(urls, URL.format(1)), [URL.format(2)])


class FlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_names_and_gallery_from_start_to_end(self) -> None:
        class Judge:
            facts: dict = {}
            own, views = "samping", ["zoom", "belakang"]
            asked: list = []

            async def __call__(self, items):
                return {i.item_id: observation(item_id=i.item_id, kecil_2="samping") for i in items}, "m"

            async def check_names(self, items):
                self.asked.append(len(items))
                return {2: item_names.NameIssue("Narvto", "Naruto", True)}

            async def view_gallery(self, urls, main_url, layout):
                return self.own, self.views

        async def post(handler, body):
            async def read():
                return body
            return json.loads((await handler(SimpleNamespace(json=read))).text)

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            store = skim.SkimStore(Path(folder) / "s.db")
            judge = Judge()
            agent = skim.SkimAgent(store, judge, "t" * 32)
            agent.start_session(10, False, "saran", "Prize Figure")
            await post(agent._handle_items, {"items": [card(1), card(2)]})
            await agent._judge_batch(agent._take(10))
            before = {r["itemId"]: r for r in store.history()}
            self.assertEqual(judge.asked, [2])
            self.assertEqual((before[1]["status"], before[2]["reasons"]), ("checked", [skim.WRONG_NAME]))

            wanted = agent._state()["gallery"]
            self.assertEqual((wanted["itemId"], wanted["url"]), (1, "https://kyou.id/items/1/figure"))
            state = await post(agent._handle_gallery, {"itemId": 1, "images": [URL.format(8), URL.format(9)]})
            self.assertEqual(state["gallery"]["itemId"], 2)
            await asyncio.gather(*agent._gallery_tasks)
            self.assertEqual({r["itemId"]: r["reasons"] for r in store.history()}[1], [skim.BAD_MAIN])

            # Panel kecil kedua ternyata sudah foto belakang: tidak ada yang perlu diperbaiki.
            judge.own = "belakang"
            await agent._judge_batch([skim.parse_item(card(3))])
            agent._gallery[2] = agent._gallery.pop(2)  # nomor 3 lebih dulu
            await post(agent._handle_gallery, {"itemId": 3, "images": [URL.format(8), URL.format(9)]})
            await asyncio.gather(*agent._gallery_tasks)
            self.assertEqual({r["itemId"]: r["status"] for r in store.history()}[3], "checked")

            # Panelnya cuma terpotong sedikit: hasil gambar lain tetap dipakai (uji kyou.id asli 23 Des).
            judge.own = "zoom"
            for number, side, expected in ((4, "depan", "revision"), (5, "samping", "ragu")):
                item = skim.parse_item(card(number))
                store.save_prediction(item, skim.Verdict("checked", (), ""), None, "uji")
                await agent._judge_gallery([URL.format(8)], item, observation(kecil_2=side), skim.ImageFacts(), None)
                self.assertEqual({r["itemId"]: r["status"] for r in store.history()}[number], expected)
            judge.own = "samping"

            # Sudah disetujui sebelum gambar lain selesai dilihat: tidak diubah lagi.
            store.save_label(2, "revision", [skim.WRONG_NAME], "saran")
            state = await post(agent._handle_gallery, {"itemId": 2, "images": [URL.format(8), URL.format(9)]})
            await asyncio.gather(*agent._gallery_tasks)
            self.assertIsNone(state["gallery"])
            self.assertEqual({r["itemId"]: r["reasons"] for r in store.history()}[2], [skim.WRONG_NAME])

    def test_decided_suggestion_is_not_judged_again(self) -> None:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            store = skim.SkimStore(Path(folder) / "s.db")
            for number in (1, 2):
                store.save_prediction(skim.parse_item(card(number)), skim.Verdict("checked", (), ""), None, "uji")
            store.save_label(1, "checked", [], "saran")
            with store._connect() as db:
                db.execute("UPDATE predictions SET version=1")
            self.assertTrue(store.has_prediction(skim.parse_item(card(1))))
            self.assertFalse(store.has_prediction(skim.parse_item(card(2))))
            self.assertFalse(store.has_prediction(skim.parse_item(card(1, imageCount=9))))


if __name__ == "__main__":
    unittest.main()
