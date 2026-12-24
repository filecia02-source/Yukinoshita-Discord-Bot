"""Mode Revisi di Discord: cari barang yang perlu difoto dari HP, urut toko lalu rak.

Hanya barang yang raknya sudah diisi di kyou.id. Catatan "Sudah difoto" sama dengan halaman Foto fisik di extension,
dan tanda di kyou.id tidak berubah.
"""

from __future__ import annotations

import re
from datetime import datetime

import discord

from .skim_agent import MAYBE_SOURCES, PHOTO_SOURCES, SkimStore

PAGE_SIZE = 10  # batas embed Discord per pesan
SHOPS = {"SS": "SS", "OMEGA": "Omega", "RPO BDE": "RPO BDE", "ALPHA": "Alpha"}
OPEN_SECONDS = 6 * 3600  # tombolnya mati kalau tidak disentuh selama ini
READY, OTHER = 0x22C55E, 0x6B7280


def _shelves(item: dict) -> list[dict]:
    """Tempat yang raknya jelas, yang bisa difoto lebih dulu."""
    order = {source: n for n, source in enumerate((*PHOTO_SOURCES, *MAYBE_SOURCES))}
    return sorted((s for s in item["stock"] if s["qty"] > 0 and s["rack"]), key=lambda s: order.get(s["source"], 99))


def _natural(text: str) -> list[tuple[int, int, str]]:
    """2F-9 sebelum 2F-19."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part) for part in re.findall(r"\d+|\D+", text.upper())]


def find(items: list[dict], shop: str = "", words: str = "") -> list[tuple[dict, list[dict]]]:
    """Barang yang belum difoto dan raknya jelas. Tanpa toko dan kata pencarian: hanya yang bisa difoto."""
    wanted = words.lower().split()
    found = []
    for item in items:
        shelves = _shelves(item)
        if shop:
            shelves.sort(key=lambda s: s["source"] != shop)
        if item["done"] or not shelves:
            continue
        first = shelves[0]["source"]
        if (first != shop if shop else not wanted and first not in PHOTO_SOURCES):
            continue
        text = " ".join([str(item["itemId"]), item["name"], item["category"], *(s["rack"] for s in shelves)]).lower()
        if all(word in text for word in wanted):
            found.append((item, shelves))
    order = [*PHOTO_SOURCES, *MAYBE_SOURCES]

    def place(row: tuple[dict, list[dict]]) -> tuple:
        item, shelves = row
        source = shelves[0]["source"]
        return (order.index(source) if source in order else len(order)), source, _natural(shelves[0]["rack"]), item["itemId"]

    return sorted(found, key=place)


def _label(shelf: dict) -> str:
    return f"{shelf['source']} {shelf['rack']} ×{shelf['qty']}"


def _embed(item: dict, shelves: list[dict]) -> discord.Embed:
    lines = [f"**{discord.utils.escape_markdown(item['name'][:180])}**", f"#{item['itemId']} · {item['category']}"]
    if len(shelves) > 1:
        lines.append("Juga di " + ", ".join(map(_label, shelves[1:5])))
    if item["stockAt"]:
        lines.append(f"-# Stok dibaca <t:{int(datetime.fromisoformat(item['stockAt']).timestamp())}:R>")
    lines.append(f"[Upload di Image Manager](https://team.kyou.id/items/{item['itemId']}/images)")
    embed = discord.Embed(
        title=f"📍 {_label(shelves[0])}",
        url=item["url"],
        description="\n".join(lines),
        color=READY if shelves[0]["source"] in PHOTO_SOURCES else OTHER,
    )
    return embed.set_thumbnail(url=item["imageUrl"].replace("/thumbnail/", "/", 1))


class RakView(discord.ui.View):
    def __init__(self, store: SkimStore, shop: str = "", words: str = "") -> None:
        super().__init__(timeout=OPEN_SECONDS)
        self.store, self.shop, self.words = store, shop, words.strip()
        self.page = 0
        self.last: list[int] = []  # yang barusan ditandai, untuk Urungkan
        self.refresh()

    def refresh(self) -> None:
        self.rows = find(self.store.photo_list(), self.shop, self.words)
        self.pages = max(1, -(-len(self.rows) // PAGE_SIZE))
        self.page = min(max(self.page, 0), self.pages - 1)
        self.shown = self.rows[self.page * PAGE_SIZE:(self.page + 1) * PAGE_SIZE]
        self.clear_items()
        if self.shown:
            self.done.options = [
                discord.SelectOption(
                    label=item["name"][:100], value=str(item["itemId"]),
                    description=f"{_label(shelves[0])} · #{item['itemId']}"[:100],
                )
                for item, shelves in self.shown
            ]
            self.done.max_values = len(self.shown)
            self.add_item(self.done)
        if self.pages > 1:
            self.back.disabled, self.next.disabled = self.page == 0, self.page == self.pages - 1
            self.add_item(self.back)
            self.add_item(self.next)
        if self.last:
            self.undo.label = f"Urungkan ({len(self.last)})"
            self.add_item(self.undo)

    def message(self) -> dict:
        title = "Perlu difoto" + (f" di {SHOPS[self.shop]}" if self.shop else "")
        if self.words:
            title += f", cari “{discord.utils.escape_markdown(self.words[:80])}”"
        lines = [f"**📸 {title}: {len(self.rows)} item**"]
        if self.pages > 1:
            lines[0] += f" · halaman {self.page + 1} dari {self.pages}"
        if self.last:
            lines.append(f"✅ {len(self.last)} item dicatat sudah difoto. Tanda di kyou.id tidak berubah.")
        if not self.rows:
            lines.append("Tidak ada yang cocok. Barang yang raknya belum diisi di kyou.id tidak muncul di sini."
                         if self.words else "Tidak ada yang perlu difoto di sini.")
        return {"content": "\n".join(lines), "embeds": [_embed(*row) for row in self.shown], "view": self}

    async def _show(self, interaction: discord.Interaction) -> None:
        self.refresh()
        await interaction.response.edit_message(**self.message())

    @discord.ui.select(placeholder="Tandai sudah difoto", min_values=1, row=0, options=[discord.SelectOption(label="-")])
    async def done(self, interaction: discord.Interaction, select: discord.ui.Select) -> None:
        self.last = [int(value) for value in select.values]
        for item_id in self.last:
            self.store.set_photo_done(item_id, True)
        await self._show(interaction)

    @discord.ui.button(label="◀ Sebelumnya", row=1)
    async def back(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        self.page -= 1
        await self._show(interaction)

    @discord.ui.button(label="Berikutnya ▶", row=1)
    async def next(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        self.page += 1
        await self._show(interaction)

    @discord.ui.button(label="Urungkan", style=discord.ButtonStyle.secondary, row=2)
    async def undo(self, interaction: discord.Interaction, _button: discord.ui.Button) -> None:
        for item_id in self.last:
            self.store.set_photo_done(item_id, False)
        self.last = []
        await self._show(interaction)
