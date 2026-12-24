// Mode Revisi: daftar merch yang perlu difoto, urut toko lalu rak.
const REFRESH_MS = 3000;
let items = [];
let queue = null; // kapan antrean Image Review terakhir dibaca
let shown = [];
let reading = 0; // halaman item yang masih akan dibaca lokasinya
let problem = "";
let tab = "bisa";
let snapshot = "";

const TABS = [
  {
    key: "bisa",
    label: "Bisa difoto",
    match: (i) => !i.done && i.photo === "bisa",
    title: "Ada di SS, Omega, atau RPO BDE",
    text: "Urut rak, jadi barangnya bisa diambil sekali jalan. Setelah difoto, tekan Sudah difoto supaya pindah dari daftar ini. Tanda di kyou.id tidak berubah.",
  },
  {
    key: "mungkin",
    label: "Alpha",
    match: (i) => !i.done && i.photo === "mungkin",
    title: "Ada di Alpha, tidak ada di SS, Omega, atau RPO BDE",
    text: "Belum tentu bisa difoto.",
  },
  {
    key: "tidak",
    label: "Toko lain",
    match: (i) => !i.done && i.photo === "tidak",
    title: "Hanya ada di Delta, Lambda, Beta, Sigma, atau Gamma",
    text: "Tidak bisa difoto sampai barangnya ada di toko yang bisa kamu foto.",
  },
  {
    key: "belum",
    label: "Lokasi belum jelas",
    match: (i) => !i.done && !i.photo,
    title: "Lokasinya belum dibaca, tidak terbaca, atau stoknya habis",
    text: "Tekan Baca lokasi. Yukinoshita membuka halaman itemnya satu per satu di jendela lain, hanya untuk membaca stoknya.",
  },
  {
    key: "selesai",
    label: "Sudah difoto",
    match: (i) => i.done,
    title: "Sudah kamu tandai selesai difoto",
    text: "Hanya catatan di Yukinoshita. Setelah gambarnya diganti di kyou.id, itemnya hilang dari sini waktu daftarnya diperbarui.",
  },
];

function card(i) {
  const box = node("article", "card");
  const image = node("img", "thumb");
  image.src = i.imageUrl;
  image.alt = "";
  image.loading = "lazy";
  const body = node("div", "body");
  const name = node("a", "name", i.name);
  name.href = i.url;
  name.target = "_blank";
  name.rel = "noreferrer";
  name.title = i.name;
  const meta = node("div", "meta");
  meta.append(node("span", "", `#${i.itemId}`), node("span", "chip cat", i.category), node("span", "", `${i.imageCount} gambar`));
  const reasons = node("div", "reasons");
  reasons.append(...i.reasons.map((r) => node("span", "chip reason", r)));
  body.append(name, meta, reasons);
  const place = stockLine(i);
  if (place) body.append(place);
  body.append(...markedLine(i));
  const bar = node("div", "actions");
  const done = node("button", `icon double approve ${i.done ? "" : "checked"}`.trim(), i.done ? "Kembalikan ke daftar" : "✓ Sudah difoto");
  done.type = "button";
  done.addEventListener("click", async () => {
    done.disabled = true;
    try {
      await send("photoDone", { body: { itemId: i.itemId, done: !i.done } });
      await load();
    } catch (error) {
      done.disabled = false;
      $("count").textContent = `Gagal menyimpan: ${error.message}`;
    }
  });
  bar.append(iconLink(ICON.image, i.imageUrl.replace("/thumbnail/", "/"), "Lihat gambar penuh"), iconLink(ICON.open, i.url, "Buka halaman item"), done);
  body.append(bar);
  box.append(image, body);
  if (tab === "bisa") box.append(node("span", "corner", shelf(i).rack || "rak ?"));
  return box;
}

