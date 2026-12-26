// Cari foto: figure disusun jadi kolase tiga panel, barang lain cukup dipilih dan diunduh. Upload ke kyou.id tetap kamu sendiri.
const SHOP = "https://otakumode.com";
const SORT_LIMIT = 12; // sama dengan MAX_COLLAGE_PHOTOS di bot
const SORT_SIDE = 640;
const CODE_WAIT_MS = 45000;
const SMALL_SIDE = 500;
const VIEW_NAMES = { depan: "Depan", samping: "Samping", serong_belakang: "Serong belakang", belakang: "Belakang", zoom: "Zoom", kolase: "Kolase", lain: "Lain", ragu: "Belum jelas" };
const isFigure = (i) => i.kind === "figure";
const onlyOne = (i) => i.reasons.includes("Image only 1");
const TABS = [
  { key: "satu", label: "Figure: gambar cuma satu", match: (i) => !i.done && isFigure(i) && onlyOne(i), text: "Tambah gambarnya, lalu buat kolase." },
  { key: "merch", label: "Merch: gambar cuma satu", match: (i) => !i.done && i.kind === "merch" && onlyOne(i), text: "Cari gambar tambahannya. Yang juga Perlu Foto Fisik tetap harus difoto." },
  { key: "manga", label: "Manga: gambar cuma satu", match: (i) => !i.done && i.kind === "manga" && onlyOne(i), text: "Cari gambar tambahannya. Nomor jilidnya harus sama." },
  { key: "kolase", label: "Figure: gambar utama perlu diganti", match: (i) => !i.done && isFigure(i) && !onlyOne(i), text: "Cek dulu gambar lain di halaman itemnya, kadang fotonya sudah ada di sana." },
  { key: "utama", label: "Merch: gambar utama perlu diganti", match: (i) => !i.done && !isFigure(i) && !onlyOne(i), text: "Cek dulu gambar lain di halaman itemnya. Kalau foto yang benar sudah ada, jadikan gambar utama lewat Image Manager." },
  { key: "selesai", label: "Selesai", match: (i) => i.done, text: "Item hilang dari sini setelah gambarnya diganti di kyou.id dan daftarnya diperbarui." },
];
let items = [];
let queue = null; // kapan antrean Image Review terakhir dibaca
let tab = "satu";
let item = null; // yang sedang dikerjakan
let photos = []; // { url, page, title }
let work = { seen: {}, panels: [null, null, null] }; // seen: hasil pemilahan per foto; panels: { url, z, cx, cy }
let selected = 0;
let barcode = "";
let looking = ""; // alamat foto yang sedang dicek (bukan figure)
let sorting = false;
let sortAgain = false;
const bitmaps = new Map(); // url -> Promise<ImageBitmap>
const photoKey = (id) => `foto:${id}`;
const workKey = (id) => `susun:${id}`;
const codeKey = (id) => `barcode:${id}`;
const hostOf = (url) => (url.startsWith("https:") ? new URL(url).hostname : "");

// ---- daftar ----
function card(i) {
  const box = node("article", "card");
  const image = node("img", "thumb");
  image.src = i.imageUrl;
  image.alt = "";
  image.loading = "lazy";
  const body = node("div", "body");
  const name = node("a", "name", i.name);
  name.href = `#${i.itemId}`;
  name.title = i.name;
  const meta = node("div", "meta");
  meta.append(node("span", "", `#${i.itemId}`), node("span", "chip cat", i.category), node("span", "", `${i.imageCount} gambar`));
  const reasons = node("div", "reasons");
  reasons.append(...i.reasons.map((r) => node("span", "chip reason", r)));
  const bar = node("div", "actions");
  const open = node("a", "icon double approve", isFigure(i) ? "Buat kolase" : "Cari foto");
  open.href = `#${i.itemId}`;
  bar.append(open);
  const place = stockLine(i);
  body.append(name, meta, reasons, ...(place ? [place] : []), ...(i.note ? [node("p", "note", i.note)] : []), ...markedLine(i), bar);
  box.append(image, body);
  return box;
}

