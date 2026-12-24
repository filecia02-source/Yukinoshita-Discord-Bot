// Hitungan kolase figure: ukuran panel, posisi foto, dan kata pencarian. Tidak menyentuh halaman, jadi bisa diuji sendiri.
const SIZE = 1200;
const PANELS = [
  { label: "Zoom", need: "foto zoom", x: 0, y: 0, w: 797, h: 1200 },
  { label: "Depan", need: "foto depan", x: 803, y: 0, w: 397, h: 597 },
  { label: "Belakang", need: "foto belakang", x: 803, y: 603, w: 397, h: 597 },
];
const MAX_ZOOM = 4;
const HEAD_GAP = 0.07; // ruang kosong di atas kepala pada foto zoom
const clamp = (value, low, high) => Math.min(Math.max(value, low), Math.max(low, high));

// Bagian foto yang terlihat di panel. z = 1 berarti foto pas menutup panel, cx/cy = titik tengahnya (0 sampai 1).
function cropOf(panel, image, pos) {
  const z = clamp(pos.z, 1, MAX_ZOOM);
  const scale = Math.max(panel.w / image.width, panel.h / image.height) * z;
  const w = panel.w / scale;
  const h = panel.h / scale;
  const x = clamp(pos.cx * image.width - w / 2, 0, image.width - w);
  const y = clamp(pos.cy * image.height - h / 2, 0, image.height - h);
  return { x, y, w, h, pos: { z, cx: (x + w / 2) / image.width, cy: (y + h / 2) / image.height } };
}

// Baris pertama yang isinya bukan latar lagi (0 sampai 1), dihitung dari piksel RGBA. Kolom demi kolom dibandingkan dengan
// latar di atasnya, supaya latar bertekstur atau bergradasi tidak dikira kepala. 0 kalau figure-nya menyentuh tepi atas.
function contentTop(pixels, width, height) {
  const DIFFERENT = 70; // jumlah selisih R+G+B
  const at = (x, y) => (y * width + x) * 4;
  const backdrop = Array.from({ length: width }, (_, x) => [0, 1, 2].map((c) => (pixels[at(x, 0) + c] + pixels[at(x, 1) + c]) / 2));
  // Tepi atasnya sendiri tidak rata: figure atau pitanya sudah menyentuh tepi.
  const middle = [0, 1, 2].map((c) => backdrop.map((b) => b[c]).sort((a, b) => a - b)[width >> 1]);
  const apart = (a, b) => Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) + Math.abs(a[2] - b[2]);
  if (backdrop.filter((b) => apart(b, middle) > DIFFERENT * 1.5).length > width * 0.04) return 0;
  for (let y = 0; y < height; y++) {
    let changed = 0;
    for (let x = 0; x < width; x++) {
      const now = [0, 1, 2].map((c) => pixels[at(x, y) + c]);
      if (apart(now, backdrop[x]) > DIFFERENT) changed++;
      else backdrop[x] = backdrop[x].map((b, c) => b * 0.9 + now[c] * 0.1);
    }
    if (changed > width * 0.04) return y / height;
  }
  return 1;
}

// Posisi awal. Di panel zoom kepala ditaruh dekat tepi atas; foto seluruh badan diperbesar dulu.
function startPos(index, image, seen) {
  const middle = { z: 1, cx: 0.5, cy: 0.5 };
  if (index !== 0 || !seen || !["zoom", "depan"].includes(seen.view)) return middle;
  const panel = PANELS[0];
  const full = cropOf(panel, image, middle).h;
  const head = seen.top * image.height;
  // Paling besar segini supaya kepala bisa naik tanpa melewati tepi bawah foto.
  const fits = (image.height - head) / (1 - HEAD_GAP);
  const z = clamp(full / Math.min(full, fits), seen.view === "depan" ? 1.7 : 1, 2.2);
  const h = full / z;
  return cropOf(panel, image, { z, cx: seen.center, cy: (head - HEAD_GAP * h + h / 2) / image.height }).pos;
}

// Foto dari satu halaman produk adalah figure yang sama, jadi versinya diputuskan bersama lewat suara terbanyak.
// Kalau barcode di halamannya sama, produknya pasti sama. Seri dianggap ragu.
// Foto yang dikirim satu-satu lewat klik kanan (single) dinilai sendiri: halamannya bisa berisi banyak produk. Foto dari PC (tanpa halaman) dinilai sendiri-sendiri.
function settleVersions(photos, seen) {
  const settled = { ...seen };
  for (const page of new Set(photos.filter((p) => !p.single).map((p) => p.page).filter(Boolean))) {
    const group = photos.filter((p) => p.page === page && !p.single && seen[p.url]);
    const votes = (version) => group.filter((p) => seen[p.url].version === version && !["lain", "ragu"].includes(seen[p.url].view)).length;
    const [same, other] = [votes("cocok"), votes("beda")];
    const version = group.some((p) => p.exact) || same > other ? "cocok" : other > same ? "beda" : "ragu";
    for (const p of group) settled[p.url] = { ...seen[p.url], version };
  }
  return settled;
}

// Foto untuk tiap panel. Yang versinya terlihat beda tidak pernah dipilih otomatis.
function pickPhotos(photos, seen) {
  // Yang ruang di atas kepalanya paling lega lebih dulu, supaya kepalanya tidak terpotong.
  const usable = photos.filter((p) => seen[p.url] && seen[p.url].version !== "beda");
  const roomy = [...usable].sort((a, b) => seen[b.url].top - seen[a.url].top);
  const best = (...views) => {
    for (const view of views)
      for (const version of ["cocok", "ragu"]) {
        const found = (view === "zoom" ? roomy : usable).find((p) => seen[p.url].view === view && seen[p.url].version === version);
        if (found) return found.url;
      }
    return null;
  };
  return [best("zoom", "depan"), best("depan"), best("belakang", "serong_belakang")];
}

