import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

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
            ):
                item = skim.SkimItem(item_id, "Figure", f"https://kyou.id/items/{item_id}/figure", "https://kyoucdn.id/items/1.jpg", 1, category)
                store.save_prediction(item, verdict, None, "uji")
                store.save_label(item_id, mark, [reason] if reason else [])
            self.assertEqual([i["itemId"] for i in store.figure_list()], [1])
            store.set_photo_done(1, True)
            self.assertTrue(store.figure_list()[0]["done"])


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
