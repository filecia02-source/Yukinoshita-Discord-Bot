import asyncio
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from yukinoshita_bot import figure_shop, skim_agent as skim

EXTENSION = Path(__file__).parents[1] / "extension"


class PhotoSortTests(unittest.TestCase):
    def test_answer_must_cover_every_photo(self) -> None:
        rows = [
            {"nomor": 1, "isi": "depan", "versi": "cocok", "atas": 5, "tengah": 50},
            {"nomor": 2, "isi": "zoom", "versi": "beda", "atas": 23, "tengah": 140},
            {"nomor": 3, "isi": "belakang", "versi": "entah", "atas": "x"},
        ]
        found = skim.parse_photos(json.dumps(rows), 3)
        self.assertEqual(found[0], {"view": "zoom", "version": "beda", "top": 0.23, "center": 1.0})
        self.assertEqual(found[1], {"view": "belakang", "version": "ragu", "top": 0.0, "center": 0.5})
        self.assertIsNone(skim.parse_photos(json.dumps(rows[:2]), 3))
        self.assertIsNone(skim.parse_photos("bukan json", 1))


class ShopTests(unittest.TestCase):
    def test_only_valid_products_and_photos(self) -> None:
        path = "/shop/63327bbe6384c8001ca3069d/Prima-Doll-Haizakura-1-7-Scale-Figure"
        products = figure_shop.parse_products({"products": [
            {"title": "Haizakura", "url": path, "main_image": {"source": "/shop/product/ab12.jpg"}},
            {"title": "Alamat lain", "url": "https://contoh.com/shop"},
            {"title": None, "url": path},
            "rusak",
        ]})
        self.assertEqual(products, [{
            "title": "Haizakura", "path": path, "thumb": "https://resize.cdn.otakumode.com/ex/200.200/shop/product/ab12.jpg",
        }])
        self.assertEqual(figure_shop.parse_products([]), [])
        photo = "https://resize.cdn.otakumode.com/ex/667.1000/shop/product/ab12.jpg"
        page = f'<img data-preview-image="{photo}"><img data-preview-image="{photo}"><img data-preview-image="https://contoh.com/a.jpg">'
        self.assertEqual(figure_shop.parse_photos(page), [photo])

    def test_product_page_gives_its_barcode(self) -> None:
        shop = figure_shop.FigureShop()
        page = '<script>{"gtin13":"4589584957239","sku":"4589584957000"},{"gtin13": "4589584957239"}</script>'
        with patch.object(shop, "_get", AsyncMock(return_value=page)):
            found = asyncio.run(shop.product("/shop/616cc77d1fc5752581d8cb65/Suzune"))
        self.assertEqual(found, {"photos": [], "barcodes": ["4589584957239"]})


class SavePhotoTests(unittest.TestCase):
    def test_folder_can_be_changed(self) -> None:
        with patch.dict("os.environ", {"YUKINOSHITA_PHOTO_DIR": ""}):
            self.assertEqual(skim.photo_folder(), Path("C:/FOFIS/DB image/Yukinoshita"))
        with patch.dict("os.environ", {"YUKINOSHITA_PHOTO_DIR": "D:/Foto"}):
            self.assertEqual(skim.photo_folder(), Path("D:/Foto"))

    def test_old_files_are_never_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "DB image" / "95795"
            names = [skim.save_photo(target, "95795-kolase", data).name for data in (b"a", b"b", b"a", b"b", b"c")]
            self.assertEqual(names, ["95795-kolase.jpg", "95795-kolase (2).jpg", "95795-kolase.jpg", "95795-kolase (2).jpg", "95795-kolase (3).jpg"])
            self.assertEqual((target / "95795-kolase.jpg").read_bytes(), b"a")


