// Dipakai bersama oleh halaman Screening dan Revisi.
const $ = (id) => document.getElementById(id);
const node = (tag, className, text) => {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
};
const send = async (route, extra) => {
  const reply = await chrome.runtime.sendMessage({ route, ...extra });
  if (!reply?.ok) throw new Error(reply?.error || "tidak ada jawaban");
  return reply.state;
};

// Halaman upload dan pilih gambar utama. Yukinoshita hanya membukanya, tidak mengubah apa pun di sana.
const managerUrl = (itemId) => `https://team.kyou.id/items/${itemId}/images`;

// Lokasi barang dari tabel stok di halaman item. Yang bisa difoto ditulis lebih dulu.
const PHOTO = { bisa: "Bisa difoto", mungkin: "Cek dulu (Alpha)", tidak: "Tidak bisa difoto" };
const PHOTO_SOURCES = ["SS", "OMEGA", "RPO BDE"];
const inStock = (i) =>
  (i.stock || [])
    .filter((s) => s.qty > 0)
    .sort((a, b) => PHOTO_SOURCES.includes(b.source) - PHOTO_SOURCES.includes(a.source));
const shelf = (i) => inStock(i).find((s) => PHOTO_SOURCES.includes(s.source));
// Urut toko, lalu rak. Yang raknya belum terbaca di akhir.
const compareShelf = (a, b) => {
  const [x, y] = [shelf(a), shelf(b)];
  return (
    PHOTO_SOURCES.indexOf(x?.source) - PHOTO_SOURCES.indexOf(y?.source) ||
    !x?.rack - !y?.rack ||
    (x?.rack || "").localeCompare(y?.rack || "", "id", { numeric: true })
  );
};
function stockLine(i) {
  const rows = inStock(i);
  if (!rows.length) return null;
  const line = node("div", "stock", "📍");
  for (const s of rows) {
    const place = node("span", PHOTO_SOURCES.includes(s.source) ? "place can" : "place");
    place.append(node("b", "", s.source), node("span", s.rack ? "rack" : "rack none", s.rack || "rak ?"), node("span", "", `×${s.qty}`));
    line.append(place);
  }
  line.title = `${PHOTO[i.photo] || "Belum tentu bisa difoto"}. "rak ?" = belum diisi di kyou.id atau belum terbaca.`;
  return line;
}

// Perbarui daftar: membaca antrean Revision di Image Review, termasuk item yang tidak pernah di-skim Yukinoshita.
const shortDate = (when) => new Date(when).toLocaleString("id", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
async function renderQueue(queue) {
  const { bacaAntrean: reading } = await chrome.storage.session.get("bacaAntrean");
  const { hasilAntrean: last } = await chrome.storage.local.get("hasilAntrean");
  const button = $("refresh");
  button.disabled = Boolean(reading);
  button.textContent = reading ? "Sedang memperbarui…" : "Perbarui daftar";
  button.onclick = async () => {
    button.disabled = true;
    await send("readQueue").catch((error) => ($("queueInfo").textContent = `Gagal memperbarui: ${error.message}`));
  };
  const lines = [];
  if (reading) lines.push("Membaca Image Review di jendela lain. Jendelanya jangan di-minimize.");
  else if (last?.problem) lines.push(`Gagal memperbarui ${shortDate(last.at)}: ${last.problem}.`);
  if (queue?.at) {
    lines.push(`${queue.read} item Revision dari Image Review, dibaca ${shortDate(queue.at)}.`);
    if (queue.read < queue.total) lines.push(`${queue.total - queue.read} item tidak terbaca.`);
  } else if (!reading) lines.push("Daftar ini baru berisi item yang pernah di-skim. Tekan Perbarui daftar untuk mengambil semuanya dari Image Review.");
  $("queueInfo").textContent = lines.join(" ");
}
const markedLine = (i) => (i.by ? [node("p", "note", `Ditandai ${shortDate(i.markedAt)} oleh ${i.by}`)] : []);

// Ikon garis sederhana, tanpa data dari luar.
const ICON = {
  image:
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-5-5L5 21"/></svg>',
  open:
    '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 3h7v7M10 14 21 3M21 14v7H3V3h7"/></svg>',
};
const iconLink = (svg, href, title) => {
  const a = node("a", "icon");
  a.innerHTML = svg;
  a.href = href;
  a.target = "_blank";
  a.rel = "noreferrer";
  a.title = title;
  a.setAttribute("aria-label", title);
  return a;
};