function renderList() {
  const current = TABS.find((t) => t.key === tab);
  $("tabs").replaceChildren(
    ...TABS.map((t) => {
      const button = node("button", "", `${t.label} (${items.filter(t.match).length})`);
      button.type = "button";
      button.setAttribute("role", "tab");
      button.setAttribute("aria-selected", String(t.key === tab));
      button.addEventListener("click", () => {
        tab = t.key;
        renderList();
      });
      return button;
    }),
  );
  const query = $("search").value.trim().toLowerCase();
  const shown = items.filter((i) => current.match(i) && `${i.itemId} ${i.name} ${i.category}`.toLowerCase().includes(query));
  $("infoTitle").textContent = current.label;
  $("infoText").textContent = current.text;
  $("count").textContent = `${shown.length} item`;
  $("list").replaceChildren(...shown.map(card));
  if (!shown.length) $("list").append(node("p", "empty", "Tidak ada item di sini."));
  renderQueue(queue);
}

// ---- foto ----
const allowed = (url) => !hostOf(url) || chrome.permissions.contains({ origins: [`https://${hostOf(url)}/*`] });
function bitmap(url) {
  if (!bitmaps.has(url)) {
    // Situs yang belum diizinkan tidak diminta sama sekali: penolakan CORS-nya tercatat sebagai error extension.
    const loading = Promise.resolve(allowed(url))
      .then((ok) => (ok ? fetch(url) : Promise.reject(new Error(`${hostOf(url)} belum diizinkan, tekan tombol Izinkan membaca foto dulu`))))
      .then((r) => (r.ok ? r.blob() : Promise.reject(new Error(`situsnya menjawab ${r.status}`))))
      .then((blob) => createImageBitmap(blob));
    loading.catch(() => bitmaps.delete(url));
    bitmaps.set(url, loading);
  }
  return bitmaps.get(url);
}

const saveWork = () => chrome.storage.local.set({ [workKey(item.itemId)]: work });
const savePhotos = () => chrome.storage.local.set({ [photoKey(item.itemId)]: photos });
async function addPhotos(added) {
  const known = new Set(photos.map((p) => p.url));
  photos = [...photos, ...added.filter((p) => !known.has(p.url))];
  await savePhotos();
}

async function usePhoto(index, url) {
  const image = await bitmap(url);
  work.panels[index] = { url, ...startPos(index, image, work.seen[url]) };
}

async function choose(url) {
  if (!isFigure(item)) {
    looking = url;
    return renderWork();
  }
  const id = item.itemId;
  try {
    await usePhoto(selected, url);
    if (item?.itemId !== id) return;
    await saveWork();
    // Lanjut ke panel yang masih kosong.
    const empty = work.panels.findIndex((p) => !p);
    if (empty >= 0) selected = empty;
  } catch (error) {
    $("photoStatus").textContent = `Foto ini tidak bisa dibuka (${error.message}). Pilih foto lain.`;
  }
  renderWork();
}

function photoCard(p) {
  const seen = work.seen[p.url];
  const box = node("div", "photo");
  const pick = node("button", "shot");
  pick.type = "button";
  const image = node("img");
  image.src = p.url;
  image.alt = p.title || "Calon foto";
  // Sebagian situs, misalnya MyFigureCollection, menolak fotonya dibuka di luar halamannya sendiri.
  image.addEventListener("error", () => {
    pick.replaceChildren(node("span", "refused", "Ditolak situsnya"));
    $("photoHelp").hidden = false;
  });
  pick.append(image);
  pick.addEventListener("click", () => choose(p.url));
  const used = isFigure(item) ? work.panels.flatMap((panel, n) => (panel?.url === p.url ? [PANELS[n].label] : [])) : p.url === looking ? ["Dicek"] : [];
  if (used.length) box.classList.add("used");
  const line = node("div", "meta");
  if (seen) line.append(node("span", "chip cat", VIEW_NAMES[seen.view] || seen.view));
  if (p.exact) line.append(node("span", "chip checked", "Barcode cocok"));
  if (seen?.version === "beda") line.append(node("span", "chip revision", "Versi beda?"));
  if (used.length) line.append(node("span", "chip checked", used.join(", ")));
  const foot = node("div", "meta");
  if (hostOf(p.page || "")) {
    const from = node("a", "", hostOf(p.page).replace(/^www\./, ""));
    from.href = p.page;
    from.target = "_blank";
    from.rel = "noreferrer";
    foot.append(from);
  } else foot.append(node("span", "", "dari PC"));
  const remove = node("button", "link", "Hapus");
  remove.type = "button";
  remove.addEventListener("click", async () => {
    photos = photos.filter((q) => q.url !== p.url);
    work.panels = work.panels.map((panel) => (panel?.url === p.url ? null : panel));
    await Promise.all([savePhotos(), saveWork()]);
    renderWork();
  });
  const save = node("button", "link", "Unduh");
  save.type = "button";
  save.addEventListener("click", () => savePhoto(p).then(
    (folder) => ($("photoStatus").textContent = `Foto tersimpan di ${folder}`),
    (error) => ($("photoStatus").textContent = `Gagal menyimpan: ${error.message}`),
  ));
  foot.append(save, remove);
  box.append(pick, line, foot);
  return box;
}

