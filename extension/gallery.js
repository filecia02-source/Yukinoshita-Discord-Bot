// Membaca alamat gambar satu item di halaman yang dibuka background.js. Tidak mengklik apa pun,
// dan tidak melakukan apa-apa di halaman item yang kamu buka sendiri.
(() => {
  const IMAGE = /https:\/\/kyoucdn\.id\/[^\s"'?&()]*items\/[^\s"'?&()/]+\.(?:jpe?g|png|webp)/gi;
  const WAIT_MS = 15000;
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

  (async () => {
    const reply = await chrome.runtime.sendMessage({ route: "galleryJob" });
    const job = reply?.state;
    if (!job || !location.pathname.startsWith(`/items/${job.itemId}`)) return;
    const until = Date.now() + WAIT_MS;
    let images = [];
    while (Date.now() < until) {
      images = collect(job);
      if (images.length >= job.imageCount) break;
      await new Promise((resolve) => setTimeout(resolve, 1000));
    }
    await chrome.runtime.sendMessage({ route: "galleryDone", itemId: job.itemId, images });
  })().catch(() => {});
})();
