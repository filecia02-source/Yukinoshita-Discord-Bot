"""Cek typo judul seri di nama item. AI menunjuk dugaannya, kode yang memutuskan."""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from typing import Iterable, Optional

CHUNK = 40  # nama per permintaan
KNOWN_MIN_ITEMS = 3  # judul dianggap ejaan baku kalau dipakai sebanyak ini
KNOWN_MIN_LENGTH = 7


@dataclass(frozen=True)
class NameIssue:
    written: str
    right: str
    sure: bool

    @property
    def note(self) -> str:
        return f'typo judul seri: "{self.written}" {"harusnya" if self.sure else "mungkin harusnya"} "{self.right}"'


def _plain(text: str) -> str:
    """Huruf dan angka saja: beda kapital, spasi, tanda baca, dan aksen bukan typo."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in decomposed if c.isalnum())


def _romanized(text: str) -> str:
    """Samakan ejaan Latin Jepang yang sama-sama benar, misalnya Bungo dan Bungou."""
    plain = _plain(text)
    for a, b in (("ou", "o"), ("oo", "o"), ("uu", "u"), ("wo", "o"), ("mb", "nb"), ("mp", "np")):
        plain = plain.replace(a, b)
    return plain


def distance(a: str, b: str) -> int:
    """Jumlah salah ketik: huruf kurang, lebih, salah, atau dua huruf bersebelahan tertukar."""
    before: list[int] = []
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        now = [i]
        for j, y in enumerate(b, 1):
            cost = min(row[j] + 1, now[j - 1] + 1, row[j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                cost = min(cost, before[j - 2] + 1)
            now.append(cost)
        before, row = row, now
    return row[-1]


def series_of(name: str) -> str:
    """Bagian setelah " - " terakhir, tanpa ukuran atau keterangan dalam kurung."""
    if " - " not in name:
        return ""
    return re.sub(r"\s*\([^)]*\)", "", name.rsplit(" - ", 1)[1]).strip()


def known_series(names: Iterable[str]) -> dict[str, str]:
    """Judul yang sudah sering dipakai -> ejaan yang paling umum."""
    spellings: dict[str, Counter] = {}
    for name in names:
        series = series_of(name)
        if len(_plain(series)) >= KNOWN_MIN_LENGTH:
            spellings.setdefault(_plain(series), Counter())[series] += 1
    return {key: c.most_common(1)[0][0] for key, c in spellings.items() if c.total() >= KNOWN_MIN_ITEMS}


def near_known(name: str, known: dict[str, str]) -> Optional[NameIssue]:
    """Judul yang beda tepat satu salah ketik dari judul yang sering dipakai."""
    series = series_of(name)
    plain = _plain(series)
    if len(plain) < KNOWN_MIN_LENGTH - 1 or plain in known:
        return None
    for key, right in known.items():
        # Angka yang berbeda itu musim atau nomor seri, bukan typo.
        if re.sub(r"\D", "", key) != re.sub(r"\D", "", plain) or _romanized(series) == _romanized(right):
            continue
        if abs(len(key) - len(plain)) <= 1 and distance(plain, key) == 1:
            return NameIssue(series, right, True)
    return None


def check_claim(name: str, written: str, right: str, names: Iterable[str]) -> Optional[NameIssue]:
    """Dugaan AI diterima hanya kalau judulnya memang ada di nama dan bedanya sekecil salah ketik."""
    written, right = written.strip(), right.strip()
    wrong, fixed = _plain(written), _plain(right)
    if not wrong or not fixed or written.lower() not in name.lower() or fixed in _plain(name):
        return None
    if _romanized(written) == _romanized(right):
        return None
    gap = distance(wrong, fixed)
    if gap > 3 or gap * 4 > len(fixed):
        return None
    supported = any(fixed in _plain(other) for other in names if other != name)
    return NameIssue(written[:80], right[:80], gap == 1 or gap == 2 and supported)


def parse_claims(text: str, items: dict[int, str], names: list[str]) -> dict[int, NameIssue]:
    try:
        raw = json.loads(text[text.find("[") : text.rfind("]") + 1])
    except json.JSONDecodeError:
        return {}
    found: dict[int, NameIssue] = {}
    for claim in raw if isinstance(raw, list) else []:
        if not isinstance(claim, dict):
            continue
        item_id, written, right = claim.get("item_id"), claim.get("tertulis"), claim.get("benar")
        if type(item_id) is int and item_id in items and isinstance(written, str) and isinstance(right, str):
            if issue := check_claim(items[item_id], written, right, names):
                found[item_id] = issue
    return found
