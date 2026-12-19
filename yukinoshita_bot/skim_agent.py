"""Skim kyou.id: mode bayangan dan mode saran.

Extension Chrome mengirim kartu produk ke server lokal ini. Gemini mengamati gambar
utamanya, kode di sini memutuskan Checked / Revision / ragu, lalu tebakan itu
dibandingkan dengan tanda dari pemilik akun. Bot tidak pernah menandai sendiri: di mode
saran, extension baru menandai setelah pemilik akun menekan tombol setuju.
"""

from __future__ import annotations

import asyncio
import csv
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Awaitable, Callable, Literal, Optional
from urllib.parse import urlparse

import aiohttp
from aiohttp import web
from google.genai import types
from pydantic import BaseModel

WIB = timezone(timedelta(hours=7))
HOST = "127.0.0.1"
PORT = 48631
BATCH_SIZE = 10
# Hanya model yang lulus uji. gemini-3.1-flash-lite-preview dicoret: sering meloloskan
# panel kecil yang terpotong.
DEFAULT_MODELS = "gemini-3.5-flash-lite"
RETRY_WAIT_SECONDS = 60.0
MAX_RETRIES = 6
# Tunggu kartu dari beberapa halaman supaya satu request tidak berisi 1-2 item saja.
BATCH_WAIT_SECONDS = 60.0
# Di mode saran pemilik akun menunggu hasilnya, jadi lebih cepat dikirim.
SUGGEST_WAIT_SECONDS = 10.0
# Naikkan setiap aturan berubah, supaya laporan tidak mencampur hasil aturan lama.
RULES_VERSION = 3
MAX_IMAGE_BYTES = 4 * 1024 * 1024
MIN_CONFIDENCE = 0.6
SUPPORTED_CATEGORIES = {"prize figure", "scale figure"}

BAD_MAIN = "Bad Main Image"
ONLY_ONE = "Image only 1"
WRONG_NAME = "Wrong Item Name"

Panel = Literal["zoom", "depan", "samping", "belakang", "lain", "ragu"]


class Observation(BaseModel):
    """Pengamatan Gemini untuk satu gambar."""

    item_id: int
    kolase: Literal["kiri_besar", "atas_besar", "tidak", "ragu"]
    besar: Panel
    kecil_1: Panel
    kecil_2: Panel
    besar_utuh: bool
    kecil_1_utuh: bool
    kecil_2_utuh: bool
    latar_sama: bool
    figure: bool
    siluet: bool
    tempelan: bool
    placeholder: bool
    hitam_putih: bool
    nama: Literal["cocok", "tidak", "ragu"]
    keyakinan: float
    catatan: str


@dataclass(frozen=True)
class SkimItem:
    item_id: int
    name: str
    url: str
    image_url: str
    image_count: int
    category: str


@dataclass(frozen=True)
class Verdict:
    status: str  # "checked" | "revision" | "ragu"
    reasons: tuple[str, ...] = ()
    note: str = ""


@dataclass(frozen=True)
class ImageFacts:
    """Hal yang diukur kode dari gambar utama, tanpa Gemini."""

    bars: bool = False
    backdrop_differs: bool = False
    plain_backdrop: bool = False


class QuotaExhausted(Exception):
    """Jatah harian skim habis."""


class ModelsBusy(Exception):
    """Model skim sedang limit atau server penuh; layak dicoba lagi."""


def parse_categories(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(",") if part.strip()]


def is_supported_category(raw: str) -> bool:
    names = {name.lower() for name in parse_categories(raw)}
    return bool(names) and names <= SUPPORTED_CATEGORIES


def parse_item(raw: object) -> Optional[SkimItem]:
    """Validasi satu kartu dari extension. Kembalikan None jika tidak layak dinilai."""
    if not isinstance(raw, dict):
        return None
    try:
        item_id = int(raw["itemId"])
        image_count = int(raw["imageCount"])
        name = str(raw["name"]).strip()[:300]
        path = str(raw["path"])
        image_url = str(raw["imageUrl"])
        category = str(raw["category"])
    except (KeyError, TypeError, ValueError):
        return None
    image = urlparse(image_url)
    if (
        item_id <= 0
        or image_count < 0
        or not name
        or not re.fullmatch(r"/items/\d+(/[\w\-.%]*)?", path)
        or image.scheme != "https"
        or image.netloc != "kyoucdn.id"
        or not is_supported_category(category)
    ):
        return None
    return SkimItem(item_id, name, f"https://kyou.id{path}", image_url, image_count, category)


