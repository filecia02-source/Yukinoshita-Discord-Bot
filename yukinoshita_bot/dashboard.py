"""Angka KPI dari halaman Image Review di team.kyou.id.

Extension mengirim teks halaman yang sedang dibuka pemilik bot. Di sini teks itu diurai menjadi angka;
yang disimpan hanya angka KPI dan daftar barang Arrival yang belum dipilah. Tidak ada permintaan ke
team.kyou.id dari bot.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from datetime import datetime, timedelta
from typing import Optional

META_KEY = "dashboard_kpi"
ARRIVAL_KEY = "dashboard_arrival"
PAGE_URL = "https://team.kyou.id/mulmed/image-review"
STALE_AFTER = timedelta(minutes=5)
HISTORY_DAYS = 31
REMINDERS_KEY = "kpi_pengingat"  # "mati" kalau dimatikan
PACE_SENT_KEY = "kpi_pace_terkirim"
ARRIVAL_SENT_KEY = "kpi_arrival_terkirim"
PACE_REPEAT = timedelta(hours=2)
# Halaman berhenti memperbarui diri saat tabnya tidak terlihat, jadi angka yang agak lama masih dipakai.
REMIND_MAX_AGE = timedelta(minutes=30)
REMIND_FROM_HOUR, WORK_END_HOUR = 10, 19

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
    "revised": rf"{_NUM} revisi kelar\s*·\s*target ±? ?{_NUM}",
    "revised_percent": rf"Revisi kelar {_NUM} ?% dari target",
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
    if "today" in found and "marked" in found:
        data: dict = {
            "work": found["today"][0].strip().title(),
            "percent": found["today"][1],
            "marked": _int(found["marked"][0]),
            "target": _int(found["marked"][1]),
        }
    elif "revised" in found:
        # Revision Mode: tidak ada Barang ditandai, yang dihitung revisi kelar.
        revised, target = map(_int, found["revised"])
        percent = found["revised_percent"][0] if "revised_percent" in found else str(round(100 * revised / target) if target else 0)
        data = {"work": "Revisi", "percent": percent, "marked": revised, "target": target}
    else:
        return None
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
    if "revised" in found:
        # Kartu Revisi kelar: angka resmi Audit DB di laporan D2D.
        data["revised"], data["revised_target"] = map(_int, found["revised"])
    return data


_BATCH = re.compile(
    r"^(?P<name>.+?) · (?P<origin>\w{1,12}) · diabsen (?P<day>[^·]+?) · \d+ barang$", re.IGNORECASE
)
_ITEM_ID = re.compile(r"^#(\d+) · \d+ gambar", re.IGNORECASE)


def parse_arrival(text: str) -> Optional[dict]:
    """Halaman Arrival Mode: barang yang belum dipilah saja. Yang tinggal menunggu difoto dilewati."""
    joined = re.sub(r"\s*[·•]\s*", " · ", text)
    total = re.search(rf"Belum dipilah: ?{_NUM} · Perlu fofis belum difoto", " ".join(joined.split()), re.IGNORECASE)
    if not total:
        return None
    items: list[dict] = []
    batch = previous = ""
    for line in filter(None, (" ".join(raw.split()) for raw in joined.splitlines())):
        if found := _BATCH.match(line):
            batch = f"{found['name']} ({found['origin']}), diabsen {found['day']}"
        elif batch and (found := _ITEM_ID.match(line)):
            items.append({"id": int(found[1]), "name": previous[:300], "batch": batch, "sorted": False})
        if items and "belum difoto" in line.lower():
            items[-1]["sorted"] = True
        previous = line
    waiting = [{k: i[k] for k in ("id", "name", "batch")} for i in items if not i["sorted"]]
    return {"unsorted": _int(total[1]), "items": waiting}


def save(store, text: str, age_seconds: float, now: datetime) -> bool:
    at = (now - timedelta(seconds=max(0.0, age_seconds))).isoformat(timespec="seconds")
    arrival = parse_arrival(text)
    if arrival is not None:
        store.set_meta(ARRIVAL_KEY, json.dumps({**arrival, "at": at}, ensure_ascii=False))
    data = parse(text)
    if data is None:
        return arrival is not None
    data["at"] = at
    saved = json.dumps(data, ensure_ascii=False)
    store.set_meta(META_KEY, saved)
    store.save_kpi_day(data["at"][:10], data["work"], saved)
    return True


def reminders_on(store) -> bool:
    return store.get_meta(REMINDERS_KEY) != "mati"


def arrival(store, now: datetime, items: int = 0) -> str:
    """Barang Arrival yang belum dipilah. `items` = jumlah barang yang ikut didaftar."""
    raw = store.get_meta(ARRIVAL_KEY)
    if not raw:
        return ""
    d = json.loads(raw)
    at = datetime.fromisoformat(d["at"])
    lines = [f"**📦 Arrival: {d['unsorted']} barang belum dipilah**"]
    lines += [f"- {name}: {count} barang" for name, count in Counter(i["batch"] for i in d["items"]).most_common(10)]
    if items and d["items"]:
        lines.append(f"{min(items, len(d['items']))} dari {len(d['items'])} barang yang terbaca:")
        lines += [f"- {i['id']} {i['name']}, batch {i['batch']}" for i in d["items"][:items]]
    when = f"{at:%H:%M}" if at.date() == now.date() else f"{at:%d/%m %H:%M}"
    lines.append(f"Dibaca dari Arrival Mode jam {when}. Buka Arrival Mode lagi untuk memperbarui.")
    return "\n".join(lines)


def due_reminder(store, now: datetime) -> tuple[str, dict[str, str]]:
    """Teks pengingat (kosong kalau tidak ada) dan penanda yang disimpan setelah pesannya terkirim."""
    raw = store.get_meta(META_KEY)
    if not raw or not reminders_on(store) or not REMIND_FROM_HOUR <= now.hour < WORK_END_HOUR:
        return "", {}
    d = json.loads(raw)
    at = datetime.fromisoformat(d["at"])
    if now - at > REMIND_MAX_AGE:
        return "", {}
    lines, marks = [], {}
    behind = "pace" in d and "needed" in d and d["marked"] < d["target"] and _number(d["pace"]) < _number(d["needed"])
    sent = store.get_meta(PACE_SENT_KEY)
    if behind and (not sent or now - datetime.fromisoformat(sent) >= PACE_REPEAT):
        left = f", sisa waktu {d['left']}" if "left" in d else ""
        lines.append(
            f"⏱️ Pace {d['work']} {d['pace']} barang/jam, butuh ±{d['needed']} untuk kejar target. "
            f"Baru {d['marked']} dari ±{d['target']}{left}."
        )
        marks[PACE_SENT_KEY] = now.isoformat(timespec="seconds")
    # Sekali sehari, lalu lagi hanya kalau barangnya bertambah.
    waiting = d.get("arrival_items", 0)
    day, _, count = store.get_meta(ARRIVAL_SENT_KEY).partition("|")
    if waiting > (int(count) if day == now.date().isoformat() else 0):
        lines.append(f"📦 Arrival: {d['arrival_batches']} batch, {waiting} barang belum dipilah.")
        marks[ARRIVAL_SENT_KEY] = f"{now.date().isoformat()}|{waiting}"
    if lines:
        lines.append(f"-# Data Image Review jam {at:%H:%M}.")
    return "\n".join(lines), marks


def _number(text: str) -> float:
    """Angka gaya Indonesia: titik untuk ribuan, koma untuk desimal."""
    return float(text.strip(".,").replace(".", "").replace(",", "."))


def history(store, now: datetime) -> str:
    """Capaian per hari. Hari yang belum selesai tidak dihitung gagal."""
    today = now.date()
    rows = store.kpi_days((today - timedelta(days=HISTORY_DAYS)).isoformat())
    if not rows:
        return "Belum ada riwayat KPI."
    done = [r for r in rows if r["marked"] >= r["target"] or r["day"] < today.isoformat() or now.hour >= WORK_END_HOUR]
    monday = (today - timedelta(days=today.weekday())).isoformat()
    lines = ["**📅 Riwayat KPI**"]
    for label, since in (("Minggu ini", monday), ("Bulan ini", today.replace(day=1).isoformat())):
        for work in sorted({r["work"] for r in rows}):
            group = [r for r in done if r["day"] >= since and r["work"] == work]
            if group:
                hit = sum(r["marked"] >= r["target"] for r in group)
                lines.append(f"{label}, {work}: target tercapai {hit} dari {len(group)} hari yang tercatat")
    for r in rows:
        state = "✅ tercapai" if r["marked"] >= r["target"] else "❌ belum tercapai" if r in done else "⏳ masih berjalan"
        lines.append(
            f"- {r['day']} {r['work']}: {r['percent']}%, {r['marked']} dari ±{r['target']}, {state} (data jam {r['at'][11:16]})"
        )
    lines.append("Hanya hari saat tab Image Review dibuka yang tercatat, memakai angka terakhir yang terbaca.")
    return "\n".join(lines)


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
