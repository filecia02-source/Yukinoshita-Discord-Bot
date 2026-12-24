import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from yukinoshita_bot import skim_agent as skim


def raw(item_id: int, name: str, *reasons: str, **extra) -> dict:
    return {
        "itemId": item_id, "path": f"/items/{item_id}/x", "name": name, "imageUrl": f"https://kyoucdn.id/items/{item_id}-x.jpg",
        "imageCount": 1, "reasons": list(reasons), "note": "", "by": "Staf", "markedAt": "2026-12-18 16:19", **extra,
    }


class QueueTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = skim.SkimStore(Path(self.tmp.name) / "skim.sqlite3")
        self.agent = skim.SkimAgent(self.store, lambda *_: None, "t" * 32)

    async def read(self, items: list, total: int | None = None, **extra) -> tuple[int, dict]:
        body = {"items": items, "total": len(items) if total is None else total, "ageSeconds": 1, **extra}
        with patch.object(skim, "_read_json", AsyncMock(return_value=body)):
            reply = await self.agent._handle_queue(SimpleNamespace())
        return reply.status, json.loads(reply.text)

    def skimmed(self, item_id: int, category: str, *codes: str) -> None:
        item = skim.SkimItem(item_id, "Lama", f"https://kyou.id/items/{item_id}/x", "https://kyoucdn.id/thumbnail/items/a.jpg", 1, category)
        self.store.save_prediction(item, skim.Verdict("revision", (), "catatan skim"), None, "uji")
        self.store.save_label(item_id, "revision", list(codes), at="2026-12-19T10:00:00+07:00")

    async def test_queue_replaces_the_old_list(self) -> None:
        self.skimmed(1, "Japanese Manga", "image_count")  # sudah dibenerin, jadi tidak ada lagi di antrean
        self.skimmed(2, "Keychain", "image_count")
        self.assertEqual({i["itemId"] for i in self.store.image_list()}, {1, 2})
        status, state = await self.read([
            raw(2, "Barang Tanpa Jenis", "Image only 1"),
            raw(3, "PVC Figure 1/7 Miku", "Bad Main Image", note="kolase lama"),
            raw(4, "Miku Badge", "Bad Main Image", "Perlu foto fisik"),
            raw(5, "Miku Badge", "Bad Main Image", "Image only 1", "Perlu foto fisik"),
            raw(6, "Kodansha Manga Miku 3", "Image only 1"),
            raw(7, "Miku Acrylic Stand", "Bad Main Image"),
            raw(8, "Miku Badge", "Wrong Item Name"),
        ])
        self.assertEqual((status, state["read"], state["total"]), (200, 7, 7))
        rows = {i["itemId"]: i for i in self.store.image_list()}
        self.assertEqual({n: i["kind"] for n, i in rows.items()}, {2: "merch", 3: "figure", 5: "merch", 6: "manga", 7: "merch"})
        self.assertEqual({i["itemId"] for i in self.store.photo_list()}, {4, 5})
        self.assertEqual((rows[2]["category"], rows[2]["note"], rows[3]["note"]), ("Keychain", "catatan skim", "kolase lama"))
        self.assertEqual((rows[3]["by"], rows[3]["markedAt"]), ("Staf", "2026-12-18T16:19:00+07:00"))
        self.assertEqual(rows[3]["imageUrl"], "https://kyoucdn.id/thumbnail/items/3-x.jpg")

    async def test_marks_after_reading_are_followed(self) -> None:
        await self.read([raw(1, "Miku Badge", "Image only 1"), raw(2, "Rei Badge", "Image only 1")])
        later = (datetime.now(skim.WIB) + timedelta(minutes=1)).isoformat(timespec="seconds")
        self.store.save_label(1, "checked", [], at=later)
        self.store.save_label(2, "revision", ["physical_photo"], at=later)
        self.skimmed(3, "Badge", "image_count")  # tanda lama yang tidak ada di antrean
        self.skimmed(4, "Badge", "image_count")
        self.store.save_label(4, "revision", ["image_count"], at=later)
        self.assertEqual([i["itemId"] for i in self.store.image_list()], [4])
        self.assertEqual([i["itemId"] for i in self.store.photo_list()], [2])

    async def test_done_until_marked_again(self) -> None:
        await self.read([raw(1, "Miku Badge", "Image only 1", "Perlu foto fisik")])
        self.store.set_photo_done(1, True, images=True)
        self.assertTrue(self.store.image_list()[0]["done"])
        self.assertFalse(self.store.photo_list()[0]["done"])
        await self.read([raw(1, "Miku Badge", "Image only 1", markedAt="2099-01-01 08:00")])
        self.assertFalse(self.store.image_list()[0]["done"])

    async def test_incomplete_reading_keeps_the_old_queue(self) -> None:
        good = [raw(n, "Miku Badge", "Image only 1") for n in range(1, 11)]
        await self.read(good)
        self.assertEqual((await self.read(good[:5], total=10))[0], 422)
        self.assertEqual((await self.read(["x", None, {"itemId": 1}], total=3))[0], 422)
        self.assertEqual((await self.read(good, total="10"))[0], 400)
        self.assertEqual(len(self.store.image_list()), 10)
        self.assertEqual((await self.read(good[:9], total=10))[1]["read"], 9)
        self.assertEqual((await self.read([], total=0))[0], 200)  # semua sudah dibenerin
        self.assertEqual(self.store.image_list(), [])

    async def test_location_reading_covers_items_never_skimmed(self) -> None:
        await self.read([raw(1, "Miku Badge", "Perlu foto fisik"), raw(2, "PVC Figure 1/7 Rei", "Perlu foto fisik")])
        self.assertEqual(self.agent.start_locating(), 2)
        self.store.save_stock(1, skim.Stock((("SS", 1, "1A-01"),), True))
        self.assertEqual({i["itemId"]: i["photo"] for i in self.store.photo_list()}, {1: "bisa", 2: ""})


if __name__ == "__main__":
    unittest.main()
