import asyncio
import collections
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from google.genai import types

from yukinoshita_bot import bot as yukinoshita
from yukinoshita_bot import claude_client
from yukinoshita_bot import skim_agent


def content(role: str, text: str) -> types.Content:
    return types.Content(role=role, parts=[types.Part.from_text(text=text)])


class ClaudeClientTests(unittest.TestCase):
    def test_history_becomes_transcript_and_files_become_blocks(self) -> None:
        last = types.Content(
            role="user",
            parts=[
                types.Part.from_text(text="lihat ini"),
                types.Part.from_bytes(data=b"x", mime_type="image/png"),
                types.Part.from_bytes(data=b"y", mime_type="application/pdf"),
            ],
        )
        blocks = claude_client.build_blocks([content("user", "halo"), content("model", "hai"), last])
        self.assertEqual([b["type"] for b in blocks[-3:]], ["text", "image", "document"])
        self.assertIn("Kamu:", [b.get("text") for b in blocks])
        with self.assertRaisesRegex(ValueError, "400"):
            audio = types.Part.from_bytes(data=b"z", mime_type="audio/ogg")
            claude_client.build_blocks([types.Content(role="user", parts=[audio])])

    def test_child_process_gets_only_the_claude_token(self) -> None:
        client = claude_client.ClaudeClient("tok", yukinoshita.DATA_DIR)
        with patch.dict("os.environ", {"DISCORD_TOKEN": "a", "GEMINI_API_KEY": "b", "ANTHROPIC_API_KEY": "c"}):
            env = client._environment()
        self.assertEqual(env["CLAUDE_CODE_OAUTH_TOKEN"], "tok")
        self.assertFalse({"DISCORD_TOKEN", "GEMINI_API_KEY", "ANTHROPIC_API_KEY"} & set(env))

    def test_errors_map_to_cooldown_codes(self) -> None:
        error = claude_client._error_from
        self.assertIn("429", str(error({"result": "You've hit your limit"})))
        self.assertIn("401", str(error({"api_error_status": 401, "result": "x"})))
        self.assertIn("503", str(error({"api_error_status": 529, "result": "Overloaded"})))

    def test_skim_format_lists_every_field_and_tolerates_code_fence(self) -> None:
        prompt = skim_agent.json_format_prompt()
        for name in skim_agent.Observation.model_fields:
            self.assertIn(f"\n{name}: ", prompt)
        raw = {
            "item_id": 7, "kolase": "tidak", "besar": "depan", "kecil_1": "ragu", "kecil_2": "ragu",
            **{
                name: True
                for name, field in skim_agent.Observation.model_fields.items()
                if field.annotation is bool
            },
            "nama": "cocok", "keyakinan": 0.9, "catatan": "ok",
        }
        text = f"```json\n{json.dumps([raw])}\n```"
        self.assertEqual(list(skim_agent._parse_observations(text, {7})), [7])


