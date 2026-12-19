import unittest

from yukinoshita_bot.bot import render_explicit_user_mentions, strip_source_footer


class ExplicitUserMentionTests(unittest.TestCase):
    def test_numeric_id_for_an_explicitly_mentioned_user_becomes_discord_markup(self) -> None:
        user_id = 1573711264591511552

        result = render_explicit_user_mentions(
            f"analisis @{user_id}",
            {user_id},
        )

        self.assertEqual(result, f"analisis <@{user_id}>")

    def test_unmentioned_numeric_ids_are_not_turned_into_mentions(self) -> None:
        result = render_explicit_user_mentions(
            "ID @1573711264591511552",
            {123456789012345678},
        )

        self.assertEqual(result, "ID @1573711264591511552")

    def test_existing_discord_mentions_are_not_double_wrapped(self) -> None:
        user_id = 1573711264591511552

        result = render_explicit_user_mentions(
            f"analisis <@{user_id}>",
            {user_id},
        )

        self.assertEqual(result, f"analisis <@{user_id}>")

    def test_strips_source_block_but_keeps_the_saved_memory_notice(self) -> None:
        answer = (
            "Jawaban utama.\n\n**Sumber Referensi:**\n"
            "• [Situs resmi](<https://example.com>)\n\n"
            "*(Catatan pribadi tersimpan; detailnya tidak kutampilkan di channel ini.)*"
        )

        result = strip_source_footer(answer)

        self.assertNotIn("https://example.com", result)
        self.assertIn("Jawaban utama.", result)
        self.assertIn("Catatan pribadi tersimpan", result)

    def test_leaves_non_footer_source_mentions_untouched(self) -> None:
        answer = "Sumber informasinya belum dapat kupastikan."

        self.assertEqual(strip_source_footer(answer), answer)


if __name__ == "__main__":
    unittest.main()
