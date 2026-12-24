import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from yukinoshita_bot import bot as yukinoshita
from yukinoshita_bot import rak
from yukinoshita_bot import skim_agent as skim


class RakTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / "skim.sqlite3"
        self.store = skim.SkimStore(self.db)

    def add(self, item_id: int, name: str, *rows: tuple[str, int, str]) -> None:
        item = skim.SkimItem(item_id, name, f"https://kyou.id/items/{item_id}/x", "https://kyoucdn.id/thumbnail/items/1.jpg", 2, "Badge")
        self.store.save_prediction(item, skim.Verdict("revision", (skim.NEEDS_PHOTO,), ""), None, "uji")
        self.store.save_label(item_id, "revision", ["physical_photo"])
        if rows:
            self.store.save_stock(item_id, skim.Stock(tuple(rows), True))

    def fill(self) -> None:
        self.add(1, "Elaina Badge", ("OMEGA", 1, "1B-02"))
        self.add(2, "Miku Badge", ("ALPHA", 2, "C-01"), ("SS", 1, "1A-10"))
        self.add(3, "Rei Badge", ("SS", 1, "1A-9"))
        self.add(4, "Asuka Badge", ("SS", 3, ""))
        self.add(5, "Elaina Stand", ("ALPHA", 1, "C-02"))
        self.add(6, "Kaguya Badge", ("BETA", 1, "D-01"))
        self.add(7, "Haibara Badge")
        self.add(8, "Habis Badge", ("SS", 0, "1A-01"), ("BETA", 1, "D-02"))
        self.add(9, "Mika Badge", ("SS", 1, ""), ("ALPHA", 1, "C-03"))

    def ids(self, **options: str) -> list[int]:
        return [item["itemId"] for item, _ in rak.find(self.store.photo_list(), **options)]

    def test_sorted_by_shop_then_rack(self) -> None:
        self.fill()
        self.assertEqual(self.ids(), [3, 2, 1])  # 1A-9 sebelum 1A-10, yang raknya kosong tidak ikut
        self.assertEqual(self.ids(shop="OMEGA"), [1])

    def test_shop_filter_uses_the_rack_of_that_shop(self) -> None:
        self.fill()
        rows = rak.find(self.store.photo_list(), "ALPHA")
        self.assertEqual([(i["itemId"], s[0]["rack"]) for i, s in rows], [(2, "C-01"), (5, "C-02"), (9, "C-03")])

    def test_search_covers_every_location(self) -> None:
        self.fill()
        self.assertEqual(self.ids(words="ELAINA"), [1, 5])
        self.assertEqual(self.ids(words="1a-9"), [3])
        self.assertEqual(self.ids(words="haibara"), [])
        self.assertEqual(self.ids(words="asuka"), [])
        self.assertEqual(self.ids(words="6"), [6])
        self.assertEqual(self.ids(words="elaina", shop="OMEGA"), [1])

    async def test_mark_undo_and_pages(self) -> None:
        for number in range(1, 24):
            self.add(number, f"Barang {number} " + "x" * 300, ("SS", 1, f"1A-{number:02d}"), *[("ALPHA", 1, "C-01")] * 6)
        view = rak.RakView(self.store)
        interaction = SimpleNamespace(response=SimpleNamespace(edit_message=AsyncMock()))
        message = view.message()
        self.assertIn("23 item** · halaman 1 dari 3", message["content"])
        # Batas Discord: 10 embed, 6000 huruf per pesan, 5 baris komponen.
        self.assertEqual(len(message["embeds"]), 10)
        self.assertLess(sum(map(len, message["embeds"])), 6000)
        self.assertIn("https://team.kyou.id/items/1/images", message["embeds"][0].description)
        self.assertTrue(view.back.disabled)
        view.to_components()

        await view.next.callback(interaction)
        await view.next.callback(interaction)
        self.assertEqual([i["itemId"] for i, _ in view.shown], [21, 22, 23])
        self.assertTrue(view.next.disabled)
        # Semua item di halaman terakhir ditandai: mundur ke halaman yang masih ada isinya.
        with patch.object(type(view.done), "values", ["21", "22", "23"]):
            await view.done.callback(interaction)
        self.assertEqual((len(view.rows), view.page, view.pages), (20, 1, 2))
        self.assertIn("3 item dicatat sudah difoto", interaction.response.edit_message.await_args.kwargs["content"])
        self.assertEqual({i["itemId"] for i in self.store.photo_list() if i["done"]}, {21, 22, 23})
        await view.undo.callback(interaction)
        self.assertEqual(len(view.rows), 23)
        self.assertNotIn(view.undo, view.children)

    async def test_only_owner(self) -> None:
        self.add(1, "Miku Badge", ("SS", 1, "1A-01"))
        with patch.object(yukinoshita, "SKIM_DB_FILE", self.db), patch.object(yukinoshita, "get_configured_owner_id", lambda: 42):
            for user, seen in ((7, False), (42, True)):
                send = AsyncMock()
                await yukinoshita.slash_rak.callback(SimpleNamespace(user=SimpleNamespace(id=user), response=SimpleNamespace(send_message=send)))
                self.assertEqual("embeds" in send.await_args.kwargs, seen)
                self.assertTrue(send.await_args.kwargs["ephemeral"])

    async def test_nothing_found(self) -> None:
        view = rak.RakView(self.store, words="tidak ada")
        self.assertIn("Tidak ada yang cocok", view.message()["content"])
        self.assertEqual(view.children, [])


if __name__ == "__main__":
    unittest.main()
