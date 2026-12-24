const list = $("list");
const count = $("count");
const search = $("search");
const tabsBar = $("tabs");
const approveSelected = $("approveSelected");
const rejectSelected = $("rejectSelected");
const pickAll = $("pickAll");
const PAGE_SIZE = 24;
const SEND_LIMIT = 200; // batas background.js per kiriman
const REFRESH_MS = 5000;
const IDLE_MS = 1500; // jangan menggeser kartu saat kursor sedang bergerak

let items = [];
let visible = [];
let jobs = {}; // status penandaan dari tab pekerja, per itemId
let tab = "perlu";
let page = 0;
let snapshot = ""; // isi riwayat terakhir, supaya halaman hanya digambar ulang kalau ada yang berubah
let lastInput = 0;
let refreshing = false;
const picked = new Set(); // item yang dipilih untuk dikerjakan bersama
const dropped = new Map(); // itemId -> alasan yang kamu buang sebelum menyetujui
const chosenReasons = new Map(); // itemId ragu -> alasan Revision yang kamu pilih sendiri
// Nama alasan harus sama persis dengan jendela alasan di kyou.id.
const REASONS = ["Bad Main Image", "Perlu Foto Fisik", "Image only 1", "Wrong Item Name"];

// Saran Revision dan Checked sama-sama menunggu persetujuanmu. Ragu ditandai sendiri.
// Yang sudah punya tanda di kyou.id (termasuk_lama) atau sedang antre otomatis tidak perlu disetujui.
const needsApproval = (i) =>
  ["revision", "checked"].includes(i.status) && !i.mark && !i.siteMark && !i.dismissed && i.auto !== "antre";
const needsDecision = (i) => i.status === "ragu" && !i.mark && !i.siteMark;
const needsReview = (i) => i.auto === "ditandai" && !i.autoReviewed;
const automatic = (i) => ["antre", "ditandai", "gagal", "batal"].includes(i.auto) || (i.auto === "uji" && i.status === "checked");
const busy = (i) => ["menunggu", "proses"].includes(jobs[i.itemId]?.status);
// Kartu yang bisa dipilih: saran yang menunggu persetujuan, dan Checked otomatis yang belum kamu cek.
const selectable = (i) => !busy(i) && (needsApproval(i) || needsReview(i));
const reasonsFor = (i) => i.reasons.filter((r) => !dropped.get(i.itemId)?.has(r));
const LABEL = { revision: "Revision", checked: "Checked", ragu: "Ragu" };

// Urutan tab, isi, dan penjelasan singkat untuk orang yang baru pakai.
const TABS = [
  {
    key: "perlu",
    label: "Perlu disetujui",
    match: needsApproval,
    title: "Menunggu persetujuanmu",
    text: "Klik alasan yang tidak cocok untuk membuangnya, lalu tekan Setujui. Kalau sarannya salah, tekan Tolak.",
  },
  {
    key: "revision",
    label: "Saran Revision",
    match: (i) => i.status === "revision",
    title: "Semua saran Revision",
    text: "Termasuk yang sudah kamu setujui, tolak, atau tandai sendiri.",
  },
  {
    key: "checked",
    label: "Saran Checked",
    match: (i) => i.status === "checked",
    title: "Semua saran Checked",
    text: "Termasuk yang sudah kamu setujui, tolak, atau tandai sendiri.",
  },
  {
    key: "ragu",
    label: "Ragu",
    match: needsDecision,
    title: "Yukinoshita tidak yakin, kamu yang menentukan",
    text: "Tekan Checked, atau pilih alasannya lalu tekan Revision.",
  },
  {
    key: "otomatis",
    label: "Otomatis",
    match: automatic,
    title: "Checked otomatis",
    text: "",
  },
  {
    key: "beda",
    label: "Beda pendapat",
    match: (i) => (i.mark || i.siteMark) && i.status !== "ragu" && (i.mark || i.siteMark) !== i.status,
    title: "Tandamu beda dengan saran Yukinoshita",
    text: "Dipakai untuk memperbaiki aturan skim.",
  },
  {
    key: "saran",
    label: "Disetujui",
    match: (i) => i.mark && i.markSource === "saran",
    title: "Sudah ditandai lewat Yukinoshita",
    text: "Termasuk item ragu yang kamu putuskan.",
  },
  {
    key: "ditolak",
    label: "Ditolak",
    match: (i) => i.dismissed,
    title: "Saran yang kamu tolak",
    text: "Tidak ditandai apa pun. Tekan Batalkan tolak kalau berubah pikiran.",
  },
  { key: "semua", label: "Semua", match: () => true, title: "Semua item yang pernah dinilai", text: "Yang belum kamu cek di depan, lalu yang terbaru." },
];
const currentTab = () => TABS.find((t) => t.key === tab) || TABS[0];

