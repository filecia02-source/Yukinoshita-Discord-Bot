"""Skim kyou.id: mode bayangan dan mode saran.

Extension Chrome mengirim kartu produk ke server lokal ini. Haiku atau Gemini mengamati gambar
utamanya, kode di sini memutuskan Checked / Revision / ragu, lalu tebakan itu
dibandingkan dengan tanda dari pemilik akun. Bot tidak pernah menandai sendiri: di mode
saran, extension baru menandai setelah pemilik akun menekan tombol setuju.
"""

from __future__ import annotations

import asyncio
import base64
import colorsys
import csv
import hmac
import io
import itertools
import json
import os
import re
import secrets
import sqlite3
import time
from collections import deque
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Awaitable, Callable, Iterable, Literal, Optional
from urllib.parse import urlencode, urlparse

import aiohttp
from aiohttp import web
from google.genai import types
from pydantic import BaseModel

from . import auto_mark, dashboard, figure_shop, item_names

WIB = timezone(timedelta(hours=7))
HOST = "127.0.0.1"
PORT = 48631
BATCH_SIZE = 10
# Hanya model yang lulus uji. gemini-3.1-flash-lite-preview dicoret: sering meloloskan
# panel kecil yang terpotong.
DEFAULT_MODELS = "gemini-3.5-flash-lite"
ENGINE_LABELS = {"haiku": "Claude Haiku", "gemini": "Gemini"}
# Lama Haiku berpikir sebanding dengan jumlah item per panggilan, jadi dipecah kecil dan
# dijalankan bersamaan. Tanpa berpikir memang lebih cepat, tetapi akurasinya jatuh.
HAIKU_BATCH_SIZE = 2
HAIKU_PARALLEL = 10
RETRY_WAIT_SECONDS = 60.0
MAX_RETRIES = 6
# Tunggu kartu dari beberapa halaman supaya satu request tidak berisi 1-2 item saja.
BATCH_WAIT_SECONDS = 60.0
# Di mode saran pemilik akun menunggu hasilnya, jadi lebih cepat dikirim.
SUGGEST_WAIT_SECONDS = 10.0
# Pendapat kedua untuk figure yang akan ditandai otomatis.
SECOND_WAIT_SECONDS = 15.0
SECOND_RETRIES = 3
NEXT_CATEGORY_WAIT = 900.0
# Naikkan setiap aturan berubah, supaya laporan tidak mencampur hasil aturan lama.
RULES_VERSION = 9
MAX_IMAGE_BYTES = 4 * 1024 * 1024
MIN_CONFIDENCE = 0.6
# Kategori kyou.id -> jenis aturan. Mini figure memakai pengamatan figure, merch punya aturan sendiri.
CATEGORY_KINDS = {
    "prize figure": "figure",
    "scale figure": "figure",
    "mini figure": "mini",
    "nendoroid": "mini",
    "badge": "merch",
    "plush": "merch",
    "keychain": "merch",
    "acrylic stand": "merch",
    "japanese manga": "merch",
    "miscellaneous": "merch",
}
SUPPORTED_CATEGORIES = set(CATEGORY_KINDS)
# Nama yang tampil di daftar filter kyou.id.
CATEGORY_NAMES = [
    "Prize Figure", "Scale Figure", "Mini Figure", "Nendoroid", "Keychain", "Badge",
    "Plush", "Acrylic Stand", "Japanese Manga", "Miscellaneous",
]
# Nilai category di URL bisa beda dari nama yang tampil. Isi hanya yang sudah dicek di kyou.id.
CATEGORY_URL_VALUES = {
    name: f"Merchandise - {name}"
    for name in ("Keychain", "Badge", "Plush", "Acrylic Stand", "Miscellaneous")
}
# Merch yang item PO-nya boleh dinilai. Aturannya cuma satu: gambar utama harus 1:1 (dicek kode, tanpa AI).
PO_CATEGORIES = ("plush", "keychain", "badge", "acrylic stand", "miscellaneous")
# Selisih lebar dan tinggi yang masih dianggap persegi.
SQUARE_TOLERANCE_PX = 2
# Gambar asli PO bisa PNG besar (9 MB lebih). Tidak dikirim ke AI, jadi batasnya longgar.
FULL_IMAGE_BYTES = 30 * 1024 * 1024
# Pilihan stok -> nilai ordertype di URL kyou.id ("" = semua).
STOCK_FILTERS = {"ready": "ready", "po": "PO", "semua": ""}
MERCH_RULES_FILE = "skim_rules_merch.md"
MINI_RULES_FILE = "skim_rules_mini.md"
NAME_RULES_FILE = "skim_rules_nama.md"
GALLERY_RULES_FILE = "skim_rules_galeri.md"
MERCH_GALLERY_RULES_FILE = "skim_rules_galeri_merch.md"
COLLAGE_RULES_FILE = "skim_rules_kolase.md"
# Kode alasan di jendela Revision kyou.id -> namanya.
SITE_REASONS = {
    "front_image": "Bad Main Image", "physical_photo": "Perlu Foto Fisik", "image_count": "Image only 1",
    "item_name": "Wrong Item Name",
}
# Halaman Image Review tidak menyebut kategori. Untuk item yang belum pernah di-skim, jenisnya ditebak dari nama.
# Dicek ke 1.472 item yang kategorinya diketahui: figure, merch, atau manga-nya benar di sekitar 99%.
NAME_CATEGORIES = tuple(
    (category, re.compile(pattern, re.IGNORECASE))
    for category, pattern in (
        ("Figure", r"\bpvc figure|\bfigure 1/|portrait of pirates|q posket|xstellar|vibration stars|finished model"),
        ("Acrylic Stand", r"\bacrylic (stand|figure)"),
        (
            "Japanese Manga",
            r"\bmanga\b|\bcomics\b|^(\[[^\]]*\] *)*(hakusensha|kodansha|shueisha|shogakukan|houbunsha|ichijinsha|square enix gangan)\b",
        ),
        ("Keychain", r"key ?chain|key ?ring|keyholder|lanyard|\bcharm\b|\bstrap\b|pendant"),
        ("Badge", r"\bbadges?\b|brooch|\bpins?\b"),
        ("Acrylic Stand", r"acrylic"),
        ("Nendoroid", r"^(\[[^\]]*\] *)*nendoroid (?!plus|pouch|more)"),
        ("Figure", r"\bfigure\b|figma|figuarts|figurine|statue|pop up parade|luminasta|noodle stopper|moderoid|model kit"),
        ("Plush", r"plush|nuigurumi|\bdoll\b|mascot|fuwakororin|\bnui\b"),
    )
)
QUEUE_KEY = "antrean"  # meta: { at, total, read }
MIN_QUEUE_SHARE = 0.9  # lebih sedikit dari ini berarti halamannya salah terbaca, daftar lama dipertahankan
STOCK_MAX_DAYS = 7  # lokasi yang lebih lama dari ini dibaca ulang
RACK_RETRY_HOURS = 12  # rak yang belum terbaca dicoba lagi setelah ini
SURVEY_LOG = "uji_stok.jsonl"
SURVEY_PEERS = 40  # pembanding di uji lokasi: saran foto fisik yang kamu setujui
MAX_GALLERY = 8  # gambar tambahan yang dilihat per item
GALLERY_SIZE = 640
GALLERY_MAX_AGE = 3600.0  # detik menunggu extension membuka halaman item
GALLERY_VIEWS = {"depan", "samping", "serong_belakang", "belakang", "zoom", "kolase", "lain", "ragu"}
MERCH_GALLERY_VIEWS = {"fisik_jelas", "fisik_kurang", "resmi", "ragu"}
PHOTO_FOLDER = "C:/FOFIS/DB image/Yukinoshita"  # kolase dan foto figure, satu folder per item
MAX_COLLAGE_PHOTOS = 12  # calon foto kolase yang dipilah sekali jalan
# Catatan sebelum gambar lain merch bisa dicek (23 Des). Saran dengan catatan ini dinilai ulang sekali.
OLD_OFFICIAL_NOTE = "masih gambar resmi, belum foto fisik"
LOCATION_PENDING = "lokasi barang belum dicek"
D2D_LAST_REPORT_KEY = "d2d_terakhir"

BAD_MAIN = "Bad Main Image"
ONLY_ONE = "Image only 1"
WRONG_NAME = "Wrong Item Name"
NEEDS_PHOTO = "Perlu Foto Fisik"

Panel = Literal["zoom", "depan", "samping", "belakang", "lain", "ragu"]


class Observation(BaseModel):
    """Pengamatan AI untuk satu gambar."""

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


class MerchObservation(BaseModel):
    """Pengamatan AI untuk gambar utama merch."""

    item_id: int
    foto: Literal["fisik", "resmi", "ragu"]
    latar: Literal["oranye_studio", "oranye_kain", "meja", "lain", "ragu"]
    kualitas: Literal["bagus", "jelek", "ragu"]
    placeholder: bool
    # Dibaca sebelum `nama`, supaya kesimpulannya berdasarkan tulisan yang terlihat.
    tertulis: str
    jilid: int
    nama: Literal["cocok", "tidak", "ragu"]
    keyakinan: float
    catatan: str


MiniPanel = Literal["seluruh_badan", "setengah_badan", "wajah", "lain", "ragu"]


class MiniObservation(BaseModel):
    """Pengamatan AI untuk kolase mini figure / Nendoroid."""

    item_id: int
    kolase: Literal["kiri_besar", "atas_besar", "tidak", "ragu"]
    besar: MiniPanel
    kecil_1: MiniPanel
    kecil_2: MiniPanel
    pose_kembar: bool
    siluet: bool
    tempelan: bool
    placeholder: bool
    hitam_putih: bool
    nama: Literal["cocok", "tidak", "ragu"]
    keyakinan: float
    catatan: str


AnyObservation = Observation | MerchObservation | MiniObservation
# Jenis kategori -> (skema pengamatan, file aturan; None = aturan figure bawaan)
KIND_SCHEMAS: dict[str, tuple[type[BaseModel], Optional[str]]] = {
    "figure": (Observation, None),
    "mini": (MiniObservation, MINI_RULES_FILE),
    "merch": (MerchObservation, MERCH_RULES_FILE),
}


@dataclass(frozen=True)
class SkimItem:
    item_id: int
    name: str
    url: str
    image_url: str
    image_count: int
    category: str
    preorder: bool = False

    @property
    def kind(self) -> str:
        return category_kind(self.category) or "figure"


@dataclass(frozen=True)
class Verdict:
    status: str  # "checked" | "revision" | "ragu"
    reasons: tuple[str, ...] = ()
    note: str = ""
    manual: bool = False  # Checked yang tetap harus disetujui pemilik, tidak boleh otomatis
    locate: bool = False  # merch yang harus difoto ulang, tapi lokasi barangnya belum dibaca


@dataclass(frozen=True)
class ImageFacts:
    """Hal yang diukur kode dari gambar utama, tanpa Gemini."""

    bars: bool = False
    backdrop_differs: bool = False
    plain_backdrop: bool = False
    # Merch: "studio" (oranye terang rata), "rata" (oranye kemerahan tapi polos rata),
    # "redup" (oranye kemerahan/gelap bertekstur), "bukan", "" = tidak diukur
    orange: str = ""
    # Seluruh tepi foto kertas oranye polos, termasuk lantainya (dipakai untuk foto kotak figure).
    paper: bool = False


@dataclass(frozen=True)
class Gallery:
    """Isi gambar lain di halaman item. `complete` = semua gambarnya berhasil dilihat."""

    views: tuple[str, ...]
    complete: bool


# Toko tempat pemilik bisa memotret merch. Alpha belum tentu bisa, toko lain tidak bisa.
PHOTO_SOURCES = ("SS", "OMEGA", "RPO BDE")
MAYBE_SOURCES = ("ALPHA",)
NO_PHOTO_SOURCES = ("DELTA", "LAMBDA", "BETA", "SIGMA", "GAMMA")
# Uji 23 Des: stok 103 dari 105 halaman terbaca pas dengan TOTAL READY. False = lokasi tidak dibaca dan tidak dipakai.
LOCATION_RULE = True


@dataclass(frozen=True)
class Stock:
    """Tabel stok di halaman item: (toko, jumlah, rak). `complete` = jumlahnya sama dengan TOTAL READY."""

    rows: tuple[tuple[str, int, str], ...] = ()
    complete: bool = False

    @property
    def sources(self) -> list[str]:
        return [source for source, quantity, _ in self.rows if quantity > 0]

    @property
    def photo(self) -> str:
        """"bisa", "mungkin", "tidak", atau "" kalau stoknya tidak bisa dipastikan."""
        if any(s in PHOTO_SOURCES for s in self.sources):
            return "bisa"
        if any(s in MAYBE_SOURCES for s in self.sources):
            return "mungkin"
        if self.complete and self.sources and all(s in NO_PHOTO_SOURCES for s in self.sources):
            return "tidak"
        return ""


def parse_stock(raw: object) -> Stock:
    """Stok dari extension. Baris yang bentuknya aneh membuat tabelnya dianggap tidak lengkap."""
    if not isinstance(raw, dict) or not isinstance(raw.get("rows"), list):
        return Stock()
    rows, clean = [], True
    for row in raw["rows"][:30]:
        source, quantity, rack = (row.get(k) for k in ("source", "qty", "rack")) if isinstance(row, dict) else (None,) * 3
        if isinstance(source, str) and source.strip() and type(quantity) is int and quantity >= 0:
            rows.append((source.strip().upper()[:30], quantity, rack.strip()[:30] if isinstance(rack, str) else ""))
        else:
            clean = False
    return Stock(tuple(rows), clean and raw.get("total") == sum(quantity for _, quantity, _ in rows))


class QuotaExhausted(Exception):
    """Jatah harian skim habis."""


class ModelsBusy(Exception):
    """Model skim sedang limit atau server penuh; layak dicoba lagi."""


def short_category(name: str) -> str:
    """"Merchandise - Keychain" -> "Keychain". Nama yang tidak dikenal dibiarkan utuh."""
    short = name.rsplit(" - ", 1)[-1].strip()
    return short if short.lower() in CATEGORY_KINDS else name.strip()


def parse_categories(raw: str) -> list[str]:
    return [short_category(part) for part in raw.split(",") if part.strip()]


def search_url(category: str, stock: str) -> str:
    """URL pencarian kyou.id untuk tab Yukinoshita."""
    # Urutannya disamakan dengan URL yang dibuat kyou.id sendiri.
    params = {"page": "1,40", "category": CATEGORY_URL_VALUES.get(category, category)}
    if STOCK_FILTERS[stock]:
        params["ordertype"] = STOCK_FILTERS[stock]
    params.update({"sort": "newest", "sold": "false", "showcast": "false"})
    return "https://kyou.id/search?" + urlencode(params)


def default_stock(category: str) -> str:
    """Merch hanya di-skim saat ready stock. Figure dan mini figure semua stok."""
    return "ready" if category_kind(category) == "merch" else "semua"


def default_engine(available: Iterable[str]) -> str:
    """Haiku untuk semua kategori (pilihan pemilik). Kalau belum diatur, pakai yang ada."""
    engines = list(available)
    return "haiku" if "haiku" in engines else engines[0]


