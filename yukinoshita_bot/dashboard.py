"""Angka KPI dari halaman Image Review di team.kyou.id.

Extension mengirim teks halaman yang sedang dibuka pemilik bot. Di sini teks itu diurai menjadi angka;
nama item di halaman tidak disimpan. Tidak ada permintaan ke team.kyou.id dari bot.
"""

from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from typing import Optional

META_KEY = "dashboard_kpi"
PAGE_URL = "https://team.kyou.id/mulmed/image-review"
STALE_AFTER = timedelta(minutes=5)

_NUM = r"(\d[\d.,]*)"
_DURATION = r"(\d+ ?j(?: ?\d+ ?m)?|\d+ ?m)"
_PATTERNS = {
    "mode": rf"(\w+) Mode {_DURATION} efektif",
    "today": rf"Hari ini · ([\w ]+?) {_NUM} ?% dari target",
    "marked": rf"Barang ditandai {_NUM} · target ±? ?{_NUM}",
    "left": rf"Sisa waktu sampai (\d\d[:.]\d\d) {_DURATION}",
    "cut": rf"Dipotong Arrival \+ Pause {_DURATION}",
    "pace": rf"Pace {_NUM} barang ?/ ?jam efektif",
    "needed": rf"Butuh buat kejar target ±? ?{_NUM} barang",
    "projection": rf"Proyeksi akhir hari ±? ?{_NUM} ?%(?: ([^\d%]{{2,40}}?) Jam efektif)?",
    "share": rf"Porsi revision {_NUM} ?% {_NUM} dari {_NUM}",
    "split": rf"Checked {_NUM}\W{{0,6}}Revision {_NUM}",
    "arrival": rf"absen {_NUM} batch · {_NUM} barang belum dipilah",
}


def _int(text: str) -> int:
    return int(re.sub(r"\D", "", text))


def parse(text: str) -> Optional[dict]:
    """None kalau angka utamanya tidak ada, misalnya halaman masih memuat atau tampilannya berubah."""
    flat = " ".join(text.replace("•", "·").split())
    found = {}
    for key, pattern in _PATTERNS.items():
        if match := re.search(pattern, flat, re.IGNORECASE):
            found[key] = [group or "" for group in match.groups()]
    if "today" not in found or "marked" not in found:
        return None
    data: dict = {
        "work": found["today"][0].strip().title(),
        "percent": found["today"][1],
        "marked": _int(found["marked"][0]),
        "target": _int(found["marked"][1]),
    }
    if "mode" in found:
        data["mode"], data["effective"] = found["mode"]
    if "left" in found:
        data["until"], data["left"] = found["left"]
    if "cut" in found:
        data["cut"] = found["cut"][0]
    if "pace" in found:
        data["pace"] = found["pace"][0]
    if "needed" in found:
        data["needed"] = found["needed"][0]
    if "projection" in found:
        data["projection"], data["verdict"] = found["projection"]
    if "share" in found:
        data["revision_percent"] = found["share"][0]
    if "split" in found:
        data["checked"], data["revision"] = map(_int, found["split"])
    if "arrival" in found:
        data["arrival_batches"], data["arrival_items"] = map(_int, found["arrival"])
    return data


def save(store, text: str, age_seconds: float, now: datetime) -> bool:
    data = parse(text)
    if data is None:
        return False
    data["at"] = (now - timedelta(seconds=max(0.0, age_seconds))).isoformat(timespec="seconds")
    store.set_meta(META_KEY, json.dumps(data, ensure_ascii=False))
    return True


def summary(store, now: datetime) -> str:
    """Teks siap tampil, dipakai `/progress` dan obrolan."""
    raw = store.get_meta(META_KEY)
    if not raw:
        return f"Belum ada data KPI. Buka <{PAGE_URL}> di Chrome yang memakai extension Yukinoshita."
    d = json.loads(raw)
    at = datetime.fromisoformat(d["at"])
    today = at.date() == now.date()
    missing = d["target"] - d["marked"]
    lines = [
        f"**📈 Progress {d['work']}: {d['percent']}% dari target**",
        f"Ditandai: **{d['marked']}** dari target ±{d['target']} "
        + (f"(kurang {missing})" if missing > 0 else "(target tercapai)"),
    ]
    if "checked" in d:
        share = f", porsi Revision {d['revision_percent']}%" if "revision_percent" in d else ""
        lines.append(f"Checked {d['checked']}, Revision {d['revision']}{share}")
    if "pace" in d:
        needed = f", butuh ±{d['needed']} barang/jam untuk kejar target" if "needed" in d else ""
        lines.append(f"Pace: {d['pace']} barang/jam efektif{needed}")
    if "projection" in d:
        lines.append(f"Proyeksi akhir hari: ±{d['projection']}%" + (f" ({d['verdict']})" if d["verdict"] else ""))
    if "left" in d:
        cut = f", terpotong Arrival + Pause {d['cut']}" if "cut" in d else ""
        lines.append(f"Sisa waktu sampai {d['until']}: {d['left']}{cut}")
    if "mode" in d:
        lines.append(f"Mode: {d['mode']}, {d['effective']} efektif")
    if "arrival_items" in d:
        lines.append(f"Arrival: {d['arrival_batches']} batch, {d['arrival_items']} barang belum dipilah")
    if not today:
        lines.append(f"⚠️ Ini data {at:%d/%m %H:%M}, bukan hari ini. Buka <{PAGE_URL}> untuk memperbarui.")
    elif now - at > STALE_AFTER:
        lines.append(f"⚠️ Data terakhir jam {at:%H:%M}. Buka <{PAGE_URL}> untuk memperbarui.")
    else:
        lines.append(f"Dibaca dari Image Review jam {at:%H:%M}.")
    return "\n".join(lines)
