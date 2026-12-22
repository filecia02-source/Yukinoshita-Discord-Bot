import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from yukinoshita_bot import pc_agent


class PcAgentSandboxTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name).resolve()
        (self.root / "demo-app").mkdir()
        (self.root / "demo-app" / "hello.txt").write_text(
            "\n".join(f"line {i}" for i in range(1, 26)),
            encoding="utf-8",
        )
        (self.root / "demo-app" / ".env").write_text("SECRET=123\n", encoding="utf-8")
        (self.root / "demo-app" / "bin.dat").write_bytes(b"\x00\x01\x02\x03")

    def tearDown(self):
        self._tmp.cleanup()

    def test_resolve_workspace_path_allows_inside_and_blocks_escape(self):
        inside = pc_agent.resolve_workspace_path("demo-app/hello.txt", root=self.root)
        self.assertEqual(inside, (self.root / "demo-app" / "hello.txt").resolve())

        with self.assertRaises(PermissionError):
            pc_agent.resolve_workspace_path("../outside.txt", root=self.root)

        with self.assertRaises(PermissionError):
            pc_agent.resolve_workspace_path(r"C:\Windows\System32", root=self.root)

    def test_sensitive_files_are_blocked(self):
        self.assertTrue(pc_agent.is_sensitive_file(Path(".env")))
        self.assertTrue(pc_agent.is_sensitive_file(Path(".env.production")))
        self.assertTrue(pc_agent.is_sensitive_file(Path("server.key")))
        self.assertTrue(pc_agent.is_sensitive_file(Path("credentials.json")))
        self.assertFalse(pc_agent.is_sensitive_file(Path("bot.py")))

        with self.assertRaises(PermissionError):
            pc_agent.read_workspace_file("demo-app/.env", root=self.root)

    def test_read_workspace_file_head_tail_and_binary(self):
        head = pc_agent.read_workspace_file("demo-app/hello.txt", max_lines=10, tail=False, root=self.root)
        self.assertIn("line 1", head)
        self.assertNotIn("line 25", head)

        tail = pc_agent.read_workspace_file("demo-app/hello.txt", max_lines=10, tail=True, root=self.root)
        self.assertIn("line 25", tail)
        self.assertNotIn("line 1\n", tail)

        with self.assertRaises(ValueError):
            pc_agent.read_workspace_file("demo-app/bin.dat", root=self.root)

    def test_list_workspace_dir_and_discover_projects(self):
        listing = pc_agent.list_workspace_dir("demo-app", root=self.root)
        self.assertIn("hello.txt", listing)
        self.assertIn(".env", listing)
        self.assertIn("🔒", listing)

        projects = pc_agent.discover_projects(root=self.root)
        self.assertEqual(projects, ["demo-app"])

    def test_classify_command_risk(self):
        self.assertEqual(pc_agent.classify_command_risk("git status")[0], "safe")
        self.assertEqual(pc_agent.classify_command_risk("python -m unittest discover -s tests")[0], "safe")
        self.assertEqual(pc_agent.classify_command_risk("npm.cmd test")[0], "safe")

        # Chaining downgrades safe command to confirm
        self.assertEqual(pc_agent.classify_command_risk("git status; Remove-Item foo")[0], "confirm")
        self.assertEqual(pc_agent.classify_command_risk("npm run build")[0], "confirm")

        # Dangerous system commands are blocked
        self.assertEqual(pc_agent.classify_command_risk("shutdown /s /t 0")[0], "blocked")
        self.assertEqual(pc_agent.classify_command_risk("format C:")[0], "blocked")
        self.assertEqual(pc_agent.classify_command_risk("reg delete HKLM\\Software")[0], "blocked")

    def test_run_agy_build_delegates_with_expected_flags(self):
        fake_result = pc_agent.CommandResult(
            ok=True,
            exit_code=0,
            stdout="Build sukses!",
            stderr="",
            duration_sec=4.2,
            timed_out=False,
            cwd=str(self.root / "demo-app"),
        )
        with (
            patch.object(pc_agent, "find_agy_executable", return_value=r"C:\mock\agy.exe"),
            patch.object(pc_agent, "_exec_subprocess", new=AsyncMock(return_value=fake_result)) as mock_exec,
        ):
            res = asyncio.run(
                pc_agent.run_agy_build(
                    task_prompt="Tambahkan fitur tes",
                    project_rel_path="demo-app",
                    mode="auto",
                    timeout_sec=180,
                    root=self.root,
                )
            )

        self.assertTrue(res.ok)
        self.assertEqual(res.stdout, "Build sukses!")
        called_args, called_kwargs = mock_exec.call_args
        cli_args = called_args[0]
        self.assertEqual(cli_args[0], r"C:\mock\agy.exe")
        self.assertIn("--dangerously-skip-permissions", cli_args)
        self.assertIn("--mode", cli_args)
        self.assertIn("auto", cli_args)
        self.assertIn("--add-dir", cli_args)
        self.assertTrue(cli_args[-1].startswith("--print="))
        self.assertIn("Tambahkan fitur tes", cli_args[-1])
        self.assertEqual(called_kwargs["cwd"], (self.root / "demo-app").resolve())

    @patch.dict("os.environ", {"PC_AGENT_ALIASES": "toko-ui/desktop=toko pc; toko-mobile = Aplikasi Toko|apk toko"})
    def test_nested_project_and_aliases_come_from_env(self):
        (self.root / "toko-ui" / "desktop").mkdir(parents=True)
        self.assertIn("toko-ui/desktop", pc_agent.discover_projects(self.root))
        self.assertEqual(pc_agent._match_project_in_text("cek toko pc", self.root), "toko-ui/desktop")

    @patch.dict("os.environ", {"PC_AGENT_ALIASES": "toko-mobile=aplikasi toko|apk toko"})
    def test_parse_natural_pc_request_dm_intents_and_casual_filtering(self):
        (self.root / "toko-mobile").mkdir()

        # Status
        intent = pc_agent.parse_natural_pc_request("cek status pc dong", root=self.root)
        self.assertIsNotNone(intent)
        self.assertEqual(intent.action, "status")

        # List folder
        intent = pc_agent.parse_natural_pc_request("lihat isi folder demo-app", root=self.root)
        self.assertIsNotNone(intent)
        self.assertEqual(intent.action, "list")
        self.assertEqual(intent.target, "demo-app")

        # Read & Tail
        intent = pc_agent.parse_natural_pc_request("baca file demo-app/hello.txt", root=self.root)
        self.assertIsNotNone(intent)
        self.assertEqual(intent.action, "baca")
        self.assertEqual(intent.target, "demo-app/hello.txt")

        intent = pc_agent.parse_natural_pc_request("bacain log terakhir demo-app/hello.txt", root=self.root)
        self.assertIsNotNone(intent)
        self.assertEqual(intent.action, "tail")

        # Command in backticks
        intent = pc_agent.parse_natural_pc_request("jalankan `git status` di demo-app", root=self.root)
        self.assertIsNotNone(intent)
        self.assertEqual(intent.action, "jalankan")
        self.assertEqual(intent.command, "git status")
        self.assertEqual(intent.target, "demo-app")

        # Build with friendly alias
        intent = pc_agent.parse_natural_pc_request(
            "tambahin kolom nama panggilan di aplikasi toko lalu build apk",
            root=self.root,
        )
        self.assertIsNotNone(intent)
        self.assertEqual(intent.action, "build")
        self.assertEqual(intent.target, "toko-mobile")
        self.assertEqual(intent.mode, "auto")

        # Plan mode (explicit)
        intent = pc_agent.parse_natural_pc_request(
            "buat rencana saja untuk update demo-app",
            root=self.root,
        )
        self.assertIsNotNone(intent)
        self.assertEqual(intent.action, "build")
        self.assertEqual(intent.mode, "plan")

        # Inspect / summarize project -> plan (read-only) mode
        (self.root / "toko-bot").mkdir()
        intent = pc_agent.parse_natural_pc_request(
            "buka toko-bot dan rangkum semua fitur yang ada di bot discordnya.",
            root=self.root,
        )
        self.assertIsNotNone(intent)
        self.assertEqual(intent.action, "build")
        self.assertEqual(intent.target, "toko-bot")
        self.assertEqual(intent.mode, "plan")

        # Casual storytelling must NOT trigger build
        self.assertIsNone(
            pc_agent.parse_natural_pc_request(
                "kemarin aku habis build aplikasi toko terus error",
                root=self.root,
            )
        )
        self.assertIsNone(
            pc_agent.parse_natural_pc_request("halo yukino lagi ngapain?", root=self.root)
        )

        # agy usage / quota natural intent
        usage_intent = pc_agent.parse_natural_pc_request("cek kuota agy dong", root=self.root)
        self.assertIsNotNone(usage_intent)
        self.assertEqual(usage_intent.action, "usage")

    def test_format_agy_usage_output_renders_bars_and_wib_times(self):
        sample = (
            "Gemini Models\tWeekly Limit Remaining\t59%\t2026-12-13T04:55:54Z\n"
            "Gemini Models\tFive Hour Limit Remaining\t87%\t2026-12-07T07:00:08Z\n"
            "Claude and GPT models\tFive Hour Limit Remaining\tdisabled\t\n"
        )
        formatted = pc_agent.format_agy_usage_output(sample)
        self.assertIn("Gemini Models", formatted)
        self.assertIn("59%", formatted)
        self.assertIn("WIB", formatted)
        self.assertIn("`disabled`", formatted)

    def test_extract_deep_research_topic_and_run_agy_research(self):
        self.assertEqual(
            pc_agent.extract_deep_research_topic("riset mendalam tentang perkembangan GPU RTX 5060"),
            "tentang perkembangan GPU RTX 5060",
        )
        self.assertEqual(
            pc_agent.extract_deep_research_topic("deep research: perbandingan Electron vs Tauri"),
            "perbandingan Electron vs Tauri",
        )
        self.assertIsNone(pc_agent.extract_deep_research_topic("cuaca Jakarta hari ini gimana?"))

        fake_result = pc_agent.CommandResult(
            ok=True,
            exit_code=0,
            stdout="Temuan riset lengkap.",
            stderr="",
            duration_sec=5.1,
            timed_out=False,
            cwd=str(self.root),
        )
        with (
            patch.object(pc_agent, "find_agy_executable", return_value=r"C:\mock\agy.exe"),
            patch.object(pc_agent, "_exec_subprocess", new=AsyncMock(return_value=fake_result)) as mock_exec,
        ):
            res = asyncio.run(
                pc_agent.run_agy_research("perbandingan Electron vs Tauri", root=self.root)
            )
        self.assertTrue(res.ok)
        cli_args = mock_exec.call_args[0][0]
        self.assertIn("--mode", cli_args)
        self.assertIn("plan", cli_args)
        self.assertIn("--dangerously-skip-permissions", cli_args)
        self.assertTrue(cli_args[-1].startswith("--print="))


if __name__ == "__main__":
    unittest.main()