// Satu bagian per toko, isinya urut rak. Tidak dipisah per rak: kebanyakan rak isinya cuma satu barang.
function groups() {
  if (tab !== "bisa") return shown.length ? [["", shown]] : [];
  const byShop = new Map();
  for (const i of [...shown].sort(compareShelf)) byShop.set(shelf(i).source, [...(byShop.get(shelf(i).source) || []), i]);
  return [...byShop];
}

function render() {
  const current = TABS.find((t) => t.key === tab);
  const categories = [...new Set(items.map((i) => i.category))].sort();
  const chosen = $("fCategory").value;
  if ($("fCategory").options.length !== categories.length + 1) {
    $("fCategory").replaceChildren(new Option("Semua kategori", ""), ...categories.map((c) => new Option(c, c)));
    $("fCategory").value = categories.includes(chosen) ? chosen : "";
  }
  $("tabs").replaceChildren(
    ...TABS.map((t) => {
      const button = node("button", "", `${t.label} (${items.filter(t.match).length})`);
      button.type = "button";
      button.setAttribute("role", "tab");
      button.setAttribute("aria-selected", String(t.key === tab));
      button.addEventListener("click", () => {
        tab = t.key;
        render();
      });
      return button;
    }),
  );
  const query = $("search").value.trim().toLowerCase();
  const text = (i) => `${i.itemId} ${i.name} ${i.stock.map((s) => `${s.source} ${s.rack}`).join(" ")}`.toLowerCase();
  shown = items.filter((i) => current.match(i) && (!$("fCategory").value || i.category === $("fCategory").value) && (!query || text(i).includes(query)));
  $("infoTitle").textContent = current.title;
  $("infoText").textContent = current.text;
  const parts = groups();
  $("count").textContent = tab === "bisa" && shown.length ? `${shown.length} item di ${new Set(shown.map((i) => `${shelf(i).source} ${shelf(i).rack}`)).size} rak` : `${shown.length} item`;
  const stale = items.filter((i) => i.stale && !i.done).length;
  $("locate").textContent = reading ? `Berhenti membaca lokasi (${reading} lagi)` : `Baca lokasi (${stale})`;
  $("locate").title = "Untuk item yang lokasinya belum terbaca atau sudah lebih dari 7 hari";
  $("locate").disabled = !reading && !stale;
  $("list").replaceChildren(
    ...parts.map(([label, group]) => {
      const section = node("section", "shelf");
      if (label) section.append(node("h2", "", `${label} (${group.length})`));
      const grid = node("div", "grid");
      grid.append(...group.map(card));
      section.append(grid);
      return section;
    }),
  );
  if (!parts.length) $("list").append(node("p", "empty", "Tidak ada item di sini."));
  renderQueue(queue);
}

async function load() {
  const live = $("live");
  try {
    const fresh = await send("revisi");
    const text = JSON.stringify(fresh);
    live.className = fresh.problem ? "live off" : "live";
    live.textContent = fresh.problem ? `Membaca lokasi ${fresh.problem}` : "● Diperbarui otomatis";
    if (text === snapshot) return;
    snapshot = text;
    ({ items, reading, problem, queue } = fresh);
    render();
  } catch (error) {
    live.className = "live off";
    live.textContent = `● Terputus dari Yukinoshita (${error.message})`;
  }
}

$("search").addEventListener("input", render);
$("fCategory").addEventListener("change", render);
$("locate").addEventListener("click", async () => {
  $("locate").disabled = true;
  try {
    await send("locate", { body: { stop: reading > 0 } });
  } catch (error) {
    $("count").textContent = `Gagal: ${error.message}`;
  }
  snapshot = "";
  await load();
});
$("copy").addEventListener("click", async () => {
  await navigator.clipboard.writeText(groups().flatMap(([, group]) => group.map((i) => i.itemId)).join("\n"));
  $("count").textContent = `${shown.length} item ID disalin`;
});
chrome.storage.onChanged.addListener((changes) => changes.bacaAntrean && renderQueue(queue));
render();
load();
setInterval(() => document.hidden || load(), REFRESH_MS);
