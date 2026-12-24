// Membaca alamat gambar dan tabel stok satu item di halaman yang dibuka background.js. Tidak mengklik apa pun,
// dan tidak melakukan apa-apa di halaman item yang kamu buka sendiri.
(() => {
  const IMAGE = /https:\/\/kyoucdn\.id\/[^\s"'?&()]*items\/[^\s"'?&()/]+\.(?:jpe?g|png|webp)/gi;
  const WAIT_MS = 15000;
  const STOCK_WAIT_MS = 28000; // tabel stok lebih lambat; background.js menyerah di 40 detik
  const RACK_WAIT_MS = 20000; // rak muncul belakangan, serentak untuk semua toko. Yang belum diisi tetap kosong
  const fileOf = (url) => url.split("/").pop();
  // Nama filenya "123-nama-barang.jpg" atau "nama-barang-1a2b3c4d.jpg".
  const slugOf = (url) => fileOf(url).replace(/\.\w+$/, "").replace(/^\d+-/, "").replace(/-(?:[0-9a-f]{8}|[0-9a-f]{16}|[0-9a-f]{32,64}|\d{9,10})$/, "");

  const decode = (text) => {
    try {
      return decodeURIComponent(text);
    } catch {
      return text;
    }
  };
  // Satu gambar bisa punya beberapa ukuran; nama filenya sama.
  const imagesIn = (root) => {
    const found = new Map();
    for (const node of [root, ...root.querySelectorAll("img, source, a[href], [style*='kyoucdn']")]) {
      const text = ["src", "srcset", "data-src", "href", "style"].map((name) => node.getAttribute?.(name) || "").join(" ");
      for (const url of decode(text).match(IMAGE) || []) if (!found.has(fileOf(url))) found.set(fileOf(url), url);
    }
    return found;
  };

  // Halaman item juga memuat gambar barang lain, jadi yang dipakai hanya wadah terkecil berisi gambar
  // utama yang jumlah gambarnya pas. Kalau tidak ada, pakai gambar yang nama filenya sama.
  function collect(job) {
    const main = fileOf(job.imageUrl);
    for (const img of document.querySelectorAll("img")) {
      if (!imagesIn(img).has(main)) continue;
      for (let root = img.parentElement; root && root !== document.body; root = root.parentElement) {
        const found = imagesIn(root);
        if (found.size === job.imageCount) return [...found.values()];
        if (found.size > job.imageCount) break;
      }
    }
    const slug = slugOf(job.imageUrl);
    return [...imagesIn(document.body).values()].filter((url) => slugOf(url) === slug);
  }

  globalThis.kyouImages = collect; // dipakai ambil.js untuk kolase figure

  // Tabel SOURCE | OPNAMED AT | QTY | RACK, contoh satu baris: "SS", "11/11/26", "1", "❗", "5", <input 1A-01>.
  // Tiap baris ditutup kotak input raknya. Kata pertama = toko, angka terakhir = jumlah (angka sebelum ❗ = hasil
  // opname yang tidak cocok). Label seperti "INB 2" di antaranya dilewati.
  const INPUT = "\u0000";
  const NUMBER = /^\d{1,6}$/;
  function stockFrom(tokens) {
    const start = tokens.findIndex((t) => /^rack$/i.test(t));
    const end = tokens.findIndex((t, n) => n > start && /^total ready$/i.test(t));
    if (start < 0 || end < 0) return null;
    const rows = [];
    let line = [];
    for (const token of tokens.slice(start + 1, end)) {
      if (!token.startsWith(INPUT)) {
        line.push(token);
        continue;
      }
      const quantity = line.slice(1).filter((t) => NUMBER.test(t)).at(-1);
      const rack = token.slice(INPUT.length).trim();
      if (quantity) rows.push({ source: line[0], qty: Number(quantity), rack: rack === "-" ? "" : rack });
      line = [];
    }
    return { rows, total: NUMBER.test(tokens[end + 1] || "") ? Number(tokens[end + 1]) : null };
  }

  const textsIn = (root) => {
    const texts = [];
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
    while (walker.nextNode()) {
      const node = walker.currentNode;
      if (node.nodeType === Node.ELEMENT_NODE) {
        if (node.tagName === "INPUT") texts.push(INPUT + node.value);
        continue;
      }
      const parent = node.parentElement;
      const text = node.textContent.trim();
      if (!text || !parent || parent.closest("script, style") || (parent.checkVisibility && !parent.checkVisibility())) continue;
      texts.push(text);
    }
    return texts;
  };
  function readStock() {
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      if (!/^source$/i.test(walker.currentNode.textContent.trim())) continue;
      let root = walker.currentNode.parentElement;
      while (root && root !== document.body && !/total ready/i.test(root.textContent)) root = root.parentElement;
      const stock = root && stockFrom(textsIn(root));
      if (stock?.rows.length) return stock;
    }
    return null;
  }

  // Uji lokasi: teks di sekitar tabel stok apa adanya, termasuk isi kotak input dan yang tersembunyi.
  function rawStock() {
    const clip = (list) => list.slice(0, 160).map((t) => t.slice(0, 40));
    const all = (root) => {
      const texts = [];
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
      while (walker.nextNode()) {
        const node = walker.currentNode;
        if (node.nodeType === Node.TEXT_NODE) {
          const parent = node.parentElement;
          if (node.textContent.trim() && !parent.closest("script, style"))
            texts.push((parent.checkVisibility?.() === false ? "(sembunyi) " : "") + node.textContent.trim());
        } else if (/^(INPUT|SELECT)$/.test(node.tagName)) texts.push(`<${node.tagName} ${node.type}> ${node.value}`);
      }
      return texts;
    };
    const page = all(document.body);
    const tables = [];
    page.forEach((text, n) => {
      if (/^(\(sembunyi\) )?source$/i.test(text) && tables.length < 3) tables.push(clip(page.slice(n, n + 160)));
    });
    return { tables, words: clip(page.filter((t) => /ready|stock|stok|opname|rack|pre.?order|sold/i.test(t))).slice(0, 30), loaded: document.readyState, texts: page.length };
  }

  (async () => {
    const reply = await chrome.runtime.sendMessage({ route: "galleryJob" });
    const job = reply?.state;
    if (!job || !location.pathname.startsWith(`/items/${job.itemId}`)) return;
    const begin = Date.now();
    const until = begin + (job.stock ? STOCK_WAIT_MS : WAIT_MS);
    let counted = 0; // kapan jumlah stoknya pertama kali cocok
    let images = [];
    let stock = null;
    while (Date.now() < until) {
      images = collect(job);
      stock = job.stock ? readStock() : null;
      // Jumlah yang belum cocok berarti tabelnya mungkin masih dimuat.
      const matched = stock && stock.total === stock.rows.reduce((sum, r) => sum + r.qty, 0);
      if (matched) counted ||= Date.now();
      const settled = !job.stock || (matched && (stock.rows.some((r) => r.rack) || Date.now() - counted > RACK_WAIT_MS));
      // Gambar yang kurang tidak ikut menahan lebih lama dari biasanya.
      if (settled && (images.length >= job.imageCount || Date.now() - begin > WAIT_MS)) break;
      await new Promise((resolve) => setTimeout(resolve, 1000));
    }
    await chrome.runtime.sendMessage({ route: "galleryDone", itemId: job.itemId, images, ...(job.stock ? { stock, raw: job.survey ? rawStock() : null } : {}) });
  })().catch(() => {});
})();
