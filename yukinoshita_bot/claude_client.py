"""Claude Haiku lewat `claude -p`, dibungkus supaya bentuknya sama dengan client Gemini.

Memakai langganan pemilik bot (CLAUDE_CODE_OAUTH_TOKEN dari `claude setup-token`), jadi
hanya boleh dipakai untuk permintaan pemilik bot sendiri. Semua tool PC dimatikan; yang
bisa dinyalakan hanya pencarian web.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import AsyncIterator, Optional

CLAUDE_MODEL = "claude-haiku-5-5"
IDLE_TIMEOUT_SECONDS = 120.0
STREAM_LIMIT_BYTES = 32 * 1024 * 1024
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif"}
# Hanya yang dibutuhkan Windows dan claude. Token Discord dan key Gemini tidak ikut.
PASSED_ENV = (
    "SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "TEMP", "TMP", "HOME",
    "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "APPDATA", "LOCALAPPDATA", "PROGRAMDATA",
    "PROGRAMFILES", "PROGRAMFILES(X86)", "SYSTEMDRIVE", "USERNAME", "OS",
    "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS",
)


def is_claude_model(name: str) -> bool:
    return name.lower().startswith("claude-")


def _part_to_block(part: object) -> Optional[dict]:
    text = getattr(part, "text", None)
    if text:
        return {"type": "text", "text": text}
    blob = getattr(part, "inline_data", None)
    if blob is None or not blob.data:
        return None
    mime = (blob.mime_type or "").split(";")[0].lower()
    source = {"type": "base64", "media_type": mime, "data": base64.b64encode(blob.data).decode()}
    if mime in IMAGE_TYPES:
        return {"type": "image", "source": source}
    if mime == "application/pdf":
        return {"type": "document", "source": source}
    raise ValueError(f"400 INVALID_ARGUMENT: Claude tidak bisa membaca lampiran {mime or 'ini'}")


def build_blocks(contents: list) -> list[dict]:
    """`claude -p` hanya menerima pesan user, jadi giliran lama dikirim sebagai transkrip."""
    blocks: list[dict] = []
    if len(contents) > 1:
        blocks.append({"type": "text", "text": "[Riwayat percakapan sebelumnya]"})
    for index, content in enumerate(contents):
        if index == len(contents) - 1 and index:
            blocks.append({"type": "text", "text": "[Akhir riwayat. Balas hanya pesan terbaru berikut.]"})
        elif len(contents) > 1:
            speaker = "Kamu" if content.role == "model" else "Pengguna"
            blocks.append({"type": "text", "text": f"{speaker}:"})
        blocks += [block for part in content.parts or [] if (block := _part_to_block(part))]
    return blocks


def _usage(raw: dict) -> SimpleNamespace:
    cached = (raw.get("cache_read_input_tokens") or 0) + (raw.get("cache_creation_input_tokens") or 0)
    return SimpleNamespace(
        prompt_token_count=(raw.get("input_tokens") or 0) + cached,
        candidates_token_count=raw.get("output_tokens") or 0,
        thoughts_token_count=0,
    )


def _sources(event: dict) -> list[SimpleNamespace]:
    """Tautan hasil WebSearch, dalam bentuk grounding metadata Gemini."""
    result = event.get("tool_use_result")
    chunks = [
        SimpleNamespace(web=SimpleNamespace(uri=link.get("url"), title=link.get("title")))
        for group in (result.get("results") or [] if isinstance(result, dict) else [])
        if isinstance(group, dict)
        for link in group.get("content") or []
        if isinstance(link, dict)
    ]
    if not chunks:
        return []
    return [SimpleNamespace(grounding_metadata=SimpleNamespace(grounding_chunks=chunks))]


def _error_from(result: dict) -> RuntimeError:
    detail = str(result.get("result") or result.get("errors") or result.get("subtype") or "")[:300]
    status = result.get("api_error_status")
    lower = detail.lower()
    if status == 429 or "limit" in lower:
        status = 429
    elif status in (401, 403) or "authenticat" in lower or "oauth" in lower or "/login" in lower:
        status = 401
    elif status == 529 or "overloaded" in lower:
        status = "503 UNAVAILABLE"
    return RuntimeError(f"{status or ''} Claude: {detail}".strip())


class ClaudeClient:
    """Cukup meniru `client.aio.models.generate_content(_stream)` milik google-genai."""

    def __init__(self, token: str, data_dir: Path, effort: str = "low", parallel: int = 3) -> None:
        self._token = token
        self._config_dir = data_dir / "claude"
        self._effort = effort
        self._executable = shutil.which("claude")
        self._slots = asyncio.Semaphore(parallel)
        self.aio = SimpleNamespace(models=self)

    @property
    def available(self) -> bool:
        return bool(self._token and self._executable)

    def _environment(self) -> dict[str, str]:
        env = {key: value for key, value in os.environ.items() if key.upper() in PASSED_ENV}
        env["CLAUDE_CODE_OAUTH_TOKEN"] = self._token
        # Folder sendiri: tidak memakai login, pengaturan, atau memori Claude Code di PC ini.
        env["CLAUDE_CONFIG_DIR"] = str(self._config_dir)
        return env

    async def _events(self, model: str, contents: list, config: object) -> AsyncIterator[dict]:
        work_dir = self._config_dir / "kosong"
        work_dir.mkdir(parents=True, exist_ok=True)
        search = bool(getattr(config, "tools", None))
        payload = {"type": "user", "message": {"role": "user", "content": build_blocks(contents)}}
        # Lewat file karena panjang argumen di Windows terbatas.
        handle, prompt_file = tempfile.mkstemp(suffix=".md", dir=self._config_dir)
        process = None
        try:
            with os.fdopen(handle, "w", encoding="utf-8") as file:
                file.write(str(getattr(config, "system_instruction", None) or "Jawab permintaan pengguna."))
            args = [
                "-p", "--model", model, "--effort", self._effort,
                "--tools", "WebSearch" if search else "",
                "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence",
                "--input-format", "stream-json", "--output-format", "stream-json",
                "--verbose", "--include-partial-messages", "--system-prompt-file", prompt_file,
            ]
            if search:
                args += ["--allowedTools", "WebSearch"]
            async with self._slots:
                process = await asyncio.create_subprocess_exec(
                    self._executable,
                    *args,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    cwd=work_dir,
                    env=self._environment(),
                    limit=STREAM_LIMIT_BYTES,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                process.stdin.write(json.dumps(payload).encode() + b"\n")
                await process.stdin.drain()
                process.stdin.close()
                while line := await asyncio.wait_for(process.stdout.readline(), IDLE_TIMEOUT_SECONDS):
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if event.get("type") == "result":
                        if event.get("is_error"):
                            raise _error_from(event)
                        yield event
                        return
                    yield event
                raise RuntimeError("Claude berhenti tanpa memberi jawaban")
        finally:
            if process is not None and process.returncode is None:
                try:
                    process.kill()
                except ProcessLookupError:
                    pass
                await process.wait()
            Path(prompt_file).unlink(missing_ok=True)

    async def generate_content(self, *, model: str, contents: list, config: object) -> SimpleNamespace:
        events = self._events(model, contents, config)
        try:
            async for event in events:
                if event.get("type") != "result":
                    continue
                text = event.get("result") or ""
                return SimpleNamespace(text=text, usage_metadata=_usage(event.get("usage") or {}), candidates=[])
        finally:
            await events.aclose()
        raise RuntimeError("Claude berhenti tanpa memberi jawaban")

    async def generate_content_stream(self, *, model: str, contents: list, config: object):
        return self._stream(model, contents, config)

    async def _stream(self, model: str, contents: list, config: object) -> AsyncIterator[SimpleNamespace]:
        events = self._events(model, contents, config)
        try:
            async for event in events:
                kind = event.get("type")
                if kind == "stream_event":
                    delta = (event.get("event") or {}).get("delta") or {}
                    if delta.get("type") == "text_delta" and delta.get("text"):
                        yield SimpleNamespace(text=delta["text"], usage_metadata=None, candidates=[])
                elif kind == "user" and (found := _sources(event)):
                    yield SimpleNamespace(text="", usage_metadata=None, candidates=found)
                elif kind == "result":
                    yield SimpleNamespace(
                        text="", usage_metadata=_usage(event.get("usage") or {}), candidates=[]
                    )
        finally:
            await events.aclose()