def decide(
    item: SkimItem, seen: Optional[Observation], facts: ImageFacts = ImageFacts()
) -> Verdict:
    """Terapkan standar Kyou pada hasil pengamatan."""
    reasons: list[str] = []
    notes: list[str] = []
    unsure = False

    if item.image_count == 1:
        reasons.append(ONLY_ONE)
    if facts.bars:
        reasons.append(BAD_MAIN)
        notes.append("ada pita hitam di tepi")

    if seen is None:
        notes.append("gambar utama gagal dinilai")
        unsure = True
    else:
        confident = seen.keyakinan >= MIN_CONFIDENCE
        problems = [
            label
            for label, found in (
                ("siluet", seen.siluet),
                ("placeholder", seen.placeholder),
                ("hitam putih", seen.hitam_putih),
                ("ada gambar tempelan", seen.tempelan),
            )
            if found
        ]
        if not seen.figure:
            # Standar kolase hanya untuk figure, jadi serahkan ke manusia.
            unsure = True
            notes.append("bukan figure")
        elif seen.kolase == "tidak":
            problems.append("bukan kolase")
        elif seen.kolase == "ragu":
            unsure = True
            notes.append("susunan kolase tidak jelas")
        else:
            # (nama panel, isi, yang diterima, yang perlu dicek manusia)
            for label, actual, accepted, doubtful in (
                # Batas zoom dan full body di panel besar kabur, jadi keduanya diterima.
                ("panel besar", seen.besar, {"zoom", "depan", "samping"}, set()),
                ("kecil pertama", seen.kecil_1, {"depan", "samping"}, set()),
                # Harus belakang, atau samping jika tidak ada foto belakang. Hadap depan
                # diputuskan manusia.
                ("kecil kedua", seen.kecil_2, {"belakang", "samping"}, {"depan"}),
            ):
                if actual == "ragu" or actual in doubtful:
                    unsure = True
                    notes.append(f"{label} {actual}")
                elif actual not in accepted:
                    problems.append(f"{label} {actual}")
            if seen.kecil_2 == "samping" and facts.plain_backdrop:
                # Foto berlatar polos biasanya punya pose belakang.
                unsure = True
                notes.append("kecil kedua samping, mungkin ada foto belakang")
            for label, whole in (
                ("kecil pertama", seen.kecil_1_utuh),
                ("kecil kedua", seen.kecil_2_utuh),
            ):
                if not whole:
                    problems.append(f"{label} terpotong, harusnya full body")
            if not seen.latar_sama or facts.backdrop_differs:
                if seen.kolase == "kiri_besar":
                    problems.append("latar panel berbeda")
                else:
                    unsure = True
                    notes.append("latar panel berbeda")
            if seen.besar_utuh and seen.kolase == "kiri_besar":
                # Tanda pemilik untuk kasus ini belum konsisten, jadi jangan diputuskan sendiri.
                unsure = True
                notes.append("panel besar tidak zoom")

        if not confident:
            unsure = True
            notes.append(f"keyakinan rendah ({seen.keyakinan:.2f})")
            notes.extend(problems)
        else:
            if problems:
                if BAD_MAIN not in reasons:
                    reasons.append(BAD_MAIN)
                notes.extend(problems)
            if seen.nama == "tidak":
                reasons.append(WRONG_NAME)
                notes.append("nama tidak cocok")
        if seen.catatan.strip():
            notes.append(seen.catatan.strip()[:200])

    status = "revision" if reasons else "ragu" if unsure else "checked"
    return Verdict(status, tuple(reasons), "; ".join(notes))


def has_black_bars(data: bytes) -> bool:
    """Deteksi pita hitam di atas-bawah atau kiri-kanan gambar (butuh Pillow)."""
    try:
        from PIL import Image
    except ImportError:
        return False
    try:
        with Image.open(io.BytesIO(data)) as source:
            image = source.convert("L").resize((100, 100))
    except (OSError, ValueError):
        return False

    def black(box: tuple[int, int, int, int]) -> bool:
        return image.crop(box).getextrema()[1] < 16

    return (black((0, 0, 100, 3)) and black((0, 97, 100, 100))) or (
        black((0, 0, 3, 100)) and black((97, 0, 100, 100))
    )


