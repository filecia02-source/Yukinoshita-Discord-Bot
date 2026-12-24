"""Data kerja DB Image untuk obrolan: ringkasan hasil skim dan item yang cocok dengan pertanyaan.

Semua angka dihitung di sini, bukan oleh AI, supaya jawabannya sama dengan riwayat dan laporan D2D.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta
from typing import Iterable, Optional

import sqlite3

from . import dashboard
from .skim_agent import BAD_MAIN, NEEDS_PHOTO, ONLY_ONE, WRONG_NAME, SkimStore

REASONS = (BAD_MAIN, NEEDS_PHOTO, ONLY_ONE, WRONG_NAME)
# Kode alasan yang dikirim kyou.id saat item ditandai.
SITE_CODES = {"front_image": BAD_MAIN, "physical_photo": NEEDS_PHOTO, "image_count": ONLY_ONE}
REASON_WORDS = {
    BAD_MAIN: r"bad main|main image",
    NEEDS_PHOTO: r"foto fisik|fofis",
    ONLY_ONE: r"only 1|only one|cuma satu|cuma 1",
    WRONG_NAME: r"wrong item|wrong name|salah nama|nama salah",
}
CATEGORY_WORDS = {
    "manga": "Japanese Manga", "komik": "Japanese Manga", "nendo": "Nendoroid", "nendoroid": "Nendoroid",
    "acrylic": "Acrylic Stand", "akrilik": "Acrylic Stand", "gantungan": "Keychain", "misc": "Miscellaneous",
}
MONTHS = ("januari", "februari", "maret", "april", "mei", "juni", "juli", "agustus",
          "september", "oktober", "november", "desember")
DAYS_SHOWN = 7
RECENT_ITEMS = 5
MATCHED_ITEMS = 25

_QUESTION = re.compile(
    r"\b(berapa|minta|kasih|kasi|list|daftar|lihat|liat|tampilkan|rekap|mana|gimana|kpi|apa aja|apa saja|terbaru|terakhir)\b"
    r"|\bdata\s+(screening|skim|checked|revisi|revision|ragu|hari|kemarin)",
    re.IGNORECASE,
)


def is_data_question(text: str) -> bool:
    """'screening berapa item hari ini' meminta data, bukan melaporkan progres."""
    return bool(_QUESTION.search(text or ""))


def guide(commands: Iterable[tuple[str, str]]) -> str:
    listed = "\n".join(f"- /{name}: {description}" for name, description in sorted(commands))
    return f"""[PANDUAN DATA KERJA]
