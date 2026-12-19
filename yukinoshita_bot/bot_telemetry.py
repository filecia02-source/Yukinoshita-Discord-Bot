from __future__ import annotations

import json
import logging
import os
import threading
import time
import uuid
from collections import deque
from pathlib import Path
from typing import Mapping, Optional

LOGGER = logging.getLogger(__name__)


def _telemetry_directory() -> Path:
    configured = os.getenv("REA_DATA_DIR", "").strip()
    if configured:
        return Path(configured) / "bot-status"
    app_data = os.getenv("APPDATA", "").strip()
    base = Path(app_data) if app_data else Path.home() / "AppData" / "Roaming"
    return base / "Rea Quick Chat" / "bot-status"


class BotTelemetry:
    def __init__(
        self,
        *,
        bot: str,
        provider: str,
        model: str,
        api_key_count: int,
    ) -> None:
        self.bot = bot
        self.provider = provider
        self.model = model
        self.api_key_count = api_key_count
        self.active_key_index: Optional[int] = None
        self.started_at = time.time()
        self.requests_total = 0
        self.requests_failed = 0
        self.rate_limited = 0
        self.input_tokens = 0
        self.output_tokens = 0
        self.usage_available = False
        self._request_times: deque[float] = deque()
        self._lock = threading.Lock()
        self._path = _telemetry_directory() / f"{bot}.json"

    def record_request(
        self,
        *,
        success: bool,
        model: str,
        key_index: Optional[int],
        usage: Mapping[str, int],
        online: bool,
        discord_connected: bool,
        error: Optional[BaseException] = None,
    ) -> None:
        now = time.time()
        with self._lock:
            self.requests_total += 1
            if not success:
                self.requests_failed += 1
                message = f"{error or ''} {getattr(error, '__cause__', '') or ''}"
                if "429" in message or "RESOURCE_EXHAUSTED" in message:
                    self.rate_limited += 1
            if success:
                self.model = model
                self.active_key_index = key_index
                input_tokens = usage.get("input_tokens")
                output_tokens = usage.get("output_tokens")
                if input_tokens is not None or output_tokens is not None:
                    self.usage_available = True
                    self.input_tokens += max(0, input_tokens or 0)
                    self.output_tokens += max(0, output_tokens or 0)
            self._request_times.append(now)
            self._trim_request_times(now)
            self._write_locked(
                online=online,
                discord_connected=discord_connected,
            )

    def heartbeat(
        self,
        *,
        online: bool,
        discord_connected: bool,
        model: Optional[str] = None,
        key_index: Optional[int] = None,
    ) -> None:
        with self._lock:
            if model:
                self.model = model
            if key_index is not None:
                self.active_key_index = key_index
            self._write_locked(
                online=online,
                discord_connected=discord_connected,
            )

    def _trim_request_times(self, now: float) -> None:
        cutoff = now - 60
        while self._request_times and self._request_times[0] < cutoff:
            self._request_times.popleft()

    def _write_locked(self, *, online: bool, discord_connected: bool) -> None:
        now = time.time()
        self._trim_request_times(now)
        document = {
            "schema_version": 1,
            "bot": self.bot,
            "updated_at": now,
            "started_at": self.started_at,
            "online": online,
            "discord_connected": discord_connected,
            "provider": self.provider,
            "model": self.model,
            "api_key_count": self.api_key_count,
            "active_key_index": self.active_key_index,
            "requests_per_minute": len(self._request_times),
            "requests_total": self.requests_total,
            "requests_failed": self.requests_failed,
            "rate_limited": self.rate_limited,
            "usage_available": self.usage_available,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
        }
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = self._path.with_name(
                f".{self._path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
            )
            temp_path.write_text(
                json.dumps(document, ensure_ascii=False),
                encoding="utf-8",
            )
            os.replace(temp_path, self._path)
        except OSError:
            LOGGER.exception("Could not write local bot telemetry.")
