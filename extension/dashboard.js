// Halaman Image Review di team.kyou.id: angka KPI dikirim ke bot di PC ini, hanya dari teks yang sudah tampil.
// Di jendela yang dibuka tombol "Perbarui daftar", antrean Revision dibaca halaman demi halaman. Tidak ada yang ditandai.
(() => {
  const PATH = "/mulmed/image-review";
  const INTERVAL_MS = 10000;
  let lastText = "";
  let freshAt = 0;

  const send = async () => {
    if (location.pathname.replace(/\/$/, "") !== PATH) return;
    const text = (document.querySelector("main") || document.body).innerText.slice(0, 60000);
    if (!/barang ditandai|revisi kelar|perlu fofis belum difoto/i.test(text)) return;
    // Tab di belakang bisa berhenti memperbarui diri, jadi umur datanya ikut dikirim.
    if (text !== lastText || document.visibilityState === "visible") freshAt = Date.now();
    lastText = text;
    await chrome.runtime.sendMessage({ route: "dashboard", body: { text, ageSeconds: (Date.now() - freshAt) / 1000 } });
  };

  const timer = setInterval(() => {
    // Extension dimuat ulang: skrip lama di tab ini berhenti.
    if (!chrome.runtime?.id) return clearInterval(timer);
    send().catch(() => {});
  }, INTERVAL_MS);
  setTimeout(() => send().catch(() => {}), 2000);

  // ---- Antrean Revision ----
  const REASONS = ["bad main image", "image only 1", "wrong item name", "perlu foto fisik"];
  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const number = (text) => Number(text.replace(/\D/g, ""));
  const texts = (root) => [...root.querySelectorAll("*")].filter((n) => !n.childElementCount).map((n) => n.textContent.trim()).filter(Boolean);
  async function until(check, timeout) {
    const end = Date.now() + timeout;
    while (Date.now() < end) {
      const value = check();
      if (value) return value;
      await wait(250);
    }
    return null;
  }

  // "26–50 dari 454 · hal 2/19"
  function readPager() {
    const found = document.body.textContent.match(/([\d.,]+)\s*[–-]\s*([\d.,]+) dari ([\d.,]+) · hal ([\d.,]+)\/([\d.,]+)/);
    if (!found) return null;
    const [from, to, total, page, pages] = found.slice(1).map(number);
    return { size: to - from + 1, total, page, pages };
  }

  // `cards` = semua kartu yang tampil, `items` = yang isinya terbaca. Kartu yang formatnya tidak dikenal
  // tetap dihitung supaya halamannya tidak macet, lalu dilaporkan sebagai item yang tidak terbaca.
  function readRevisions() {
    const items = new Map();
    const cards = new Set();
    for (const link of document.querySelectorAll('a[href*="kyou.id/items/"]')) {
      const image = link.querySelector("img");
      const path = new URL(link.href).pathname;
      const itemId = Number(path.match(/^\/items\/(\d+)/)?.[1]);
      if (!image || !itemId || cards.has(itemId)) continue;
      // Kartu (Grid) atau baris (Tabel) = leluhur terdekat yang memuat nomor itemnya.
      let root = link.parentElement;
      while (root && root !== document.body && !texts(root).includes(`#${itemId}`)) root = root.parentElement;
      if (!root || root === document.body) continue;
      cards.add(itemId);
      const words = texts(root);
      const count = words.map((w) => w.match(/^(\d+) gambar$/)).find(Boolean);
      const reasons = words.filter((w) => REASONS.includes(w.toLowerCase()));
      if (!count || !reasons.length) continue;
      const when = words.findIndex((w) => /^\d{4}-\d\d-\d\d \d\d:\d\d$/.test(w));
      items.set(itemId, {
        itemId,
        path,
        name: image.alt,
        imageUrl: image.src,
        imageCount: Number(count[1]),
        reasons,
        note: (words.find((w) => /^“.*”$/s.test(w)) || "").slice(1, -1),
        by: when > 0 ? words[when - 1] : "",
        markedAt: when >= 0 ? words[when] : "",
      });
    }
    return { items, cards };
  }

  async function readQueue(show) {
    const began = Date.now();
    const tab = () => [...document.querySelectorAll("button")].find((b) => /^Revision \([\d.,]+\)$/.test(b.textContent.trim()));
    if (!(await until(tab, 30000))) throw new Error("daftar Revision tidak muncul, cek login team.kyou.id");
    tab().click();
    const all = new Map();
    let pager = null;
    let previous = "";
    for (let page = 1; number(tab().textContent); page++) {
      let last = "";
      const cards = await until(() => {
        pager = readPager();
        if (pager?.page !== page) return null;
        // Pastikan yang tampil tab Revision. Selisih kecil wajar: bisa ada yang dibenerin saat ini juga.
        if (page === 1 && Math.abs(pager.total - number(tab()?.textContent || "")) > 5) return null;
        // Selama halaman berikutnya dimuat, kartu halaman sebelumnya bisa masih tampil.
        // Tidak harus ada item baru: kalau ada yang ditandai Revision saat dibaca, isi halaman bergeser.
        const found = readRevisions();
        const key = [...found.cards].join();
        const settled = found.cards.size === pager.size && key === last && key !== previous;
        last = key;
        return settled ? found : null;
      }, 20000);
      if (!cards) throw new Error(`halaman ${page} tidak terbaca`);
      previous = [...cards.cards].join();
      for (const [id, item] of cards.items) all.set(id, item);
      show(`Yukinoshita: membaca halaman ${page} dari ${pager.pages}`);
      if (page >= pager.pages) break;
      const next = document.querySelector('button[aria-label="Halaman berikutnya"]');
      if (!next || next.disabled) throw new Error(`tombol ke halaman ${page + 1} tidak ada`);
      next.click();
    }
    return { items: [...all.values()], total: pager?.total || 0, ageSeconds: (Date.now() - began) / 1000 };
  }

  chrome.runtime.sendMessage({ route: "whoami" }).then(async (reply) => {
    if (!reply?.state?.readQueue) return;
    const note = document.createElement("div");
    note.style.cssText =
      "position:fixed;left:16px;bottom:16px;z-index:2147483647;padding:10px 14px;border-radius:8px;background:#16a34a;color:#fff;font:14px sans-serif";
    note.textContent = "Yukinoshita: menunggu daftar Revision";
    document.body.append(note);
    const result = await readQueue((text) => (note.textContent = text)).catch((error) => ({ problem: error.message }));
    await chrome.runtime.sendMessage({ route: "queueDone", result });
  }).catch(() => {});
})();