const base64 = async (blob) => {
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let text = "";
  for (let n = 0; n < bytes.length; n += 8192) text += String.fromCharCode(...bytes.subarray(n, n + 8192));
  return btoa(text);
};
// Disimpan oleh bot, karena extension hanya bisa menyimpan ke folder Download. Hasilnya alamat folder itemnya.
async function download(blob, name) {
  const reply = await askBot("savePhoto", { itemId: item.itemId, name, data: await base64(blob) });
  if (reply.problem) throw new Error(reply.problem);
  return reply.folder;
}
async function savePhoto(p) {
  const name = String(photos.indexOf(p) + 1);
  const image = await bitmap(p.url);
  const sheet = new OffscreenCanvas(image.width, image.height);
  const pen = sheet.getContext("2d");
  pen.fillStyle = "#fff";
  pen.fillRect(0, 0, image.width, image.height);
  pen.drawImage(image, 0, 0);
  return download(await sheet.convertToBlob({ type: "image/jpeg", quality: 0.95 }), name);
}

// ---- pemilahan oleh AI ----
// Langsung ke bot, tidak lewat background.js: Chrome menghentikan background yang menunggu jawaban lebih dari 30 detik.
async function askBot(route, body) {
  const { port, token } = await (await fetch(chrome.runtime.getURL("config.local.json"))).json();
  const response = await fetch(`http://127.0.0.1:${port}/skim/${route}`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Skim-Token": token },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(180000),
  });
  if (!response.ok) throw new Error(`bot menjawab ${response.status}`);
  return response.json();
}

async function small(image) {
  const scale = Math.min(1, SORT_SIDE / Math.max(image.width, image.height));
  const sheet = new OffscreenCanvas(Math.round(image.width * scale), Math.round(image.height * scale));
  const pen = sheet.getContext("2d");
  pen.fillStyle = "#fff";
  pen.fillRect(0, 0, sheet.width, sheet.height);
  pen.drawImage(image, 0, 0, sheet.width, sheet.height);
  return base64(await sheet.convertToBlob({ type: "image/jpeg", quality: 0.8 }));
}

// AI kadang salah mengira letak kepala, dan kepalanya jadi terpotong. Yang dipakai selalu yang paling atas.
async function measureHeads() {
  for (const p of photos) {
    const seen = work.seen[p.url];
    if (!seen || seen.measured || !(await allowed(p.url))) continue;
    const image = await bitmap(p.url).catch(() => null);
    if (!image) continue;
    const width = 160;
    const height = Math.max(2, Math.round((image.height * width) / image.width));
    const pen = new OffscreenCanvas(width, height).getContext("2d");
    pen.fillStyle = "#fff";
    pen.fillRect(0, 0, width, height);
    pen.drawImage(image, 0, 0, width, height);
    seen.top = Math.min(seen.top, contentTop(pen.getImageData(0, 0, width, height).data, width, height));
    seen.measured = true;
  }
}

