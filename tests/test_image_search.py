import unittest

from yukinoshita_bot import bot as yukinoshita


class ImageSearchQueryTests(unittest.TestCase):
    def test_extracts_query_from_natural_indonesian_requests(self) -> None:
        self.assertEqual(
            yukinoshita.extract_image_search_query("cari gambar kyou hobby shop"),
            "kyou hobby shop",
        )
        self.assertEqual(
            yukinoshita.extract_image_search_query("tolong cariin foto yukino yukinoshita dong"),
            "yukino yukinoshita",
        )
        self.assertEqual(
            yukinoshita.extract_image_search_query("kirim gambar gunung fuji ya"),
            "gunung fuji",
        )

    def test_ignores_non_image_search_messages(self) -> None:
        self.assertIsNone(yukinoshita.extract_image_search_query("gambar ini bagus ga"))
        self.assertIsNone(yukinoshita.extract_image_search_query("halo yukinoshita"))
        self.assertIsNone(
            yukinoshita.extract_image_search_query(
                "kamu kok gabisa kirim gambar HD kaya rimuru"
            )
        )

    def test_strips_hallucinated_lampiran_lines(self) -> None:
        raw = "Nih gambarnya.\n\n[Lampiran: gambar_hd_1.jpg]\n[Lampiran: gambar_hd_2.jpg]"
        cleaned, _, _ = yukinoshita.extract_and_apply_tags(None, raw, apply_changes=False)
        self.assertEqual(cleaned, "Nih gambarnya.")


if __name__ == "__main__":
    unittest.main()