const BRANDS =
  /\b(luminasta|noodle stopper|figurizm|xstellar|espresto|vivit|trio-try-it|grandista|glitter & glamours|vibration stars|q ?posket|wcf|world collectable|tip ?'?n'? ?pop|artist masterpiece|amp|maximatic|super clearise|prime|desktop cute|coreful|bicute bunnies|hikkake|ichiban kuji|g\.s\. collection|pop up parade|premium)\b\+?/gi;
const FILLER = /\b(pvc|figures?|scale|mini|first press|limited edition|with bonus|vol\. ?\d+|\d\/\d+)(?=\s|$)/gi;
const tidy = (text) => text.replace(/[\s/]+/g, " ").replace(/^[\s\-–+]+|[\s\-–+]+$/g, "").trim();
const bare = (name) => tidy(name.replace(/\[[^\]]*\]|\([^)]*\)/g, " "));

// "PVC Figure 1/7 Suzune Miyama - Selection Project" -> "Suzune Miyama"
// Manga: "Shueisha Jump Manga Moriarty the Patriot / Yuukoku no Moriarty 20 - Hikaru Miyoshi" -> "Yuukoku no Moriarty 20"
function searchWords(name, kind = "figure") {
  if (kind === "manga") {
    const title = bare(name.replaceAll(" / ", " \u0001 ")).replace(/^.*?\bManga\s+/i, "").replace(/ - [^-]*$/, "");
    return tidy(title.split("\u0001").at(-1)) || bare(name);
  }
  // Merch: judul serinya ikut, karena nama barangnya sering terlalu umum.
  if (kind === "merch") return bare(name.replaceAll(" - ", " "));
  const front = name.replace(/\[[^\]]*\]|\([^)]*\)/g, " ").split(" - ")[0];
  return tidy(front.replace(BRANDS, " ").replace(FILLER, " ")) || bare(name);
}

// Hasil pencarian yang paling banyak memuat kata dari nama item ditaruh di atas.
function rankProducts(name, products) {
  const words = [...new Set(bare(name).toLowerCase().match(/[a-z0-9]{3,}/g) || [])];
  const score = (p) => words.filter((w) => p.title.toLowerCase().includes(w)).length;
  return [...products].sort((a, b) => score(b) - score(a));
}

// Lini figure di nama item (misalnya Luminasta) yang tidak ada di judul produk: kemungkinan figure lain.
function otherLine(name, title) {
  const flat = (text) => text.toLowerCase().replace(/[^a-z0-9]/g, "");
  const line = [...bare(name).matchAll(BRANDS)].map((m) => m[0].replace(/\+$/, "").trim())[0];
  return line && !flat(title).includes(flat(line)) ? line : "";
}

// Situs yang bisa dicari. Kata pencariannya sudah siap dipakai di alamat.
const SITES = {
  mfc: ["MyFigureCollection", (q) => `https://myfigurecollection.net/?_tb=item&keywords=${q}`],
  hpoi: ["Hpoi", (q) => `https://www.hpoi.net/search?keyword=${q}`],
  ee: ["Entertainment Earth", (q) => `https://www.entertainmentearth.com/s/?query1=${q}`],
  bbts: ["BigBadToyStore", (q) => `https://www.bigbadtoystore.com/Search?SearchText=${q}`],
  bilibili: ["bilibili", (q) => `https://mall.bilibili.com/neul-next/index.html?page=flow_searchResult&keyword=${q}`],
  amiami: ["AmiAmi", (q) => `https://www.amiami.com/eng/search/list/?s_keywords=${q}`],
  amazon: ["Amazon Jepang", (q) => `https://www.amazon.co.jp/s?k=${q}`],
  cdjapan: ["CDJapan", (q) => `https://www.cdjapan.co.jp/searchuni?q=${q}`],
  google: ["Google", (q) => `https://www.google.com/search?q=${q}`],
};
const BY_CODE = { figure: ["mfc", "hpoi"], merch: ["mfc", "hpoi", "amiami"], manga: ["amazon", "cdjapan"] };
const BY_NAME = { figure: ["mfc", "hpoi", "ee", "bbts", "bilibili"], merch: ["mfc", "hpoi", "bilibili", "amiami"], manga: ["amazon", "cdjapan"] };
const linksTo = (sites, words) => sites.map((key) => [SITES[key][0], SITES[key][1](encodeURIComponent(words))]);
const barcodeLinks = (code, kind = "figure") => [...linksTo(BY_CODE[kind], code), ...linksTo(["google"], `"${code}"`)];

// Google Lens langsung memuat gambarnya dari alamat ini, jadi tidak perlu diunggah.
const lensLink = (imageUrl) => `https://lens.google.com/uploadbyurl?url=${encodeURIComponent(imageUrl)}`;

function siteLinks(name, kind = "figure") {
  const words = searchWords(name, kind);
  const official = `${words} (site:goodsmile.com OR site:segaplaza.jp OR site:bsp-prize.jp OR site:taito.co.jp OR site:kotobukiya.co.jp)`;
  return [
    ...linksTo(BY_NAME[kind], words),
    ...(kind === "figure" ? [["Situs resmi", SITES.google[1](encodeURIComponent(official))]] : []),
    ...linksTo(["google"], bare(name)),
  ];
}

if (typeof module !== "undefined") module.exports = { PANELS, cropOf, contentTop, startPos, settleVersions, pickPhotos, searchWords, rankProducts, otherLine, siteLinks, barcodeLinks, lensLink };