// replace = tombolnya kamu tekan sendiri, jadi susunan lama boleh diganti.
async function arrange(replace = false) {
  if (!item || !isFigure(item)) return;
  if (sorting) return void (sortAgain = true); // foto yang masuk belakangan dipilah setelah ini selesai
  const id = item.itemId;
  sorting = true;
  sortAgain = false;
  $("arrange").disabled = true;
  let problem = "";
  try {
    const open = await Promise.all(photos.map((p) => allowed(p.url)));
    const waiting = photos.filter((p, n) => open[n] && !work.seen[p.url]);
    for (let n = 0; n < waiting.length && !problem; n += SORT_LIMIT) {
      $("photoStatus").textContent = `Memilah ${waiting.length - n} foto...`;
      const loaded = (await Promise.all(waiting.slice(n, n + SORT_LIMIT).map((p) => bitmap(p.url).then((image) => ({ p, image }), () => null)))).filter(Boolean);
      if (!loaded.length) problem = "Fotonya ditolak situsnya. Salin gambarnya di situs itu, lalu tempel di sini dengan Ctrl+V.";
      else {
        const views = (await askBot("sortPhotos", { itemId: id, photos: await Promise.all(loaded.map((l) => small(l.image))) })).photos;
        if (item?.itemId !== id) return;
        if (views) loaded.forEach((l, at) => (work.seen[l.p.url] = views[at]));
        else problem = "AI sedang penuh. Pilih fotonya sendiri, atau coba pilah lagi nanti.";
      }
    }
    await measureHeads();
    if (item?.itemId !== id) return;
    work.seen = settleVersions(photos, work.seen);
    const wanted = pickPhotos(photos, work.seen);
    for (const [n, url] of wanted.entries()) if (url && (replace || !work.panels[n])) await usePhoto(n, url).catch(() => {});
    if (item?.itemId !== id) return;
    await saveWork();
  } catch (error) {
    problem = `Gagal memilah: ${error.message}. Fotonya tetap bisa kamu pilih sendiri.`;
  } finally {
    sorting = false;
    $("arrange").disabled = false;
  }
  if (item?.itemId !== id) return;
  await renderWork();
  if (problem) $("photoStatus").textContent = problem;
  else if (sortAgain) await arrange();
}

// ---- kolase ----
let lineColor = "#ffffff";
let drawing = 0;
async function draw(target = $("canvas"), clean = false) {
  const turn = ++drawing;
  const sheet = new OffscreenCanvas(SIZE, SIZE);
  const pen = sheet.getContext("2d");
  pen.fillStyle = lineColor; // celah di antara panel jadi garisnya
  pen.fillRect(0, 0, SIZE, SIZE);
  for (const [n, panel] of PANELS.entries()) {
    const chosen = work.panels[n];
    const image = chosen && (await bitmap(chosen.url).catch(() => null));
    if (image) {
      const c = cropOf(panel, image, chosen);
      pen.imageSmoothingQuality = "high";
      pen.drawImage(image, c.x, c.y, c.w, c.h, panel.x, panel.y, panel.w, panel.h);
    } else if (!clean) {
      pen.fillStyle = "#e4e4ea";
      pen.fillRect(panel.x, panel.y, panel.w, panel.h);
      pen.fillStyle = "#6b6b78";
      pen.font = "600 34px system-ui";
      pen.textAlign = "center";
      pen.fillText(chosen ? "Foto tidak bisa dibuka" : `Belum ada ${panel.need}`, panel.x + panel.w / 2, panel.y + panel.h / 2, panel.w - 20);
    }
    if (!clean && n === selected) {
      pen.strokeStyle = "#ff5a1f";
      pen.lineWidth = 8;
      pen.strokeRect(panel.x + 4, panel.y + 4, panel.w - 8, panel.h - 8);
    }
  }
  if (turn === drawing) target.getContext("2d").drawImage(sheet, 0, 0); // gambar yang lebih baru sudah jalan
  return sheet;
}

const missing = () => PANELS.filter((_, n) => !work.panels[n]).map((p) => p.need);

async function renderWork() {
  if (!item) return;
  const figure = isFigure(item);
  if (!photos.some((p) => p.url === looking)) looking = photos[0]?.url || "";
  $("collageSide").hidden = !figure;
  $("previewSide").hidden = figure || !looking;
  $("photoTitle").textContent = figure ? `2. Pilih foto untuk panel ${PANELS[selected].label}` : "2. Foto yang ketemu";
  $("photoHelp").hidden = true;
  $("photos").replaceChildren(...photos.map(photoCard));
  $("photoStatus").textContent = photos.length
    ? `${photos.length} foto. ${figure ? `Klik foto untuk memasangnya di panel ${PANELS[selected].label}.` : "Klik foto untuk melihatnya lebih besar."}`
    : "Belum ada foto. Cari dulu di sebelah kiri.";
  $("saveAll").hidden = !photos.length;
  $("arrange").hidden = !figure || !photos.length;
  $("manager").href = managerUrl(item.itemId);
  $("done").textContent = item.done ? "Kembalikan ke daftar" : "✓ Sudah diupload";
  await askAccess();
  if (!figure) return showPreview();
  const chosen = work.panels[selected];
  $("zoom").disabled = !chosen;
  $("zoom").value = chosen?.z || 1;
  const lacking = missing();
  const versions = work.panels.map((p) => p && work.seen[p.url]?.version);
  $("verdict").className = lacking.length || versions.includes("beda") ? "job gagal" : versions.every((v) => v === "cocok") ? "job ok" : "job proses";
  $("verdict").textContent = lacking.length
    ? `Belum lengkap: belum ada ${lacking.join(", ")}.`
    : versions.includes("beda")
      ? "Lengkap, tapi ada foto yang versinya mungkin beda. Bandingkan dulu dengan nama itemnya."
      : versions.every((v) => v === "cocok")
        ? "Lengkap. Cek sekali lagi versinya sebelum diupload."
        : "Lengkap, tapi versinya belum bisa dipastikan. Bandingkan dulu dengan nama itemnya.";
  $("download").disabled = lacking.length > 0;
  await draw();
}

