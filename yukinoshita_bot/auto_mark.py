"""Checked otomatis: catatan item yang boleh ditandai tanpa persetujuan.

Hanya Checked. Revision dan ragu selalu menunggu pemilik akun. Satu item berpindah keadaan:
"uji" (uji kering, tidak ditandai) atau "antre" -> "ditandai" / "gagal" / "batal".
"""

from __future__ import annotations

import random
from collections import Counter
from typing import Optional

CATEGORIES = ("Keychain", "Badge", "Acrylic Stand", "Miscellaneous", "Prize Figure", "Scale Figure")
# Pilihan `kategori` yang menjalankan beberapa kategori berurutan.
GROUPS = {
    "4 merch berurutan": CATEGORIES[:4],
    "Prize + Scale Figure berurutan": CATEGORIES[4:],
    "Semua 6 kategori berurutan": CATEGORIES,
}
DAILY_LIMIT = 600
# Uji kering dianggap lulus kalau sebanyak ini berturut-turut cocok dengan tanda pemilik.
PROOF_ITEMS = 25
# Dan sebanyak ini item yang ditandai Revision, berturut-turut, tidak ada yang disarankan Checked.
REVISION_ITEMS = 10
SAMPLE_ITEMS = 10
MAX_FAILURES = 3

TABLES = """
CREATE TABLE IF NOT EXISTS auto_marks (
    item_id INTEGER PRIMARY KEY, category TEXT NOT NULL, session TEXT NOT NULL, state TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '', at TEXT NOT NULL, reviewed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS site_marks (
    item_id INTEGER PRIMARY KEY, status TEXT NOT NULL, at TEXT NOT NULL
);
"""

# Tanda pemilik yang paling baru: di kyou.id bisa sudah berubah setelah dicatat (misalnya fotonya sudah diganti).
OWNER_MARK = (
    "CASE WHEN s.at > l.created_at THEN s.status ELSE"
    " COALESCE(l.status, CASE WHEN d.item_id IS NOT NULL THEN 'ditolak' END, s.status) END"
)
OWNER_JOINS = (
    "LEFT JOIN labels l USING (item_id) LEFT JOIN dismissed d USING (item_id) LEFT JOIN site_marks s USING (item_id)"
)


