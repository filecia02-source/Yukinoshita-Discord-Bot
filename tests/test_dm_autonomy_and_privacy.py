import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import discord

from yukinoshita_bot import bot as yukinoshita
from yukinoshita_bot.bot import (
    DM_REPLY_SYSTEM_INSTRUCTION,
    YukinoshitaBot,
    _is_primary_work_user,
    build_system_prompt,
    start_dm_conversation,
)


class PublicMemoryPrivacyTests(unittest.TestCase):
    def test_public_prompt_does_not_load_or_expose_private_memories_or_plans(self) -> None:
        with (
            patch("yukinoshita_bot.bot._is_primary_work_user", return_value=True),
            patch("yukinoshita_bot.bot.get_user_memories", return_value=["PRIVATE PROFILE"]) as memories,
            patch("yukinoshita_bot.bot._has_work_plan_access", return_value=True) as plan_access,
            patch("yukinoshita_bot.bot.format_plan_display", return_value="PRIVATE PLAN") as plan,
        ):
            prompt = build_system_prompt(
                user_id=123,
                include_private_context=False,
            )

        self.assertNotIn("PRIVATE PROFILE", prompt)
        self.assertNotIn("PRIVATE PLAN", prompt)
        self.assertIn("tidak dimuat untuk percakapan publik", prompt)
        memories.assert_not_called()
        plan_access.assert_not_called()
        plan.assert_not_called()

    def test_memory_text_cannot_grant_owner_identity_without_configured_owner_id(self) -> None:
        with (
            patch("yukinoshita_bot.bot.get_configured_owner_id", return_value=None),
            patch("yukinoshita_bot.bot.get_user_memories", return_value=["Miria memiliki bot ini."]),
        ):
            self.assertFalse(_is_primary_work_user(123))