function showPreview() {
  const image = $("preview");
  if (image.src !== looking) {
    $("previewInfo").textContent = "";
    image.src = looking;
  }
  image.onerror = () => ($("previewInfo").textContent = "Foto ini tidak bisa ditampilkan. Pilih foto lain.");
  image.onload = () => {
    const small = Math.min(image.naturalWidth, image.naturalHeight) < SMALL_SIDE;
    $("previewInfo").textContent = `${image.naturalWidth} × ${image.naturalHeight} piksel.${small ? " Fotonya kecil, buka situs aslinya untuk versi yang lebih besar." : ""}`;
  };
  if (image.complete && image.naturalWidth) image.onload();
}

// Situs yang belum pernah dipakai perlu izin sekali, lewat klik.
async function askAccess() {
  const blocked = [...new Set((await Promise.all(photos.map(async (p) => ((await allowed(p.url)) ? "" : hostOf(p.url))))).filter(Boolean))];
  $("allow").hidden = !blocked.length;
  $("allow").textContent = `Izinkan membaca foto dari ${blocked.join(", ")}`;
  $("allow").onclick = async () => {
    if (await chrome.permissions.request({ origins: blocked.map((h) => `https://${h}/*`) })) await renderWork().then(() => arrange());
  };
}

const canvas = $("canvas");
const pointIn = (event) => {
  const box = canvas.getBoundingClientRect();
  return { x: ((event.clientX - box.left) / box.width) * SIZE, y: ((event.clientY - box.top) / box.height) * SIZE };
};
const panelAt = ({ x, y }) => PANELS.findIndex((p) => x >= p.x && x <= p.x + p.w && y >= p.y && y <= p.y + p.h);
let drag = null;
let saving = 0;
const changed = () => {
  clearTimeout(saving);
  saving = setTimeout(saveWork, 300);
  return draw();
};
async function move(dx, dy) {
  const chosen = work.panels[selected];
  if (!chosen) return;
  const image = await bitmap(chosen.url);
  const c = cropOf(PANELS[selected], image, chosen);
  const ratio = c.w / PANELS[selected].w;
  Object.assign(chosen, cropOf(PANELS[selected], image, { z: chosen.z, cx: chosen.cx - (dx * ratio) / image.width, cy: chosen.cy - (dy * ratio) / image.height }).pos);
  await changed();
}
async function zoomTo(z) {
  const chosen = work.panels[selected];
  if (!chosen) return;
  Object.assign(chosen, cropOf(PANELS[selected], await bitmap(chosen.url), { ...chosen, z }).pos);
  $("zoom").value = chosen.z;
  await changed();
}
canvas.addEventListener("pointerdown", (event) => {
  const at = pointIn(event);
  const hit = panelAt(at);
  if (hit < 0) return;
  if (hit !== selected) {
    selected = hit;
    renderWork();
  }
  drag = at;
  canvas.setPointerCapture(event.pointerId);
});
canvas.addEventListener("pointermove", (event) => {
  if (!drag) return;
  const at = pointIn(event);
  move(at.x - drag.x, at.y - drag.y).catch(() => {});
  drag = at;
});
for (const name of ["pointerup", "pointercancel"]) canvas.addEventListener(name, () => (drag = null));
canvas.addEventListener("keydown", (event) => {
  const step = { ArrowLeft: [-10, 0], ArrowRight: [10, 0], ArrowUp: [0, -10], ArrowDown: [0, 10] }[event.key];
  if (!step) return;
  event.preventDefault();
  move(...step).catch(() => {});
});
$("zoom").addEventListener("input", () => zoomTo(Number($("zoom").value)).catch(() => {}));
$("arrange").addEventListener("click", () => arrange(true));
$("download").addEventListener("click", async () => {
  const sheet = await draw($("canvas"), true);
  try {
    const folder = await download(await sheet.convertToBlob({ type: "image/jpeg", quality: 0.94 }), "kolase");
    $("verdict").textContent = `Kolase tersimpan di ${folder}`;
  } catch (error) {
    $("verdict").textContent = `Gagal menyimpan: ${error.message}`;
  }
  await draw();
});
$("previewSave").addEventListener("click", async () => {
  const chosen = photos.find((p) => p.url === looking);
  $("previewInfo").textContent = "Menyimpan...";
  await savePhoto(chosen).then(
    (folder) => ($("previewInfo").textContent = `Foto tersimpan di ${folder}`),
    (error) => ($("previewInfo").textContent = `Gagal menyimpan: ${error.message}`),
  );
});
$("saveAll").addEventListener("click", async () => {
  const id = item.itemId;
  $("saveAll").disabled = true;
  let saved = 0;
  let folder = "";
  let problem = "";
  for (const p of [...photos]) {
    if (item?.itemId !== id) break;
    $("photoStatus").textContent = `Mengunduh foto ${saved + 1} dari ${photos.length}...`;
    try {
      folder = await savePhoto(p);
      saved++;
    } catch (error) {
      problem = error.message;
    }
  }
  $("saveAll").disabled = false;
  if (item?.itemId !== id) return;
  const failed = photos.length - saved;
  $("photoStatus").textContent = [saved && `${saved} foto tersimpan di ${folder}`, failed && `${failed} foto gagal (${problem})`].filter(Boolean).join(". ");
});
// Pilihan garis berlaku untuk semua item sampai diganti lagi.
for (const input of document.querySelectorAll("input[name=line]"))
  input.addEventListener("change", () => {
    lineColor = input.value;
    chrome.storage.local.set({ warnaGaris: lineColor });
    if (item) draw();
  });
