// Foto fisik: daftar merch yang perlu difoto, urut toko lalu rak.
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
    match: (i) => !i.square && !i.done && i.photo === "bisa",
    title: "Ada di SS, Omega, atau RPO BDE",
    text: "Urut rak. Setelah difoto, tekan Sudah difoto.",
  },
  {
    key: "mungkin",
    label: "Alpha",
    match: (i) => !i.square && !i.done && i.photo === "mungkin",
    title: "Ada di Alpha",
    text: "Belum tentu bisa difoto.",
  },
  {
    key: "tidak",
    label: "Toko lain",
    match: (i) => !i.square && !i.done && i.photo === "tidak",
    title: "Hanya ada di Delta, Lambda, Beta, Sigma, atau Gamma",
    text: "Belum bisa difoto.",
  },
  {
    key: "belum",
    label: "Lokasi belum jelas",
    match: (i) => !i.square && !i.done && !i.photo,
    title: "Lokasinya belum terbaca, atau stoknya habis",
    text: "Tekan Baca lokasi. Halaman itemnya dibuka satu per satu di jendela lain.",
  },
  {
    key: "selesai",
    label: "Sudah difoto",
    match: (i) => !i.square && i.done,
    title: "Tinggal upload",
    text: "Tekan Buka Image Manager untuk upload. Item hilang dari sini setelah gambarnya diganti di kyou.id dan daftarnya diperbarui.",
  },
  {
    key: "square",
    label: "Bukan 1:1",
    match: (i) => i.square,
    title: "Item PO yang kamu tandai Revision karena gambar utamanya bukan 1:1",
    text: "Hanya item yang sudah kamu tandai Revision, supaya revisinya masuk KPI. Tekan Jadikan 1:1: latar putih ditambah di sisi yang kurang, tidak ada yang dipotong. File PNG-nya disimpan di folder foto, lalu upload lewat Image Manager. Item hilang dari sini setelah gambar utamanya di kyou.id sudah 1:1.",
  },
];
const made = new Map(); // itemId -> hasil Jadikan 1:1 di sesi halaman ini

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
  if (i.square) return squareCard(i, box, image, body, bar);
  const done = node("button", `icon double ${i.done ? "reject" : "approve checked"}`, i.done ? "Kembalikan ke daftar" : "✓ Sudah difoto");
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
  if (i.done) {
    const upload = node("a", "icon double approve", "Buka Image Manager");
    upload.href = managerUrl(i.itemId);
    upload.target = "_blank";
    upload.rel = "noreferrer";
    bar.append(upload);
  }
  bar.append(iconLink(ICON.image, i.imageUrl.replace("/thumbnail/", "/"), "Lihat gambar penuh"), iconLink(ICON.open, i.url, "Buka halaman item"), done);
  body.append(bar);
  box.append(image, body);
  if (tab === "bisa") box.append(node("span", "corner", shelf(i).rack || "rak ?"));
  return box;
}

function squareCard(i, box, image, body, bar) {
  const result = made.get(i.itemId);
  if (result?.preview) image.src = `data:image/jpeg;base64,${result.preview}`;
  const info = node("div", "note", result?.text || (i.squarePath ? `Sudah dibuat: ${i.squarePath}` : i.note));
  body.append(info);
  const make = node("button", "icon double approve", i.done || result ? "Buat ulang 1:1" : "Jadikan 1:1");
  make.type = "button";
  make.addEventListener("click", async () => {
    make.disabled = true;
    info.textContent = "Membuat…";
    try {
      const reply = await send("square", { body: { itemId: i.itemId } });
      made.set(i.itemId, reply.problem ? { text: reply.problem } : { text: `${reply.from} → ${reply.to}, disimpan di ${reply.path}`, preview: reply.preview });
      snapshot = "";
      await load();
      render();
    } catch (error) {
      make.disabled = false;
      info.textContent = `Gagal: ${error.message}`;
    }
  });
  const upload = node("a", "icon double approve", "Buka Image Manager");
  upload.href = managerUrl(i.itemId);
  upload.target = "_blank";
  upload.rel = "noreferrer";
  bar.append(make, upload, iconLink(ICON.image, i.imageUrl.replace("/thumbnail/", "/"), "Lihat gambar penuh"), iconLink(ICON.open, i.url, "Buka halaman item"));
  body.append(bar);
  box.append(image, body);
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

// Gambar utama yang sudah diganti di kyou.id: halaman item dibaca di Chrome ini, bot mengecek 1:1-nya.
const squareChecked = new Set();
let checkingSquares = false;
async function checkSquares() {
  if (checkingSquares) return;
  checkingSquares = true;
  let fixed = false;
  try {
    for (const i of items.filter((x) => x.square && !squareChecked.has(x.itemId))) {
      squareChecked.add(i.itemId);
      try {
        const html = await (await fetch(`https://kyou.id/items/${i.itemId}`, { credentials: "include" })).text();
        const imageUrl = html.match(/property="og:image"\s+content="([^"]+)"/)?.[1];
        if (!imageUrl || imageUrl === i.imageUrl.replace("/thumbnail/", "/")) continue;
        fixed = (await send("squareCheck", { body: { itemId: i.itemId, imageUrl } })).fixed || fixed;
      } catch {
        // Halaman item gagal dibaca: dicoba lagi saat halaman Revisi dibuka ulang.
      }
    }
  } finally {
    checkingSquares = false;
  }
  if (fixed) {
    snapshot = "";
    await load();
  }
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
    checkSquares();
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