async function approve(chosen) {
  const ready = chosen.filter((i) => needsApproval(i) && !busy(i) && (i.status === "checked" || reasonsFor(i).length));
  if (!ready.length) return;
  const sent = await submit(ready.map((i) => ({ item: i, mark: i.status, reasons: i.status === "revision" ? reasonsFor(i) : [] })));
  if (sent) ready.forEach((i) => picked.delete(i.itemId));
}

// Item ragu: tandanya kamu pilih sendiri, tab pekerja hanya menekannya.
function decide(i, mark) {
  const reasons = mark === "revision" ? [...(chosenReasons.get(i.itemId) || [])] : [];
  if (!needsDecision(i) || busy(i) || (mark === "revision" && !reasons.length)) return;
  return submit([{ item: i, mark, reasons }]);
}

async function submit(marks) {
  try {
    const queue = marks.map(({ item, mark, reasons }) => ({ itemId: item.itemId, name: item.name, mark, reasons }));
    for (let n = 0; n < queue.length; n += SEND_LIMIT) await send("approve", { items: queue.slice(n, n + SEND_LIMIT) });
    await refreshJobs();
    return true;
  } catch (error) {
    count.textContent = `Gagal mengirim: ${error.message}`;
    return false;
  }
}

async function dismiss(item, value) {
  try {
    await send("dismiss", { body: { itemId: item.itemId, dismissed: value } });
    item.dismissed = value;
    snapshot = "";
    picked.delete(item.itemId);
    render();
  } catch (error) {
    count.textContent = `Gagal: ${error.message}`;
  }
}

// Item yang ditandai otomatis: "ok" = memang benar, bukan ok = salah, dan Checked otomatis dimatikan.
async function review(chosen, ok) {
  if (!chosen.length) return;
  try {
    for (let n = 0; n < chosen.length; n += SEND_LIMIT)
      await send("review", { body: { itemIds: chosen.slice(n, n + SEND_LIMIT).map((i) => i.itemId), ok } });
    for (const i of chosen) {
      i.autoReviewed = ok ? 1 : -1;
      picked.delete(i.itemId);
    }
    snapshot = "";
    render();
  } catch (error) {
    count.textContent = `Gagal: ${error.message}`;
  }
}

const AUTO_TEXT = {
  uji: "Akan otomatis (uji kering, belum ditandai)",
  antre: "Otomatis: menunggu giliran ditandai",
  gagal: "Otomatis gagal",
  batal: "Otomatis dibatalkan",
};
function autoLine(i) {
  if (!automatic(i)) return null;
  if (i.auto === "ditandai") {
    const text = { 1: "Otomatis, sudah kamu cek", "-1": "Otomatis, kamu bilang salah" }[i.autoReviewed] || "Otomatis, belum kamu cek";
    return node("div", `auto ${i.autoReviewed ? "" : "new"}`.trim(), i.autoSample && !i.autoReviewed ? `${text} · contoh acak, cek ini dulu` : text);
  }
  return node("div", "auto", `${AUTO_TEXT[i.auto]}${i.autoNote ? `: ${i.autoNote}` : ""}`);
}