chrome.storage.local.get("warnaGaris").then(({ warnaGaris }) => {
  const saved = document.querySelector(`input[name=line][value="${warnaGaris === "#000000" ? "#000000" : "#ffffff"}"]`);
  saved.checked = true;
  lineColor = saved.value;
  if (item) draw();
});
async function addFiles(files) {
  const id = item.itemId;
  const added = [];
  for (const file of files) {
    const image = await createImageBitmap(file).catch(() => null);
    if (!image) continue;
    const scale = Math.min(1, 1600 / Math.max(image.width, image.height));
    const sheet = node("canvas");
    [sheet.width, sheet.height] = [Math.round(image.width * scale), Math.round(image.height * scale)];
    sheet.getContext("2d").drawImage(image, 0, 0, sheet.width, sheet.height);
    added.push({ url: sheet.toDataURL("image/jpeg", 0.92), page: "", title: file.name });
  }
  if (item?.itemId !== id) return;
  if (!added.length) return void ($("photoStatus").textContent = "File itu bukan gambar yang bisa dibuka.");
  await addPhotos(added);
  await renderWork();
  await arrange();
}
$("files").addEventListener("change", async () => {
  const files = [...$("files").files];
  $("files").value = "";
  await addFiles(files);
});
// Gambar yang disalin dari situs mana pun bisa langsung ditempel.
addEventListener("paste", (event) => {
  const files = [...(event.clipboardData?.files || [])].filter((f) => f.type.startsWith("image/"));
  if (!item || !files.length) return;
  event.preventDefault();
  addFiles(files);
});

// ---- barcode ----
const linkButtons = (links) =>
  links.map(([label, href]) => {
    const a = node("a", "btn small", label);
    a.href = href;
    a.target = "_blank";
    a.rel = "noreferrer";
    return a;
  });
const activate = () =>
  chrome.storage.local.set({ kolaseAktif: { itemId: item.itemId, name: item.name, imageUrl: item.imageUrl, imageCount: item.imageCount, barcode, at: Date.now() } });
function showBarcode() {
  $("code").value = barcode;
  $("codeRead").hidden = Boolean(barcode);
  $("codeLinks").replaceChildren(...linkButtons(barcode ? barcodeLinks(barcode, item.kind) : []));
  $("codeStatus").textContent = barcode ? "Cari pakai barcode, biasanya langsung ketemu produknya:" : "Barcode belum ada. Bisa diketik sendiri.";
}