class FigureListTests(unittest.TestCase):
    def test_only_figures_marked_revision(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = skim.SkimStore(Path(folder) / "skim.sqlite3")
            verdict = skim.Verdict("revision", (skim.ONLY_ONE,), "")
            for item_id, category, mark, reason in (
                (1, "Prize Figure", "revision", "image_count"),
                (2, "Prize Figure", "checked", ""),
                (3, "Badge", "revision", "image_count"),
                (4, "Scale Figure", "revision", "item_name"),
                (5, "Japanese Manga", "revision", "image_count"),
                (6, "Badge", "revision", "need_photo"),
            ):
                item = skim.SkimItem(item_id, "Figure", f"https://kyou.id/items/{item_id}/figure", "https://kyoucdn.id/items/1.jpg", 1, category)
                store.save_prediction(item, verdict, None, "uji")
                store.save_label(item_id, mark, [reason] if reason else [])
            self.assertEqual([i["itemId"] for i in store.figure_list()], [1])
            store.set_photo_done(1, True)
            self.assertTrue(store.figure_list()[0]["done"])
            # Barang lain yang gambarnya cuma satu ikut di halaman Cari foto, dengan catatan selesai sendiri.
            self.assertEqual({i["itemId"]: i["kind"] for i in store.image_list()}, {1: "figure", 3: "merch", 5: "manga"})
            store.set_photo_done(3, True)
            self.assertEqual([i["itemId"] for i in store.image_list() if i["done"]], [1])
            store.set_photo_done(3, True, images=True)
            self.assertEqual([i["itemId"] for i in store.image_list() if i["done"]], [3, 1])


@unittest.skipUnless(shutil.which("node"), "Node.js tidak terpasang")
class CollageMathTests(unittest.TestCase):
    def run_js(self, code: str) -> object:
        script = f"const k = require({json.dumps(str(EXTENSION / 'kolase.js'))}); console.log(JSON.stringify((() => {{ {code} }})()));"
        done = subprocess.run(["node", "-e", script], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_head_sits_near_the_top(self) -> None:
        # Foto Haizakura: kepalanya mulai di 23% tinggi foto, dulu ruang kosongnya kebanyakan (24 Des 2026).
        gap = self.run_js(
            "const image = { width: 667, height: 1000 };"
            "const pos = k.startPos(0, image, { view: 'zoom', top: 0.23, center: 0.55 });"
            "const c = k.cropOf(k.PANELS[0], image, pos); return (230 - c.y) / c.h;"
        )
        self.assertAlmostEqual(gap, 0.07, places=2)

    def test_head_is_found_from_pixels(self) -> None:
        # Latar bergradasi, kepala mulai di baris 20 dari 100. Kalau menyentuh tepi atas, hasilnya 0.
        tops = self.run_js(
            "const paint = (from) => { const d = new Uint8ClampedArray(50 * 100 * 4); for (let y = 0; y < 100; y++) for (let x = 0; x < 50; x++) {"
            " const head = y >= from && x > 15 && x < 35; d.set(head ? [240, 160, 190, 255] : [90 + y / 2, 60 + y / 2, 40 + y / 2, 255], (y * 50 + x) * 4); }"
            " return k.contentTop(d, 50, 100); }; return [paint(20), paint(0), paint(100)];"
        )
        self.assertEqual(tops, [0.2, 0, 1])

    def test_crop_never_leaves_the_photo(self) -> None:
        inside = self.run_js(
            "return k.PANELS.every((p) => [[667, 1000], [1600, 900], [300, 300]].every(([width, height]) =>"
            " [[1, 0, 0], [4, 1, 1], [9, -3, 5]].every(([z, cx, cy]) => { const c = k.cropOf(p, { width, height }, { z, cx, cy });"
            " return c.x >= -1e-6 && c.y >= -1e-6 && c.x + c.w <= width + 1e-6 && c.y + c.h <= height + 1e-6"
            " && Math.abs(c.w / c.h - p.w / p.h) < 1e-6; })));"
        )
        self.assertTrue(inside)

    def test_other_version_is_never_picked(self) -> None:
        picked = self.run_js(
            "const photos = ['a', 'b', 'c', 'd', 'e'].map((url) => ({ url }));"
            "return k.pickPhotos(photos, { a: { view: 'zoom', version: 'beda', top: 0.3 }, b: { view: 'zoom', version: 'cocok', top: 0.02 },"
            " c: { view: 'zoom', version: 'cocok', top: 0.2 }, d: { view: 'depan', version: 'ragu', top: 0 }, e: { view: 'belakang', version: 'beda', top: 0 } });"
        )
        self.assertEqual(picked, ["c", "d", None])

    def test_one_product_page_is_one_version(self) -> None:
        versions = self.run_js(
            "const see = (view, version) => ({ view, version });"
            "const photos = [['a', 'x'], ['b', 'x'], ['c', 'x'], ['d', 'y'], ['e', 'y'], ['f', ''], ['g', '']].map(([url, page]) => ({ url, page }));"
            "const seen = k.settleVersions(photos, { a: see('depan', 'cocok'), b: see('zoom', 'cocok'), c: see('belakang', 'beda'),"
            " d: see('depan', 'beda'), e: see('lain', 'cocok'), f: see('depan', 'beda'), g: see('depan', 'cocok') });"
            "return photos.map((p) => seen[p.url].version);"
        )
        self.assertEqual(versions, ["cocok", "cocok", "cocok", "beda", "beda", "beda", "cocok"])

    def test_manga_words_and_sites(self) -> None:
        names = {
            "Shueisha Jump Manga Moriarty the Patriot / Yuukoku no Moriarty 20 - Hikaru Miyoshi": "Yuukoku no Moriarty 20",
            "Shogakukan Manga Kusuriya no Hitorigoto: Maomao no Koukyuu Nazotoki Techou 21 - Minoji Kurata": "Kusuriya no Hitorigoto: Maomao no Koukyuu Nazotoki Techou 21",
            "Kadokawa Dengeki Comics Next Manga 86 -Eighty Six- Official Comic Anthology": "86 -Eighty Six- Official Comic Anthology",
            "Manga Boku no Hero Academia MCL HeroAca / HiroAka Kareshi": "HiroAka Kareshi",
        }
        self.assertEqual(self.run_js(f"return {json.dumps(list(names))}.map((n) => k.searchWords(n, 'manga'));"), list(names.values()))
        self.assertEqual(self.run_js("return k.searchWords('[Set of 8] Gold Foil Blind Box Badge - Kamisama Kiss', 'merch');"), "Gold Foil Blind Box Badge Kamisama Kiss")
        sites = self.run_js("return [k.siteLinks('Manga A 1 - B', 'manga'), k.siteLinks('Badge A - B', 'merch'), k.barcodeLinks('9784088725093', 'manga')].map((l) => l.map((s) => s[0]));")
        self.assertEqual(sites, [["Amazon Jepang", "CDJapan", "Google"], ["MyFigureCollection", "Hpoi", "bilibili", "AmiAmi", "Google"], ["Amazon Jepang", "CDJapan", "Google"]])

    def test_photos_sent_one_by_one_are_judged_alone(self) -> None:
        versions = self.run_js(
            "const photos = ['a', 'b', 'c'].map((url) => ({ url, page: 'cari', single: true }));"
            "const s = k.settleVersions(photos, { a: { view: 'depan', version: 'beda' }, b: { view: 'zoom', version: 'beda' }, c: { view: 'depan', version: 'cocok' } });"
            "return [s.a.version, s.c.version];"
        )
        self.assertEqual(versions, ["beda", "cocok"])

    def test_original_photo_address(self) -> None:
        found = self.run_js(
            f"const f = require({json.dumps(str(EXTENSION / 'foto.js'))}); return ['https://i0.hdslb.com/bfs/mall/a.png@397w_397h.webp', 'https://i0.hdslb.com/bfs/face/a.jpg',"
            " 'https://m.media-amazon.com/images/I/81abc._SY466_.jpg', 'https://contoh.com/a@2x.jpg'].map(f.original);"
        )
        self.assertEqual(found, ["https://i0.hdslb.com/bfs/mall/a.png", "", "https://m.media-amazon.com/images/I/81abc.jpg", "https://contoh.com/a@2x.jpg"])

    def test_same_barcode_settles_the_version(self) -> None:
        version = self.run_js(
            "const photos = ['a', 'b'].map((url) => ({ url, page: 'x', exact: true }));"
            "return k.settleVersions(photos, { a: { view: 'depan', version: 'beda' }, b: { view: 'zoom', version: 'beda' } }).a.version;"
        )
        self.assertEqual(version, "cocok")

    def test_barcode(self) -> None:
        found = self.run_js(
            f"const b = require({json.dumps(str(EXTENSION / 'barcode.js'))});"
            "return [b.read('TOTAL 1 1 0 0\\nBarcode: 4537807180018\\nShow on Customer Screen'), b.read('Barcode: 4537807180019'), b.read('Barcode:'),"
            " b.same('012345678905', '12345678905'), b.same('', ''), b.inText('4537807180018', 'JPY • 4537807180018'), b.inText('4537807180018', '945378071800181')];"
        )
        self.assertEqual(found, ["4537807180018", "", "", True, False, True, False])

    def test_search_links(self) -> None:
        links = self.run_js("return [k.lensLink('https://kyoucdn.id/items/a b.jpg?x=1&y=2'), Object.fromEntries(k.siteLinks('AMP+ Figure Snow Miku - Vocaloid')).bilibili];")
        self.assertEqual(links, [
            "https://lens.google.com/uploadbyurl?url=https%3A%2F%2Fkyoucdn.id%2Fitems%2Fa%20b.jpg%3Fx%3D1%26y%3D2",
            "https://mall.bilibili.com/neul-next/index.html?page=flow_searchResult&keyword=Snow%20Miku",
        ])

    def test_search_words(self) -> None:
        names = {
            "PVC Figure 1/7 Suzune Miyama - Selection Project": "Suzune Miyama",
            "[With Bonus] PVC Figure 1/7 Prima Doll Haizakura First Press Limited Edition": "Prima Doll Haizakura",
            "[Susuharai SALE] [JAPVER] Q Posket Figure Diablo - Tensura Ver. B (14cm)": "Diablo",
            "Artist MasterPiece+ / AMP+ Figure Snow Miku - Snow Miku 2018 Ver. Vocaloid (21cm)": "Snow Miku",
        }
        self.assertEqual(self.run_js(f"return {json.dumps(list(names))}.map(k.searchWords);"), list(names.values()))
        self.assertEqual(
            self.run_js("return ['Pop Up Parade Maomao', 'Luminasta Maomao'].map((t) => k.otherLine('Luminasta Figure Maomao - Kusuriya', t));"),
            ["Luminasta", ""],
        )


if __name__ == "__main__":
    unittest.main()