function reasonChips(i) {
  const box = node("div", "reasons");
  if (needsDecision(i) && !busy(i)) {
    const chosen = chosenReasons.get(i.itemId) || new Set();
    for (const reason of REASONS) {
      const button = node("button", chosen.has(reason) ? "choice on" : "choice", reason);
      button.type = "button";
      button.title = "Alasan untuk Revision";
      button.setAttribute("aria-pressed", String(chosen.has(reason)));
      button.addEventListener("click", () => {
        chosen.has(reason) ? chosen.delete(reason) : chosen.add(reason);
        chosenReasons.set(i.itemId, chosen);
        render();
      });
      box.append(button);
    }
    return box;
  }
  if (!needsApproval(i) || busy(i)) {
    i.reasons.forEach((r) => box.append(node("span", "chip reason", r)));
    return box;
  }
  // Klik alasan untuk membuangnya sebelum disetujui.
  for (const reason of i.reasons) {
    const off = dropped.get(i.itemId)?.has(reason);
    const label = node("label", off ? "off" : "", reason);
    label.title = off ? "Klik untuk memakai alasan ini lagi" : "Klik untuk membuang alasan ini";
    label.addEventListener("click", () => {
      const set = dropped.get(i.itemId) || new Set();
      set.has(reason) ? set.delete(reason) : set.add(reason);
      dropped.set(i.itemId, set);
      render();
    });
    box.append(label);
  }
  return box;
}

function actions(i) {
  const bar = node("div", "actions");
  bar.append(
    iconLink(ICON.image, i.imageUrl.replace("/thumbnail/", "/"), "Lihat gambar penuh"),
    iconLink(ICON.open, i.url, "Buka halaman item"),
  );
  if (needsDecision(i)) {
    const good = node("button", "icon approve checked", "✓ Checked");
    good.type = "button";
    good.title = "Tandai Checked di kyou.id";
    good.disabled = busy(i);
    good.addEventListener("click", () => decide(i, "checked"));
    const bad = node("button", "icon approve", "⚠ Revision");
    bad.type = "button";
    bad.disabled = busy(i) || !chosenReasons.get(i.itemId)?.size;
    bad.title = bad.disabled ? "Pilih alasannya dulu" : "Tandai Revision di kyou.id dengan alasan yang menyala";
    bad.addEventListener("click", () => decide(i, "revision"));
    bar.append(good, bad);
    return bar;
  }
  if (i.dismissed) {
    const undo = node("button", "icon double", "Batalkan tolak");
    undo.type = "button";
    undo.addEventListener("click", () => dismiss(i, false));
    bar.append(undo);
    return bar;
  }
  if (needsReview(i)) {
    const good = node("button", "icon approve checked", "✓ Sudah dicek");
    good.type = "button";
    good.title = "Tanda Checked-nya memang benar";
    good.addEventListener("click", () => review([i], true));
    const bad = node("button", "icon reject", "✕ Salah");
    bad.type = "button";
    bad.title = "Checked otomatis dimatikan. Tandanya kamu ubah sendiri di kyou.id";
    bad.addEventListener("click", () => review([i], false));
    bar.append(good, bad);
    return bar;
  }
  if (!needsApproval(i)) return bar;
  const yes = node("button", `icon approve ${i.status}`, "✓ Setujui");
  yes.type = "button";
  yes.title = i.status === "checked" ? "Tandai Checked di kyou.id" : "Tandai Revision di kyou.id dengan alasan yang menyala";
  yes.disabled = busy(i) || (i.status === "revision" && !reasonsFor(i).length);
  yes.addEventListener("click", () => approve([i]));
  const no = node("button", "icon reject", "✕ Tolak");
  no.type = "button";
  no.title = "Saran salah, jangan ditandai";
  no.disabled = busy(i);
  no.addEventListener("click", () => dismiss(i, true));
  bar.append(yes, no);
  return bar;
}