let codeTab = null; // { id, timer } halaman item yang dibuka di belakang untuk membaca barcodenya
function closeCodeTab() {
  if (!codeTab) return;
  clearTimeout(codeTab.timer);
  chrome.tabs.remove(codeTab.id).catch(() => {});
  codeTab = null;
}
async function readBarcode() {
  closeCodeTab();
  const id = item.itemId;
  if (!item.url.startsWith("https://kyou.id/items/")) return;
  $("codeStatus").textContent = "Membaca barcode dari halaman kyou.id...";
  const tab = await chrome.tabs.create({ url: item.url, active: false });
  if (item?.itemId !== id) return void chrome.tabs.remove(tab.id).catch(() => {});
  codeTab = {
    id: tab.id,
    timer: setTimeout(() => {
      closeCodeTab();
      $("codeStatus").textContent = "Barcode tidak terbaca di halaman kyou.id. Ketik sendiri, atau cari pakai nama.";
    }, CODE_WAIT_MS),
  };
}
async function useBarcode(code) {
  closeCodeTab();
  barcode = code;
  showBarcode();
  await activate();
  await checkProducts();
}
addEventListener("pagehide", closeCodeTab);
$("codeRead").addEventListener("click", () => readBarcode().catch(() => showBarcode()));
$("codeForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const code = $("code").value.replace(/[\s-]/g, "");
  if (code && !kyouBarcode.valid(code)) return void ($("codeStatus").textContent = "Angka barcodenya tidak pas. Cek lagi.");
  if (code === barcode) return;
  if (code) return void (await chrome.storage.local.set({ [codeKey(item.itemId)]: code })); // dipakai lewat onChanged
  await chrome.storage.local.remove(codeKey(item.itemId));
  await useBarcode("");
});

// ---- Otakumode ----
// Pencariannya tidak mengenal barcode, tapi halaman produknya mencantumkannya.
const CHECK_LIMIT = 3;
let shown = []; // { product, button } hasil pencarian yang sedang tampil
const productPages = new Map(); // path -> Promise<{ photos, barcodes }>
function productPage(path) {
  if (!productPages.has(path)) {
    const loading = askBot("shop", { path }).then((reply) => (reply.problem ? Promise.reject(new Error(reply.problem)) : reply));
    loading.catch(() => productPages.delete(path));
    productPages.set(path, loading);
  }
  return productPages.get(path);
}
const isExact = (page) => (page.barcodes || []).some((code) => kyouBarcode.same(code, barcode));
async function checkProducts() {
  const [id, code, list] = [item?.itemId, barcode, shown];
  if (!code || !list.length) return;
  $("shopStatus").textContent = "Mencocokkan barcode...";
  let different = 0;
  for (const { product, button } of list.slice(0, CHECK_LIMIT)) {
    const page = await productPage(product.path).catch(() => null);
    if (item?.itemId !== id || barcode !== code || shown !== list) return;
    if (page && isExact(page)) {
      button.append(node("span", "chip checked", "Barcode cocok"));
      if (!photos.length) return takeProduct(product); // sudah pasti produk yang sama
      return void ($("shopStatus").textContent = "Ada produk dengan barcode yang sama:");
    }
    if (page?.barcodes?.length) different++;
  }
  $("shopStatus").textContent = different
    ? "Barcodenya tidak ada yang sama. Bisa versi lain atau cetak ulang, jadi bandingkan dulu:"
    : "Pilih produk yang versinya sama:";
}
async function searchShop(words) {
  shown = [];
  $("shopResults").replaceChildren();
  $("shopStatus").textContent = "Mencari...";
  const id = item.itemId;
  try {
    const reply = await askBot("shop", { words });
    if (reply.problem) throw new Error(reply.problem);
    const found = rankProducts(item.name, reply.products);
    if (item?.itemId !== id) return;
    $("shopStatus").textContent = found.length ? "Pilih produk yang versinya sama:" : "Tidak ada di Otakumode. Coba kata lain, atau pakai situs di bawah.";
    shown = found.slice(0, 6).map((p) => {
        const button = node("button", "result");
        button.type = "button";
        const image = node("img");
        image.src = p.thumb;
        image.alt = "";
        const text = node("span", "", p.title);
        const line = otherLine(item.name, p.title);
        if (line) text.append(" ", node("span", "chip revision", `Bukan ${line}?`));
        button.append(image, text);
        button.addEventListener("click", () => takeProduct(p));
        return { product: p, button };
      });
    $("shopResults").replaceChildren(...shown.map((s) => s.button));
    await checkProducts();
  } catch (error) {
    if (item?.itemId === id) $("shopStatus").textContent = `Gagal mencari: ${error.message}`;
  }
}