def category_kind(raw: str) -> Optional[str]:
    """Jenis aturan untuk filter kategori, atau None jika campur jenis / tidak didukung."""
    kinds = {CATEGORY_KINDS.get(name.lower()) for name in parse_categories(raw)}
    return kinds.pop() if len(kinds) == 1 and None not in kinds else None


def guess_category(name: str) -> str:
    return next((category for category, pattern in NAME_CATEGORIES if pattern.search(name)), "Miscellaneous")


def photo_kind(category: str) -> str:
    """Cara mengerjakan gambarnya: kolase (figure), atau cukup dicari (manga dan merch)."""
    if category == "Figure" or category_kind(category) in ("figure", "mini"):
        return "figure"
    return "manga" if category.lower() == "japanese manga" else "merch"


def is_supported_category(raw: str) -> bool:
    return category_kind(raw) is not None


def parse_item(raw: object, any_category: bool = False) -> Optional[SkimItem]:
    """Validasi satu kartu dari extension. Kembalikan None jika tidak layak dipakai."""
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
        or not (category.strip() if any_category else is_supported_category(category))
    ):
        return None
    return SkimItem(
        item_id, name, f"https://kyou.id{path}", image_url, image_count,
        ", ".join(parse_categories(category))[:200],
        # Merch hanya dinilai dari halaman berfilter Ready Stock: tulisan PO di kartu tidak selalu terbaca.
        raw.get("preorder") is True
        or (category_kind(category) == "merch" and raw.get("stock", "ready") != "ready"),
    )


def parse_queue_item(raw: object) -> Optional[dict]:
    """Satu item dari antrean Revision di Image Review."""
    card = parse_item({**raw, "category": "-"}, any_category=True) if isinstance(raw, dict) else None
    if card is None or not isinstance(raw.get("reasons"), list):
        return None
    names = {name.lower(): name for name in SITE_REASONS.values()}
    marked = re.fullmatch(r"(\d{4}-\d\d-\d\d) (\d\d:\d\d)", str(raw.get("markedAt")))
    return {
        "item_id": card.item_id, "name": card.name, "url": card.url,
        "image_url": card.image_url.replace("kyoucdn.id/items/", "kyoucdn.id/thumbnail/items/"),
        "image_count": card.image_count,
        "reasons": json.dumps([names[str(r).lower()] for r in raw["reasons"] if str(r).lower() in names]),
        "note": str(raw.get("note") or "")[:300], "by": str(raw.get("by") or "")[:100],
        "marked_at": f"{marked[1]}T{marked[2]}:00+07:00" if marked else "",
    }


def decide(
    item: SkimItem, seen: Optional[AnyObservation], facts: ImageFacts = ImageFacts(),
    gallery: Optional[Gallery] = None, name_issue: Optional[item_names.NameIssue] = None,
    stock: Optional[Stock] = None,
) -> Verdict:
    """Terapkan standar Kyou pada hasil pengamatan, sesuai jenis kategorinya."""
    return with_name_issue(_decide_image(item, seen, facts, gallery, stock), name_issue)


def with_name_issue(verdict: Verdict, issue: Optional[item_names.NameIssue]) -> Verdict:
    """Typo judul seri berlaku untuk semua kategori. Yang belum pasti diserahkan ke manusia."""
    if issue is None:
        return verdict
    note = "; ".join(filter(None, (issue.note, verdict.note)))
    if not issue.sure:
        return replace(verdict, status="ragu" if verdict.status == "checked" else verdict.status, note=note)
    reasons = verdict.reasons if WRONG_NAME in verdict.reasons else (*verdict.reasons, WRONG_NAME)
    return replace(verdict, status="revision", reasons=reasons, note=note)


def needs_gallery(item: SkimItem, seen: Optional[AnyObservation], facts: ImageFacts) -> bool:
    """Item yang putusannya bergantung pada gambar lain di halamannya.

    Merch: gambar utamanya masih resmi, mungkin karena foto fisiknya tidak menjelaskan isinya.
    """
    if item.kind == "merch" and isinstance(seen, MerchObservation):
        return item.image_count >= 2 and seen.keyakinan >= MIN_CONFIDENCE and official_main(seen, facts)
    if item.kind != "figure" or item.image_count < 2 or not isinstance(seen, Observation):
        return False
    if not seen.figure or facts.paper or seen.keyakinan < MIN_CONFIDENCE:
        return False
    if seen.kolase in ("kiri_besar", "atas_besar"):
        # Kecil pertama belakang: fotonya sudah dipakai, cuma urutan panelnya tertukar.
        return seen.kecil_2 in ("samping", "depan") and seen.kecil_1 != "belakang"
    return seen.kolase == "tidak" and bool(SINGLE_PHOTO_NAMES.search(item.name))


def _decide_image(
    item: SkimItem, seen: Optional[AnyObservation], facts: ImageFacts, gallery: Optional[Gallery],
    stock: Optional[Stock] = None,
) -> Verdict:
    if item.kind == "merch":
        return decide_merch(item, seen if isinstance(seen, MerchObservation) else None, facts, gallery, stock)
    if item.kind == "mini":
        return decide_mini(item, seen if isinstance(seen, MiniObservation) else None, facts)
    return decide_figure(item, seen if isinstance(seen, Observation) else None, facts, gallery)


def _finish(
    reasons: list[str], notes: list[str], unsure: bool, manual: bool = False, locate: bool = False
) -> Verdict:
    status = "revision" if reasons else "ragu" if unsure else "checked"
    return Verdict(status, tuple(reasons), "; ".join(notes), manual, locate)


def volume_in_name(name: str) -> Optional[int]:
    """Nomor jilid di nama manga: "... Hikaru ga Shinda Natsu 3 - Mokumokuren" -> 3."""
    found = re.search(r"\s(\d{1,3})\s+-\s", name)
    return int(found[1]) if found else None


def official_main(seen: MerchObservation, facts: ImageFacts) -> bool:
    """Gambar utama merch jelas gambar resmi, bukan foto fisik dan bukan placeholder."""
    return (
        seen.foto == "resmi" and not seen.placeholder
        and seen.latar != "oranye_studio" and facts.orange not in ("studio", "rata")
    )


# Kategori yang latar studionya boleh dipercaya dari AI walaupun warna tepinya tidak oranye terang. Uji 23 Des:
# semua item seperti ini di sini ditandai Checked, dan foto berlatar kain selalu dikenali AI sebagai kain.
# Japanese Manga tidak ikut: 4 dari 4 ternyata berlatar dinding gelap atau meja. Plush belum ada datanya.
TRUSTED_STUDIO = ("keychain", "badge", "acrylic stand", "miscellaneous")


def decide_merch(
    item: SkimItem, seen: Optional[MerchObservation], facts: ImageFacts = ImageFacts(),
    gallery: Optional[Gallery] = None, stock: Optional[Stock] = None,
) -> Verdict:
    """Merch ready stock: gambar utama harus foto fisik berlatar oranye studio.

    Kecuali foto fisiknya tidak menjelaskan isi item (misalnya set di dalam amplop): gambar resmi yang dipakai.
    Yang harus difoto ulang dicek dulu lokasinya: di Alpha atau tidak terbaca jadi ragu, di toko lain tetap Revision.
    `stock` None = halaman itemnya belum dibuka.
    """
    reasons: list[str] = [ONLY_ONE] if item.image_count == 1 else []
    notes: list[str] = []
    unsure = manual = locate = False
    if facts.bars:
        reasons.append(BAD_MAIN)
        notes.append("ada pita hitam di tepi")
    if seen is None:
        return _finish(reasons, notes + ["gambar utama gagal dinilai"], True)

    problems: list[str] = []
    official = reshoot = False  # reshoot = foto fisiknya ada tapi harus diulang
    # Kertas studio kadang terfoto kemerahan. Dipercaya hanya kalau AI juga melihat latar studio.
    studio = facts.orange == "studio" or (facts.orange == "rata" and seen.latar == "oranye_studio")
    if seen.placeholder:
        official = True
        problems.append("placeholder")
    elif seen.foto == "resmi" and not studio:
        if seen.latar == "oranye_studio" or facts.orange == "rata":
            # Kemasan yang menyentuh tepi membuat warna latar tidak terukur jelas.
            unsure = True
            notes.append("AI bilang gambar resmi, tapi latarnya oranye studio")
        elif gallery and "fisik_jelas" in gallery.views:
            problems.append("foto fisik sudah ada di gambar lain, belum jadi gambar utama")
        elif gallery and "fisik_kurang" in gallery.views:
            notes.append("gambar resmi dipertahankan, foto fisiknya tidak menjelaskan isi item")
        else:
            official = True
            problems.append(
                "masih gambar resmi, tidak ada foto fisik di gambar lain" if gallery
                else "masih gambar resmi, gambar lain belum dicek" if item.image_count > 1
                else OLD_OFFICIAL_NOTE
            )
    elif seen.foto == "ragu" and not studio:
        unsure = True
        notes.append("tidak jelas foto fisik atau gambar resmi")
    else:
        # Tepi yang terukur oranye studio berarti foto toko, walaupun AI mengira kemasan bergambar itu
        # gambar resmi. Uji Keychain 22 Des: 53 dari 53 item seperti ini ditandai Checked.
        background_bad = not studio and seen.latar in ("oranye_kain", "meja", "lain") or facts.orange in ("redup", "bukan")
        if seen.latar == "oranye_studio" and facts.orange in ("redup", "bukan"):
            if item.category.lower() in TRUSTED_STUDIO:
                manual = True
            else:
                unsure = True
            notes.append("AI bilang latar studio, tapi warnanya tidak oranye terang")
        elif facts.orange == "rata" and not studio or studio and seen.latar in ("oranye_kain", "meja"):
            unsure = True
            notes.append(f"AI bilang latar {seen.latar}, tapi tepinya oranye studio")
        elif background_bad:
            label = {"oranye_kain": "latar kain/oranye redup", "meja": "latar meja", "lain": "latar bukan oranye"}
            reshoot = True
            problems.append(label.get(seen.latar, "latar oranye redup"))
        elif seen.latar == "ragu":
            unsure = True
            notes.append("latar tidak jelas")
        if seen.kualitas == "jelek":
            reshoot = True
            problems.append("foto gelap/kusam")
        elif seen.kualitas == "ragu":
            unsure = True
            notes.append("kualitas foto tidak jelas")
        if not facts.orange and seen.latar == "oranye_studio" and not problems:
            # Warna tidak terukur (Pillow tidak ada / gambar gagal dibaca): jangan Checked sendiri.
            unsure = True
            notes.append("warna latar tidak terukur")

    if seen.keyakinan < MIN_CONFIDENCE:
        unsure = True
        notes.append(f"keyakinan rendah ({seen.keyakinan:.2f})")
        notes.extend(problems)
    else:
        photo = "bisa" if not LOCATION_RULE else stock.photo if stock else ""
        far = photo == "tidak" and (official or reshoot)
        if far:
            notes.append(f"barangnya cuma di {', '.join(stock.sources)}")
        if not (official or reshoot) or photo == "bisa" or far and item.image_count > 1:
            if official:
                reasons.append(NEEDS_PHOTO)
            if problems and BAD_MAIN not in reasons:
                reasons.append(BAD_MAIN)
        elif not far:  # di toko lain dan gambarnya cuma satu: cukup Image only 1
            unsure, locate = True, stock is None
            notes.append(
                LOCATION_PENDING if stock is None
                else f"belum tentu bisa difoto, barangnya di {', '.join(stock.sources)}" if photo == "mungkin"
                else "stok tidak terbaca, cek lokasi barangnya sendiri"
            )
        notes.extend(problems)
        # AI hanya membaca angka jilid di sampul, kode yang membandingkan.
        volume = volume_in_name(item.name) if "japanese manga" in item.category.lower() else None
        if volume is not None and seen.jilid > 0 and seen.jilid != volume:
            reasons.append(WRONG_NAME)
            notes.append(f"sampul jilid {seen.jilid}, nama item jilid {volume}")
        elif seen.nama == "tidak" and volume is not None and seen.jilid == volume:
            unsure = True
            notes.append("AI bilang nama beda, tapi nomor jilidnya sama")
        elif seen.nama == "tidak":
            reasons.append(WRONG_NAME)
            notes.append("nama tidak cocok")
    if seen.catatan.strip():
        notes.append(seen.catatan.strip()[:200])
    return _finish(reasons, notes, unsure, manual, locate)


def decide_mini(
    item: SkimItem, seen: Optional[MiniObservation], facts: ImageFacts = ImageFacts()
) -> Verdict:
    """Mini figure / Nendoroid: kolase 3 panel, semua seluruh badan, tanpa pose kembar.

    Foto resmi pabrikan boleh, jadi latar tidak dinilai. Nendoroid memenuhi panel, jadi
    tangan atau alas yang terpotong tepi panel tetap dihitung seluruh badan.
    """
    reasons: list[str] = [ONLY_ONE] if item.image_count == 1 else []
    notes: list[str] = []
    unsure = False
    if facts.bars:
        reasons.append(BAD_MAIN)
        notes.append("ada pita hitam di tepi")
    if seen is None:
        return _finish(reasons, notes + ["gambar utama gagal dinilai"], True)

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
    if seen.kolase == "tidak":
        problems.append("bukan kolase")
    elif seen.kolase == "ragu":
        unsure = True
        notes.append("susunan kolase tidak jelas")
    else:
        for label, actual in (("panel besar", seen.besar), ("kecil pertama", seen.kecil_1),
                              ("kecil kedua", seen.kecil_2)):
            if actual in ("setengah_badan", "wajah"):
                problems.append(f"{label} zoom ({actual.replace('_', ' ')}), harusnya full body")
            elif actual == "ragu":
                unsure = True
                notes.append(f"{label} ragu")
            elif actual == "lain":
                unsure = True
                notes.append(f"{label} bukan foto figure")
        if seen.pose_kembar:
            problems.append("ada dua panel dengan pose sama")

    # Haiku sering mengira badan Nendoroid di panel kecil terpotong setengah, padahal utuh.
    mild = bool(problems) and all(p.startswith("kecil") and "setengah badan" in p for p in problems)
    if seen.keyakinan < MIN_CONFIDENCE or mild:
        unsure = True
        if seen.keyakinan < MIN_CONFIDENCE:
            notes.append(f"keyakinan rendah ({seen.keyakinan:.2f})")
    elif problems and BAD_MAIN not in reasons:
        reasons.append(BAD_MAIN)
    notes.extend(problems)
    if seen.keyakinan >= MIN_CONFIDENCE and seen.nama == "tidak":
        reasons.append(WRONG_NAME)
        notes.append("nama tidak cocok")
    if seen.catatan.strip():
        notes.append(seen.catatan.strip()[:200])
    return _finish(reasons, notes, unsure)


# Bust, patung, dan figure yang menyatu dengan koper atau diorama.
SINGLE_PHOTO_NAMES = re.compile(r"\b(bust|statue|diorama|petite world)\b", re.IGNORECASE)
MILD_PROBLEMS = {
    "kecil pertama zoom",
    "kecil pertama belakang",
    "kecil pertama terpotong, harusnya full body",
    "ada gambar tempelan",
}