function card(i) {
  const box = node("article", "card");
  if (picked.has(i.itemId)) box.classList.add("picked");
  const image = node("img", "thumb");
  image.src = i.imageUrl;
  image.alt = "";
  image.loading = "lazy";
  box.append(image, node("span", `chip ${i.status} verdict`, LABEL[i.status] || i.status));
  if (selectable(i)) {
    const pick = node("input", "pick");
    pick.type = "checkbox";
    pick.checked = picked.has(i.itemId);
    const toggle = () => {
      picked.has(i.itemId) ? picked.delete(i.itemId) : picked.add(i.itemId);
      render();
    };
    // Klik fotonya juga memilih, supaya tidak perlu membidik kotak kecil.
    pick.title = image.title = "Klik untuk memilih, lalu pakai tombol di atas";
    image.classList.add("pickable");
    pick.addEventListener("change", toggle);
    image.addEventListener("click", toggle);
    box.append(pick);
  }

  const body = node("div", "body");
  const name = node("a", "name", i.name);
  name.href = i.url;
  name.target = "_blank";
  name.rel = "noreferrer";
  name.title = i.name;
  const meta = node("div", "meta");
  meta.append(node("span", "", `#${i.itemId}`));
  if (i.category) meta.append(node("span", "chip cat", i.category));
  if (i.imageCount) meta.append(node("span", "", `${i.imageCount} gambar`));
  body.append(name, meta, reasonChips(i));
  const place = stockLine(i);
  if (place) body.append(place);
  if (i.note) body.append(node("div", "note", `“${i.note}”`));

  const mine = node("div", "mine");
  const when = i.judgedAt.slice(0, 16).replace("T", " ");
  if (i.mark) {
    mine.append("Tandamu: ", node("b", "", LABEL[i.mark] || i.mark), { saran: " (lewat Yukinoshita)", otomatis: " (otomatis)" }[i.markSource] || "");
  } else if (i.siteMark) {
    mine.append("Tanda di kyou.id: ", node("b", "", LABEL[i.siteMark] || i.siteMark));
  } else {
    mine.append(i.dismissed ? "Saran ditolak" : "Belum ditandai di kyou.id");
  }
  mine.append(` · dinilai ${when}`);
  body.append(mine);

  const auto = autoLine(i);
  if (auto) body.append(auto);

  const job = jobs[i.itemId];
  const JOB_TEXT = { menunggu: "⏳ Menunggu giliran Yukinoshita", proses: "🔄 Sedang ditandai…", ok: "✅", gagal: "❌ Gagal:" };
  if (job) body.append(node("div", `job ${job.status}`, `${JOB_TEXT[job.status] || job.status} ${job.message || ""}`.trim()));
  body.append(actions(i));
  box.append(body);
  return box;
}

function renderTabs() {
  tabsBar.replaceChildren(
    ...TABS.map((t) => {
      const button = node("button", "", `${t.label} (${items.filter((i) => t.match(i) && passes(i)).length})`);
      button.type = "button";
      button.setAttribute("role", "tab");
      button.setAttribute("aria-selected", String(t.key === tab));
      button.addEventListener("click", () => {
        tab = t.key;
        page = 0;
        render();
      });
      return button;
    }),
  );
}

// Saringan berlaku di semua tab. Tanggal = kapan item dinilai.
const FILTERS = [
  { el: $("fCategory"), all: "Semua kategori", values: (i) => [i.category || "Tanpa kategori"] },
  { el: $("fDay"), all: "Semua tanggal", values: (i) => [i.judgedAt.slice(0, 10)], newestFirst: true },
  { el: $("fReason"), all: "Semua alasan", values: (i) => i.reasons },
  { el: $("fPhoto"), all: "Semua lokasi", values: (i) => (PHOTO[i.photo] ? [PHOTO[i.photo]] : []) },
];
const passes = (i) => FILTERS.every((f) => !f.el.value || f.values(i).includes(f.el.value));

