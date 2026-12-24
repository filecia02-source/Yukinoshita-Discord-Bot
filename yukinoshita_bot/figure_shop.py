"""Mencari foto figure di Tokyo Otaku Mode. Hanya membaca halaman umum, dengan jeda sesuai robots.txt situsnya."""

from __future__ import annotations

import asyncio
import html
import json
import re
import time
from typing import Optional

import aiohttp

SITE = "https://otakumode.com"
IMAGES = "https://resize.cdn.otakumode.com"
GAP_SECONDS = 1.5  # robots.txt meminta minimal 1 detik
MAX_BYTES = 4 * 1024 * 1024
PRODUCT_PATH = re.compile(r"^/shop/[0-9a-f]{24}/[\w%.,()!&'+~-]*$")
IMAGE_PATH = re.compile(r"^/shop/product/\w+\.(?:jpe?g|png|webp)$")
PREVIEW = re.compile(r'data-preview-image="([^"]+)"')
BARCODE = re.compile(r'"gtin\d*"\s*:\s*"(\d{8,14})"')


class ShopError(Exception):
    """Pesannya langsung ditampilkan ke pemilik."""


def parse_products(payload: object) -> list[dict]:
    raw = payload.get("products") if isinstance(payload, dict) else None
    found = []
    for product in raw if isinstance(raw, list) else []:
        if not isinstance(product, dict):
            continue
        title, path = product.get("title"), product.get("url")
        if not isinstance(title, str) or not isinstance(path, str) or not PRODUCT_PATH.match(path):
            continue
        main = product.get("main_image")
        source = main.get("source") if isinstance(main, dict) else None
        thumb = f"{IMAGES}/ex/200.200{source}" if isinstance(source, str) and IMAGE_PATH.match(source) else ""
        found.append({"title": title[:300], "path": path, "thumb": thumb})
    return found


def parse_photos(page: str) -> list[str]:
    urls = dict.fromkeys(html.unescape(url) for url in PREVIEW.findall(page))
    return [url for url in urls if url.startswith(f"{IMAGES}/")]


class FigureShop:
    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._last = 0.0

    async def _get(self, path: str, params: Optional[dict] = None) -> str:
        async with self._lock:
            await asyncio.sleep(max(0.0, self._last + GAP_SECONDS - time.monotonic()))
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
                    async with session.get(SITE + path, params=params) as response:
                        if response.status != 200:
                            raise ShopError(f"Otakumode menjawab {response.status}")
                        data = await response.content.read(MAX_BYTES)
                        while len(data) < MAX_BYTES and not response.content.at_eof():
                            data += await response.content.read(MAX_BYTES - len(data))
                        return data.decode("utf-8", "replace")
            except (aiohttp.ClientError, asyncio.TimeoutError) as error:
                raise ShopError("Otakumode tidak bisa dihubungi") from error
            finally:
                self._last = time.monotonic()

    async def search(self, words: str) -> list[dict]:
        text = await self._get("/search/api/products", {"keyword": words, "limit": "12", "page": "1", "sort": "rec"})
        try:
            return parse_products(json.loads(text))
        except json.JSONDecodeError as error:
            raise ShopError("jawaban Otakumode tidak terbaca") from error

    async def product(self, path: str) -> dict:
        """Foto dan barcode satu produk. Barcodenya hanya ada di halaman produk, tidak bisa dipakai mencari."""
        if not PRODUCT_PATH.match(path):
            raise ShopError("alamat produk tidak valid")
        page = await self._get(path)
        return {"photos": parse_photos(page), "barcodes": list(dict.fromkeys(BARCODE.findall(page)))}