Data di bawah diambil langsung dari database saat pesan ini masuk, jadi pakai ini, bukan angka dari riwayat obrolan.
Pengguna ini pemilik datanya, jadi boleh dibagikan kepadanya, termasuk di server.
- Screening = item yang ditandai Revision. Skim Image = item yang ditandai Checked. Ini istilah laporan D2D.
- "Tanda" = keputusan pengguna di kyou.id. "Saran" = penilaian Yukinoshita yang belum tentu disetujui.
- Progress, target, pace, dan KPI hari ini: pakai [KPI IMAGE REVIEW], angka resmi dari team.kyou.id. Sebutkan jam datanya kalau ada tanda ⚠️.
- KPI hari lain, minggu ini, atau bulan ini: pakai [RIWAYAT KPI]. Hari yang tidak ada di situ berarti tidak tercatat, bukan nol.
- Angka KPI dan hitungan D2D boleh berbeda: KPI menghitung tanda hari ini, D2D menghitung sejak laporan terakhir. Rincian per hari dan per kategori hanya memuat tanda yang tercatat extension.
- Ragu = Yukinoshita tidak yakin dan pengguna yang memutuskan.
- Checked otomatis: kalau dinyalakan pengguna lewat `/skim otomatis:Checked`, item yang benar-benar sesuai aturan ditandai Checked tanpa persetujuan. Revision tidak pernah otomatis.
- Alasan Revision: {', '.join(REASONS)}.
- Kalau diminta data, langsung beri angka dan item yang relevan, sebutkan tanggal atau rentangnya. Tulis item sebagai [ID](<url>) nama.
- Jangan mengarang atau menebak angka, item, maupun alasan yang tidak tertulis. Kalau tidak ada di data, bilang tidak ada.
- Semua daftar item sudah urut dari yang terbaru. Untuk "terbaru", ambil dari baris paling atas dan pertahankan urutannya.
- Kalau daftar di data dipotong, sebutkan totalnya dan arahkan ke halaman riwayat (`/skim aksi:Riwayat`) untuk sisanya.
- Data hanya mencakup tanda yang tercatat selama Yukinoshita dan extension berjalan.
- Lewat obrolan kamu tidak bisa memulai skim, menandai item, mencari di internet, atau mengakses PC. Arahkan ke perintah yang sesuai.
Perintah yang tersedia:
{listed or '- (daftar perintah tidak tersedia)'}
Skim: `/skim aksi:Mulai kategori:<kategori>`, aksi lain: Riwayat, Status, Laporan, Stop. Mode: Saran, Bayangan, Belajar kategori baru."""


def _rows(store: SkimStore) -> list[dict]:
    """Semua item yang pernah dinilai atau ditandai, tanda terbaru dulu."""
    fields = (
        "p.name, p.url, p.category, p.status, p.reasons, p.note, p.image_count, p.created_at AS judged_at,"
        " l.status AS mark, l.reasons AS mark_reasons, l.source, l.created_at AS marked_at,"
        " d.item_id IS NOT NULL AS dismissed"
    )
    with closing(sqlite3.connect(store._path)) as db:
        db.row_factory = sqlite3.Row
        found = db.execute(
            f"SELECT p.item_id, {fields} FROM predictions p LEFT JOIN labels l USING (item_id)"
            " LEFT JOIN dismissed d USING (item_id)"
            f" UNION ALL SELECT l.item_id, {fields} FROM labels l LEFT JOIN predictions p USING (item_id)"
            " LEFT JOIN dismissed d USING (item_id) WHERE p.item_id IS NULL"
        ).fetchall()
    rows = [
        {
            **dict(r),
            "name": r["name"] or "(nama tidak tercatat)",
            "url": r["url"] or f"https://kyou.id/items/{r['item_id']}",
            "category": r["category"] or "Tanpa kategori",
            "reasons": json.loads(r["reasons"] or "[]"),
            "mark_reasons": [_reason_name(code) for code in json.loads(r["mark_reasons"] or "[]")],
            "when": r["marked_at"] or r["judged_at"],
        }
        for r in found
    ]
    return sorted(rows, key=lambda r: r["when"], reverse=True)


def _reason_name(code: str) -> str:
    return SITE_CODES.get(code) or (WRONG_NAME if "name" in code.lower() else code)


def _line(row: dict, note_limit: int = 100) -> str:
    parts = [f"- [{row['item_id']}](<{row['url'][:120]}>) {row['name'][:90]} | {row['category']}"]
    if row["mark"]:
        reasons = ", ".join(row["mark_reasons"])
        how = {"saran": ", lewat persetujuan saran", "otomatis": ", Checked otomatis"}.get(row["source"], "")
        parts.append(f"tanda {row['mark']}{f' ({reasons})' if reasons else ''} {row['marked_at'][:16].replace('T', ' ')}{how}")
    else:
        parts.append("saran ditolak, belum ditandai" if row["dismissed"] else "belum ditandai")
    if row["status"]:
        reasons = ", ".join(row["reasons"])
        note = f": {row['note'][:note_limit]}" if row["note"] else ""
        parts.append(f"saran {row['status']}{f' ({reasons})' if reasons else ''}{note}")
    return " | ".join(parts)


def _counts(rows: list[dict]) -> str:
    count = Counter(r["mark"] for r in rows)
    return f"{count['revision']} Revision, {count['checked']} Checked"


def _asked_day(text: str, now: datetime) -> Optional[str]:
    if re.search(r"\bkemarin\b|\bkemaren\b", text):
        return (now - timedelta(days=1)).date().isoformat()
    if re.search(r"\bhari ini\b|\btadi\b|\bsekarang\b", text):
        return now.date().isoformat()
    if found := re.search(r"\b(20\d\d)-(\d\d)-(\d\d)\b", text):
        return found.group(0)
    month = day = 0
    if found := re.search(r"\b(\d{1,2})/(\d{1,2})\b", text):
        day, month = int(found.group(1)), int(found.group(2))
    elif found := re.search(r"\b(\d{1,2})\s+([a-z]{3,9})\b", text):
        matches = [i for i, name in enumerate(MONTHS, 1) if name.startswith(found.group(2)[:3])]
        if matches and MONTHS[matches[0] - 1].startswith(found.group(2)):
            day, month = int(found.group(1)), matches[0]
    try:
        asked = now.date().replace(month=month, day=day)
    except ValueError:
        return None
    # "30/12" yang disebut di bulan Januari berarti tahun lalu.
    return (asked if asked <= now.date() else asked.replace(year=asked.year - 1)).isoformat()


def _matching(rows: list[dict], prompt: str, now: datetime) -> str:
    """Item yang disebut di pertanyaan, atau yang cocok dengan hari, kategori, status, dan alasannya."""
    text = prompt.lower()
    ids = {int(found) for found in re.findall(r"(?<!\d)\d{4,7}(?!\d)", re.sub(r"\b20\d\d-\d\d-\d\d\b", " ", text))}
    by_id = [r for r in rows if r["item_id"] in ids]
    if by_id:
        return "[ITEM YANG DITANYAKAN]\n" + "\n".join(_line(r, 600) for r in by_id[:MATCHED_ITEMS])

    day = _asked_day(text, now)
    names = {r["category"].lower(): r["category"] for r in rows}
    categories = {full for name, full in names.items() if name in text}
    categories |= {full for word, full in CATEGORY_WORDS.items() if re.search(rf"\b{word}\b", text)}
    if not categories and re.search(r"\bfigur(e|in)?\b", text):
        categories = {full for name, full in names.items() if "figure" in name}
    status = (
        "ragu" if re.search(r"\bragu\b", text)
        else "revision" if re.search(r"\b(screening|revision|revisi)\b", text)
        else "checked" if re.search(r"\b(checked|skim image)\b", text)
        else ""
    )
    reasons = {code for code, words in REASON_WORDS.items() if re.search(words, text)}

    if day or categories or status or reasons:
        chosen = [
            r for r in rows
            if (not day or r["when"][:10] == day)
            and (not categories or r["category"] in categories)
            and (not status or (r["status"] == "ragu" if status == "ragu" else r["mark"] == status))
            and (not reasons or reasons & set(r["mark_reasons"] if r["mark"] else r["reasons"]))
        ]
        label = ", ".join(filter(None, (
            day, "/".join(sorted(categories)), f"{'saran' if status == 'ragu' else 'tanda'} {status}" if status else "",
            "/".join(sorted(reasons)),
        )))
        if not chosen:
            return f"[COCOK DENGAN PERTANYAAN: {label}]\nTidak ada item."
        per_category = ", ".join(f"{c} {n}" for c, n in Counter(r["category"] for r in chosen).most_common())
        why = Counter(c for r in chosen for c in r["mark_reasons"])
        shown = f", {MATCHED_ITEMS} terbaru ditampilkan" if len(chosen) > MATCHED_ITEMS else ""
        return "\n".join([
            f"[COCOK DENGAN PERTANYAAN: {label}]",
            f"Total {len(chosen)} item{shown}."
            + ("" if status in ("revision", "checked") else f" Tandanya: {_counts(chosen)}, belum ditandai {sum(not r['mark'] for r in chosen)}."),
            f"Per kategori: {per_category}.",
            "Daftar ini hanya item yang lolos saringan di judul, bukan semua item hari atau kategori itu.",
            *([f"Alasan: {', '.join(f'{name} {n}' for name, n in why.most_common())} (satu item bisa lebih dari satu)."] if why else []),
            *(_line(r) for r in chosen[:MATCHED_ITEMS]),
        ])

    words = set(re.findall(r"[a-z0-9]{3,}", text))
    scored = [(len(words & set(re.findall(r"[a-z0-9]{3,}", r["name"].lower()))), r) for r in rows]
    best = max((score for score, _ in scored), default=0)
    named = [r for score, r in scored if score == best] if best else []
    # Kata yang ada di banyak nama item bukan petunjuk item tertentu.
    if named and len(named) <= 8:
        return "[MUNGKIN ITEM INI YANG DIMAKSUD, abaikan kalau tidak nyambung]\n" + "\n".join(_line(r) for r in named)
    return ""


def build(store: SkimStore, prompt: str, now: datetime) -> str:
    rows = _rows(store)
    kpi = f"[KPI IMAGE REVIEW]\n{dashboard.summary(store, now).replace('**', '')}\n\n"
    kpi += f"[RIWAYAT KPI]\n{dashboard.history(store, now).replace('**', '')}\n\n"
    if waiting_arrival := dashboard.arrival(store, now, items=60):
        kpi += f"[ARRIVAL]\n{waiting_arrival.replace('**', '')}\n\n"
    if not rows:
        return kpi + "[DATA SKIM]\nBelum ada item yang dinilai atau ditandai."
    marked = [r for r in rows if r["mark"]]
    waiting = [r for r in rows if not r["mark"] and not r["dismissed"]]
    since, _ = store.d2d_window()
    window = store.d2d_counts()
    lines = [
        f"[DATA SKIM, diambil {now:%Y-%m-%d %H:%M} WIB]",
        f"Sejak laporan D2D terakhir ({since[:16].replace('T', ' ')}): Screening {window['revision']}, Skim Image {window['checked']}, Audit DB (revisi selesai) {store.d2d_revised()}."
        + (f" Termasuk {window['missed']} tanda hari ini dari Image Review yang tidak tercatat extension." if window["missed"] else ""),
        f"Total tersimpan: {len(marked)} item ditandai ({_counts(marked)}).",
        "Belum ditandai: {revision} saran Revision, {checked} saran Checked, {ragu} ragu.".format(
            **{s: sum(r["status"] == s for r in waiting) for s in ("revision", "checked", "ragu")}
        ),
        "",
        f"Tanda per hari ({DAYS_SHOWN} hari kerja terakhir yang ada datanya):",
    ]
    if marked and marked[0]["marked_at"][:10] != now.date().isoformat():
        lines.insert(2, "Hari ini belum ada item yang ditandai.")
    for day in sorted({r["marked_at"][:10] for r in marked}, reverse=True)[:DAYS_SHOWN]:
        group = [r for r in marked if r["marked_at"][:10] == day]
        lines.append(f"- {day}: {_counts(group)}")
        for category in sorted({r["category"] for r in group}):
            lines.append(f"  - {category}: {_counts([r for r in group if r['category'] == category])}")

    # Saran yang disetujui pasti cocok, jadi hanya tanda manual yang menguji akurasi.
    tested = [r for r in marked if r["source"] == "sendiri" and r["status"]]
    if tested:
        lines += ["", "Kecocokan saran dengan tanda manual (semua versi aturan):"]
        for category in sorted({r["category"] for r in tested}):
            group = [r for r in tested if r["category"] == category]
            sure = [r for r in group if r["status"] != "ragu"]
            lines.append(
                f"- {category}: {sum(r['status'] == r['mark'] for r in sure)} dari {len(sure)} cocok, {len(group) - len(sure)} ragu"
            )
    if marked:
        lines += ["", f"{min(RECENT_ITEMS, len(marked))} item terakhir ditandai:", *(_line(r) for r in marked[:RECENT_ITEMS])]
    if waiting:
        lines += ["", f"Belum ditandai, {min(RECENT_ITEMS, len(waiting))} terbaru:", *(_line(r) for r in waiting[:RECENT_ITEMS])]
    found = _matching(rows, prompt, now)
    return kpi + "\n".join(lines) + (f"\n\n{found}" if found else "")