def measure_backdrop(data: bytes) -> tuple[bool, bool]:
    """Kembalikan (latar besar vs kecil berbeda, latar panel kecil polos). Butuh Pillow.

    Gemini sering melewatkan putih polos lawan abu-abu polos. Latar yang ramai tidak
    diukur di sini. Pada 100 gambar uji, latar yang sama berselisih paling besar 11.
    """
    try:
        from PIL import Image, ImageStat
    except ImportError:
        return False, False
    try:
        with Image.open(io.BytesIO(data)) as source:
            image = source.convert("RGB").resize((600, 600))
    except (OSError, ValueError):
        return False, False

    def plain_corners(box: tuple[int, int, int, int], max_noise: float) -> list[list[float]]:
        x0, y0, x1, y1 = box
        width, height = int((x1 - x0) * 0.14), int((y1 - y0) * 0.12)
        found = []
        for corner in ((x0, y0, x0 + width, y0 + height), (x1 - width, y0, x1, y0 + height)):
            stat = ImageStat.Stat(image.crop(corner))
            if max(stat.stddev) < max_noise:
                found.append(stat.mean)
        return found

    big = plain_corners((6, 6, 392, 594), 8)
    small = plain_corners((408, 6, 594, 292), 12) + plain_corners((408, 308, 594, 594), 12)
    plain = len(small) >= 3
    if len(big) < 2 or not plain:
        return False, plain
    gap = min(max(abs(a - b) for a, b in zip(x, y)) for x in big for y in small)
    return gap > 40, plain


def divider_layout(data: bytes) -> Optional[str]:
    """Baca susunan kolase dari garis pembatas template Kyou (butuh Pillow).

    None berarti garisnya tidak ketemu, bukan berarti gambarnya pasti bukan kolase.
    """
    try:
        from PIL import Image, ImageStat
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(data)) as source:
            image = source.convert("L").resize((600, 600))
    except (OSError, ValueError):
        return None

    def has_line(boxes: list[tuple[int, int, int, int]]) -> bool:
        for box in boxes:
            stat = ImageStat.Stat(image.crop(box))
            if not 35 <= stat.mean[0] <= 225 and stat.stddev[0] < 12:
                return True
        return False

    left = has_line([(x, 10, x + 1, 590) for x in range(392, 412)]) and has_line(
        [(415, y, 590, y + 1) for y in range(290, 310)]
    )
    top = has_line([(10, y, 590, y + 1) for y in range(392, 412)]) and has_line(
        [(x, 415, x + 1, 590) for x in range(290, 310)]
    )
    # Foto berlatar putih polos bisa memenuhi keduanya, jadi tidak disimpulkan.
    if left == top:
        return None
    return "kiri_besar" if left else "atas_besar"


def enlarge_small_panels(data: bytes) -> Optional[bytes]:
    """Jajarkan panel kanan atas dan kanan bawah dalam ukuran besar (butuh Pillow).

    Template kolase Kyou membagi gambar di 2/3 lebar dan 1/2 tinggi.
    """
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(data)) as source:
            image = source.convert("RGB")
    except (OSError, ValueError):
        return None
    width, height = image.size
    left = round(width * 0.672)
    sheet = Image.new("RGB", (820, 600), "magenta")
    for index, box in enumerate(
        ((left, 0, width, round(height * 0.497)), (left, round(height * 0.503), width, height))
    ):
        sheet.paste(image.crop(box).resize((400, 600)), (index * 420, 0))
    buffer = io.BytesIO()
    sheet.save(buffer, "JPEG", quality=88)
    return buffer.getvalue()


class SkimStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS predictions (
                    item_id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL, url TEXT NOT NULL, image_url TEXT NOT NULL,
                    image_count INTEGER NOT NULL, category TEXT NOT NULL,
                    status TEXT NOT NULL, reasons TEXT NOT NULL, note TEXT NOT NULL,
                    observation TEXT, model TEXT NOT NULL, created_at TEXT NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS labels (
                    item_id INTEGER PRIMARY KEY,
                    status TEXT NOT NULL, reasons TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS requests (
                    id INTEGER PRIMARY KEY, day TEXT NOT NULL, model TEXT NOT NULL,
                    success INTEGER NOT NULL, items INTEGER NOT NULL,
                    input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1
                );
                """
            )
            for table in ("predictions", "requests"):
                columns = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
                if "version" not in columns:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
            if "source" not in {row["name"] for row in db.execute("PRAGMA table_info(labels)")}:
                # "sendiri" = ditandai manual, "saran" = lewat tombol setuju.
                db.execute("ALTER TABLE labels ADD COLUMN source TEXT NOT NULL DEFAULT 'sendiri'")

    def _connect(self) -> "_Connection":
        return _Connection(self._path)

    def has_prediction(self, item: SkimItem) -> bool:
        """Item dinilai ulang hanya jika gambar utama atau jumlah gambarnya berubah."""
        with self._connect() as db:
            row = db.execute(
                "SELECT 1 FROM predictions WHERE item_id=? AND image_url=? AND image_count=?"
                " AND version=?",
                (item.item_id, item.image_url, item.image_count, RULES_VERSION),
            ).fetchone()
        return row is not None

    def save_prediction(
        self, item: SkimItem, verdict: Verdict, seen: Optional[Observation], model: str
    ) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO predictions VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    item.item_id, item.name, item.url, item.image_url, item.image_count,
                    item.category, verdict.status, json.dumps(verdict.reasons),
                    verdict.note, seen.model_dump_json() if seen else None, model, _now(),
                    RULES_VERSION,
                ),
            )

    def save_label(
        self, item_id: int, status: str, reasons: list[str], source: str = "sendiri"
    ) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO labels VALUES (?,?,?,?,?)",
                (item_id, status, json.dumps(reasons), _now(), source),
            )

    def history(self, limit: int = 1000) -> list[dict]:
        """Semua item yang pernah dinilai, terbaru dulu, lengkap dengan tanda pemilik akun."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT p.item_id AS itemId, p.name, p.url, p.image_url AS imageUrl, p.category,"
                " p.status, p.reasons, p.note, p.created_at AS judgedAt,"
                " l.status AS mark, l.source AS markSource, l.created_at AS markedAt"
                " FROM predictions p LEFT JOIN labels l USING (item_id)"
                " ORDER BY p.created_at DESC, p.item_id LIMIT ?",
                (limit,),
            ).fetchall()
        return [{**dict(r), "reasons": json.loads(r["reasons"])} for r in rows]

    def suggestions(self, item_ids: list[int]) -> dict[str, dict]:
        with self._connect() as db:
            rows = db.execute(
                f"SELECT * FROM predictions WHERE version=? AND item_id IN ({','.join('?' * len(item_ids))})",
                (RULES_VERSION, *item_ids),
            ).fetchall()
        return {
            str(r["item_id"]): {
                "status": r["status"],
                "reasons": json.loads(r["reasons"]),
                "note": r["note"],
                "imageUrl": r["image_url"],
                "imageCount": r["image_count"],
            }
            for r in rows
        }

    def record_request(
        self, model: str, success: bool, items: int, input_tokens: int = 0, output_tokens: int = 0
    ) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO requests (day, model, success, items, input_tokens, output_tokens, version)"
                " VALUES (?,?,?,?,?,?,?)",
                (_now()[:10], model, int(success), items, input_tokens, output_tokens, RULES_VERSION),
            )

    def requests_today(self) -> int:
        with self._connect() as db:
            return db.execute(
                "SELECT COUNT(*) FROM requests WHERE day=?", (_now()[:10],)
            ).fetchone()[0]

    def compared(self) -> list[sqlite3.Row]:
        with self._connect() as db:
            return db.execute(
                "SELECT p.*, l.status AS label, l.reasons AS label_reasons, l.source"
                " FROM predictions p JOIN labels l USING (item_id)"
                " WHERE p.version=? ORDER BY l.created_at",
                (RULES_VERSION,),
            ).fetchall()

    def usage(self) -> sqlite3.Row:
        with self._connect() as db:
            return db.execute(
                "SELECT COUNT(*) AS requests, COALESCE(SUM(1-success),0) AS failed,"
                " COALESCE(SUM(CASE WHEN success THEN items END),0) AS items,"
                " COALESCE(SUM(input_tokens+output_tokens),0) AS tokens FROM requests WHERE version=?",
                (RULES_VERSION,),
            ).fetchone()


class _Connection:
    """Koneksi SQLite yang commit lalu benar-benar ditutup."""

    def __init__(self, path: Path) -> None:
        self._db = sqlite3.connect(path, timeout=10)
        self._db.row_factory = sqlite3.Row

    def __enter__(self) -> sqlite3.Connection:
        return self._db

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if exc_type is None:
                self._db.commit()
        finally:
            self._db.close()


def _now() -> str:
    return datetime.now(WIB).isoformat(timespec="seconds")


