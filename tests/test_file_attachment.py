import unittest

from yukinoshita_bot import bot as yukinoshita


class FileAttachmentGenerationTests(unittest.TestCase):
    def test_detects_indonesian_file_attachment_requests(self) -> None:
        self.assertTrue(yukinoshita.wants_file_attachment("bikinin filenya kirim kesini"))
        self.assertTrue(yukinoshita.wants_file_attachment("tolong kirim file index.html"))
        self.assertTrue(yukinoshita.wants_file_attachment("jadikan file python dong"))
        self.assertFalse(yukinoshita.wants_file_attachment("halo yukinoshita apa kabar"))

    def test_extracts_kirim_file_tag_and_sanitizes_filename(self) -> None:
        raw = (
            "Ini filenya, Mir.\n\n"
            "[KIRIM_FILE: ../../index.html]\n"
            "<!doctype html><html><body>Halo</body></html>\n"
            "[/KIRIM_FILE]"
        )
        cleaned, files = yukinoshita.extract_file_attachments(raw)
        self.assertEqual(cleaned, "Ini filenya, Mir.")
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0][0], "index.html")
        self.assertIn(b"<!doctype html>", files[0][1])

    def test_fallback_extracts_code_fence_when_tag_omitted(self) -> None:
        raw = "Silakan pakai kode ini:\n```html\n<h1>Test</h1>\n```"
        _, files = yukinoshita.extract_file_attachments(raw, fallback_code_fence=True)
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0][0], "index.html")
        self.assertEqual(files[0][1], b"<h1>Test</h1>")


if __name__ == "__main__":
    unittest.main()