function renderFilters() {
  for (const f of FILTERS) {
    const values = [...new Set(items.flatMap(f.values))].sort();
    if (f.newestFirst) values.reverse();
    const key = values.join("|");
    // Pilihan yang sedang terbuka tidak dibangun ulang kalau isinya sama.
    if (f.key !== key) {
      const chosen = f.el.value;
      f.el.replaceChildren(new Option(f.all, ""), ...values.map((v) => new Option(v, v)));
      f.el.value = values.includes(chosen) ? chosen : "";
      f.key = key;
    }
    f.el.classList.toggle("on", Boolean(f.el.value));
  }
  $("fClear").style.display = FILTERS.some((f) => f.el.value) ? "" : "none";
}

// Hanya yang dipilih DAN terlihat di saringan sekarang, supaya tidak ada yang ikut tanpa kelihatan.
const chosenItems = (match = needsApproval) => visible.filter((i) => picked.has(i.itemId) && match(i) && !busy(i));
const shownItems = () => visible.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
// Yang kamu pilih, atau satu halaman penuh kalau belum memilih apa-apa.
const toReview = () => {
  const chosen = chosenItems(needsReview);
  return chosen.length ? chosen : shownItems().filter(needsReview);
};

function render() {
  renderFilters();
  const query = search.value.trim().toLowerCase();
  const current = currentTab();
  visible = items.filter((i) => current.match(i) && passes(i) && (!query || `${i.itemId} ${i.name}`.toLowerCase().includes(query)));
  // Di semua tab: yang belum kamu cek (contoh acak lebih dulu), yang menunggu keputusanmu, lalu yang sudah beres.
  const rank = (i) => (needsReview(i) ? (i.autoSample ? 0 : 1) : needsApproval(i) || needsDecision(i) ? 2 : 3);
  visible.sort((a, b) => rank(a) - rank(b));
  // Daftar foto: urut rak, supaya barangnya bisa diambil sekali jalan.
  if ($("fPhoto").value === PHOTO.bisa) visible.sort(compareShelf);
  const pages = Math.max(1, Math.ceil(visible.length / PAGE_SIZE));
  page = Math.min(page, pages - 1);
  const shown = shownItems();
  renderTabs();
  $("infoTitle").textContent = current.title;
  const unread = items.filter(needsReview).length;
  $("infoText").textContent =
    tab !== "otomatis"
      ? current.text
      : `${unread} belum kamu cek. Kalau ada yang salah, tekan Salah dan ubah tandanya di kyou.id. Checked otomatis langsung mati. ` +
        "Item uji kering ikut tampil, tapi tidak ditandai.";
  count.textContent = visible.length
    ? `${page * PAGE_SIZE + 1}–${page * PAGE_SIZE + shown.length} dari ${visible.length} · hal ${page + 1}/${pages}`
    : "0 item";
  $("prev").disabled = page === 0;
  $("next").disabled = page >= pages - 1;

  const pickable = shown.filter(selectable);
  const chosen = chosenItems();
  const approving = chosen.length > 0 || pickable.some(needsApproval);
  const reviewable = toReview();
  $("reviewPage").style.display = reviewable.length ? "" : "none";
  $("reviewPage").textContent = chosenItems(needsReview).length
    ? `Yang dipilih sudah dicek (${reviewable.length})`
    : `Semua di halaman ini sudah dicek (${reviewable.length})`;
  $("pickAllWrap").style.display = pickable.length ? "" : "none";
  pickAll.checked = pickable.length > 0 && pickable.every((i) => picked.has(i.itemId));
  approveSelected.style.display = approving ? "" : "none";
  approveSelected.disabled = !chosen.length;
  approveSelected.textContent = `Setujui yang dipilih (${chosen.length})`;
  rejectSelected.style.display = approving ? "" : "none";
  rejectSelected.disabled = !chosen.length;
  rejectSelected.textContent = `Tolak yang dipilih (${chosen.length})`;

  list.replaceChildren(...shown.map(card));
  if (!shown.length)
    list.append(node("p", "empty", items.length ? "Tidak ada item di sini." : "Belum ada item yang dinilai."));
}