def build_report(store: SkimStore) -> str:
    everything = store.compared()
    # Saran yang disetujui pasti cocok, jadi tidak dihitung sebagai bukti akurasi.
    rows = [r for r in everything if r["source"] == "sendiri"]
    usage = store.usage()
    lines = [f"**📊 Laporan skim (aturan v{RULES_VERSION})**"]
    if len(everything) > len(rows):
        lines.append(f"Saran Revision yang kamu setujui: **{len(everything) - len(rows)} item**")
    if not rows:
        lines.append("Belum ada item yang dinilai sekaligus kamu tandai.")
    else:
        agreed = sum(r["status"] == r["label"] for r in rows)
        unsure = sum(r["status"] == "ragu" for r in rows)
        said_checked = [r for r in rows if r["status"] == "checked"]
        missed = [r for r in said_checked if r["label"] == "revision"]
        strict = [r for r in rows if r["status"] == "revision" and r["label"] == "checked"]
        lines += [
            f"Ditandai manual dan dibandingkan: **{len(rows)} item**",
            f"• Cocok: {agreed} | Ragu: {unsure}",
            f"• Kelolosan (dia Checked, kamu Revision): **{len(missed)} dari {len(said_checked)}**"
            + (f" = {len(missed) / len(said_checked):.1%}, target ≤ 2%" if said_checked else ""),
            f"• Terlalu ketat (dia Revision, kamu Checked): {len(strict)}",
        ]
        by_model: dict[str, list[bool]] = {}
        for r in rows:
            if r["model"] != "-":
                by_model.setdefault(r["model"], []).append(r["status"] == r["label"])
        for model, results in by_model.items():
            lines.append(f"• `{model}`: cocok {sum(results)}/{len(results)}")
        examples = missed[-5:] + strict[-3:]
        if examples:
            lines.append("\n**Beda pendapat terakhir:**")
            for r in examples:
                codes = ", ".join(json.loads(r["label_reasons"]))
                lines.append(
                    f"• [{r['item_id']}](<{r['url'][:120]}>) dia {r['status']},"
                    f" kamu {r['label']}{f' ({codes})' if codes else ''} — {r['note'][:70] or '-'}"
                )
    tokens = f"{usage['tokens']:,}".replace(",", ".")
    lines.append(f"\nGemini: {usage['requests']} request ({usage['failed']} gagal), {tokens} token")
    if usage["items"]:
        per_item = usage["tokens"] / usage["items"]
        needed = usage["requests"] / usage["items"] * 1200
        lines.append(
            f"Perkiraan untuk 1.200 item: ±{needed:.0f} request, ±{per_item * 1200 / 1e6:.1f} juta token"
        )
    return "\n".join(lines)


def history_messages(store: SkimStore) -> tuple[str, str]:
    """Ringkasan untuk Discord dan isi file CSV lengkap."""
    rows = store.history(100_000)
    if not rows:
        return "Belum ada item yang dinilai.", ""
    lines = [f"**🗂️ Riwayat skim: {len(rows)} item** (15 terbaru, lengkapnya di file)"]
    for r in rows[:15]:
        mark = f"kamu {r['mark']}" if r["mark"] else "belum kamu tandai"
        lines.append(f"• [{r['itemId']}](<https://kyou.id/items/{r['itemId']}>) saran {r['status']}, {mark}")
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["item_id", "nama", "link", "saran", "alasan", "catatan", "tandamu", "lewat", "dinilai"])
    for r in rows:
        # Nama berasal dari web: cegah Excel membacanya sebagai rumus.
        cells = [r["itemId"], r["name"], r["url"], r["status"], ", ".join(r["reasons"]), r["note"],
                 r["mark"] or "", (r["markSource"] or "") if r["mark"] else "", r["judgedAt"]]
        writer.writerow([f"'{c}" if str(c)[:1] in "=+-@" and c != "" else c for c in cells])
    return "\n".join(lines), buffer.getvalue()


