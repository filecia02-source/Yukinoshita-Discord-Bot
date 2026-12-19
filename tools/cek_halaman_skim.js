// Tahap 1: baca struktur halaman skim kyou.id.
// Skrip ini TIDAK menekan tombol dan TIDAK mengirim data ke mana pun.
// Hasilnya cuma file JSON yang terunduh saat kamu menekan "Simpan hasil".
(() => {
  if (window.__cekSkim) return console.log("Skrip sudah aktif.");
  const RAHASIA = /token|csrf|xsrf|session|auth|cookie|password|secret|email|phone|signature|api_?key/i;
  const requests = [];
  const popups = [];

  const rapikan = (v, key = "") => {
    if (RAHASIA.test(key)) return "[disembunyikan]";
    if (Array.isArray(v)) return v.slice(0, 5).map((x) => rapikan(x));
    if (v && typeof v === "object")
      return Object.fromEntries(Object.entries(v).slice(0, 40).map(([k, x]) => [k, rapikan(x, k)]));
    return typeof v === "string" ? v.slice(0, 200) : v;
  };
  const bacaUrl = (raw) => {
    const u = new URL(raw, location.href);
    for (const k of [...u.searchParams.keys()]) if (RAHASIA.test(k)) u.searchParams.set(k, "[disembunyikan]");
    return u;
  };
  const bacaBody = (b) => {
    if (b == null) return null;
    if (b instanceof FormData || b instanceof URLSearchParams)
      return rapikan(Object.fromEntries([...b].map(([k, v]) => [k, typeof v === "string" ? v : "[file]"])));
    if (typeof b !== "string") return "[" + (b.constructor?.name || typeof b) + "]";
    try { return rapikan(JSON.parse(b)); } catch {}
    return /^[^=&\s]+=/.test(b) ? rapikan(Object.fromEntries(new URLSearchParams(b))) : "[teks]";
  };
  const catat = (method, raw, body, headerNames) => {
    try {
      const u = bacaUrl(raw);
      if (method === "GET" || !/(^|\.)kyou\.id$/.test(u.hostname) || requests.length >= 30) return null;
      const r = { method, url: u.href, headerNames, body: bacaBody(body) };
      requests.push(r);
      tampil();
      return r;
    } catch { return null; }
  };

  const fetchAsli = window.fetch;
  window.fetch = async function (input, init = {}) {
    let r = null;
    try {
      const req = input instanceof Request ? input : null;
      const method = (init?.method || req?.method || "GET").toUpperCase();
      const names = [...new Headers(init?.headers || req?.headers || {}).keys()];
      const body = init?.body ?? (req && method !== "GET" ? await req.clone().text() : null);
      r = catat(method, req ? req.url : String(input), body, names);
    } catch {}
    const res = await fetchAsli.apply(this, arguments);
    if (r) r.status = res.status;
    return res;
  };
  const X = XMLHttpRequest.prototype, openAsli = X.open, sendAsli = X.send;
  X.open = function (m, u) { this.__cek = [String(m).toUpperCase(), String(u)]; return openAsli.apply(this, arguments); };
  X.send = function (b) {
    const r = this.__cek && catat(this.__cek[0], this.__cek[1], b, []);
    if (r) this.addEventListener("loadend", () => (r.status = this.status));
    return sendAsli.apply(this, arguments);
  };

  const teks = (el) => (el.textContent || "").replace(/\s+/g, " ").trim();
  const bersih = (el, max) => {
    const c = el.cloneNode(true);
    c.querySelectorAll("script,style,noscript").forEach((x) => x.remove());
    c.querySelectorAll("input,textarea").forEach((x) => {
      if (RAHASIA.test(x.name + x.id) || x.type === "hidden") x.setAttribute("value", "[disembunyikan]");
    });
    return c.outerHTML.slice(0, max);
  };
  const tombolChecked = () =>
    [...document.querySelectorAll("button,[role=button],a")].filter((b) => /^\W*checked$/i.test(teks(b)));
  const kartuDari = (b) => {
    let el = b;
    while (el && el !== document.body) {
      if (el.querySelector('a[href*="/items/"]') && el.querySelector("img")) return el;
      el = el.parentElement;
    }
    return null;
  };
  const semuaKartu = () => [...new Set(tombolChecked().map(kartuDari).filter(Boolean))];

  const pantau = new MutationObserver(() => {
    if (popups.length) return;
    const judul = [...document.querySelectorAll("div,form,section,dialog")]
      .filter((e) => !panel.contains(e) && /alasannya\?/i.test(teks(e)) && /simpan/i.test(teks(e))).pop();
    if (judul) { popups.push(bersih(judul, 15000)); tampil(); }
  });

  const hasil = () => {
    const kartu = semuaKartu();
    const induk = kartu[0]?.parentElement;
    return {
      versi: 1,
      halaman: bacaUrl(location.href).href,
      jumlahTombolChecked: tombolChecked().length,
      jumlahKartu: kartu.length,
      jumlahTautanItem: new Set([...document.querySelectorAll('a[href*="/items/"]')].map((a) => a.pathname)).size,
      tinggiHalaman: document.documentElement.scrollHeight,
      grid: induk ? induk.cloneNode(false).outerHTML : null,
      contohKartu: kartu.slice(0, 3).map((k) => bersih(k, 15000)),
      navigasiHalaman: [...document.querySelectorAll('nav,[class*="pagina"]')]
        .filter((n) => /page=|pagina/i.test(n.outerHTML)).slice(0, 2).map((n) => bersih(n, 5000)),
      popupRevision: popups,
      permintaanSaatMenandai: requests,
    };
  };

  const panel = document.createElement("div");
  panel.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:2147483647;background:#1d1d22;color:#fff;padding:12px;border-radius:8px;font:13px sans-serif;box-shadow:0 2px 12px #0008";
  const info = document.createElement("div");
  const simpan = document.createElement("button");
  simpan.textContent = "Simpan hasil";
  simpan.style.cssText = "margin-top:8px;padding:6px 10px;background:#ff5000;color:#fff;border:0;border-radius:6px;cursor:pointer";
  simpan.onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([JSON.stringify(hasil(), null, 2)], { type: "application/json" }));
    a.download = "hasil_cek_skim.json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  };
  panel.append(info, simpan);
  function tampil() {
    info.textContent = `Kartu: ${semuaKartu().length} | Popup Revision: ${popups.length ? "terbaca" : "belum"} | Tanda terekam: ${requests.length}`;
  }
  document.body.append(panel);
  pantau.observe(document.body, { childList: true, subtree: true });
  tampil();
  window.__cekSkim = { hasil };
  console.log("Cek skim aktif. Muat ulang halaman untuk mematikannya.");
})();