def decide_figure(
    item: SkimItem, seen: Optional[Observation], facts: ImageFacts = ImageFacts(),
    gallery: Optional[Gallery] = None,
) -> Verdict:
    """Prize / Scale Figure. `gallery` diisi setelah gambar lain di halaman item ikut dilihat."""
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
        if facts.paper:
            # Satu latar oranye di semua tepi pasti bukan kolase. Kotak di kertas studio boleh Checked,
            # tapi kain yang halus mirip kertas, jadi pemilik yang memutuskan.
            unsure = True
            notes.append("foto tunggal di kertas oranye polos, boleh Checked kalau ini foto kotak")
        elif not seen.figure:
            # Standar kolase hanya untuk figure, jadi serahkan ke manusia.
            unsure = True
            notes.append("bukan figure")
        elif seen.kolase == "tidak" and SINGLE_PHOTO_NAMES.search(item.name):
            # Barang seperti ini sering tidak punya foto lain untuk kolase.
            unsure = True
            if gallery is None:
                notes.append("patung atau set, cek apakah ada gambar lain")
            else:
                full = [v for v in gallery.views if v in ("depan", "samping", "belakang")]
                notes.append("patung atau set, gambar lain: " + (", ".join(full) if full else "tidak ada foto seluruh badan"))
            problems = [p for p in problems if p != "hitam putih"]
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
                if label == "kecil kedua" and actual in ("samping", "depan") and gallery and "belakang" in gallery.views:
                    problems.append("ada foto belakang di gambar lain, belum dipakai di gambar utama")
                elif label == "kecil kedua" and actual in ("samping", "depan") and gallery and "serong_belakang" in gallery.views:
                    unsure = True
                    notes.append(f"{label} {actual}, ada foto dari arah belakang di gambar lain")
                elif actual == "ragu" or actual in doubtful:
                    unsure = True
                    notes.append(f"{label} {actual}")
                    if gallery and gallery.complete:
                        notes.append("tidak ada foto belakang di gambar lain")
                elif actual not in accepted:
                    problems.append(f"{label} {actual}")
            if seen.kecil_2 == "samping" and facts.plain_backdrop and gallery is None:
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

        # Masalah yang sering salah dilihat AI: stafnya lebih sering menandai Checked, jadi serahkan ke manusia.
        mild_set = set(MILD_PROBLEMS)
        if seen.kecil_2 != "zoom":
            # Disebut terpotong tapi panelnya bukan zoom: jawaban AI bertentangan sendiri.
            mild_set.add("kecil kedua terpotong, harusnya full body")
        if not facts.backdrop_differs:
            # Hanya AI yang melihat latarnya beda, pengukuran warna tidak.
            mild_set.add("latar panel berbeda")
        mild = bool(problems) and mild_set.issuperset(problems)
        if not confident or mild:
            unsure = True
            if not confident:
                notes.append(f"keyakinan rendah ({seen.keyakinan:.2f})")
            notes.extend(problems)
        elif problems:
            if BAD_MAIN not in reasons:
                reasons.append(BAD_MAIN)
            notes.extend(problems)
        if confident and seen.nama == "tidak" and not seen.placeholder:
            # Uji 23 Des: 1 dari 4 dugaan seperti ini yang benar, jadi pemilik yang memutuskan.
            unsure = True
            notes.append("nama mungkin tidak cocok, cek karakternya")
        if seen.catatan.strip():
            notes.append(seen.catatan.strip()[:200])

    status = "revision" if reasons else "ragu" if unsure else "checked"
    return Verdict(status, tuple(reasons), "; ".join(notes))


def po_allowed(category: str) -> bool:
    """Kategori merch yang boleh di-skim di filter Pre Order."""
    names = [name.lower() for name in parse_categories(category)]
    return bool(names) and all(name in PO_CATEGORIES for name in names)


def judged_as_po(item: SkimItem) -> bool:
    return item.preorder and item.kind == "merch" and po_allowed(item.category)


def image_size(data: Optional[bytes]) -> Optional[tuple[int, int]]:
    if not data:
        return None
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as source:
            return source.size
    except Exception:
        return None


def decide_po(size: Optional[tuple[int, int]], image_count: int = 2) -> Verdict:
    """Item PO: barangnya belum ada, jadi yang dinilai gambar utama harus 1:1 dan gambarnya lebih dari satu.

    Nama item dicek terpisah (with_name_issue), sama seperti kategori lain.
    """
    reasons, notes = [], []
    if image_count <= 1:
        reasons.append(ONLY_ONE)
        notes.append("gambarnya cuma 1")
    if size is None:
        notes.append("gambar utama ukuran penuh gagal dibaca, cek sendiri")
        return Verdict("revision" if reasons else "ragu", tuple(reasons), "PO, " + "; ".join(notes))
    width, height = size
    if abs(width - height) > SQUARE_TOLERANCE_PX:
        reasons.insert(0, BAD_MAIN)
        notes.insert(0, f"gambar utama {width}x{height}, bukan 1:1")
    else:
        notes.insert(0, f"gambar utama 1:1 ({width}x{height})")
    if reasons:
        return Verdict("revision", tuple(reasons), "PO, " + "; ".join(notes))
    return Verdict("checked", (), "PO, " + "; ".join(notes), manual=True)


PO_MODEL = "kode (PO 1:1)"