class GeminiJudge:
    """Menilai satu batch gambar, pindah model/key hanya di antara model skim."""

    def __init__(
        self,
        clients: list,
        models: list[str],
        store: SkimStore,
        rules_path: Path,
        cooldown_remaining: Callable[[int, str], float],
        record_failure: Callable[[int, str, Exception], None],
        max_requests_per_day: int,
    ) -> None:
        self._clients = clients
        self._models = models
        self._store = store
        self._rules_path = rules_path
        self._cooldown_remaining = cooldown_remaining
        self._record_failure = record_failure
        self._max_requests = max_requests_per_day
        self.facts: dict[int, ImageFacts] = {}
        self._layouts: dict[int, Optional[str]] = {}

    async def _download(self, session: aiohttp.ClientSession, item: SkimItem):
        urls = [item.image_url.replace("/thumbnail/", "/", 1), item.image_url]
        for url in dict.fromkeys(urls):
            try:
                async with session.get(url, allow_redirects=False) as response:
                    mime = response.headers.get("Content-Type", "").split(";")[0]
                    if response.status != 200 or mime not in ("image/jpeg", "image/png", "image/webp"):
                        continue
                    data = await response.content.read(MAX_IMAGE_BYTES + 1)
                    while len(data) <= MAX_IMAGE_BYTES and not response.content.at_eof():
                        data += await response.content.read(MAX_IMAGE_BYTES + 1 - len(data))
                    if data and len(data) <= MAX_IMAGE_BYTES:
                        self.facts[item.item_id] = ImageFacts(has_black_bars(data), *measure_backdrop(data))
                        parts = [types.Part.from_bytes(data=data, mime_type=mime)]
                        layout = divider_layout(data)
                        self._layouts[item.item_id] = layout
                        panels = None if layout == "atas_besar" else enlarge_small_panels(data)
                        if panels:
                            parts += [
                                types.Part.from_text(text="panel kanan atas (kiri) dan kanan bawah (kanan), diperbesar:"),
                                types.Part.from_bytes(data=panels, mime_type="image/jpeg"),
                            ]
                        return parts
            except (aiohttp.ClientError, asyncio.TimeoutError):
                continue
        return None

    async def __call__(self, items: list[SkimItem]) -> tuple[dict[int, Observation], str]:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            images = await asyncio.gather(*(self._download(session, item) for item in items))
        parts: list[types.Part] = []
        expected: set[int] = set()
        for item, image in zip(items, images):
            if image is None:
                continue
            expected.add(item.item_id)
            parts += [types.Part.from_text(text=f"item_id: {item.item_id}\nnama: {item.name}"), *image]
        if not expected:
            return {}, "-"

        config = types.GenerateContentConfig(
            system_instruction=self._rules_path.read_text(encoding="utf-8"),
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=list[Observation],
            media_resolution=types.MediaResolution.MEDIA_RESOLUTION_MEDIUM,
        )
        for model in self._models:
            for key_index, client in enumerate(self._clients):
                if self._cooldown_remaining(key_index, model) > 0:
                    continue
                if self._store.requests_today() >= self._max_requests:
                    raise QuotaExhausted("jatah request skim hari ini habis")
                try:
                    response = await asyncio.wait_for(
                        client.aio.models.generate_content(
                            model=model,
                            contents=[types.Content(role="user", parts=parts)],
                            config=config,
                        ),
                        timeout=90,
                    )
                except Exception as error:
                    self._store.record_request(model, False, 0)
                    self._record_failure(key_index, model, error)
                    print(f"[SKIM] {model} key #{key_index + 1} gagal: {type(error).__name__}")
                    continue
                usage = response.usage_metadata
                seen = {
                    item_id: correct_layout(found, self._layouts.get(item_id))
                    for item_id, found in _parse_observations(response.text or "", expected).items()
                }
                self._store.record_request(
                    model,
                    True,
                    len(expected),
                    (usage.prompt_token_count or 0) if usage else 0,
                    (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0) if usage else 0,
                )
                return seen, model
        raise ModelsBusy("model skim sedang limit atau server penuh")


def correct_layout(seen: Observation, measured: Optional[str]) -> Observation:
    """Gemini kadang menukar kedua susunan. Garis pembatas lebih bisa dipercaya."""
    if measured and seen.kolase in ("kiri_besar", "atas_besar"):
        return seen.model_copy(update={"kolase": measured})
    return seen


def _parse_observations(text: str, expected: set[int]) -> dict[int, Observation]:
    try:
        raw_items = json.loads(text)
    except json.JSONDecodeError:
        return {}
    found: dict[int, Observation] = {}
    duplicated: set[int] = set()
    for raw in raw_items if isinstance(raw_items, list) else []:
        try:
            seen = Observation.model_validate(raw)
        except ValueError:
            continue
        if seen.item_id in found:
            duplicated.add(seen.item_id)
        if seen.item_id in expected:
            found[seen.item_id] = seen
    # ID dobel berarti gambarnya tertukar, jadi jangan dipercaya.
    return {item_id: seen for item_id, seen in found.items() if item_id not in duplicated}