class DirectDmReplyTests(unittest.IsolatedAsyncioTestCase):
    async def test_dm_recap_is_owner_only_and_sends_last_messages_privately(self) -> None:
        bot_user = SimpleNamespace(id=999)
        recipient_id = 789123456789012345
        recipient = SimpleNamespace(
            id=recipient_id,
            bot=False,
            display_name="Ari",
        )
        newest_first_messages = [
            SimpleNamespace(
                author=bot_user,
                content="Aku bisa bantu mendengarkan.",
                attachments=[],
                created_at=discord.utils.utcnow(),
            ),
            SimpleNamespace(
                author=recipient,
                content="Aku sedang ada masalah.",
                attachments=[],
                created_at=discord.utils.utcnow(),
            ),
        ]

        class FakeDMChannel:
            def __init__(self) -> None:
                self.history_args = None

            def history(self, *, limit: int, oldest_first: bool):
                self.history_args = (limit, oldest_first)

                async def messages():
                    for message in newest_first_messages:
                        yield message

                return messages()

        channel = FakeDMChannel()
        recipient.create_dm = AsyncMock(return_value=channel)
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=123),
            response=SimpleNamespace(defer=AsyncMock(), send_message=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        yukinoshita.bot._connection.user = bot_user

        with (
            patch("yukinoshita_bot.bot.get_configured_owner_id", return_value=123),
            patch.object(
                yukinoshita.bot,
                "fetch_user",
                new=AsyncMock(return_value=recipient),
            ) as fetch_user,
            patch(
                "yukinoshita_bot.bot.generate_one_shot",
                new=AsyncMock(return_value="Ari sedang menghadapi masalah."),
            ) as generate,
        ):
            await yukinoshita.slash_rekap_chat.callback(
                interaction,
                user_id=str(recipient_id),
            )

        interaction.response.defer.assert_awaited_once_with(
            ephemeral=True,
            thinking=True,
        )
        fetch_user.assert_awaited_once_with(recipient_id)
        self.assertEqual(channel.history_args, (50, False))
        prompt = generate.await_args.args[0]
        self.assertLess(
            prompt.index("Ari: Aku sedang ada masalah."),
            prompt.index("Yukinoshita: Aku bisa bantu mendengarkan."),
        )

        interaction.followup.send.assert_awaited_once()
        sent = interaction.followup.send.await_args.kwargs
        self.assertTrue(sent["ephemeral"])
        self.assertIn("Ari sedang menghadapi masalah.", sent["content"])
        transcript_file = sent["file"]
        transcript_file.fp.seek(0)
        transcript = transcript_file.fp.read().decode("utf-8")
        self.assertLess(
            transcript.index("Ari:\nAku sedang ada masalah."),
            transcript.index("Yukinoshita:\nAku bisa bantu mendengarkan."),
        )

    async def test_non_owner_cannot_request_dm_recap(self) -> None:
        interaction = SimpleNamespace(
            user=SimpleNamespace(id=456),
            response=SimpleNamespace(send_message=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        with (
            patch("yukinoshita_bot.bot.get_configured_owner_id", return_value=123),
            patch.object(yukinoshita.bot, "fetch_user", new=AsyncMock()) as fetch_user,
        ):
            await yukinoshita.slash_rekap_chat.callback(
                interaction,
                user_id="789",
            )

        interaction.response.send_message.assert_awaited_once()
        self.assertTrue(
            interaction.response.send_message.await_args.kwargs["ephemeral"]
        )
        fetch_user.assert_not_awaited()

    async def test_starting_dm_enables_auto_reply_for_new_session(self) -> None:
        opening_dm = SimpleNamespace(channel=SimpleNamespace(id=456))
        recipient = SimpleNamespace(
            id=789,
            bot=False,
            display_name="Ari",
            mention="<@789>",
            send=AsyncMock(return_value=opening_dm),
        )
        interaction = SimpleNamespace(
            response=SimpleNamespace(defer=AsyncMock()),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        with (
            patch("yukinoshita_bot.bot.get_dm_allowlist", return_value=set()),
            patch("yukinoshita_bot.bot.get_dm_auto_reply_allowlist", return_value=set()),
            patch("yukinoshita_bot.bot.set_dm_allowlisted") as set_allowlisted,
            patch("yukinoshita_bot.bot.set_dm_auto_reply_allowed") as set_auto_reply,
            patch("yukinoshita_bot.bot.record_dm_activity"),
            patch.object(yukinoshita.bot, "append_history") as append_history,
        ):
            await start_dm_conversation(
                interaction,
                recipient,
                "Hai, aku ingin mengobrol.",
            )

        set_allowlisted.assert_called_once_with(789, True)
        set_auto_reply.assert_called_once_with(789, True)
        recipient.send.assert_awaited_once()
        append_history.assert_called_once()
        interaction.followup.send.assert_awaited_once()

    async def test_allowlisted_dm_is_answered_without_owner_review(self) -> None:
        class FakeDMChannel:
            id = 456

            def __init__(self) -> None:
                self.send = AsyncMock()

            def typing(self):
                class Typing:
                    async def __aenter__(self):
                        return None

                    async def __aexit__(self, *_args):
                        return None

                return Typing()

        client = YukinoshitaBot()
        client._connection.user = SimpleNamespace(id=999)
        channel = FakeDMChannel()
        message = SimpleNamespace(
            author=SimpleNamespace(id=789, display_name="Ari", bot=False),
            channel=channel,
            content="Aku lagi sedih.",
            guild=None,
            mentions=[],
            reference=None,
            attachments=[],
        )
        with (
            patch.object(yukinoshita.discord, "DMChannel", FakeDMChannel),
            patch("yukinoshita_bot.bot.get_configured_owner_id", return_value=123),
            patch("yukinoshita_bot.bot.get_dm_allowlist", return_value={789}),
            patch("yukinoshita_bot.bot.get_dm_auto_reply_allowlist", return_value={789}),
            patch("yukinoshita_bot.bot.record_dm_activity"),
            patch.object(
                client,
                "extract_referenced_and_forwarded_context",
                new=AsyncMock(return_value=("", [])),
            ),
            patch.object(
                client,
                "build_conversation_contents",
                new=AsyncMock(return_value=[]),
            ),
            patch.object(client, "append_history"),
            patch.object(client, "queue_dm_reply_review", new=AsyncMock()) as review,
            patch(
                "yukinoshita_bot.bot.generate_dm_reply",
                new=AsyncMock(return_value="Aku dengar. Ceritakan apa yang terjadi."),
            ) as generate,
        ):
            await client.on_message(message)

        generate.assert_awaited_once()
        review.assert_not_awaited()
        channel.send.assert_awaited_once()
        self.assertEqual(
            channel.send.await_args.args[0],
            "Aku dengar. Ceritakan apa yang terjadi.",
        )
        allowed_mentions = channel.send.await_args.kwargs["allowed_mentions"]
        self.assertFalse(allowed_mentions.everyone)
        self.assertFalse(allowed_mentions.users)
        self.assertFalse(allowed_mentions.roles)

    async def test_legacy_allowlisted_dm_still_waits_for_owner_review(self) -> None:
        class FakeDMChannel:
            id = 456

            def __init__(self) -> None:
                self.send = AsyncMock()

            def typing(self):
                class Typing:
                    async def __aenter__(self):
                        return None

                    async def __aexit__(self, *_args):
                        return None

                return Typing()

        client = YukinoshitaBot()
        client._connection.user = SimpleNamespace(id=999)
        channel = FakeDMChannel()
        message = SimpleNamespace(
            author=SimpleNamespace(id=789, display_name="Ari", bot=False),
            channel=channel,
            content="Aku lagi sedih.",
            guild=None,
            mentions=[],
            reference=None,
            attachments=[],
        )
        with (
            patch.object(yukinoshita.discord, "DMChannel", FakeDMChannel),
            patch("yukinoshita_bot.bot.get_configured_owner_id", return_value=123),
            patch("yukinoshita_bot.bot.get_dm_allowlist", return_value={789}),
            patch("yukinoshita_bot.bot.get_dm_auto_reply_allowlist", return_value=set()),
            patch("yukinoshita_bot.bot.record_dm_activity"),
            patch.object(
                client,
                "extract_referenced_and_forwarded_context",
                new=AsyncMock(return_value=("", [])),
            ),
            patch.object(
                client,
                "build_conversation_contents",
                new=AsyncMock(return_value=[]),
            ),
            patch.object(client, "append_history"),
            patch.object(client, "queue_dm_reply_review", new=AsyncMock()) as review,
            patch(
                "yukinoshita_bot.bot.generate_dm_reply",
                new=AsyncMock(return_value="Aku dengar. Ceritakan apa yang terjadi."),
            ) as generate,
        ):
            await client.on_message(message)

        generate.assert_awaited_once()
        review.assert_awaited_once()
        self.assertEqual(
            review.await_args.kwargs,
            {
                "prompt_text": "Aku lagi sedih.",
                "raw_draft": "Aku dengar. Ceritakan apa yang terjadi.",
            },
        )
        channel.send.assert_not_awaited()

    async def test_dm_reply_is_sent_to_recipient_and_added_to_its_history(self) -> None:
        client = YukinoshitaBot()
        channel = SimpleNamespace(id=456, send=AsyncMock())
        message = SimpleNamespace(
            author=SimpleNamespace(id=789),
            channel=channel,
        )
        with patch.object(client, "append_history") as append_history:
            response = await client._send_dm_reply_directly(
                message,
                prompt_text="Aku lagi sedih.",
                raw_reply="Aku dengar kamu sedang merasa berat. Ceritakan bagian yang paling mengganggu.",
            )

        self.assertIn("Aku dengar", response)
        channel.send.assert_awaited_once()
        self.assertEqual(
            channel.send.await_args.args[0],
            response,
        )
        self.assertFalse(channel.send.await_args.kwargs["allowed_mentions"].users)
        self.assertEqual(append_history.call_count, 2)
        self.assertEqual(append_history.call_args_list[0].args[2:], ("user", "Aku lagi sedih."))
        self.assertEqual(append_history.call_args_list[1].args[2:], ("model", response))

    def test_dm_instruction_uses_yukinoshita_voice_and_handles_venting_seriously(self) -> None:
        prompt = build_system_prompt(
            additional_system_instruction=DM_REPLY_SYSTEM_INSTRUCTION,
        )

        self.assertIn("berbicara langsung", prompt)
        self.assertIn("bukan perantara", prompt)
        self.assertIn("Tanggapi setiap pesan dengan serius", prompt)
        self.assertIn("Jangan pernah membagikan memori", prompt)


if __name__ == "__main__":
    unittest.main()