class HaikuQueueTests(unittest.IsolatedAsyncioTestCase):
    async def run_session(self, judge, wait_for) -> skim_agent.SkimAgent:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        agent = skim_agent.SkimAgent.__new__(skim_agent.SkimAgent)
        agent.store = skim_agent.SkimStore(Path(folder.name) / "s.sqlite3")
        agent._judge, agent._facts, agent._name_tasks, agent.auto = judge, {}, {}, ""
        agent._queue = collections.deque(
            skim_agent.SkimItem(i, f"n{i}", "u", "g", 3, "Prize Figure") for i in range(1, 26)
        )
        agent.active, agent.mode, agent.session_id = True, "saran", 1
        agent.accepted, agent.limit, agent.judged, agent.message = 25, 100, 0, ""
        agent._wake = asyncio.Event()
        agent._wake.set()
        task = asyncio.create_task(agent._work())
        with patch.object(skim_agent, "SUGGEST_WAIT_SECONDS", 0.1):
            await asyncio.wait_for(wait_for(agent), 5)
        task.cancel()
        return agent

    async def test_small_batches_run_together_within_the_slot_limit(self) -> None:
        judge = FakeJudge()

        async def finished(agent):
            while agent.judged < 25:
                await asyncio.sleep(0.01)

        await self.run_session(judge, finished)
        self.assertEqual(sorted(judge.seen), list(range(1, 26)))
        self.assertEqual(judge.peak, 4)

    async def test_stop_cancels_batches_still_waiting(self) -> None:
        judge = FakeJudge()

        async def stopped(agent):
            while not judge.seen:
                await asyncio.sleep(0.005)
            agent.active = False
            await asyncio.sleep(0.3)

        await self.run_session(judge, stopped)
        self.assertEqual(len(judge.seen), 8)

    def test_request_count_is_separate_per_engine(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = skim_agent.SkimStore(Path(folder) / "s.sqlite3")
            store.record_request("claude-haiku-5-5", True, 2)
            store.record_request("claude-haiku-5-5", True, 2)
            store.record_request("gemini-3.5-flash-lite", True, 10)
            counts = [store.requests_today(claude=value) for value in (True, False, None)]
        self.assertEqual(counts, [2, 1, 3])


class FakeJudge:
    batch_size = 2
    parallel = 4

    def __init__(self) -> None:
        self.seen: list[int] = []
        self.running = self.peak = 0

    async def __call__(self, batch):
        self.seen += [item.item_id for item in batch]
        self.running += 1
        self.peak = max(self.peak, self.running)
        await asyncio.sleep(0.05)
        self.running -= 1
        return {}, "claude-haiku-5-5"


class OwnerOnlyTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        for item in (
            patch.object(yukinoshita, "CLAUDE_CLIENT", object()),
            patch.object(yukinoshita, "AI_CLIENTS", [object()]),
            patch.object(yukinoshita, "FALLBACK_MODELS", ["gemini-3.5-flash-lite"]),
            patch.object(yukinoshita, "_KEY_COOLDOWNS", {}),
            patch.object(yukinoshita, "_MODEL_COOLDOWNS", {}),
            patch.object(yukinoshita, "get_configured_owner_id", return_value=123),
        ):
            item.start()
            self.addCleanup(item.stop)

    def models(self, **options) -> list[str]:
        return [model for _, _, model in yukinoshita._iter_candidate_targets(**options)]

    def test_claude_first_then_gemini_unless_gemini_chosen(self) -> None:
        with patch.object(yukinoshita, "preferred_model", return_value="claude-haiku-5-5"):
            self.assertEqual(self.models(), ["claude-haiku-5-5", "gemini-3.5-flash-lite"])
            self.assertEqual(self.models(allow_claude=False), ["gemini-3.5-flash-lite"])
            yukinoshita._record_failure_cooldown(
                yukinoshita.CLAUDE_KEY_INDEX, "claude-haiku-5-5", RuntimeError("429 limit")
            )
            self.assertEqual(self.models(), ["gemini-3.5-flash-lite"])
        with patch.object(yukinoshita, "preferred_model", return_value="gemini-3.8-flash"):
            self.assertNotIn("claude-haiku-5-5", self.models())

    async def test_slash_commands_refuse_other_people(self) -> None:
        def interaction(user_id: int):
            return SimpleNamespace(
                user=SimpleNamespace(id=user_id),
                type=yukinoshita.discord.InteractionType.application_command,
                response=SimpleNamespace(send_message=AsyncMock()),
            )

        tree = yukinoshita.bot.tree
        self.assertTrue(await tree.interaction_check(interaction(123)))
        stranger = interaction(456)
        self.assertFalse(await tree.interaction_check(stranger))
        stranger.response.send_message.assert_awaited_once()

    async def test_mention_from_other_people_is_answered_without_claude(self) -> None:
        client = yukinoshita.bot
        me = SimpleNamespace(id=999)
        message = SimpleNamespace(
            id=1000,
            author=SimpleNamespace(id=456, bot=False, display_name="Orang", name="orang", global_name=None),
            guild=SimpleNamespace(id=1, members=[]),
            channel=SimpleNamespace(id=2, typing=lambda: _NoTyping()),
            mentions=[me],
            content="<@999> halo",
            reference=None,
            attachments=[],
            stickers=[],
            embeds=[],
            reply=AsyncMock(),
        )
        with (
            patch.object(type(client), "user", me),
            patch.object(yukinoshita, "generate_and_stream", new=AsyncMock(return_value="halo juga")) as generate,
            patch.object(type(client), "append_history"),
        ):
            await client.on_message(message)
        generate.assert_awaited_once()
        self.assertEqual(generate.await_args.kwargs["user_id"], 456)
        self.assertFalse(message.reply.await_count and message.reply.await_args.args[0] == yukinoshita.OWNER_ONLY_MESSAGE)


class _NoTyping:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


if __name__ == "__main__":
    unittest.main()