class AutoMarks:
    def __init__(self, store, now, version: int) -> None:
        self._store = store
        self._now = now
        self._version = version

    def set_site_mark(self, item_id: int, status: str) -> None:
        """Tanda yang sudah ada di kyou.id waktu kartunya dibaca (kosong = belum ditandai)."""
        with self._store._connect() as db:
            if status in ("checked", "revision"):
                db.execute("INSERT OR REPLACE INTO site_marks VALUES (?,?,?)", (item_id, status, self._now()))
            else:
                db.execute("DELETE FROM site_marks WHERE item_id=?", (item_id,))

    def add(self, item, session: str, live: bool) -> bool:
        """Item yang lolos semua syarat. Kalau tidak ditambahkan, item menunggu persetujuan seperti biasa."""
        if live and self.used_today() >= DAILY_LIMIT:
            return False
        with self._store._connect() as db:
            if live and db.execute(
                "SELECT 1 FROM site_marks WHERE item_id=:i UNION SELECT 1 FROM labels WHERE item_id=:i"
                " UNION SELECT 1 FROM dismissed WHERE item_id=:i", {"i": item.item_id}
            ).fetchone():
                return False
            done = db.execute(
                "INSERT INTO auto_marks (item_id, category, session, state, at) VALUES (?,?,?,?,?)"
                " ON CONFLICT (item_id) DO UPDATE SET category=excluded.category, session=excluded.session,"
                " state=excluded.state, note='', at=excluded.at, reviewed=0 WHERE auto_marks.state != 'ditandai'",
                (item.item_id, item.category, session, "antre" if live else "uji", self._now()),
            )
            return done.rowcount > 0

    def used_today(self) -> int:
        with self._store._connect() as db:
            return db.execute(
                "SELECT COUNT(*) FROM auto_marks WHERE state IN ('antre','ditandai') AND at >= ?", (self._now()[:10],)
            ).fetchone()[0]

    def next(self) -> Optional[dict]:
        """Satu item berikutnya untuk tab pekerja. Satu per satu, supaya Stop langsung terasa."""
        with self._store._connect() as db:
            row = db.execute(
                "SELECT p.item_id AS itemId, p.name, p.image_url AS imageUrl, p.image_count AS imageCount"
                " FROM auto_marks a JOIN predictions p USING (item_id)"
                " WHERE a.state='antre' AND p.status='checked'"
                " AND a.item_id NOT IN (SELECT item_id FROM labels) AND a.item_id NOT IN (SELECT item_id FROM dismissed)"
                " ORDER BY a.at, a.item_id LIMIT 1"
            ).fetchone()
        return dict(row) if row else None

    def state(self, item_id: int) -> str:
        with self._store._connect() as db:
            row = db.execute("SELECT state FROM auto_marks WHERE item_id=?", (item_id,)).fetchone()
        return row["state"] if row else ""

    def set_state(self, item_id: int, state: str, note: str = "") -> None:
        with self._store._connect() as db:
            db.execute("UPDATE auto_marks SET state=?, note=? WHERE item_id=?", (state, note[:200], item_id))

    def cancel(self, note: str) -> int:
        """Batalkan yang belum sempat ditandai. Itemnya kembali ke daftar persetujuan."""
        with self._store._connect() as db:
            return db.execute("UPDATE auto_marks SET state='batal', note=? WHERE state='antre'", (note,)).rowcount

    def review(self, item_ids: list[int], good: bool) -> None:
        with self._store._connect() as db:
            db.executemany(
                "UPDATE auto_marks SET reviewed=? WHERE item_id=? AND state='ditandai'",
                [(1 if good else -1, i) for i in item_ids],
            )

    def proof(self, category: str) -> tuple[int, int]:
        """(berapa yang terakhir cocok berturut-turut, berapa yang sudah bisa dibandingkan) di uji kering."""
        with self._store._connect() as db:
            rows = db.execute(
                f"SELECT {OWNER_MARK} AS mark FROM auto_marks a JOIN predictions p USING (item_id) {OWNER_JOINS}"
                " WHERE a.state='uji' AND a.category=? AND p.version=? AND p.status='checked' AND mark IS NOT NULL"
                # Di detik yang sama, yang salah dihitung lebih dulu supaya buktinya tidak terlihat lebih bagus.
                " ORDER BY a.at DESC, mark='checked'",
                (category, self._version),
            ).fetchall()
        return next((n for n, r in enumerate(rows) if r["mark"] != "checked"), len(rows)), len(rows)

    def revision_proof(self, category: str) -> tuple[int, int]:
        """Sama, tapi untuk item yang ditandai Revision: berapa yang terakhir tidak disarankan Checked.

        Tanpa ini, uji kering yang semua pembandingnya Checked selalu lulus. Hanya saran dari mesin yang
        terakhir dipakai di kategori itu yang dihitung.
        """
        with self._store._connect() as db:
            rows = db.execute(
                # Checked yang wajib disetujui dulu tidak pernah ditandai otomatis, jadi bukan kesalahan.
                "SELECT CASE WHEN p.item_id IN (SELECT item_id FROM manual_checks) THEN 'manual' ELSE p.status END AS status,"
                f" {OWNER_MARK} AS mark FROM predictions p {OWNER_JOINS}"
                " WHERE p.category=:c AND mark='revision' AND p.model="
                "(SELECT model FROM predictions WHERE category=:c ORDER BY created_at DESC LIMIT 1)"
                " ORDER BY MAX(COALESCE(l.created_at, ''), COALESCE(s.at, '')) DESC, p.status!='checked'",
                {"c": category},
            ).fetchall()
        return next((n for n, r in enumerate(rows) if r["status"] == "checked"), len(rows)), len(rows)

    def missing(self, category: str) -> str:
        """Bukti yang masih kurang sebelum kategori ini boleh ditandai otomatis. Kosong = lulus."""
        streak, compared = self.proof(category)
        caught, revisions = self.revision_proof(category)
        parts = []
        if streak < PROOF_ITEMS:
            parts.append(f"baru {streak} terakhir cocok dari {compared} yang bisa dibandingkan, butuh {PROOF_ITEMS} berturut-turut")
        if caught < REVISION_ITEMS:
            parts.append(
                f"baru {caught} item Revision terakhir yang tidak disarankan Checked dari {revisions}, "
                f"butuh {REVISION_ITEMS} berturut-turut"
            )
        return "; ".join(parts)

    def sample(self) -> set[int]:
        """Contoh acak dari sesi terakhir yang sudah selesai ditandai, untuk dicek lebih dulu."""
        with self._store._connect() as db:
            last = db.execute("SELECT session FROM auto_marks WHERE state='ditandai' ORDER BY at DESC LIMIT 1").fetchone()
            if not last or db.execute("SELECT 1 FROM auto_marks WHERE state='antre'").fetchone():
                return set()
            ids = [r["item_id"] for r in db.execute(
                "SELECT item_id FROM auto_marks WHERE state='ditandai' AND session=? ORDER BY item_id", (last["session"],)
            )]
        return set(random.Random(last["session"]).sample(ids, min(SAMPLE_ITEMS, len(ids))))

    def summary(self) -> str:
        """Untuk /skim aksi:Status. Kosong kalau fiturnya belum pernah dipakai."""
        with self._store._connect() as db:
            rows = db.execute("SELECT state, reviewed, category FROM auto_marks").fetchall()
        if not rows:
            return ""
        states = Counter(r["state"] for r in rows)
        waiting = sum(r["state"] == "ditandai" and not r["reviewed"] for r in rows)
        text = (
            f"\n**Checked otomatis:** {states['ditandai']} ditandai ({waiting} belum kamu cek), {states['antre']} antre,"
            f" hari ini {self.used_today()} dari {DAILY_LIMIT}"
        )
        for category in sorted({r["category"] for r in rows if r["state"] == "uji"}):
            problem = self.missing(category)
            text += f"\n- Uji kering {category}: {f'belum lulus, {problem}' if problem else 'lulus'}"
        return text