async function takeProduct(product) {
  const id = item.itemId;
  $("shopStatus").textContent = `Mengambil foto ${product.title}...`;
  try {
    const page = `${SHOP}${product.path}`;
    const reply = await productPage(product.path);
    const urls = reply.photos;
    if (item?.itemId !== id) return;
    if (!urls.length) throw new Error("tidak ada foto di halaman produknya");
    await addPhotos(urls.map((url) => ({ url, page, title: product.title, ...(isExact(reply) ? { exact: true } : {}) })));
    $("shopStatus").textContent = `${urls.length} foto diambil dari ${product.title}.${isExact(reply) ? " Barcode cocok." : ""}`;
    await arrange();
  } catch (error) {
    if (item?.itemId === id) $("shopStatus").textContent = `Gagal mengambil foto: ${error.message}`;
  }
}
$("shopForm").addEventListener("submit", (event) => {
  event.preventDefault();
  const words = $("shopWords").value.trim();
  if (words) searchShop(words);
});

// ---- buka dan tutup satu item ----
async function openItem(id) {
  closeCodeTab();
  shown = [];
  item = items.find((i) => i.itemId === id) || null;
  $("listView").hidden = Boolean(item);
  $("workView").hidden = !item;
  if (!item) return renderList();
  const saved = await chrome.storage.local.get([photoKey(id), workKey(id), codeKey(id)]);
  if (item?.itemId !== id) return;
  photos = saved[photoKey(id)] || [];
  work = saved[workKey(id)] || { seen: {}, panels: [null, null, null] };
  selected = 0;
  looking = "";
  barcode = saved[codeKey(id)] || "";
  await activate();
  showBarcode();
  $("itemName").textContent = `#${id} ${item.name}`;
  $("itemName").href = item.url;
  $("current").src = item.imageUrl.replace("/thumbnail/", "/");
  $("lens").href = lensLink($("current").src);
  $("itemNote").textContent = item.note;
  $("shopWords").value = searchWords(item.name, item.kind);
  $("shopForm").hidden = item.kind === "manga"; // Otakumode tidak menjual manga
  $("shopStatus").textContent = "";
  $("shopResults").replaceChildren();
  const links = item.imageCount > 1 ? [["Halaman kyou.id", item.url], ...siteLinks(item.name, item.kind)] : siteLinks(item.name, item.kind);
  $("links").replaceChildren(...linkButtons(links));
  scrollTo(0, 0);
  await renderWork();
  if (item?.itemId !== id) return;
  if (!barcode && !photos.length) readBarcode().catch(() => showBarcode());
  if (!photos.length && item.kind !== "manga") searchShop($("shopWords").value);
}
const route = () => openItem(Number(location.hash.slice(1)) || 0);
addEventListener("hashchange", route);
$("back").addEventListener("click", () => {
  location.hash = "";
});
$("done").addEventListener("click", async () => {
  try {
    await send("photoDone", { body: { itemId: item.itemId, done: !item.done, images: true } });
    if (!item.done) await chrome.storage.local.remove([photoKey(item.itemId), workKey(item.itemId), "kolaseAktif"]);
    await load();
    location.hash = "";
  } catch (error) {
    $("photoStatus").textContent = `Gagal menyimpan: ${error.message}`;
  }
});
$("search").addEventListener("input", renderList);
// Foto baru dari tombol di situs lain langsung masuk ke sini.
chrome.storage.onChanged.addListener((changes) => {
  if (changes.bacaAntrean) load();
  const code = item && changes[codeKey(item.itemId)]?.newValue;
  if (code && code !== barcode) useBarcode(code);
  const fresh = item && changes[photoKey(item.itemId)]?.newValue;
  const news = (list) => list.length + list.filter((p) => p.exact).length;
  if (!fresh || news(fresh) <= news(photos)) return;
  photos = fresh;
  renderWork().then(() => arrange());
});

async function load() {
  try {
    ({ items, queue } = await send("figures"));
    renderList();
  } catch (error) {
    $("count").textContent = `Terputus dari Yukinoshita (${error.message})`;
  }
}
load().then(route);