Judge = Callable[[list[SkimItem]], Awaitable[tuple[dict[int, Observation], str]]]


class SkimAgent:
    def __init__(self, store: SkimStore, judge: Judge, token: str) -> None:
        self.store = store
        self._judge = judge
        self._facts: dict[int, ImageFacts] = getattr(judge, "facts", {})
        self.mode = "bayangan"
        self._token = token
        self.active = False
        self.include_marked = False
        self.limit = 0
        self.accepted = 0
        self.judged = 0
        self.message = "belum dimulai"
        self.session_id = ""
        self.last_seen = 0.0
        self._queue: deque[SkimItem] = deque()
        self._queued_ids: set[int] = set()
        self._wake = asyncio.Event()
        self._worker: Optional[asyncio.Task] = None
        self._runner: Optional[web.AppRunner] = None

    # ---- kontrol dari Discord ----
    def start_session(self, limit: int, include_marked: bool, mode: str = "bayangan") -> None:
        self.mode = mode
        self._queue.clear()
        self._queued_ids.clear()
        self.limit = limit
        self.include_marked = include_marked
        self.accepted = self.judged = 0
        self.message = "menunggu halaman kyou.id"
        self.session_id = secrets.token_hex(4)
        self.active = True

    def stop_session(self, message: str = "dihentikan") -> None:
        self.active = False
        self._queue.clear()
        self._queued_ids.clear()
        self.message = message

    def status_text(self) -> str:
        connected = time.monotonic() - self.last_seen < 15 if self.last_seen else False
        return (
            f"**Skim:** {'🟢 aktif' if self.active else '⚪ mati'}, mode {self.mode} ({self.message})\n"
            f"**Extension:** {'terhubung' if connected else 'belum terhubung'}\n"
            f"**Sesi ini:** {self.judged}/{self.accepted} dinilai, batas {self.limit}\n"
            f"**Request Gemini hari ini:** {self.store.requests_today()}"
        )

    # ---- server lokal ----
    async def start(self) -> None:
        app = web.Application(middlewares=[self._guard], client_max_size=512 * 1024)
        app.router.add_get("/skim/status", self._handle_status)
        app.router.add_post("/skim/items", self._handle_items)
        app.router.add_post("/skim/label", self._handle_label)
        app.router.add_get("/skim/history", self._handle_history)
        app.router.add_post("/skim/suggestions", self._handle_suggestions)
        self._runner = web.AppRunner(app, access_log=None)
        await self._runner.setup()
        await web.TCPSite(self._runner, HOST, PORT).start()
        self._worker = asyncio.create_task(self._work())

    async def close(self) -> None:
        self.active = False
        if self._worker:
            self._worker.cancel()
            await asyncio.gather(self._worker, return_exceptions=True)
        if self._runner:
            await self._runner.cleanup()

    @web.middleware
    async def _guard(self, request: web.Request, handler):
        given = request.headers.get("X-Skim-Token", "")
        if request.host != f"{HOST}:{PORT}" or not hmac.compare_digest(
            given.encode(), self._token.encode()
        ):
            return web.json_response({"error": "ditolak"}, status=403)
        self.last_seen = time.monotonic()
        return await handler(request)

    def _state(self) -> dict:
        return {
            "active": self.active,
            "sessionId": self.session_id,
            "mode": self.mode,
            "includeMarked": self.include_marked,
            "accepted": self.accepted,
            "judged": self.judged,
            "limit": self.limit,
            "message": self.message,
        }

    async def _handle_status(self, request: web.Request) -> web.Response:
        return web.json_response(self._state())

    async def _handle_items(self, request: web.Request) -> web.Response:
        payload = await _read_json(request)
        raw_items = payload.get("items")
        if not isinstance(raw_items, list):
            return web.json_response({"error": "items wajib berupa daftar"}, status=400)
        if self.active:
            for raw in raw_items[:100]:
                item = parse_item(raw)
                if item is None or item.item_id in self._queued_ids:
                    continue
                if raw.get("marked") and not self.include_marked:
                    continue
                if self.accepted >= self.limit:
                    break
                if self.store.has_prediction(item):
                    continue
                self._queued_ids.add(item.item_id)
                self._queue.append(item)
                self.accepted += 1
            self._wake.set()
        return web.json_response(self._state())

    async def _handle_history(self, request: web.Request) -> web.Response:
        return web.json_response({"items": self.store.history()})

    async def _handle_suggestions(self, request: web.Request) -> web.Response:
        ids = (await _read_json(request)).get("ids")
        if not isinstance(ids, list) or not all(type(i) is int for i in ids) or len(ids) > 200:
            return web.json_response({"error": "ids tidak valid"}, status=400)
        # Di mode bayangan tebakan tidak boleh terlihat, supaya pembandingnya jujur.
        found = self.store.suggestions(ids) if ids and self.mode == "saran" else {}
        return web.json_response({"suggestions": found})

    async def _handle_label(self, request: web.Request) -> web.Response:
        payload = await _read_json(request)
        status = payload.get("status")
        reasons = payload.get("reasons")
        item_id = payload.get("itemId")
        if status not in ("checked", "revision") or type(item_id) is not int:
            return web.json_response({"error": "tanda tidak valid"}, status=400)
        clean = [str(r)[:60] for r in reasons[:10]] if isinstance(reasons, list) else []
        source = "saran" if payload.get("approved") is True else "sendiri"
        self.store.save_label(item_id, status, clean, source)
        return web.json_response(self._state())

    # ---- penilaian ----
    async def _work(self) -> None:
        while True:
            await self._wake.wait()
            wait = SUGGEST_WAIT_SECONDS if self.mode == "saran" else BATCH_WAIT_SECONDS
            deadline = time.monotonic() + wait
            while (
                self.active
                and len(self._queue) < BATCH_SIZE
                and self.accepted < self.limit
                and time.monotonic() < deadline
            ):
                await asyncio.sleep(0.2)
            self._wake.clear()
            while self.active and self._queue:
                # Sisa yang sedikit menunggu kartu berikutnya, kecuali waktunya habis.
                if (
                    len(self._queue) < BATCH_SIZE
                    and self.accepted < self.limit
                    and time.monotonic() < deadline
                ):
                    self._wake.set()
                    break
                batch = [self._queue.popleft() for _ in range(min(BATCH_SIZE, len(self._queue)))]
                try:
                    await self._judge_with_retry(batch)
                except (QuotaExhausted, ModelsBusy) as error:
                    self.stop_session(f"berhenti: {error}")
                except Exception as error:
                    print(f"[SKIM] Error: {type(error).__name__}: {error}")
                    self.stop_session(f"berhenti karena error {type(error).__name__}")
            if self.active and self.accepted >= self.limit:
                self.stop_session("selesai, batas item tercapai")

    async def _judge_with_retry(self, batch: list[SkimItem]) -> None:
        session_id = self.session_id
        for attempt in range(MAX_RETRIES + 1):
            try:
                await self._judge_batch(batch)
                return
            except ModelsBusy:
                if attempt == MAX_RETRIES:
                    raise
                self.message = f"Gemini sibuk, coba lagi ({attempt + 1}/{MAX_RETRIES})"
                await asyncio.sleep(RETRY_WAIT_SECONDS)
                if not self.active or self.session_id != session_id:
                    return

    async def _judge_batch(self, batch: list[SkimItem]) -> None:
        self.message = "menilai"
        seen, model = await self._judge(batch)
        for item in batch:
            observation = seen.get(item.item_id)
            verdict = decide(item, observation, self._facts.pop(item.item_id, ImageFacts()))
            self.store.save_prediction(item, verdict, observation, model)
        self.judged += len(batch)
        if self.active:
            self.message = "menunggu kartu berikutnya"


async def _read_json(request: web.Request) -> dict:
    try:
        payload = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def write_extension_config(extension_dir: Path) -> str:
    """Buat token sekali, simpan di folder extension agar tidak perlu diketik manual."""
    path = extension_dir / "config.local.json"
    try:
        token = json.loads(path.read_text(encoding="utf-8"))["token"]
        if isinstance(token, str) and len(token) >= 32:
            return token
    except (OSError, ValueError, KeyError, TypeError):
        pass
    token = secrets.token_urlsafe(32)
    path.write_text(json.dumps({"port": PORT, "token": token}), encoding="utf-8")
    return token


def skim_models() -> list[str]:
    raw = os.getenv("YUKINOSHITA_SKIM_MODELS", "").strip() or DEFAULT_MODELS
    return [name.strip() for name in raw.split(",") if name.strip()]


def max_requests_per_day() -> int:
    raw = os.getenv("YUKINOSHITA_SKIM_MAX_REQUESTS", "").strip()
    return int(raw) if raw.isdigit() else 150
