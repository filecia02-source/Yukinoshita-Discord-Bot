// Tombol "Ambil foto dari halaman ini". Hanya muncul kalau kamu sedang mengerjakan satu item di
// halaman Cari foto, dan hanya mengambil alamat fotonya setelah tombolnya kamu tekan.
(() => {
  const ACTIVE_MS = 2 * 60 * 60 * 1000;
  const MIN_SIDE = 300;
  const BARCODE_WAIT_MS = 40000;
  const MAX_PHOTOS = 24;
  const IMAGE = /\.(?:jpe?g|png|webp)(?:$|[?!])/i;
  const kyou = location.hostname === "kyou.id";
  // Fotonya ditolak kalau dibuka di luar situs ini, jadi disalin sendiri.
  const copyOnly = /(^|\.)myfigurecollection\.net$/.test(location.hostname);
  // Foto milik pengguna tidak diambil, hanya foto produknya.
  const USER_PHOTO = /\/upload\/pictures\/|\/pictures?\//i;
  const absolute = (url) => {
    try {
      const found = new URL(url, location.href);
      return found.protocol === "https:" ? found.href : "";
    } catch {
      return "";
    }
  };
  const widest = (srcset) =>
    (srcset || "")
      .split(/,\s+/)
      .map((part) => part.trim().split(/\s+/))
      .sort((a, b) => parseFloat(b[1] || 0) - parseFloat(a[1] || 0))[0]?.[0] || "";

  function photosHere(item) {
    if (kyou) return (globalThis.kyouImages?.(item) || []).map((url) => url.replace("/thumbnail/", "/"));
    const found = new Set();
    for (const img of document.querySelectorAll("img")) {
      const link = img.closest("a[href]")?.href || "";
      // Versi besar dari foto kecil biasanya ada di tautan atau atribut data.
      const large = [img.dataset.previewImage, img.dataset.zoomImage, img.dataset.large, IMAGE.test(link) ? link : ""].find(Boolean);
      if (!large && Math.min(img.naturalWidth, img.naturalHeight) < MIN_SIDE) continue;
      const url = kyouPhoto.original(absolute(large || widest(img.srcset) || img.currentSrc || img.src));
      if (url && !USER_PHOTO.test(url)) found.add(url);
    }
    return [...found].slice(0, MAX_PHOTOS);
  }

  // Tulisan "Barcode: ..." di halaman item kyou.id. Muncul belakangan, jadi ditunggu.
  const onItem = (active) => location.pathname.split("/")[2] === String(active.itemId);
  function barcodeHere() {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      if (!/barcode/i.test(walker.currentNode.textContent)) continue;
      let box = walker.currentNode.parentElement;
      for (let up = 0; box && up < 3; up++, box = box.parentElement) {
        if (box.closest("script, style")) break;
        const code = kyouBarcode.read(box.innerText);
        if (code) return code;
      }
    }
    return "";
  }
  let reading = false;
  async function readBarcode(active) {
    if (reading) return;
    reading = true;
    for (const until = Date.now() + BARCODE_WAIT_MS; Date.now() < until; await new Promise((r) => setTimeout(r, 1000))) {
      const code = barcodeHere();
      if (code) return chrome.storage.local.set({ [`barcode:${active.itemId}`]: code });
    }
    reading = false;
  }
  // Halaman hasil pencarian memuat barcode yang kamu ketik sendiri, jadi bukan bukti produknya sama.
  const sameProduct = (active) =>
    !kyou && Boolean(active.barcode) && !location.href.includes(active.barcode) &&
    kyouBarcode.inText(active.barcode, [document.body.innerText, ...[...document.querySelectorAll('script[type="application/ld+json"]')].map((s) => s.textContent)].join("\n"));

  const host = document.createElement("div");
  const root = host.attachShadow({ mode: "closed" });
  root.innerHTML = `<style>
    div { position: fixed; right: 20px; bottom: 20px; z-index: 2147483647; display: flex; gap: 8px; align-items: center; max-width: 340px;
      padding: 12px; border-radius: 12px; background: #1b1b21; color: #ececf1; font: 14px/1.4 system-ui, "Segoe UI", sans-serif; box-shadow: 0 6px 24px #0008; }
    p { margin: 0 0 8px; } section { flex: 1; min-width: 0; }
    button { font: inherit; cursor: pointer; border: 0; border-radius: 8px; padding: 8px 14px; background: #ff5a1f; color: #fff; font-weight: 600; }
    button.x { align-self: start; padding: 2px 8px; background: #33333d; }
  </style><div><section><p></p><button type="button">Ambil foto dari halaman ini</button></section><button type="button" class="x" aria-label="Sembunyikan">×</button></div>`;
  const text = root.querySelector("p");
  const [take, hide] = root.querySelectorAll("button");
  let item = null;
  take.hidden = copyOnly;
  hide.addEventListener("click", () => host.remove());
  take.addEventListener("click", async (event) => {
    if (!event.isTrusted || !item) return;
    const urls = photosHere(item);
    if (!urls.length) return void (text.textContent = "Tidak ada foto produk yang cukup besar di halaman ini.");
    const reply = await chrome.runtime.sendMessage({ route: "takePhotos", itemId: item.itemId, urls, title: document.title, exact: sameProduct(item) }).catch(() => null);
    text.textContent = reply?.ok ? `${reply.state.added} foto baru masuk. Kembali ke tab Cari foto.` : "Gagal menyimpan. Muat ulang halaman ini, lalu coba lagi.";
  });

  const show = (active) => {
    const fresh = active && Date.now() - active.at < ACTIVE_MS;
    if (!fresh || (kyou && !onItem(active))) return void host.remove();
    text.textContent = `Yukinoshita: ${active.name}${sameProduct(active) ? " · Barcode cocok" : ""}`;
    if (copyOnly) text.append(document.createElement("br"), "Klik kanan fotonya, pilih Salin gambar (Copy image), lalu Ctrl+V di Cari foto.");
    item = active;
    if (kyou && !active.barcode) readBarcode(active).catch(() => {});
    if (!host.isConnected) document.documentElement.append(host);
  };
  chrome.storage.local.get("kolaseAktif").then((saved) => show(saved.kolaseAktif));
  chrome.storage.onChanged.addListener((changes) => changes.kolaseAktif && show(changes.kolaseAktif.newValue));
})();