// Item baru ditaruh di belakang urutan yang sudah tampil, supaya kartu yang mau diklik tidak bergeser.
function mergeItems(fresh) {
  const incoming = new Map(fresh.map((i) => [i.itemId, i]));
  const kept = items.filter((i) => incoming.has(i.itemId)).map((i) => incoming.get(i.itemId));
  const known = new Set(kept.map((i) => i.itemId));
  return [...kept, ...fresh.filter((i) => !known.has(i.itemId))];
}

function accept(fresh) {
  const text = JSON.stringify(fresh);
  if (text === snapshot) return false;
  snapshot = text;
  items = mergeItems(fresh);
  return true;
}

// Saran baru muncul sendiri selama halaman terbuka, tanpa F5.
async function autoRefresh() {
  if (refreshing || document.hidden || Date.now() - lastInput < IDLE_MS) return;
  refreshing = true;
  try {
    const fresh = (await send("history")).items;
    // Kursor bisa mulai bergerak selagi menunggu jawaban. Coba lagi di giliran berikutnya.
    if (Date.now() - lastInput >= IDLE_MS && accept(fresh)) render();
    $("live").textContent = "● Diperbarui otomatis";
    $("live").className = "live";
  } catch {
    $("live").textContent = "● Terputus dari Yukinoshita, mencoba lagi";
    $("live").className = "live off";
  } finally {
    refreshing = false;
  }
}

async function load() {
  try {
    accept((await send("history")).items);
    render();
  } catch (error) {
    count.textContent = "";
    list.replaceChildren(node("p", "empty", `Tidak bisa memuat. Pastikan Yukinoshita jalan di PC ini. (${error.message})`));
  }
}

// Pantau tab pekerja. Kalau ada item yang selesai, muat ulang supaya tandanya terlihat.
async function refreshJobs() {
  try {
    const fresh = (await send("jobs")).jobs || {};
    const finished = Object.values(fresh).some(
      (j) => j.status !== jobs[j.itemId]?.status && ["ok", "gagal"].includes(j.status),
    );
    jobs = fresh;
    if (finished) await load();
    else render();
  } catch {}
}

search.addEventListener("input", () => {
  page = 0;
  render();
});
$("prev").addEventListener("click", () => {
  page -= 1;
  render();
  scrollTo({ top: 0 });
});
$("next").addEventListener("click", () => {
  page += 1;
  render();
  scrollTo({ top: 0 });
});
pickAll.addEventListener("change", () => {
  shownItems().filter(selectable).forEach((i) => (pickAll.checked ? picked.add(i.itemId) : picked.delete(i.itemId)));
  render();
});
approveSelected.addEventListener("click", () => approve(chosenItems()));
$("reviewPage").addEventListener("click", async () => {
  await review(toReview(), true);
  scrollTo({ top: 0 }); // yang belum dicek naik ke depan
});
rejectSelected.addEventListener("click", async () => {
  rejectSelected.disabled = true;
  for (const item of chosenItems()) await dismiss(item, true);
});
for (const f of FILTERS)
  f.el.addEventListener("change", () => {
    page = 0;
    render();
  });
$("fClear").addEventListener("click", () => {
  for (const f of FILTERS) f.el.value = "";
  page = 0;
  render();
});
$("copy").addEventListener("click", async () => {
  await navigator.clipboard.writeText(visible.map((i) => i.itemId).join("\n"));
  count.textContent = `${visible.length} item ID disalin`;
});

count.textContent = "Memuat…";
load().then(refreshJobs);
setInterval(() => {
  if (Object.values(jobs).some((j) => ["menunggu", "proses"].includes(j.status))) refreshJobs();
}, 2000);
for (const type of ["pointermove", "pointerdown", "wheel", "keydown"])
  addEventListener(type, () => (lastInput = Date.now()), { passive: true });
setInterval(autoRefresh, REFRESH_MS);
document.addEventListener("visibilitychange", autoRefresh);