def make_square(data: bytes) -> Optional[bytes]:
    """Kanvas putih seukuran sisi terpanjang, gambar asli di tengah tanpa dipotong atau diperkecil (PNG).

    None kalau gambarnya rusak atau sudah 1:1.
    """
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as source:
            image = source.convert("RGBA")
    except Exception:
        return None
    width, height = image.size
    if abs(width - height) <= SQUARE_TOLERANCE_PX:
        return None
    side = max(width, height)
    canvas = Image.new("RGB", (side, side), "white")
    canvas.paste(image, ((side - width) // 2, (side - height) // 2), image)
    buffer = io.BytesIO()
    canvas.save(buffer, "PNG")
    return buffer.getvalue()


def square_preview(data: bytes) -> str:
    """JPEG kecil (base64) untuk ditampilkan di kartu."""
    from PIL import Image

    with Image.open(io.BytesIO(data)) as source:
        image = source.convert("RGB")
    image.thumbnail((320, 320))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=85)
    return base64.b64encode(buffer.getvalue()).decode()


async def read_full_image(url: str) -> Optional[bytes]:
    """Gambar utama ukuran penuh. Thumbnail di kartu selalu dipotong persegi, jadi tidak dipakai."""
    address = url.replace("/thumbnail/", "/", 1)
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            async with session.get(address, allow_redirects=False) as response:
                if response.status != 200:
                    return None
                data = await response.content.read(FULL_IMAGE_BYTES + 1)
                while len(data) <= FULL_IMAGE_BYTES and not response.content.at_eof():
                    data += await response.content.read(FULL_IMAGE_BYTES + 1 - len(data))
    except (aiohttp.ClientError, asyncio.TimeoutError):
        return None
    return data if len(data) <= FULL_IMAGE_BYTES else None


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


def is_plain_paper(data: bytes) -> bool:
    """Seluruh tepi foto kertas oranye polos. Kain bertekstur, meja, dan lantai putih tidak lolos."""
    try:
        from PIL import Image, ImageStat

        with Image.open(io.BytesIO(data)) as source:
            image = source.convert("RGB").resize((200, 200))
    except Exception:
        return False
    gray = image.convert("L")
    hues, textures, orange, cells = [], [], 0, 0
    for x in range(0, 200, 20):
        for y in range(0, 200, 20):
            if 0 < x < 180 and 0 < y < 180:
                continue
            box = (x, y, x + 20, y + 20)
            hue, saturation, value = colorsys.rgb_to_hsv(*(c / 255 for c in ImageStat.Stat(image.crop(box)).mean))
            hues.append(hue * 360)
            textures.append(ImageStat.Stat(gray.crop(box)).stddev[0])
            orange += 8 <= hue * 360 <= 40 and saturation > 0.6 and value > 0.6
            cells += 1
    smooth = sorted(textures)[cells // 2] <= 2.7
    return orange >= cells * 0.95 and smooth and max(hues) - min(hues) <= 6


def measure_orange(data: bytes) -> str:
    """Ukur latar foto fisik merch dari 4 sudut dan 2 sisi tengah (butuh Pillow).

    Pada contoh pemilik, kertas studio Kyou ber-hue 23-39 derajat dan hampir putih terang
    (value >= 0.99). Kain dan dinding oranye kemerahan (hue 12-18) dan lebih gelap.
    Kertas studio kadang terfoto kemerahan juga, tapi permukaannya rata (stddev <= 2) sedangkan kain
    bertekstur (uji Badge 22 Des): hasilnya "rata".
    Kembalikan "studio", "rata", "redup", "bukan", atau "" jika tidak bisa diukur.
    """
    try:
        from PIL import Image, ImageStat
    except ImportError:
        return ""
    try:
        with Image.open(io.BytesIO(data)) as source:
            image = source.convert("RGB").resize((200, 200))
    except (OSError, ValueError):
        return ""
    boxes = ((2, 2, 18, 18), (182, 2, 198, 18), (2, 182, 18, 198), (182, 182, 198, 198),
             (2, 90, 18, 110), (182, 90, 198, 110))
    studio = dim = smooth = 0
    for box in boxes:
        stat = ImageStat.Stat(image.crop(box))
        red, green, blue = (value / 255 for value in stat.mean)
        hue, saturation, value = colorsys.rgb_to_hsv(red, green, blue)
        hue *= 360
        if max(stat.stddev) >= 12 or saturation < 0.4 or not 5 <= hue <= 45:
            continue
        if 20 <= hue <= 45 and saturation >= 0.45 and value >= 0.95:
            studio += 1
        else:
            dim += 1
        if hue >= 14 and value >= 0.82 and max(stat.stddev) <= 2.5:
            smooth += 1
    if studio >= 3:
        return "studio"
    if smooth >= 3:
        return "rata"
    return "redup" if dim >= 3 else "bukan"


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
                CREATE TABLE IF NOT EXISTS samples (
                    item_id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL, url TEXT NOT NULL, image_url TEXT NOT NULL,
                    image_count INTEGER NOT NULL, category TEXT NOT NULL,
                    status TEXT NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS kpi_days (
                    day TEXT NOT NULL, work TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY (day, work)
                );
                CREATE TABLE IF NOT EXISTS dismissed (
                    item_id INTEGER PRIMARY KEY, created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS stocks (
                    item_id INTEGER PRIMARY KEY, rows TEXT NOT NULL, complete INTEGER NOT NULL, at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS photo_done (item_id INTEGER PRIMARY KEY, at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS image_done (item_id INTEGER PRIMARY KEY, at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS square_fixed (item_id INTEGER PRIMARY KEY, image_url TEXT NOT NULL, at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS revision_queue (
                    item_id INTEGER PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL, image_url TEXT NOT NULL,
                    image_count INTEGER NOT NULL, reasons TEXT NOT NULL, note TEXT NOT NULL, by TEXT NOT NULL,
                    marked_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS manual_checks (item_id INTEGER PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS requests (
                    id INTEGER PRIMARY KEY, day TEXT NOT NULL, model TEXT NOT NULL,
                    success INTEGER NOT NULL, items INTEGER NOT NULL,
                    input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL,
                    version INTEGER NOT NULL DEFAULT 1
                );
                """
                + auto_mark.TABLES
            )
            for table in ("predictions", "requests"):
                columns = {row["name"] for row in db.execute(f"PRAGMA table_info({table})")}
                if "version" not in columns:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN version INTEGER NOT NULL DEFAULT 1")
            if "source" not in {row["name"] for row in db.execute("PRAGMA table_info(labels)")}:
                # "sendiri" = ditandai manual, "saran" = lewat tombol setuju, "otomatis" = Checked otomatis.
                db.execute("ALTER TABLE labels ADD COLUMN source TEXT NOT NULL DEFAULT 'sendiri'")

    def _connect(self) -> "_Connection":
        return _Connection(self._path)

    def has_own_label(self, item_id: int) -> bool:
        """Sudah kamu tandai sendiri (bukan lewat tombol setuju)."""
        with self._connect() as db:
            row = db.execute("SELECT 1 FROM labels WHERE item_id=? AND source='sendiri'", (item_id,)).fetchone()
        return row is not None

    def has_prediction(self, item: SkimItem) -> bool:
        """Item dinilai ulang jika gambarnya berubah atau aturannya baru.

        Saran yang sudah kamu putuskan tidak ditimpa aturan baru, karena dipakai laporan akurasi.
        """
        with self._connect() as db:
            row = db.execute(
                "SELECT observation, note, reasons, item_id IN (SELECT item_id FROM stocks) AS located, item_id IN (SELECT item_id FROM labels UNION SELECT item_id FROM dismissed)"
                " AS decided FROM predictions WHERE item_id=? AND image_url=? AND image_count=?"
                " AND (version=? OR item_id IN (SELECT item_id FROM labels WHERE source!='sendiri'))",
                (item.item_id, item.image_url, item.image_count, RULES_VERSION),
            ).fetchone()
        if row is None:
            return False
        if item.kind == "merch" and item.image_count > 1 and not row["decided"] and OLD_OFFICIAL_NOTE in row["note"]:
            return False  # gambar lainnya belum pernah dicek
        if LOCATION_RULE and item.kind == "merch" and not row["decided"] and not row["located"] and (
            NEEDS_PHOTO in row["reasons"] or LOCATION_PENDING in row["note"]
        ):
            return False  # lokasi barangnya belum pernah dibaca
        # Mini figure sempat dinilai dengan aturan figure (21 Des). Nilai ulang dengan aturannya sendiri.
        return item.kind != "mini" or '"pose_kembar"' in (row["observation"] or "")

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
            self._set_manual(db, item.item_id, verdict)

    @staticmethod
    def _set_manual(db, item_id: int, verdict: Verdict) -> None:
        """Checked yang harus disetujui dulu tidak dihitung sebagai bukti untuk Checked otomatis."""
        if verdict.manual and verdict.status == "checked":
            db.execute("INSERT OR IGNORE INTO manual_checks VALUES (?)", (item_id,))
        else:
            db.execute("DELETE FROM manual_checks WHERE item_id=?", (item_id,))

    def save_stock(self, item_id: int, stock: Stock) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT OR REPLACE INTO stocks VALUES (?,?,?,?)",
                (item_id, json.dumps(stock.rows), int(stock.complete), _now()),
            )

    def save_queue(self, items: list[dict], total: int, at: str) -> None:
        """Ganti seluruh antrean dengan yang baru dibaca. Item yang sudah dibenerin di kyou.id otomatis hilang."""
        with self._connect() as db:
            db.execute("DELETE FROM revision_queue")
            db.executemany(
                "INSERT OR REPLACE INTO revision_queue VALUES"
                " (:item_id, :name, :url, :image_url, :image_count, :reasons, :note, :by, :marked_at)", items,
            )
        self.set_meta(QUEUE_KEY, json.dumps({"at": at, "total": total, "read": len(items)}))

    def queue_state(self) -> dict:
        """Kapan antrean Image Review terakhir dibaca. Kosong kalau belum pernah."""
        return json.loads(self.get_meta(QUEUE_KEY) or "{}")

    def _revision_rows(self) -> list[tuple[dict, list[str]]]:
        """Semua item yang tandanya sekarang Revision, dengan alasannya.

        Sumbernya antrean Image Review, ditambah tanda yang kamu pasang sesudah antreannya dibaca.
        """
        read_at = self.queue_state().get("at", "")
        with self._connect() as db:
            queue = db.execute(
                "SELECT q.*, p.category, p.note AS skim_note, l.status AS label, l.reasons AS label_reasons, l.created_at AS label_at,"
                " k.rows AS stock, k.complete, k.at AS stock_at, f.at AS done_at, g.at AS image_done_at FROM revision_queue q"
                " LEFT JOIN predictions p USING (item_id) LEFT JOIN labels l USING (item_id) LEFT JOIN stocks k USING (item_id)"
                " LEFT JOIN photo_done f USING (item_id) LEFT JOIN image_done g USING (item_id)"
            ).fetchall()
        found = {}
        for r in map(dict, queue):
            reasons = json.loads(r["reasons"])
            if (r["label_at"] or "") > read_at:
                if r["label"] != "revision":
                    continue
                reasons = [SITE_REASONS.get(c, c) for c in json.loads(r["label_reasons"])]
                r["marked_at"] = r["label_at"]
            r["category"] = r["category"] or guess_category(r["name"])
            r["note"] = r["note"] or r["skim_note"] or ""
            found[r["item_id"]] = (r, reasons)
        for r, reasons in self._own_revisions():
            if r["item_id"] not in found and (not read_at or r["marked_at"] > read_at):
                found[r["item_id"]] = ({**dict(r), "by": ""}, reasons)
        return [found[item_id] for item_id in sorted(found, reverse=True)]

    def _own_revisions(self) -> list[tuple[sqlite3.Row, list[str]]]:
        """Item yang pernah di-skim dan tandanya Revision menurut catatan Yukinoshita."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT p.*, l.status AS label, l.reasons AS label_reasons, COALESCE(l.created_at, s.at) AS marked_at,"
                " k.rows AS stock, k.complete, k.at AS stock_at, f.at AS done_at, g.at AS image_done_at"
                f" FROM predictions p {auto_mark.OWNER_JOINS} LEFT JOIN stocks k USING (item_id)"
                f" LEFT JOIN photo_done f USING (item_id) LEFT JOIN image_done g USING (item_id) WHERE {auto_mark.OWNER_MARK}='revision'"
                " ORDER BY p.item_id DESC"
            ).fetchall()
        # Alasan yang benar-benar kamu pilih. Saran hanya dipakai kalau tandanya terbaca tanpa kode alasan.
        return [
            (r, [SITE_REASONS.get(c, c) for c in json.loads(r["label_reasons"])] if r["label"] == "revision" else json.loads(r["reasons"]))
            for r in rows
        ]

    @staticmethod
    def _revision_item(r: dict, reasons: list[str], done_at: Optional[str]) -> dict:
        return {
            "itemId": r["item_id"], "name": r["name"], "url": r["url"], "imageUrl": r["image_url"],
            "imageCount": r["image_count"], "category": r["category"], "reasons": reasons,
            "note": r["note"] or "", "by": r["by"], "markedAt": r["marked_at"],
            # Ditandai Revision lagi setelah selesai = perlu dikerjakan lagi.
            "done": bool(done_at) and done_at >= (r["marked_at"] or ""),
        }

    def image_list(self) -> list[dict]:
        """Isi halaman Cari foto: gambarnya cuma satu, atau gambar utamanya perlu diganti.

        Merch dan manga yang masih harus difoto fisik ada di Mode Revisi, kecuali gambarnya juga cuma satu.
        """
        result = []
        for r, reasons in self._revision_rows():
            kind, photo = photo_kind(r["category"]), NEEDS_PHOTO in reasons
            if ONLY_ONE not in reasons and (BAD_MAIN not in reasons or photo and kind != "figure"):
                continue
            # Dulu figure memakai catatan selesai yang sama dengan foto fisik.
            done_at = r["image_done_at"] or (r["done_at"] if kind == "figure" and not photo else None)
            result.append(self._revision_item(r, reasons, done_at) | {
                "kind": kind, "stock": [{"source": s, "qty": q, "rack": k} for s, q, k in json.loads(r["stock"] or "[]")],
            })
        return result

    def figure_list(self) -> list[dict]:
        return [i for i in self.image_list() if i["kind"] == "figure"]

    def photo_list(self) -> list[dict]:
        """Item bertanda Revision dengan alasan Perlu Foto Fisik, lengkap dengan lokasi barangnya."""
        now, result = datetime.now(WIB), []
        for r, reasons in self._revision_rows():
            if NEEDS_PHOTO not in reasons:
                continue
            stock = Stock(tuple(map(tuple, json.loads(r["stock"] or "[]"))), bool(r["complete"]))
            age = now - datetime.fromisoformat(r["stock_at"]) if r["stock_at"] else None
            rackless = stock.photo == "bisa" and not any(rack for s, q, rack in stock.rows if s in PHOTO_SOURCES and q > 0)
            result.append(self._revision_item(r, reasons, r["done_at"]) | {
                "stock": [{"source": s, "qty": q, "rack": k} for s, q, k in stock.rows], "photo": stock.photo,
                "stockAt": r["stock_at"],
                "stale": age is None or not stock.photo or age > timedelta(days=STOCK_MAX_DAYS)
                or rackless and age > timedelta(hours=RACK_RETRY_HOURS),
            })
        return result

    def square_list(self, folder: Path) -> list[dict]:
        """Item PO yang sudah kamu tandai Revision karena gambar utamanya bukan 1:1, sampai gambar utamanya di kyou.id
        sudah 1:1. Hanya tanda Revision darimu yang masuk, supaya revisinya terhitung di KPI Image Review."""
        with self._connect() as db:
            rows = db.execute(
                f"SELECT p.*, {auto_mark.OWNER_MARK} AS mark FROM predictions p {auto_mark.OWNER_JOINS}"
                " WHERE p.model=? AND p.status='revision' AND p.reasons LIKE ?"
                " AND p.item_id NOT IN (SELECT item_id FROM square_fixed) ORDER BY p.item_id DESC",
                (PO_MODEL, f"%{BAD_MAIN}%"),
            ).fetchall()
        result = []
        for r in rows:
            if r["mark"] != "revision":
                continue
            made = sorted((folder / str(r["item_id"])).glob(f"{r['item_id']}-1x1*.png"))
            result.append({
                "itemId": r["item_id"], "name": r["name"], "url": r["url"], "imageUrl": r["image_url"],
                "imageCount": r["image_count"], "category": r["category"], "reasons": json.loads(r["reasons"]),
                "note": r["note"] or "", "by": "", "markedAt": "", "square": True, "stock": [], "photo": "",
                "stale": False, "done": bool(made), "squarePath": str(made[-1]) if made else "",
            })
        return result

    def set_square_fixed(self, item_id: int, image_url: str) -> None:
        """Gambar utama di kyou.id sudah diganti dengan yang 1:1: item keluar dari daftar Bukan 1:1."""
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO square_fixed VALUES (?,?,?)", (item_id, image_url, _now()))

    def set_photo_done(self, item_id: int, done: bool, images: bool = False) -> None:
        table = "image_done" if images else "photo_done"
        with self._connect() as db:
            if done:
                db.execute(f"INSERT OR REPLACE INTO {table} VALUES (?,?)", (item_id, _now()))
            else:
                db.execute(f"DELETE FROM {table} WHERE item_id=?", (item_id,))

    def survey_items(self) -> tuple[list[SkimItem], list[SkimItem]]:
        """Saran Perlu Foto Fisik yang ternyata kamu tandai Checked atau tolak, dan pembanding yang kamu setujui."""
        with self._connect() as db:
            rows = db.execute(
                f"SELECT p.*, {auto_mark.OWNER_MARK} AS mark FROM predictions p {auto_mark.OWNER_JOINS}"
                " WHERE p.status='revision' AND p.reasons LIKE ? AND mark IS NOT NULL ORDER BY p.created_at DESC",
                (f"%{NEEDS_PHOTO}%",),
            ).fetchall()
        make = lambda r: SkimItem(r["item_id"], r["name"], r["url"], r["image_url"], r["image_count"], r["category"])
        return (
            [make(r) for r in rows if r["mark"] != "revision"],
            [make(r) for r in rows if r["mark"] == "revision"][:SURVEY_PEERS],
        )

    @property
    def folder(self) -> Path:
        return self._path.parent

    def stock_state(self, item_id: int) -> str:
        with self._connect() as db:
            row = db.execute("SELECT rows, complete FROM stocks WHERE item_id=?", (item_id,)).fetchone()
        return "" if row is None else "kosong" if row["rows"] == "[]" else "lengkap" if row["complete"] else "sebagian"

    def survey_report(self) -> str:
        """Hasil uji lokasi: di mana barangnya, untuk saran yang meleset dan yang kamu setujui."""
        groups = json.loads(self.get_meta("survey") or "{}")
        if not groups:
            return ""
        with self._connect() as db:
            stocks = {
                r["item_id"]: Stock(tuple(map(tuple, json.loads(r["rows"]))), bool(r["complete"]))
                for r in db.execute("SELECT * FROM stocks")
            }
        lines = []
        for key, label in (("meleset", "Saran yang meleset"), ("setuju", "Saran yang kamu setujui")):
            ids = groups.get(key, [])
            found = [stocks[n].photo for n in ids if n in stocks]
            lines.append(
                f"- {label}: {len(found)}/{len(ids)} terbaca. SS/Omega/RPO BDE {found.count('bisa')}, Alpha {found.count('mungkin')},"
                f" toko lain {found.count('tidak')}, stok tidak jelas {found.count('')}"
            )
        return "**Uji lokasi barang:**\n" + "\n".join(lines) + "\n"

    def update_verdict(self, item: SkimItem, verdict: Verdict) -> None:
        """Perbarui saran setelah gambar lain dilihat. Saran yang sudah kamu putuskan tidak diubah."""
        with self._connect() as db:
            changed = db.execute(
                "UPDATE predictions SET status=?, reasons=?, note=? WHERE item_id=? AND image_url=?"
                " AND item_id NOT IN (SELECT item_id FROM labels WHERE source!='sendiri')"
                " AND item_id NOT IN (SELECT item_id FROM dismissed)",
                (verdict.status, json.dumps(verdict.reasons), verdict.note, item.item_id, item.image_url),
            ).rowcount
            if changed:
                self._set_manual(db, item.item_id, verdict)

    def item_names(self) -> list[str]:
        with self._connect() as db:
            return [r["name"] for r in db.execute("SELECT name FROM predictions")]

    def save_sample(self, item: SkimItem, status: str, detail: str) -> bool:
        """Catat contoh tanda untuk mempelajari kategori baru. True jika itemnya baru."""
        with self._connect() as db:
            known = db.execute("SELECT 1 FROM samples WHERE item_id=?", (item.item_id,)).fetchone()
            db.execute(
                "INSERT OR REPLACE INTO samples VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    item.item_id, item.name, item.url, item.image_url, item.image_count,
                    item.category, status, detail, _now(),
                ),
            )
        return known is None

    def sample_counts(self) -> list[sqlite3.Row]:
        with self._connect() as db:
            return db.execute(
                "SELECT category, SUM(status='checked') AS checked, SUM(status='revision') AS revision"
                " FROM samples GROUP BY category ORDER BY category"
            ).fetchall()

    def save_label(
        self, item_id: int, status: str, reasons: list[str], source: str = "sendiri", at: str = ""
    ) -> None:
        """`at` untuk tanda susulan dari extension. Tanda yang lebih baru tidak ditimpa."""
        with self._connect() as db:
            db.execute(
                "INSERT INTO labels (item_id, status, reasons, created_at, source) VALUES (?,?,?,?,?)"
                " ON CONFLICT (item_id) DO UPDATE SET status=excluded.status, reasons=excluded.reasons,"
                " created_at=excluded.created_at, source=excluded.source WHERE excluded.created_at >= labels.created_at",
                (item_id, status, json.dumps(reasons), at or _now(), source),
            )

    def history(self, limit: int = 5000) -> list[dict]:
        """Semua item yang pernah dinilai, terbaru dulu, lengkap dengan tanda pemilik akun."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT p.item_id AS itemId, p.name, p.url, p.image_url AS imageUrl, p.category, p.image_count AS imageCount,"
                " p.status, p.reasons, p.note, p.created_at AS judgedAt,"
                " l.status AS mark, l.source AS markSource, l.created_at AS markedAt,"
                " d.item_id IS NOT NULL AS dismissed, s.status AS siteMark,"
                " a.state AS auto, a.note AS autoNote, a.reviewed AS autoReviewed,"
                " k.rows AS stock, k.complete AS stockComplete"
                " FROM predictions p LEFT JOIN labels l USING (item_id)"
                " LEFT JOIN dismissed d USING (item_id) LEFT JOIN site_marks s USING (item_id)"
                " LEFT JOIN auto_marks a USING (item_id) LEFT JOIN stocks k USING (item_id)"
                " ORDER BY p.created_at DESC, p.item_id LIMIT ?",
                (limit,),
            ).fetchall()
        result = []
        for r in rows:
            entry = {**dict(r), "reasons": json.loads(r["reasons"]), "dismissed": bool(r["dismissed"])}
            raw, complete = entry.pop("stock") or "[]", bool(entry.pop("stockComplete"))
            stock = Stock(tuple(map(tuple, json.loads(raw))), complete) if LOCATION_RULE else Stock()
            entry["stock"] = [{"source": s, "qty": q, "rack": k} for s, q, k in stock.rows]
            entry["photo"] = stock.photo
            result.append(entry)
        return result

    def get_meta(self, key: str) -> str:
        with self._connect() as db:
            row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else ""

    def set_meta(self, key: str, value: str) -> None:
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, value))

    def save_kpi_day(self, day: str, work: str, data: str) -> None:
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO kpi_days VALUES (?,?,?)", (day, work, data))

    def kpi_days(self, since: str) -> list[dict]:
        """Angka KPI terakhir tiap hari dan tiap pekerjaan, terbaru dulu."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT day, data FROM kpi_days WHERE day >= ? ORDER BY day DESC, work", (since,)
            ).fetchall()
        return [{"day": r["day"], **json.loads(r["data"])} for r in rows]

    def count_marks(self, since: str, until: str) -> dict[str, int]:
        """Jumlah tandamu di kyou.id dalam rentang waktu (ISO WIB). Satu item = tanda terakhirnya."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT status, COUNT(*) AS n FROM labels WHERE created_at > ? AND created_at <= ? GROUP BY status",
                (since, until),
            ).fetchall()
        counts = {"checked": 0, "revision": 0}
        counts.update({r["status"]: r["n"] for r in rows if r["status"] in counts})
        return counts

    def d2d_counts(self) -> dict[str, int]:
        """Tanda untuk laporan D2D. `missed` = tanda hari ini yang hanya tercatat di Image Review.

        Image Review menghitung semua tanda hari ini, termasuk yang dibuat saat bot mati. Angkanya dipakai
        kalau lebih lengkap, lalu ditambah tanda lokal setelah halaman itu terakhir terbaca.
        """
        since, until = self.d2d_window()
        counts = self.count_marks(since, until)
        midnight = until[:10] + "T00:00:00+07:00"
        kpi = next((r for r in self.kpi_days(until[:10]) if r["work"] == "Screening" and "checked" in r), None)
        # Laporan sudah pernah dikirim hari ini: angka harian Image Review tidak bisa dipotong per jam.
        if kpi is None or since > midnight:
            return {**counts, "missed": 0}
        local = self.count_marks(midnight, until)
        later = self.count_marks(kpi["at"], until)
        full = {status: kpi[status] + later[status] for status in ("checked", "revision")}
        missed = sum(full.values()) - sum(local.values())
        if missed <= 0:
            return {**counts, "missed": 0}
        return {**{s: counts[s] - local[s] + full[s] for s in full}, "missed": missed}

    def count_revised(self, since: str, until: str) -> int:
        """Item yang kamu tandai Sudah diupload atau Sudah difoto dalam rentang waktu. Satu item dihitung sekali."""
        with self._connect() as db:
            return db.execute(
                "SELECT COUNT(*) FROM (SELECT MIN(at) AS at FROM"
                " (SELECT item_id, at FROM image_done UNION ALL SELECT item_id, at FROM photo_done) GROUP BY item_id)"
                " WHERE at > ? AND at <= ?",
                (since, until),
            ).fetchone()[0]

    def d2d_revised(self) -> int:
        """Audit DB untuk laporan D2D: item yang selesai direvisi.

        Angka Revisi kelar di Image Review dipakai kalau terbaca hari ini, karena catatan extension bisa lebih
        atau kurang darinya. Yang ditandai setelah halaman itu terakhir terbaca ditambahkan dari catatan extension.
        """
        since, until = self.d2d_window()
        counted = self.count_revised(since, until)
        midnight = until[:10] + "T00:00:00+07:00"
        kpi = max((r for r in self.kpi_days(until[:10]) if "revised" in r), key=lambda r: r["at"], default=None)
        # Laporan sudah pernah dikirim hari ini: angka harian Image Review tidak bisa dipotong per jam.
        if kpi is None or since > midnight:
            return counted
        return counted - self.count_revised(midnight, until) + kpi["revised"] + self.count_revised(kpi["at"], until)

    def weekly_accuracy(self, since: str, until: str) -> dict[str, dict[str, int]]:
        """Keputusanmu atas saran dalam rentang waktu, per kategori. Ditolak = saran salah."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT p.category, p.status AS guess, l.status AS mark, l.source, a.reviewed FROM predictions p"
                " LEFT JOIN labels l USING (item_id) LEFT JOIN dismissed d USING (item_id)"
                " LEFT JOIN auto_marks a USING (item_id)"
                " WHERE COALESCE(l.created_at, d.created_at) >= ? AND COALESCE(l.created_at, d.created_at) < ?",
                (since, until),
            ).fetchall()
        result: dict[str, dict[str, int]] = {}
        for r in rows:
            entry = result.setdefault(r["category"], {"match": 0, "wrong": 0, "unsure": 0, "approved": 0, "unread": 0})
            if r["source"] == "otomatis" and r["reviewed"] != 1:
                # Yang belum kamu cek bukan bukti sarannya tepat.
                entry["wrong" if r["reviewed"] == -1 else "unread"] += 1
            elif r["guess"] == "ragu":
                entry["unsure"] += 1
            elif r["mark"] == r["guess"]:
                entry["match"] += 1
                entry["approved"] += r["source"] != "sendiri"
            else:
                entry["wrong"] += 1
        return result

    def d2d_window(self) -> tuple[str, str]:
        """Sejak laporan D2D terakhir (atau awal hari ini) sampai sekarang."""
        now = _now()
        since = self.get_meta(D2D_LAST_REPORT_KEY) or now[:10] + "T00:00:00+07:00"
        return since, now

    def set_dismissed(self, item_id: int, dismissed: bool) -> None:
        """Saran yang kamu tolak dari riwayat: hilang dari antrean, tercatat di laporan."""
        with self._connect() as db:
            if dismissed:
                db.execute("INSERT OR REPLACE INTO dismissed VALUES (?,?)", (item_id, _now()))
            else:
                db.execute("DELETE FROM dismissed WHERE item_id=?", (item_id,))

    def dismissed_count(self) -> int:
        with self._connect() as db:
            return db.execute(
                "SELECT COUNT(*) FROM dismissed d JOIN predictions p USING (item_id) WHERE p.version=?",
                (RULES_VERSION,),
            ).fetchone()[0]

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

    def requests_today(self, claude: Optional[bool] = None) -> int:
        """Semua request hari ini, atau hanya milik Claude / hanya milik Gemini."""
        query = "SELECT COUNT(*) FROM requests WHERE day=?"
        if claude is not None:
            query += " AND model LIKE 'claude-%'" if claude else " AND model NOT LIKE 'claude-%'"
        with self._connect() as db:
            return db.execute(query, (_now()[:10],)).fetchone()[0]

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
    if approved := sum(r["source"] == "saran" for r in everything):
        lines.append(f"Saran yang kamu setujui: **{approved} item**")
    if automatic := sum(r["source"] == "otomatis" for r in everything):
        lines.append(f"Checked otomatis: **{automatic} item**")
    dismissed = store.dismissed_count()
    if dismissed:
        lines.append(f"Saran Revision yang kamu tolak di riwayat: **{dismissed} item**")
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
        by_category: dict[str, list[sqlite3.Row]] = {}
        for r in rows:
            by_category.setdefault(r["category"], []).append(r)
        if len(by_category) > 1:
            for category, group in sorted(by_category.items()):
                checked = [r for r in group if r["status"] == "checked"]
                wrong = sum(r["label"] == "revision" for r in checked)
                lines.append(
                    f"• {category}: cocok {sum(r['status'] == r['label'] for r in group)}/{len(group)},"
                    f" kelolosan {wrong}/{len(checked)}"
                )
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


WEEKLY_KEY = "ringkasan_mingguan"
WEEKLY_MIN_ITEMS = 20
WEEKLY_DROP_POINTS = 10


def weekly_report(store: SkimStore, now: datetime) -> str:
    """Akurasi Senin-Minggu pekan lalu, dibanding pekan sebelumnya. Kosong kalau tidak ada datanya."""
    monday = (now - timedelta(days=now.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    starts = [(monday - timedelta(days=7 * n)).isoformat(timespec="seconds") for n in (2, 1, 0)]
    before = store.weekly_accuracy(starts[0], starts[1])
    week = store.weekly_accuracy(starts[1], starts[2])
    if not week:
        return ""
    first, last = monday - timedelta(days=7), monday - timedelta(days=1)
    lines = [f"**📊 Akurasi skim {first:%d/%m}-{last:%d/%m}**"]
    for category, r in sorted(week.items()):
        sure = r["match"] + r["wrong"]
        unread = f", {r['unread']} otomatis belum dicek" if r["unread"] else ""
        if not sure:
            lines.append(f"- {category}: {r['unsure']} ragu{unread}")
            continue
        percent = 100 * r["match"] / sure
        text = f"- {category}: {r['match']} dari {sure} saran tepat ({percent:.0f}%), {r['unsure']} ragu{unread}"
        old = before.get(category)
        old_sure = old["match"] + old["wrong"] if old else 0
        if min(sure, old_sure) >= WEEKLY_MIN_ITEMS:
            drop = 100 * old["match"] / old_sure - percent
            if drop >= WEEKLY_DROP_POINTS:
                text += f" ⚠️ turun {drop:.0f} poin"
        elif sure < WEEKLY_MIN_ITEMS:
            text += ", datanya masih sedikit"
        lines.append(text)
    approved = sum(r["approved"] for r in week.values())
    lines.append(f"-# Tepat = kamu setujui ({approved}) atau tandai sama. Salah = kamu tolak atau tandai beda.")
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


class ImageJudge:
    """Menilai satu batch gambar dengan mesin terpilih. Tidak pindah mesin di tengah sesi."""

    def __init__(
        self,
        engines: dict[str, list[tuple[int, object, str]]],
        store: SkimStore,
        rules_path: Path,
        cooldown_remaining: Callable[[int, str], float],
        record_failure: Callable[[int, str, Exception], None],
        max_requests_per_day: int,
    ) -> None:
        # nama mesin -> urutan (nomor key, client, model) yang boleh dicoba
        self.engines = {name: targets for name, targets in engines.items() if targets}
        self.engine = next(iter(self.engines), "")
        self._store = store
        self._rules_path = rules_path
        self._cooldown_remaining = cooldown_remaining
        self._record_failure = record_failure
        self._max_requests = max_requests_per_day
        self.facts: dict[int, ImageFacts] = {}
        # Nama yang benar-benar selesai dicek, syarat untuk Checked otomatis.
        self.names_ok: set[int] = set()
        self._layouts: dict[int, Optional[str]] = {}

    @property
    def batch_size(self) -> int:
        return HAIKU_BATCH_SIZE if self.engine == "haiku" else BATCH_SIZE

    @property
    def parallel(self) -> int:
        return HAIKU_PARALLEL if self.engine == "haiku" else 1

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
                        parts = [types.Part.from_bytes(data=data, mime_type=mime)]
                        if item.kind == "merch":
                            # Merch tidak berupa kolase, jadi cukup gambar utama dan warna latarnya.
                            self.facts[item.item_id] = ImageFacts(
                                has_black_bars(data), orange=measure_orange(data)
                            )
                            return parts
                        self.facts[item.item_id] = ImageFacts(
                            has_black_bars(data), *measure_backdrop(data), paper=is_plain_paper(data)
                        )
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

    async def _ask(self, rules_file: str, parts: list[types.Part]) -> Optional[str]:
        """Pengecekan tambahan. None kalau gagal: saran utama tetap jalan tanpa hasilnya."""
        haiku = self.engine == "haiku"
        config = types.GenerateContentConfig(
            system_instruction=self._rules_path.with_name(rules_file).read_text(encoding="utf-8"),
            temperature=0.0,
            response_mime_type="application/json",
        )
        limit = self._max_requests * (BATCH_SIZE // self.batch_size)
        for key_index, client, model in self.engines.get(self.engine, []):
            if self._cooldown_remaining(key_index, model) > 0:
                continue
            if self._store.requests_today(claude=haiku) >= limit:
                return None
            try:
                response = await asyncio.wait_for(
                    client.aio.models.generate_content(
                        model=model, contents=[types.Content(role="user", parts=parts)], config=config
                    ),
                    timeout=90,
                )
            except Exception as error:
                self._store.record_request(model, False, 0)
                self._record_failure(key_index, model, error)
                print(f"[SKIM] cek tambahan {model} gagal: {type(error).__name__}")
                continue
            usage = response.usage_metadata
            self._store.record_request(
                model, True, 0,
                (usage.prompt_token_count or 0) if usage else 0,
                (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0) if usage else 0,
            )
            return response.text or ""
        return None

    async def check_names(self, items: list[SkimItem]) -> dict[int, item_names.NameIssue]:
        """Typo judul seri, hanya dari teks nama, jadi satu permintaan cukup untuk satu halaman."""
        names = self._store.item_names() + [i.name for i in items]
        known = item_names.known_series(names)
        chunks = [items[k : k + item_names.CHUNK] for k in range(0, len(items), item_names.CHUNK)]
        answers = await asyncio.gather(*(
            self._ask(NAME_RULES_FILE, [types.Part.from_text(text="\n".join(f"{i.item_id}: {i.name}" for i in chunk))])
            for chunk in chunks
        ))
        found: dict[int, item_names.NameIssue] = {}
        for chunk, answer in zip(chunks, answers):
            if _is_json_list(answer):
                self.names_ok.update(i.item_id for i in chunk)
            found.update(item_names.parse_claims(answer or "", {i.item_id: i.name for i in chunk}, names))
        for item in items:
            if issue := item_names.near_known(item.name, known):
                found[item.item_id] = issue
        return found

    async def view_gallery(self, urls: list[str], main_url: str, layout: str) -> Optional[tuple[str, list[str]]]:
        """(isi panel kecil kedua gambar utama, isi tiap gambar lain), atau None kalau gagal dilihat.

        Panel kecil kedua ikut dinilai lagi: di antara 17 panel yang awalnya disebut "samping",
        6 ternyata foto belakang (uji 23 Des). Kalau dibiarkan, saran Revision-nya salah.
        """
        main, *images = await self._read_images([main_url, *urls])
        own = second_panel(main) if main and layout != "tidak" else None
        images = [small for image in images if image and (small := shrink_image(image))]
        if not images or own is None and layout != "tidak":
            return None
        if own:
            images.insert(0, own)
        views = parse_gallery(await self._ask(GALLERY_RULES_FILE, numbered_images(images)) or "", len(images))
        if views is None:
            return None
        return (views[0], views[1:]) if own else ("", views)

    async def view_merch_gallery(self, urls: list[str], item: SkimItem) -> Optional[list[str]]:
        """Isi tiap gambar lain merch, dibandingkan dengan gambar utamanya. None kalau gagal dilihat."""
        main, *others = [data and shrink_image(data) for data in await self._read_images([item.image_url, *urls])]
        images = [image for image in others if image]
        if not main or not images:
            return None
        parts = [types.Part.from_text(text=f"nama item: {item.name}"), *numbered_images([main, *images])]
        views = parse_gallery(
            await self._ask(MERCH_GALLERY_RULES_FILE, parts) or "", len(images) + 1, MERCH_GALLERY_VIEWS
        )
        return views[1:] if views else None

    async def sort_photos(self, name: str, image_url: str, photos: list[bytes]) -> Optional[list[dict]]:
        """Isi, versi, dan letak kepala tiap calon foto kolase. None kalau gagal dilihat."""
        main = (await self._read_images([image_url]))[0]
        images = [data and shrink_image(data) for data in [main, *photos]]
        if not all(images):
            return None
        parts = [types.Part.from_text(text=f"nama item: {name}"), *numbered_images(images)]
        return parse_photos(await self._ask(COLLAGE_RULES_FILE, parts) or "", len(images))

    async def _read_images(self, urls: list[str]) -> list[Optional[bytes]]:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            return list(await asyncio.gather(*(self._read_image(session, url) for url in urls)))

    async def _read_image(self, session: aiohttp.ClientSession, url: str) -> Optional[bytes]:
        # Ukuran penuh dulu: di thumbnail, arah badan di panel kecil sering tidak terbaca.
        for address in dict.fromkeys((url.replace("/thumbnail/", "/", 1), url)):
            try:
                async with session.get(address, allow_redirects=False) as response:
                    if response.status != 200:
                        continue
                    data = await response.content.read(MAX_IMAGE_BYTES + 1)
                    while len(data) <= MAX_IMAGE_BYTES and not response.content.at_eof():
                        data += await response.content.read(MAX_IMAGE_BYTES + 1 - len(data))
            except (aiohttp.ClientError, asyncio.TimeoutError):
                continue
            if len(data) <= MAX_IMAGE_BYTES:
                return data
        return None

    async def __call__(self, items: list[SkimItem]) -> tuple[dict[int, AnyObservation], str]:
        """Satu batch harus satu jenis aturan (figure/mini atau merch)."""
        kind = items[0].kind if items else "figure"
        if any(item.kind != kind for item in items):
            raise ValueError("batch skim mencampur jenis kategori")
        merch = kind == "merch"
        schema, rules_file = KIND_SCHEMAS[kind]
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

        haiku = self.engine == "haiku"
        rules_path = self._rules_path.with_name(rules_file) if rules_file else self._rules_path
        rules = rules_path.read_text(encoding="utf-8")
        config = types.GenerateContentConfig(
            # Untuk Haiku, format di prompt lebih cepat dan hemat daripada skema.
            system_instruction=rules + (json_format_prompt(schema) if haiku else ""),
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=None if haiku else list[schema],
            media_resolution=types.MediaResolution.MEDIA_RESOLUTION_MEDIUM,
        )
        timeout = 120 if haiku else 90
        # Batasnya dihitung per 10 item, jadi panggilan kecil Haiku dapat jatah lebih banyak.
        limit = self._max_requests * (BATCH_SIZE // self.batch_size)
        for key_index, client, model in self.engines.get(self.engine, []):
            if self._cooldown_remaining(key_index, model) > 0:
                continue
            if self._store.requests_today(claude=haiku) >= limit:
                raise QuotaExhausted("jatah request skim hari ini habis")
            try:
                response = await asyncio.wait_for(
                    client.aio.models.generate_content(
                        model=model,
                        contents=[types.Content(role="user", parts=parts)],
                        config=config,
                    ),
                    timeout=timeout,
                )
            except Exception as error:
                self._store.record_request(model, False, 0)
                self._record_failure(key_index, model, error)
                print(f"[SKIM] {model} key #{key_index + 1} gagal: {type(error).__name__}")
                continue
            usage = response.usage_metadata
            seen = {
                item_id: found if merch else correct_layout(found, self._layouts.get(item_id))
                for item_id, found in _parse_observations(response.text or "", expected, schema).items()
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


def shrink_image(data: bytes) -> Optional[bytes]:
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as source:
            image = source.convert("RGB")
        image.thumbnail((GALLERY_SIZE, GALLERY_SIZE))
        buffer = io.BytesIO()
        image.save(buffer, "JPEG", quality=85)
        return buffer.getvalue()
    except Exception:
        return None


def second_panel(data: bytes) -> Optional[bytes]:
    """Panel kanan bawah kolase. Letaknya hampir sama di kedua susunan template Kyou."""
    try:
        from PIL import Image

        with Image.open(io.BytesIO(data)) as source:
            image = source.convert("RGB")
        width, height = image.size
        measured = divider_layout(data)
        box = (0.503, 0.672, 1, 1) if measured == "atas_besar" else (0.672, 0.503, 1, 1)
        panel = image.crop((round(width * box[0]), round(height * box[1]), width, height))
        scale = max(1, 480 // max(1, panel.width))
        panel = panel.resize((panel.width * scale, panel.height * scale))
        buffer = io.BytesIO()
        panel.save(buffer, "JPEG", quality=88)
    except Exception:
        return None
    return shrink_image(buffer.getvalue())


def _is_json_list(text: Optional[str]) -> bool:
    try:
        return bool(text) and isinstance(json.loads(text[text.find("[") : text.rfind("]") + 1]), list)
    except json.JSONDecodeError:
        return False


def numbered_images(images: list[bytes]) -> list[types.Part]:
    parts: list[types.Part] = []
    for number, image in enumerate(images, 1):
        parts += [types.Part.from_text(text=f"gambar {number}:"), types.Part.from_bytes(data=image, mime_type="image/jpeg")]
    return parts


def parse_gallery(text: str, count: int, allowed: Iterable[str] = GALLERY_VIEWS) -> Optional[list[str]]:
    """Jawaban harus lengkap satu per gambar, supaya "tidak ada foto belakang" bisa dipercaya."""
    try:
        raw = json.loads(text[text.find("[") : text.rfind("]") + 1])
        views = {int(r["nomor"]): r["isi"] for r in raw}
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None
    if set(views) != set(range(1, count + 1)) or not set(allowed).issuperset(views.values()):
        return None
    return [views[n] for n in range(1, count + 1)]


def parse_photos(text: str, count: int) -> Optional[list[dict]]:
    """Hasil pemilahan foto tanpa gambar 1 (pembanding dari kyou.id). None kalau tidak lengkap."""
    views = parse_gallery(text, count)
    if views is None:
        return None
    raw = {int(r["nomor"]): r for r in json.loads(text[text.find("[") : text.rfind("]") + 1])}

    def percent(value: object, default: float) -> float:
        return min(100.0, max(0.0, float(value))) / 100 if type(value) in (int, float) else default

    return [
        {
            "view": views[n - 1],
            "version": raw[n].get("versi") if raw[n].get("versi") in ("cocok", "beda") else "ragu",
            "top": percent(raw[n].get("atas"), 0.0),
            "center": percent(raw[n].get("tengah"), 0.5),
        }
        for n in range(2, count + 1)
    ]


def clean_gallery(raw: object, main_url: str) -> list[str]:
    """Alamat gambar dari extension: hanya CDN Kyou, tanpa gambar utama dan tanpa kembar."""
    found: dict[str, str] = {}
    for url in raw if isinstance(raw, list) else []:
        parsed = urlparse(url) if isinstance(url, str) and len(url) < 500 else None
        if not parsed or parsed.scheme != "https" or parsed.netloc != "kyoucdn.id" or "/items/" not in parsed.path:
            continue
        name = parsed.path.rsplit("/", 1)[-1]
        if name != urlparse(main_url).path.rsplit("/", 1)[-1]:
            found.setdefault(name, f"https://kyoucdn.id{parsed.path}")
    return list(found.values())


def correct_layout(seen: Observation, measured: Optional[str]) -> Observation:
    """Gemini kadang menukar kedua susunan. Garis pembatas lebih bisa dipercaya."""
    if measured and seen.kolase in ("kiri_besar", "atas_besar"):
        return seen.model_copy(update={"kolase": measured})
    return seen


def json_format_prompt(model: type[BaseModel] = Observation) -> str:
    schema = model.model_json_schema()
    lines = []
    for name, field in schema["properties"].items():
        if "$ref" in field:
            field = schema["$defs"][field["$ref"].split("/")[-1]]
        lines.append(f"{name}: " + ("|".join(field["enum"]) if "enum" in field else field["type"]))
    return (
        "\n\nJawab HANYA dengan array JSON satu baris tanpa pagar kode, satu objek per item_id,"
        " semua kunci wajib:\n" + "\n".join(lines) + '\n"catatan" maksimal 8 kata.'
    )


def _parse_observations(
    text: str, expected: set[int], model: type[BaseModel] = Observation
) -> dict[int, AnyObservation]:
    try:
        # Kadang ada teks atau pagar kode di sekitar array.
        raw_items = json.loads(text[text.find("[") : text.rfind("]") + 1])
    except json.JSONDecodeError:
        return {}
    found: dict[int, AnyObservation] = {}
    duplicated: set[int] = set()
    for raw in raw_items if isinstance(raw_items, list) else []:
        try:
            seen = model.model_validate(raw)
        except ValueError:
            continue
        if seen.item_id in found:
            duplicated.add(seen.item_id)
        if seen.item_id in expected:
            found[seen.item_id] = seen
    # ID dobel berarti gambarnya tertukar, jadi jangan dipercaya.
    return {item_id: seen for item_id, seen in found.items() if item_id not in duplicated}


Judge = Callable[[list[SkimItem]], Awaitable[tuple[dict[int, AnyObservation], str]]]


class SkimAgent:
    def __init__(self, store: SkimStore, judge: Judge, token: str) -> None:
        self.store = store
        self._judge = judge
        self._shop = figure_shop.FigureShop()
        self._facts: dict[int, ImageFacts] = getattr(judge, "facts", {})
        self.mode = "bayangan"
        self.target_category = ""
        self.target_url = ""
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
        # Typo judul seri: item_id -> task yang mengecek halaman tempat item itu berada.
        self._name_tasks: dict[int, asyncio.Task] = {}
        # Figure yang menunggu extension membaca gambar lain di halaman itemnya.
        self._gallery: dict[int, tuple[float, SkimItem, AnyObservation, ImageFacts, Optional[item_names.NameIssue]]] = {}
        self._gallery_tasks: set[asyncio.Task] = set()
        # Uji lokasi: hanya stoknya yang dibaca, saran dan tandanya tidak berubah.
        self._survey: dict[int, SkimItem] = {}
        self._survey_raw = False  # catat teks mentah tabelnya, hanya untuk uji lokasi
        self._survey_problem = ""
        # Checked otomatis: "" mati, "uji" uji kering, "checked" benar-benar ditandai.
        self.auto = ""
        self.auto_message = ""
        self.auto_marks = auto_mark.AutoMarks(store, _now, RULES_VERSION)
        self._auto_failures = 0
        # Kategori berikutnya kalau beberapa kategori dijalankan berurutan.
        self.upcoming: list[str] = []
        self._category_limit = 0
        self._next_task: Optional[asyncio.Task] = None
        self.follows = ""
        # Mesin -> penilai lain untuk pendapat kedua figure (diisi bot).
        self.second_judges: dict[str, Judge] = {}
        self._second: deque[tuple[SkimItem, Optional[Gallery]]] = deque()
        self._second_task: Optional[asyncio.Task] = None
        self._worker: Optional[asyncio.Task] = None
        self._runner: Optional[web.AppRunner] = None

    # ---- kontrol dari Discord ----
    def start_session(
        self, limit: int, include_marked: bool, mode: str = "bayangan", category: str = "", stock: str = "",
        auto: str = "",
    ) -> None:
        """Dengan `category`, extension membuka tab Yukinoshita sendiri di filter itu."""
        self.follows = ""
        self.mode = mode
        self.target_category = category
        self.target_url = search_url(category, stock or default_stock(category)) if category else ""
        self._queue.clear()
        self._queued_ids.clear()
        self._name_tasks.clear()
        self.limit = limit
        self.include_marked = include_marked
        self.accepted = self.judged = 0
        self.message = "menunggu halaman kyou.id"
        self._end_message = "selesai, batas item tercapai"
        self.auto = auto if mode == "saran" and category in auto_mark.CATEGORIES else ""
        self.auto_message = ""
        self._auto_failures = 0
        self._second.clear()
        self.session_id = secrets.token_hex(4)
        self.active = True

    def stop_session(self, message: str = "dihentikan") -> None:
        self.active = False
        self.upcoming = []
        self._queue.clear()
        self._queued_ids.clear()
        self.message = message

    def start_sessions(self, categories: list[str], limit: int, include_marked: bool, auto: str = "") -> None:
        """Beberapa kategori berurutan di mode saran. `limit` berlaku untuk tiap kategori."""
        self.start_session(limit, include_marked, "saran", categories[0], "", auto)
        self.upcoming = list(categories[1:])
        self._category_limit = limit  # `limit` sendiri mengecil kalau halamannya habis lebih dulu

    def _finish_session(self, message: str) -> None:
        """Selesai wajar: lanjut ke kategori berikutnya kalau ada. Dihentikan atau error tidak lewat sini."""
        upcoming = self.upcoming
        self.stop_session(message)
        if upcoming:
            self.upcoming = upcoming
            self._next_task = asyncio.create_task(self._start_next(self.session_id))

    async def _start_next(self, session_id: str) -> None:
        # Figure: tunggu gambar lain dan pendapat kedua selesai, karena sesi baru mengosongkannya.
        deadline = time.monotonic() + NEXT_CATEGORY_WAIT
        while time.monotonic() < deadline and (
            self._gallery or self._gallery_tasks or self._second or self._second_task and not self._second_task.done()
        ):
            await asyncio.sleep(1)
        if self.active or self.session_id != session_id or not self.upcoming:
            return  # dihentikan atau diganti selama menunggu
        self.start_sessions(self.upcoming, self._category_limit, self.include_marked, self.auto)
        self.follows = session_id

    def clear_gallery(self) -> None:
        self._gallery.clear()
        self._survey.clear()

    def start_survey(self, sample: int = 0) -> int:
        """Baca stok saran foto fisik yang sudah kamu putuskan. Mengembalikan jumlah halaman yang akan dibuka.

        `sample` = hanya sekian item, dibagi rata antara yang kemarin kosong, terbaca sebagian, dan terbaca lengkap.
        """
        missed, agreed = self.store.survey_items()
        if sample:
            kinds: dict[object, list[int]] = {}
            for item in (*missed, *agreed):
                kinds.setdefault(self.store.stock_state(item.item_id), []).append(item.item_id)
            turns = [n for group in itertools.zip_longest(*kinds.values()) for n in group if n is not None]
            chosen = set(turns[:sample])
            missed, agreed = ([i for i in group if i.item_id in chosen] for group in (missed, agreed))
        (self.store.folder / SURVEY_LOG).unlink(missing_ok=True)
        groups = {"meleset": [i.item_id for i in missed], "setuju": [i.item_id for i in agreed]}
        self.store.set_meta("survey", json.dumps(groups))
        self._survey = {item.item_id: item for item in (*missed, *agreed)}
        self._survey_problem, self._survey_raw = "", True
        return len(self._survey)

    def start_locating(self) -> int:
        """Baca lokasi barang di daftar foto yang belum terbaca atau sudah lama. Tandanya tidak berubah."""
        if not self._survey:
            self._survey = {
                i["itemId"]: SkimItem(i["itemId"], i["name"], i["url"], i["imageUrl"], i["imageCount"], i["category"])
                for i in self.store.photo_list() if i["stale"] and not i["done"]
            }
            self._survey_problem, self._survey_raw = "", False
        return len(self._survey)

    # ---- Checked otomatis ----
    def stop_auto(self, message: str) -> int:
        """Matikan sampai dinyalakan lagi lewat /skim. Item yang masih antre kembali menunggu persetujuan."""
        self.auto = ""
        self.auto_message = message
        self.upcoming = []
        self._second.clear()
        return self.auto_marks.cancel(message)

    def second_judge(self) -> Optional[Judge]:
        engine = getattr(self._judge, "engine", "")
        return next((judge for name, judge in self.second_judges.items() if name != engine), None)

    def _consider_auto(self, item: SkimItem, verdict: Verdict, gallery: Optional[Gallery] = None) -> None:
        """Hanya Checked yang tanpa keraguan. Yang lain tetap di daftar persetujuan."""
        if (
            not self.auto
            or verdict.status != "checked"
            or verdict.manual
            or item.image_count < 2
            or item.category != self.target_category
            or item.item_id not in getattr(self._judge, "names_ok", ())
        ):
            return
        if item.kind != "figure":
            self.auto_marks.add(item, self.session_id, self.auto == "checked")
        elif self.second_judge():
            self._second.append((item, gallery))
            if self._second_task is None or self._second_task.done():
                self._second_task = asyncio.create_task(self._second_opinion())

    async def _second_opinion(self) -> None:
        """Figure: mesin lain menilai ulang tanpa tahu hasil pertama. Tidak setuju atau gagal = manual."""
        while self._second and (judge := self.second_judge()):
            await asyncio.sleep(SECOND_WAIT_SECONDS)  # kumpulkan dulu supaya hemat permintaan
            batch = [self._second.popleft() for _ in range(min(BATCH_SIZE, len(self._second)))]
            if not batch:
                continue  # dihentikan selama menunggu
            session, live = self.session_id, self.auto == "checked"
            for attempt in range(SECOND_RETRIES + 1):
                try:
                    seen, _ = await judge([item for item, _ in batch])
                    break
                except ModelsBusy:
                    seen = {}
                    if attempt < SECOND_RETRIES:
                        await asyncio.sleep(SECOND_WAIT_SECONDS)
                except Exception as error:
                    print(f"[SKIM] pendapat kedua gagal: {type(error).__name__}")
                    seen = {}
                    break
            facts = getattr(judge, "facts", {})
            for item, gallery in batch:
                fact = facts.pop(item.item_id, ImageFacts())
                agreed = decide(item, seen.get(item.item_id), fact, gallery).status == "checked"
                # Sesi bisa dihentikan atau diganti selama menunggu jawaban.
                if agreed and self.auto and self.session_id == session:
                    self.auto_marks.add(item, session, live)

    def _auto_was_wrong(self, item_id: int) -> None:
        if self.auto != "uji" and self.auto_marks.state(item_id) == "ditandai":
            self.stop_auto(f"dimatikan karena #{item_id} ternyata salah")

    async def _handle_auto(self, request: web.Request) -> web.Response:
        """Hasil tab pekerja untuk satu item otomatis, atau tanda lama yang ditemukan di item yang kamu setujui."""
        payload = await _read_json(request)
        item_id = payload.get("itemId")
        if type(item_id) is not int:
            return web.json_response({"error": "itemId tidak valid"}, status=400)
        message = str(payload.get("message") or "")[:200]
        found = payload.get("mark") in ("checked", "revision")
        if found:
            self.auto_marks.set_site_mark(item_id, payload["mark"])
        if self.auto_marks.state(item_id) == "antre":
            if found:
                self.auto_marks.set_state(item_id, "batal", "sudah punya tanda")
            elif payload.get("ok") is True:
                self.auto_marks.set_state(item_id, "ditandai")
                self._auto_failures = 0
            else:
                self.auto_marks.set_state(item_id, "gagal", message)
                self._auto_failures += 1
                if payload.get("closed") is True:
                    self.stop_auto("jendela penanda Yukinoshita ditutup")
                elif self._auto_failures >= auto_mark.MAX_FAILURES:
                    self.stop_auto(f"dihentikan setelah {self._auto_failures} kali gagal: {message}")
        return web.json_response(self._state())

    async def _handle_review(self, request: web.Request) -> web.Response:
        """Item otomatis yang sudah kamu cek di riwayat."""
        payload = await _read_json(request)
        ids, good = payload.get("itemIds"), payload.get("ok")
        if not isinstance(ids, list) or not all(type(i) is int for i in ids) or len(ids) > 500 or type(good) is not bool:
            return web.json_response({"error": "itemIds tidak valid"}, status=400)
        self.auto_marks.review(ids, good)
        if not good:
            for item_id in ids:
                self._auto_was_wrong(item_id)
        return web.json_response(self._state())

    def _next_gallery(self) -> Optional[dict]:
        """Halaman item berikutnya untuk dibuka extension, satu per satu."""
        for item_id, (since, item, *_) in list(self._gallery.items()):
            if time.monotonic() - since > GALLERY_MAX_AGE:
                del self._gallery[item_id]
                continue
            return {
                "itemId": item_id, "url": item.url, "imageUrl": item.image_url, "imageCount": item.image_count,
                "stock": LOCATION_RULE and item.kind == "merch",
            }
        for item_id, item in self._survey.items():
            return {
                "itemId": item_id, "url": item.url, "imageUrl": item.image_url, "imageCount": item.image_count,
                "stock": True, "survey": True,
            }
        return None

    def status_text(self) -> str:
        connected = time.monotonic() - self.last_seen < 15 if self.last_seen else False
        label = ENGINE_LABELS.get(getattr(self._judge, "engine", ""), "")
        engine = f", mesin {label}" if label else ""
        return (
            f"**Skim:** {'🟢 aktif' if self.active else '⚪ mati'}, mode {self.mode}{engine} ({self.message})\n"
            f"**Extension:** {'terhubung' if connected else 'belum terhubung'}\n"
            f"**Sesi ini:** {self.judged}/{self.accepted} dinilai, batas {self.limit}\n"
            + (f"**Berikutnya:** {', '.join(self.upcoming)}\n" if self.upcoming else "")
            + (f"**Membaca lokasi barang:** {len(self._survey)} halaman lagi\n" if self._survey else "")
            + (f"**Membaca lokasi barang:** {self._survey_problem}\n" if self._survey_problem else "")
            + self.store.survey_report()
            +            f"**Request AI hari ini:** {self.store.requests_today()}\n"
            + "**Tandamu sejak laporan D2D terakhir:** {revision} Revision (Screening), {checked} Checked (Skim Image)".format(
                **self.store.d2d_counts()
            )
            + "".join(
                f"\n**Contoh {row['category']}:** {row['checked']} Checked, {row['revision']} Revision"
                for row in self.store.sample_counts()
            )
            + self.auto_marks.summary()
            + (f"\n- Terakhir {self.auto_message}" if self.auto_message else "")
        )

    # ---- server lokal ----
    async def start(self) -> None:
        app = web.Application(middlewares=[self._guard], client_max_size=16 * 1024 * 1024)
        app.router.add_get("/skim/status", self._handle_status)
        app.router.add_post("/skim/items", self._handle_items)
        app.router.add_post("/skim/label", self._handle_label)
        app.router.add_get("/skim/history", self._handle_history)
        app.router.add_post("/skim/suggestions", self._handle_suggestions)
        app.router.add_post("/skim/stop", self._handle_stop)
        app.router.add_post("/skim/dismiss", self._handle_dismiss)
        app.router.add_post("/skim/dashboard", self._handle_dashboard)
        app.router.add_post("/skim/gallery", self._handle_gallery)
        app.router.add_post("/skim/auto", self._handle_auto)
        app.router.add_post("/skim/review", self._handle_review)
        app.router.add_get("/skim/revisi", self._handle_revisi)
        app.router.add_get("/skim/figures", self._handle_figures)
        app.router.add_post("/skim/sortPhotos", self._handle_sort_photos)
        app.router.add_post("/skim/shop", self._handle_shop)
        app.router.add_post("/skim/queue", self._handle_queue)
        app.router.add_post("/skim/savePhoto", self._handle_save_photo)
        app.router.add_post("/skim/photoDone", self._handle_photo_done)
        app.router.add_post("/skim/square", self._handle_square)
        app.router.add_post("/skim/squareCheck", self._handle_square_check)
        app.router.add_post("/skim/locate", self._handle_locate)
        # Antrean dari sebelum bot mati tidak dilanjutkan diam-diam.
        self.auto_marks.cancel("bot dimulai ulang")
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
            "targetCategory": self.target_category,
            "targetUrl": self.target_url,
            "gallery": self._next_gallery(),
            "follows": self.follows,
            "upcoming": self.upcoming,
            "auto": self.auto,
            "autoMark": self.auto_marks.next(),
        }

    async def _handle_status(self, request: web.Request) -> web.Response:
        return web.json_response(self._state())

    async def _handle_items(self, request: web.Request) -> web.Response:
        payload = await _read_json(request)
        raw_items = payload.get("items")
        if not isinstance(raw_items, list):
            return web.json_response({"error": "items wajib berupa daftar"}, status=400)
        if self.active and self.mode == "belajar":
            self._learn(raw_items[:100])
        elif self.active:
            for raw in raw_items[:100]:
                item = parse_item(raw)
                if item is None or item.item_id in self._queued_ids:
                    continue
                # Bayangan: item yang keburu ditandai sebelum terbaca tetap berguna sebagai pembanding.
                compare = self.mode == "bayangan" and self.store.has_own_label(item.item_id)
                if raw.get("marked") and not self.include_marked and not compare:
                    continue
                if item.preorder and item.kind == "merch" and not judged_as_po(item):
                    # Merch PO belum ada barangnya untuk difoto. Hanya PO_CATEGORIES yang dinilai, dengan aturan 1:1.
                    continue
                if self.accepted >= self.limit:
                    break
                if self.store.has_prediction(item):
                    continue
                self._queued_ids.add(item.item_id)
                self._queue.append(item)
                self.auto_marks.set_site_mark(item.item_id, str(raw.get("markStatus") or "") if raw.get("marked") else "")
                self.accepted += 1
            self._start_name_check()
            self._wake.set()
        return web.json_response(self._state())

    def _start_name_check(self) -> None:
        check = getattr(self._judge, "check_names", None)
        fresh = [i for i in self._queue if i.item_id not in self._name_tasks]
        if check and fresh:
            task = asyncio.create_task(check(fresh))
            self._name_tasks.update({i.item_id: task for i in fresh})

    async def _name_issue(self, item: SkimItem) -> Optional[item_names.NameIssue]:
        task = self._name_tasks.get(item.item_id)
        if task is None:
            return None
        try:
            return (await asyncio.shield(task)).get(item.item_id)
        except Exception as error:
            print(f"[SKIM] cek nama gagal: {type(error).__name__}")
            return None

    async def _handle_gallery(self, request: web.Request) -> web.Response:
        """Alamat gambar lain satu item, dibaca extension dari halaman itemnya."""
        payload = await _read_json(request)
        item_id = payload.get("itemId")
        if type(item_id) is not int:
            return web.json_response({"error": "itemId tidak valid"}, status=400)
        waiting = self._gallery.pop(item_id, None)
        if payload.get("stopSurvey") is True:
            self._survey.clear()
        elif item_id in self._survey and "stock" in payload and not isinstance(payload.get("raw"), dict):
            self._survey.clear()
            self._survey_problem = "berhenti, extension di Chrome masih versi lama. Muat ulang extension, lalu ulangi."
        elif self._survey.pop(item_id, None) and not waiting and "stock" in payload:
            found = parse_stock(payload.get("stock"))
            if found.rows or self.store.stock_state(item_id) in ("", "kosong"):
                self.store.save_stock(item_id, found)  # hasil kosong tidak menimpa stok yang pernah terbaca
            # Teks mentah tabelnya, untuk memperbaiki pembacanya. Hanya disimpan di PC ini.
            if self._survey_raw:
                with (self.store.folder / SURVEY_LOG).open("a", encoding="utf-8") as log:
                    seen = {k: payload.get(k) for k in ("itemId", "stock", "raw")}
                    log.write(json.dumps(seen, ensure_ascii=False)[:60000] + "\n")
        if waiting:
            item = waiting[1]
            urls = clean_gallery(payload.get("images"), item.image_url)
            if item.kind == "merch":
                stock = parse_stock(payload.get("stock"))
                if "stock" in payload:  # halamannya sempat dibaca, jadi tidak perlu dibuka lagi
                    self.store.save_stock(item_id, stock)
                work = self._judge_merch_gallery(urls, *waiting[1:], stock)
            else:
                work = self._judge_gallery(urls, *waiting[1:]) if urls else None
            if work:
                task = asyncio.create_task(work)
                self._gallery_tasks.add(task)
                task.add_done_callback(self._gallery_tasks.discard)
            else:
                print(f"[SKIM] gambar lain #{item_id} tidak ketemu di halaman item")
        return web.json_response(self._state())

    async def _judge_gallery(
        self, urls: list[str], item: SkimItem, seen: AnyObservation, facts: ImageFacts,
        issue: Optional[item_names.NameIssue],
    ) -> None:
        try:
            result = await self._judge.view_gallery(urls[:MAX_GALLERY], item.image_url, seen.kolase)
        except Exception as error:
            print(f"[SKIM] gambar lain #{item.item_id} gagal dinilai: {type(error).__name__}")
            return
        if result is None:
            return
        own, views = result
        print(f"[SKIM] gambar lain #{item.item_id}: panel kecil {own or '-'}, lainnya {', '.join(views)}")
        if own in ("belakang", "serong_belakang"):
            own = "belakang"
            # Gambar utamanya ternyata sudah memakai foto belakang.
            seen = seen.model_copy(update={"kecil_2": "belakang"})
        elif own == "zoom":
            # Panelnya cuma sedikit terpotong. "Samping" kadang ternyata foto belakang, jadi kalau ada foto
            # belakang di gambar lain, pemilik yang memutuskan. "Depan" tidak pernah tertukar dengan belakang.
            if seen.kecil_2 == "samping":
                views = ["serong_belakang" if view == "belakang" else view for view in views]
        elif own not in ("samping", "depan", ""):
            return  # panelnya tidak jelas, jadi saran awal tetap dipakai
        # Belum semua gambar terlihat: "tidak ada foto belakang" belum bisa disimpulkan.
        complete = len(views) >= item.image_count - 1 and "ragu" not in views
        if complete or {"belakang", "serong_belakang"} & {own, *views}:
            gallery = Gallery(tuple(views), complete)
            verdict = decide(item, seen, facts, gallery, issue)
            self.store.update_verdict(item, verdict)
            self._consider_auto(item, verdict, gallery)

    async def _judge_merch_gallery(
        self, urls: list[str], item: SkimItem, seen: AnyObservation, facts: ImageFacts,
        issue: Optional[item_names.NameIssue], stock: Stock,
    ) -> None:
        """Gambar lain dan lokasi barang. Yang gagal dilihat tidak ditebak: hasilnya ragu atau saran tanpa gambar lain."""
        gallery = None
        if urls and needs_gallery(item, seen, facts):
            try:
                views = await self._judge.view_merch_gallery(urls[:MAX_GALLERY], item)
            except Exception as error:
                print(f"[SKIM] gambar lain #{item.item_id} gagal dinilai: {type(error).__name__}")
                views = None
            if views:
                print(f"[SKIM] gambar lain #{item.item_id}: {', '.join(views)}")
                complete = len(views) >= item.image_count - 1 and "ragu" not in views
                if complete or "fisik_jelas" in views:
                    gallery = Gallery(tuple(views), complete)
        # Tidak pernah Checked otomatis: cukup jelas atau tidaknya sebuah foto tetap kamu yang putuskan.
        self.store.update_verdict(item, decide(item, seen, facts, gallery, issue, stock))

    def _learn(self, raw_items: list) -> None:
        """Mode belajar: simpan kartu yang sudah ditandai, tanpa AI dan tanpa saran."""
        for raw in raw_items:
            item = parse_item(raw, any_category=True)
            if item is None or raw.get("markStatus") not in ("checked", "revision"):
                continue
            if self.store.save_sample(item, raw["markStatus"], str(raw.get("markDetail") or "")[:300]):
                self.accepted += 1
                self.judged += 1
            if self.accepted >= self.limit:
                self.stop_session("selesai, batas contoh tercapai")
                return
        self.message = "mencatat contoh"

    async def _handle_history(self, request: web.Request) -> web.Response:
        sample = self.auto_marks.sample()
        items = self.store.history()
        for item in items:
            item["autoSample"] = item["itemId"] in sample
        return web.json_response({"items": items})

    async def _handle_suggestions(self, request: web.Request) -> web.Response:
        ids = (await _read_json(request)).get("ids")
        if not isinstance(ids, list) or not all(type(i) is int for i in ids) or len(ids) > 200:
            return web.json_response({"error": "ids tidak valid"}, status=400)
        # Di mode bayangan tebakan tidak boleh terlihat, supaya pembandingnya jujur.
        judged = self.store.suggestions(ids) if ids else {}
        found = judged if self.mode == "saran" else {}
        # Item yang masih antre, supaya tab Yukinoshita tahu kapan boleh pindah halaman.
        pending = [i for i in ids if i in self._queued_ids and str(i) not in judged]
        return web.json_response({"suggestions": found, "pending": pending})

    async def _handle_dismiss(self, request: web.Request) -> web.Response:
        payload = await _read_json(request)
        item_id = payload.get("itemId")
        if type(item_id) is not int:
            return web.json_response({"error": "itemId tidak valid"}, status=400)
        self.store.set_dismissed(item_id, payload.get("dismissed") is not False)
        return web.json_response(self._state())

    async def _handle_revisi(self, request: web.Request) -> web.Response:
        """Isi halaman Mode Revisi."""
        return web.json_response(
            {
                "items": self.store.photo_list() + self.store.square_list(photo_folder()),
                "reading": len(self._survey), "problem": self._survey_problem,
                "queue": self.store.queue_state(),
            }
        )

    async def _handle_figures(self, request: web.Request) -> web.Response:
        """Isi halaman Cari foto."""
        return web.json_response({"items": self.store.image_list(), "queue": self.store.queue_state()})

    async def _handle_save_photo(self, request: web.Request) -> web.Response:
        """Simpan kolase ("kolase") atau satu foto (nomornya) ke folder item."""
        payload = await _read_json(request)
        item_id, name = payload.get("itemId"), payload.get("name")
        try:
            data = base64.b64decode(payload.get("data"), validate=True)
        except (ValueError, TypeError):
            data = b""
        valid = type(item_id) is int and item_id > 0 and isinstance(name, str) and re.fullmatch(r"kolase|[1-9]\d{0,2}", name)
        if not valid or not data.startswith(b"\xff\xd8\xff"):
            return web.json_response({"error": "foto tidak valid"}, status=400)
        folder = photo_folder()
        try:
            saved = await asyncio.to_thread(save_photo, folder / str(item_id), f"{item_id}-{name}", data)
        except OSError as error:
            return web.json_response({"problem": f"folder {folder} tidak bisa ditulis ({type(error).__name__})"})
        return web.json_response({"folder": str(saved.parent)})

    async def _handle_square(self, request: web.Request) -> web.Response:
        """Buat versi 1:1 gambar utama item PO (latar putih, tidak dipotong) di folder item."""
        payload = await _read_json(request)
        item_id = payload.get("itemId")
        found = next((i for i in self.store.square_list(photo_folder()) if i["itemId"] == item_id), None)
        if type(item_id) is not int or found is None:
            return web.json_response({"error": "item tidak ada di daftar Bukan 1:1"}, status=400)
        data = await read_full_image(found["imageUrl"])
        size = image_size(data)
        if size is None:
            return web.json_response({"problem": "gambar utama ukuran penuh gagal diunduh"})
        square = await asyncio.to_thread(make_square, data)
        if square is None:
            return web.json_response({"problem": f"gambarnya sudah 1:1 ({size[0]}x{size[1]}), mungkin sudah diganti"})
        folder = photo_folder()
        try:
            saved = await asyncio.to_thread(save_photo, folder / str(item_id), f"{item_id}-1x1", square, ".png")
        except OSError as error:
            return web.json_response({"problem": f"folder {folder} tidak bisa ditulis ({type(error).__name__})"})
        side = max(size)
        return web.json_response({
            "path": str(saved), "from": f"{size[0]}x{size[1]}", "to": f"{side}x{side}",
            "preview": await asyncio.to_thread(square_preview, square),
        })

    async def _handle_square_check(self, request: web.Request) -> web.Response:
        """Gambar utama terbaru dari halaman item (dibaca extension). Kalau sudah 1:1, item keluar dari daftar."""
        payload = await _read_json(request)
        item_id, image_url = payload.get("itemId"), payload.get("imageUrl")
        listed = any(i["itemId"] == item_id for i in self.store.square_list(photo_folder()))
        valid = type(item_id) is int and isinstance(image_url, str) and image_url.startswith("https://kyoucdn.id/")
        if not valid or not listed:
            return web.json_response({"error": "item tidak ada di daftar Bukan 1:1"}, status=400)
        size = image_size(await read_full_image(image_url))
        fixed = size is not None and abs(size[0] - size[1]) <= SQUARE_TOLERANCE_PX
        if fixed:
            self.store.set_square_fixed(item_id, image_url)
        return web.json_response({"fixed": fixed, "size": f"{size[0]}x{size[1]}" if size else ""})

    async def _handle_queue(self, request: web.Request) -> web.Response:
        """Antrean Revision yang baru dibaca dari Image Review."""
        payload = await _read_json(request)
        raw, total, age = payload.get("items"), payload.get("total"), payload.get("ageSeconds", 0)
        if not isinstance(raw, list) or type(total) is not int or type(age) not in (int, float) or not 0 <= age < 3600:
            return web.json_response({"error": "antrean tidak valid"}, status=400)
        items = {i["item_id"]: i for i in map(parse_queue_item, raw[:5000]) if i}
        if len(items) < total * MIN_QUEUE_SHARE:
            return web.json_response({"error": f"baru {len(items)} dari {total} item yang terbaca"}, status=422)
        # Dihitung sejak mulai membaca, supaya tanda yang kamu pasang selama itu tidak hilang.
        at = (datetime.now(WIB) - timedelta(seconds=age)).isoformat(timespec="seconds")
        self.store.save_queue(list(items.values()), total, at)
        return web.json_response(self.store.queue_state())

    async def _handle_shop(self, request: web.Request) -> web.Response:
        """Pencarian produk (words) atau foto satu produk (path) di Otakumode."""
        payload = await _read_json(request)
        words, path = payload.get("words"), payload.get("path")
        try:
            if isinstance(path, str):
                return web.json_response(await self._shop.product(path))
            if isinstance(words, str) and 0 < len(words.strip()) <= 200:
                return web.json_response({"products": await self._shop.search(words.strip())})
        except figure_shop.ShopError as error:
            return web.json_response({"problem": str(error)})
        return web.json_response({"error": "kata pencarian tidak valid"}, status=400)

    async def _handle_sort_photos(self, request: web.Request) -> web.Response:
        payload = await _read_json(request)
        item = next((i for i in self.store.figure_list() if i["itemId"] == payload.get("itemId")), None)
        raw = payload.get("photos")
        if item is None or not isinstance(raw, list) or not 0 < len(raw) <= MAX_COLLAGE_PHOTOS:
            return web.json_response({"error": "item atau foto tidak valid"}, status=400)
        try:
            photos = [base64.b64decode(data, validate=True) for data in raw]
        except (ValueError, TypeError):
            return web.json_response({"error": "foto tidak valid"}, status=400)
        return web.json_response({"photos": await self._judge.sort_photos(item["name"], item["imageUrl"], photos)})

    async def _handle_photo_done(self, request: web.Request) -> web.Response:
        payload = await _read_json(request)
        item_id = payload.get("itemId")
        if type(item_id) is not int or type(payload.get("done")) is not bool:
            return web.json_response({"error": "itemId tidak valid"}, status=400)
        self.store.set_photo_done(item_id, payload["done"], payload.get("images") is True)
        return web.json_response(self._state())

    async def _handle_locate(self, request: web.Request) -> web.Response:
        if (await _read_json(request)).get("stop") is True:
            self._survey.clear()
        else:
            self.start_locating()
        return web.json_response(self._state())

    async def _handle_dashboard(self, request: web.Request) -> web.Response:
        payload = await _read_json(request)
        text, age = payload.get("text"), payload.get("ageSeconds", 0)
        if not isinstance(text, str) or type(age) not in (int, float) or not 0 <= age < 7 * 86400:
            return web.json_response({"error": "data dashboard tidak valid"}, status=400)
        if not dashboard.save(self.store, text, age, datetime.now(WIB)):
            return web.json_response({"error": "angka KPI tidak ditemukan"}, status=422)
        return web.json_response(self._state())

    async def _handle_stop(self, request: web.Request) -> web.Response:
        """Tab Yukinoshita berhenti sendiri: halaman habis, filter diubah, atau tabnya ditutup."""
        payload = await _read_json(request)
        # Bayangan hanya mengamati: berhenti lewat /skim aksi:Stop atau kalau batas item tercapai.
        if self.active and self.mode != "bayangan" and payload.get("sessionId") == self.session_id:
            reason = str(payload.get("reason") or "dihentikan dari extension")[:120]
            if payload.get("drain") is True and self.judged >= self.accepted:
                self._finish_session(reason)
            elif payload.get("drain") is True:
                # Halaman habis, tapi masih ada yang antre: nilai dulu semuanya, baru berhenti.
                self.limit = self.accepted
                self._end_message = reason
                self._wake.set()
            else:
                self.stop_session(reason)
        return web.json_response(self._state())

    async def _handle_label(self, request: web.Request) -> web.Response:
        payload = await _read_json(request)
        status = payload.get("status")
        reasons = payload.get("reasons")
        item_id = payload.get("itemId")
        if status not in ("checked", "revision") or type(item_id) is not int:
            return web.json_response({"error": "tanda tidak valid"}, status=400)
        clean = [str(r)[:60] for r in reasons[:10]] if isinstance(reasons, list) else []
        source = "saran" if payload.get("approved") is True else "sendiri"
        if source == "saran" and payload.get("auto") is True and status == "checked" and self.auto_marks.state(item_id):
            source = "otomatis"
        at = ""
        if payload.get("markedAt") is not None:
            # Tanda yang sempat gagal terkirim, misalnya karena bot belum jalan.
            try:
                marked = datetime.fromisoformat(str(payload["markedAt"])).astimezone(WIB)
            except ValueError:
                return web.json_response({"error": "waktu tanda tidak valid"}, status=400)
            if not timedelta(0) <= datetime.now(WIB) - marked + timedelta(minutes=1) <= timedelta(days=7):
                return web.json_response({"error": "waktu tanda tidak valid"}, status=400)
            at = marked.isoformat(timespec="seconds")
        self.store.save_label(item_id, status, clean, source, at)
        if source == "otomatis":
            self.auto_marks.set_state(item_id, "ditandai")
        elif status == "revision":
            self._auto_was_wrong(item_id)
        return web.json_response(self._state())

    # ---- penilaian ----
    async def _work(self) -> None:
        while True:
            await self._wake.wait()
            size = getattr(self._judge, "batch_size", BATCH_SIZE)
            slots = asyncio.Semaphore(getattr(self._judge, "parallel", 1))
            wait = SUGGEST_WAIT_SECONDS if self.mode == "saran" else BATCH_WAIT_SECONDS
            deadline = time.monotonic() + wait
            while (
                self.active
                and len(self._queue) < size
                and self.accepted < self.limit
                and time.monotonic() < deadline
            ):
                await asyncio.sleep(0.2)
            self._wake.clear()
            while self.active and self._queue:
                # Sisa yang sedikit menunggu kartu berikutnya, kecuali waktunya habis.
                if (
                    len(self._queue) < size
                    and self.accepted < self.limit
                    and time.monotonic() < deadline
                ):
                    self._wake.set()
                    break
                batches: list[list[SkimItem]] = []
                # Haiku mengambil semua antrean, dan slot membatasi yang jalan bersamaan.
                while self._queue and (not batches or size < BATCH_SIZE):
                    batches.append(self._take(size))
                results = await asyncio.gather(
                    *(self._judge_in_slot(slots, batch) for batch in batches), return_exceptions=True
                )
                try:
                    for result in results:
                        if isinstance(result, BaseException):
                            raise result
                except (QuotaExhausted, ModelsBusy) as error:
                    self.stop_session(f"berhenti: {error}")
                except Exception as error:
                    print(f"[SKIM] Error: {type(error).__name__}: {error}")
                    self.stop_session(f"berhenti karena error {type(error).__name__}")
            if self.active and self.accepted >= self.limit:
                self._finish_session(self._end_message)

    def _take(self, size: int) -> list[SkimItem]:
        """Ambil sampai `size` item dengan jenis aturan yang sama seperti item terdepan."""
        kind = self._queue[0].kind
        batch: list[SkimItem] = []
        rest: deque[SkimItem] = deque()
        while self._queue:
            item = self._queue.popleft()
            if len(batch) < size and item.kind == kind:
                batch.append(item)
            else:
                rest.append(item)
        self._queue = rest
        return batch

    async def _judge_in_slot(self, slots: asyncio.Semaphore, batch: list[SkimItem]) -> None:
        session_id = self.session_id
        async with slots:
            # Sesi bisa dihentikan saat batch ini masih menunggu giliran.
            if self.active and self.session_id == session_id:
                await self._judge_with_retry(batch)

    async def _judge_with_retry(self, batch: list[SkimItem]) -> None:
        session_id = self.session_id
        for attempt in range(MAX_RETRIES + 1):
            try:
                await self._judge_batch(batch)
                return
            except ModelsBusy:
                if attempt == MAX_RETRIES:
                    raise
                self.message = f"AI sibuk, coba lagi ({attempt + 1}/{MAX_RETRIES})"
                await asyncio.sleep(RETRY_WAIT_SECONDS)
                if not self.active or self.session_id != session_id:
                    return

    async def _judge_batch(self, batch: list[SkimItem]) -> None:
        self.message = "menilai"
        preorders = [item for item in batch if judged_as_po(item)]
        if preorders:
            images = await asyncio.gather(*(read_full_image(item.image_url) for item in preorders))
            for item, data in zip(preorders, images):
                verdict = with_name_issue(decide_po(image_size(data), item.image_count), await self._name_issue(item))
                self.store.save_prediction(item, verdict, None, PO_MODEL)
            batch = [item for item in batch if not judged_as_po(item)]
            if not batch:
                self.judged += len(preorders)
                if self.active:
                    self.message = "menunggu kartu berikutnya"
                return
            self.judged += len(preorders)
        seen, model = await self._judge(batch)
        for item in batch:
            observation = seen.get(item.item_id)
            facts = self._facts.pop(item.item_id, ImageFacts())
            issue = await self._name_issue(item)
            verdict = decide(item, observation, facts, None, issue)
            self.store.save_prediction(item, verdict, observation, model)
            if hasattr(self._judge, "view_gallery") and (verdict.locate or needs_gallery(item, observation, facts)):
                # Checked otomatis menunggu gambar lain dan lokasi barangnya selesai dilihat.
                self._gallery[item.item_id] = (time.monotonic(), item, observation, facts, issue)
            else:
                self._consider_auto(item, verdict)
        self.judged += len(batch)
        if self.active:
            self.message = "menunggu kartu berikutnya"


def photo_folder() -> Path:
    """Dibaca saat dipakai, karena .env dimuat bot sesudah modul ini diimpor."""
    return Path(os.getenv("YUKINOSHITA_PHOTO_DIR", "").strip() or PHOTO_FOLDER)


def save_photo(folder: Path, stem: str, data: bytes, suffix: str = ".jpg") -> Path:
    """File lama tidak pernah ditimpa. Isi yang sama persis tidak disimpan dua kali."""
    folder.mkdir(parents=True, exist_ok=True)
    for number in itertools.count(1):
        path = folder / (f"{stem}{suffix}" if number == 1 else f"{stem} ({number}){suffix}")
        try:
            with path.open("xb") as file:
                file.write(data)
            return path
        except FileExistsError:
            if path.read_bytes() == data:
                return path
    raise AssertionError("tidak pernah sampai sini")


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
    return int(raw) if raw.isdigit() else 300
