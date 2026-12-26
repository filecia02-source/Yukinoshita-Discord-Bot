// Membaca kartu produk, menampilkan saran Yukinoshita, dan menandai Revision / Checked
// setelah pemilik akun menekan tombol setuju. Checked ditandai tab pekerja: setelah disetujui di riwayat, atau
// lewat Checked otomatis kalau pemilik akun menyalakannya. Revision selalu butuh persetujuan.
(() => {
  // Harus sama dengan CATEGORY_KINDS di skim_agent.py.
  const SUPPORTED = new Set([
    "prize figure", "scale figure", "mini figure", "nendoroid",
    "badge", "plush", "keychain", "acrylic stand", "japanese manga", "miscellaneous",
  ]);
  const COLORS = { revision: "#ff5000", checked: "#16a34a", ragu: "#6b7280" };
  const CONFIRM_TIMEOUT = 10000;
  const PAGE_PAUSE = 4000; // jeda sebelum pindah halaman, supaya tidak membebani kyou.id
  const EMPTY_LIMIT = 20000;
  const LOAD_LIMIT = 30000; // tab Yukinoshita: batas menunggu kartu sebelum halaman dimuat ulang
  const MAX_RELOADS = 2;
  const MAX_SKIPPED = 30; // halaman beres berturut-turut sebelum berhenti
  const AUTO_KEY = "yukinoshita-auto-halaman";
  let state = null;
  let sessionId = "";
  let sent = new Set();
  let busy = false;
  let submitting = false;
  let notice = "";
  let suggestions = {};
  let pending = [];
  let botTab = false; // tab ini dibuka extension khusus untuk sesi Yukinoshita
  let workerJob = null; // tab pekerja: { itemId, reasons } yang disetujui dari riwayat
  const rejected = new Set();
  const badges = new Map(); // itemId -> { badge, root }
  const awaiting = new Map(); // itemId -> resolve, menunggu kyou.id menerima tanda

  const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const el = (tag, css, text = "") => {
    const node = document.createElement(tag);
    node.style.cssText = css;
    node.textContent = text;
    return node;
  };

  const panel = el(
    "div",
    "position:fixed;left:20px;bottom:20px;z-index:2147483647;background:#1d1d22;color:#fff;max-width:440px;" +
      "padding:14px 18px;border-radius:10px;font:16px/1.4 sans-serif;box-shadow:0 4px 20px #000a;border:2px solid #ff5000;display:none",
  );
  const info = el("div", "");
  const approve = el(
    "button",
    "display:none;margin-top:12px;padding:10px 16px;background:#ff5000;color:#fff;border:0;border-radius:6px;" +
      "font:bold 16px sans-serif;cursor:pointer",
  );
  approve.type = "button";
  const history = el(
    "button",
    "margin-top:12px;padding:0;background:none;color:#9ecbff;border:0;font:14px sans-serif;cursor:pointer;text-decoration:underline",
    "Lihat riwayat",
  );
  history.type = "button";
  history.addEventListener("click", () => chrome.runtime.sendMessage({ route: "openHistory" }).catch(() => {}));
  const auto = el(
    "button",
    "display:none;margin:12px 10px 0 0;padding:10px 16px;background:#34343c;color:#fff;border:1px solid #55555f;" +
      "border-radius:6px;font:15px sans-serif;cursor:pointer",
  );
  auto.type = "button";
  const skip = el("button", auto.style.cssText, "Lewati halaman");
  skip.type = "button";
  const dismiss = el("button", "display:none;" + auto.style.cssText.replace("display:none;", ""), "Tutup notif");
  dismiss.type = "button";
  const DISMISS_KEY = "yukinoshita-notif-ditutup";
  dismiss.addEventListener("click", (event) => {
    if (!event.isTrusted) return;
    localStorage.setItem(DISMISS_KEY, sessionId);
    show("");
  });
  const tools = el("div", "");
  tools.append(auto, skip, dismiss, history);
  panel.append(info, approve, tools);
  document.body.append(panel);
  const show = (text) => {
    info.textContent = text;
    panel.style.display = text ? "block" : "none";
  };

  const call = async (route, body) => {
    const reply = await chrome.runtime.sendMessage({ route, body });
    if (!reply?.ok) throw new Error(reply?.error || "tidak ada jawaban");
    return reply.state;
  };

  const category = () => new URLSearchParams(location.search).get("category") || "";
  const learning = () => state?.mode === "belajar";
  const stockFilter = () => new URLSearchParams(location.search).get("ordertype") || "semua";
  const ANY_STOCK = new Set(["prize figure", "scale figure", "mini figure", "nendoroid"]);
  // Merch yang item PO-nya dinilai bot (cuma cek gambar utama 1:1). Samakan dengan PO_CATEGORIES di skim_agent.py.
  const PO_OK = new Set(["plush", "keychain", "badge", "acrylic stand", "miscellaneous"]);
  const names = () => category().split(",").map((n) => n.split(" - ").pop().trim().toLowerCase());
  const needsReady = () =>
    stockFilter() !== "ready" &&
    !(stockFilter() === "PO" && names().every((n) => PO_OK.has(n))) &&
    names().some((n) => !ANY_STOCK.has(n));
  // Nilai di URL bisa berawalan grup, misalnya "Merchandise - Keychain".
  const supported = () => {
    if (learning()) return category() !== "";
    const names = category().split(",").map((n) => n.split(" - ").pop().trim().toLowerCase()).filter(Boolean);
    return names.length > 0 && names.every((n) => SUPPORTED.has(n));
  };

  // Tanda Revision di kyou.id hanya menampilkan alasannya, misalnya "⚠ Bad Main Image, Image only 1".
  const markStatusOf = (text) => (/checked/i.test(text) ? "checked" : /⚠|revision/i.test(text) ? "revision" : "");

  // Kartu = leluhur terdekat dari tombol tanda yang punya tautan item dan gambar.
  function readCards() {
    const cards = new Map();
    for (const button of document.querySelectorAll("button")) {
      const isMark = /klik untuk mengubah/i.test(button.title);
      if (!isMark && !/^\W*(checked|revision)$/i.test(button.textContent.trim())) continue;
      let root = button.parentElement;
      while (root && root !== document.body && !(root.querySelector('a[href*="/items/"]') && root.querySelector("img")))
        root = root.parentElement;
      if (!root || root === document.body) continue;
      const links = new Set([...root.querySelectorAll('a[href*="/items/"]')].map((a) => new URL(a.href).pathname));
      if (links.size !== 1) continue;
      const path = [...links][0];
      const itemId = Number(path.match(/^\/items\/(\d+)/)?.[1]);
      const image = root.querySelector('a[href*="/items/"] img');
      const count = [...root.querySelectorAll("span")].map((s) => s.textContent.trim().match(/^(\d+) gambar$/)).find(Boolean);
      if (!itemId || !image || !count) continue;
      const mark = [...root.querySelectorAll("button")].find((b) => /klik untuk mengubah/i.test(b.title));
      cards.set(itemId, {
        root,
        data: {
          itemId,
          path,
          name: image.alt || image.title,
          imageUrl: image.src,
          imageCount: Number(count[1]),
          category: category(),
          // Merch hanya dinilai bot kalau halamannya memakai filter Ready Stock.
          stock: stockFilter(),
          preorder: !/ready\s*stock/i.test(root.textContent) && (/pre[\s-]?order/i.test(root.textContent) || /\bPO\b/.test(root.textContent)),
          marked: Boolean(mark),
          markStatus: mark ? markStatusOf(mark.textContent) : "",
          markDetail: mark ? `${mark.textContent.trim()} | ${mark.title}` : "",
        },
      });
    }
    return cards;
  }

  // Saran hanya berlaku kalau gambarnya masih sama dengan yang dinilai.
  function suggestionFor(card) {
    const found = suggestions[card.data.itemId];
    if (!found || card.data.marked) return null;
    return found.imageUrl === card.data.imageUrl && found.imageCount === card.data.imageCount ? found : null;
  }

  function removeBadge(itemId) {
    const entry = badges.get(itemId);
    if (!entry) return;
    entry.badge.remove();
    entry.root.style.outline = "";
    badges.delete(itemId);
  }

  const selected = (cards) =>
    [...cards.values()].filter((c) => suggestionFor(c)?.status === "revision" && !rejected.has(c.data.itemId));

  function render(cards) {
    for (const [itemId, entry] of badges) {
      const card = cards.get(itemId);
      if (!card || card.root !== entry.root || !entry.badge.isConnected || !suggestionFor(card)) removeBadge(itemId);
    }
    for (const [itemId, card] of cards) {
      const suggestion = suggestionFor(card);
      if (!suggestion || badges.has(itemId)) continue;
      const color = COLORS[suggestion.status];
      const badge = el(
        "label",
        `position:absolute;left:4px;right:4px;bottom:28px;z-index:7;background:${color}e6;color:#fff;padding:4px 6px;` +
          "border-radius:6px;font:11px/1.3 sans-serif;cursor:default;max-height:72px;overflow:hidden",
      );
      if (suggestion.status === "revision") {
        const box = document.createElement("input");
        box.type = "checkbox";
        box.checked = !rejected.has(itemId);
        box.style.cssText = "margin:0 4px 0 0;vertical-align:middle";
        box.addEventListener("change", () => {
          if (box.checked) rejected.delete(itemId);
          else rejected.add(itemId);
          updateButton(readCards());
        });
        badge.style.cursor = "pointer";
        badge.append(box);
      }
      const title = { revision: suggestion.reasons.join(", "), checked: "Saran: Checked", ragu: "Ragu, cek sendiri" }[suggestion.status];
      badge.append(el("b", "", title));
      if (suggestion.note) badge.append(el("div", "", suggestion.note));
      badge.title = suggestion.note;
      card.root.style.outline = `3px solid ${color}`;
      card.root.append(badge);
      badges.set(itemId, { badge, root: card.root });
    }
    updateButton(cards);
  }

  function updateButton(cards) {
    const count = selected(cards).length;
    // Tab Yukinoshita tidak menunggu persetujuan: saran disetujui dari halaman riwayat.
    approve.style.display = (count || submitting) && !botTab ? "block" : "none";
    approve.disabled = submitting;
    if (!submitting) approve.textContent = `Setujui ${count} saran Revision`;
  }

  // ---- Pindah halaman otomatis: berhenti di halaman yang masih ada item belum ditandai ----
  const pageStarted = Date.now();
  let lastCount = -1;
  let scrolled = false;
  let leaving = false;
  const readAuto = () => {
    try {
      return JSON.parse(sessionStorage.getItem(AUTO_KEY));
    } catch {
      return null;
    }
  };
  const saveAuto = (value) =>
    value ? sessionStorage.setItem(AUTO_KEY, JSON.stringify(value)) : sessionStorage.removeItem(AUTO_KEY);
  function stopAuto(reason) {
    saveAuto(null);
    if (reason) notice = reason;
  }
  function nextPageUrl() {
    const url = new URL(location.href);
    const [page, size] = (url.searchParams.get("page") || "1,40").split(",").map(Number);
    if (!Number.isInteger(page) || page < 1) return null;
    url.searchParams.set("page", `${page + 1},${Number.isInteger(size) && size > 0 ? size : 40}`);
    return url.href;
  }
  async function goNext(skipped) {
    const target = nextPageUrl();
    if (leaving || !target) return;
    leaving = true;
    saveAuto({ session: sessionId, skipped });
    await wait(PAGE_PAUSE);
    if (readAuto()) location.assign(target);
    else leaving = false;
  }
  function updateAuto(cards) {
    const running = readAuto();
    auto.style.display = "inline-block";
    auto.textContent = running ? "Stop pindah otomatis" : "Pindah halaman otomatis";
    skip.style.display = running ? "inline-block" : "none";
    if (!running || submitting || leaving) return;
    if (running.session !== sessionId) return stopAuto("");
    if (!state.active) return stopAuto("pindah otomatis berhenti, sesi skim selesai");
    if (!cards.size) {
      if (Date.now() - pageStarted > EMPTY_LIMIT) stopAuto("pindah otomatis berhenti, tidak ada item di halaman ini");
      return;
    }
    // Tunggu sampai jumlah kartu stabil, supaya halaman yang belum selesai dimuat tidak dilewati.
    const stable = cards.size === lastCount;
    lastCount = cards.size;
    if (!stable) return;
    // Mode belajar hanya mengumpulkan yang sudah ditandai, jadi tidak perlu menunggu.
    const open = learning() ? [] : [...cards.values()].filter((c) => !c.data.marked);
    if (open.length) {
      if (running.skipped) saveAuto({ ...running, skipped: 0 });
      if (!scrolled) open[0].root.scrollIntoView({ behavior: "smooth", block: "center" });
      scrolled = true;
      notice = `${open.length} item belum ditandai di halaman ini`;
      return;
    }
    if (running.skipped >= MAX_SKIPPED) return stopAuto(`berhenti setelah ${MAX_SKIPPED} halaman beres, klik lagi untuk lanjut`);
    notice = "halaman ini beres, pindah…";
    goNext(running.skipped + 1);
  }
  auto.addEventListener("click", (event) => {
    if (!event.isTrusted) return;
    if (readAuto()) stopAuto("pindah otomatis dimatikan");
    else {
      saveAuto({ session: sessionId, skipped: 0 });
      notice = "pindah otomatis aktif";
    }
    tick();
  });
  skip.addEventListener("click", (event) => {
    if (event.isTrusted && readAuto() && !submitting) goNext(0);
  });

  // ---- Menandai lewat tombol kyou.id sendiri, satu per satu ----
  const popups = () =>
    [...document.querySelectorAll("div")].filter(
      (d) => d.firstElementChild?.textContent.trim() === "Revision, alasannya?" && d.querySelector("input[type=checkbox]"),
    );
  async function until(check, timeout = 3000) {
    const end = Date.now() + timeout;
    while (Date.now() < end) {
      const value = check();
      if (value) return value;
      await wait(50);
    }
    return null;
  }
  const buttonIn = (root, pattern) => [...root.querySelectorAll("button")].find((b) => pattern.test(b.textContent.trim()));

  // Checked dari riwayat: tekan tombol Checked di kartu, lalu tunggu kyou.id menerimanya.
  async function markChecked(itemId) {
    const card = readCards().get(itemId);
    if (!card || card.data.marked) return "dilewati";
    const button = buttonIn(card.root, /^\W*checked$/i);
    if (!button) throw new Error(`tombol Checked #${itemId} tidak ketemu`);
    const confirmed = new Promise((resolve) => awaiting.set(itemId, resolve));
    button.click();
    const mark = await Promise.race([confirmed, wait(CONFIRM_TIMEOUT * 1.5)]);
    awaiting.delete(itemId);
    if (popups().length) throw new Error(`kyou.id membuka jendela tak terduga untuk #${itemId}, cek jendela Yukinoshita`);
    if (mark?.status !== "checked") throw new Error(`kyou.id belum mengonfirmasi #${itemId}, cek kartunya`);
    return "ditandai";
  }

  async function markRevision(itemId, reasons, fromHistory = false) {
    const card = readCards().get(itemId);
    if (!card || card.data.marked || (!fromHistory && !suggestionFor(card))) return "dilewati";
    if (popups().length) throw new Error("tutup dulu jendela alasan yang masih terbuka");
    const open = buttonIn(card.root, /^\W*revision$/i);
    if (!open) throw new Error(`tombol Revision #${itemId} tidak ketemu`);
    open.click();
    // Tab pekerja jalan di belakang, jadi timer-nya diperlambat Chrome: beri waktu lebih lama.
    const patience = fromHistory ? 15000 : 3000;
    const popup = await until(() => (popups().length === 1 ? popups()[0] : null), patience);
    if (!popup) throw new Error(`jendela alasan #${itemId} tidak muncul`);
    const cancel = (message) => {
      buttonIn(popup, /^batal$/i)?.click();
      throw new Error(message);
    };
    if (!card.root.contains(popup)) cancel(`jendela alasan bukan milik #${itemId}`);

    const options = new Map(
      [...popup.querySelectorAll("label")].map((label) => [
        label.querySelector("span span")?.textContent.trim().toLowerCase(),
        label.querySelector("input[type=checkbox]"),
      ]),
    );
    const wanted = new Set(reasons.map((r) => r.toLowerCase()));
    if (!wanted.size || [...wanted].some((name) => !options.get(name))) cancel(`alasan untuk #${itemId} tidak ada di daftar`);
    for (const [name, box] of options) if (box && box.checked !== wanted.has(name)) box.click();
    const save = await until(() => {
      const button = buttonIn(popup, /^simpan$/i);
      return button && !button.disabled ? button : null;
    }, patience);
    if (!save || [...options].some(([name, box]) => box && box.checked !== wanted.has(name)))
      cancel(`alasan untuk #${itemId} gagal dipilih`);

    const confirmed = new Promise((resolve) => awaiting.set(itemId, resolve));
    save.click();
    const mark = await Promise.race([confirmed, wait(CONFIRM_TIMEOUT)]);
    awaiting.delete(itemId);
    if (mark?.status !== "revision") throw new Error(`kyou.id belum mengonfirmasi #${itemId}, cek kartunya`);
    return "ditandai";
  }

  approve.addEventListener("click", async (event) => {
    // Hanya klik asli dari manusia, bukan klik buatan skrip halaman.
    if (!event.isTrusted || submitting) return;
    submitting = true;
    const queue = selected(readCards()).map((c) => [c.data.itemId, suggestionFor(c).reasons]);
    let done = 0;
    notice = "";
    try {
      for (const [itemId, reasons] of queue) {
        approve.disabled = true;
        approve.textContent = `Menandai ${done + 1}/${queue.length}…`;
        if ((await markRevision(itemId, reasons)) === "ditandai") done += 1;
        await wait(400);
      }
      notice = `${done} Revision ditandai`;
    } catch (error) {
      notice = `Berhenti setelah ${done} item: ${error.message}`;
    } finally {
      submitting = false;
      tick();
    }
  });

  // ---- Tab Yukinoshita: filter dari Discord, pindah halaman sendiri setelah semua item dinilai ----
  const filterOf = (href) => {
    const params = new URL(href).searchParams;
    return `${(params.get("category") || "").trim().toLowerCase()}|${params.get("ordertype") || ""}`;
  };
  // Bayangan: Yukinoshita hanya mengamati. Tidak pindah halaman, tidak berhenti sendiri, dan ikut
  // membaca tab mana pun yang membuka kategori yang sama.
  const observing = () => state?.mode === "bayangan" && Boolean(state.targetUrl);
  const categoryOf = (href) => filterOf(href).split("|")[0];
  const stopBot = (reason, drain = false) => call("stop", { sessionId, reason, drain }).catch(() => {});
  // kyou.id kadang lama memuat: halaman kosong dimuat ulang dulu, jangan langsung dianggap habis.
  const RELOAD_KEY = "yukinoshita-muat-ulang";
  const pageNumber = () => Number((new URLSearchParams(location.search).get("page") || "1").split(",")[0]) || 1;
  // Dari tulisan "Showing 1521—1560 of 5049" di atas daftar.
  function pageCount() {
    const size = Number((new URLSearchParams(location.search).get("page") || "").split(",")[1]) || 40;
    const found = document.body.textContent.match(/Showing\s+[\d.,]+\D{1,5}[\d.,]+\s+of\s+(\d[\d.,]*)/i);
    const total = found ? Number(found[1].replace(/\D/g, "")) : 0;
    return total ? Math.ceil(total / size) : 0;
  }
  function updateBotAuto(cards) {
    auto.style.display = skip.style.display = "none";
    if (observing() || !state.active || submitting || leaving) return;
    if (!cards.size) {
      // Daftar menyusut selama skim: halaman di luar akhir menulis "Showing 521—508 of 508", jadi sudah selesai.
      const end = pageCount();
      if (end && pageNumber() > end) return stopBot("selesai, tidak ada item lagi", true);
      if (Date.now() - pageStarted <= LOAD_LIMIT) return;
      const key = `${sessionId}:${pageNumber()}:`;
      const saved = sessionStorage.getItem(RELOAD_KEY) || "";
      const tries = saved.startsWith(key) ? Number(saved.slice(key.length)) : 0;
      if (tries >= MAX_RELOADS) return stopBot(`berhenti di halaman ${pageNumber()}, kartunya tidak muncul`, true);
      sessionStorage.setItem(RELOAD_KEY, key + (tries + 1));
      leaving = true;
      return location.reload();
    }
    const stable = cards.size === lastCount;
    lastCount = cards.size;
    if (!stable) return;
    if (pending.length) {
      notice = `menunggu ${pending.length} item di halaman ini dinilai`;
      return;
    }
    const last = pageCount();
    if (last && pageNumber() >= last) return stopBot("selesai, tidak ada item lagi", true);
    const target = nextPageUrl();
    if (!target) return;
    leaving = true;
    notice = "halaman ini selesai dinilai, pindah…";
    wait(PAGE_PAUSE).then(() => (state.active ? location.assign(target) : (leaving = false)));
  }

  // Di mode belajar, kartu dikirim ulang begitu tandanya berubah.
  const sentKey = (c) => (learning() ? `${c.itemId}:${c.markDetail}` : c.itemId);

  async function tick() {
    if (workerJob) return;
    // Tab Yukinoshita tetap jalan walau tertutup jendela lain.
    if (busy || submitting || (document.hidden && !botTab)) return;
    if (location.pathname !== "/search") return show("");
    busy = true;
    try {
      state = await call("status");
      if (!state.sessionId) return show("");
      // Halaman ini milik kategori sebelumnya dan sebentar lagi dipindahkan background.js.
      if (sessionId && botTab && state.follows === sessionId) return show(`Yukinoshita: lanjut ke ${state.targetCategory}…`);
      botTab = Boolean(state.targetUrl) && (await call("whoami")).botSession === state.sessionId;
      if (state.sessionId !== sessionId) {
        sessionId = state.sessionId;
        sent = new Set();
        suggestions = {};
        rejected.clear();
        notice = "";
      }
      // Sesi kategori dari Discord selesai: notif tetap tampil sampai ditutup, saran tetap bisa disetujui.
      const finished =
        state.targetUrl && !state.active && localStorage.getItem(DISMISS_KEY) !== state.sessionId
          ? state.judged < state.accepted
            ? `⚠️ Skim ${state.targetCategory} berhenti: baru ${state.judged} dari ${state.accepted} item dinilai (${state.message}).`
            : state.accepted
              ? `✅ Skim ${state.targetCategory} selesai: ${state.judged} item dinilai (${state.message}).${state.mode === "saran" ? " Cek di riwayat." : ""}`
              : `⚠️ Skim ${state.targetCategory}: tidak ada item baru untuk dinilai (${state.message}).`
          : "";
      dismiss.style.display = finished ? "inline-block" : "none";
      if (botTab && state.active && !observing() && filterOf(location.href) !== filterOf(state.targetUrl)) {
        await stopBot("filter tab Yukinoshita diubah, skim dihentikan");
        return show("Filter tab ini diubah, jadi skim Yukinoshita dihentikan.");
      }
      if (!supported()) {
        render(new Map());
        return show(finished || `Yukinoshita: buka filter ${learning() ? "kategori" : "kategori yang didukung"} dulu`);
      }
      if (state.active && !learning() && needsReady()) {
        render(new Map());
        return show("Yukinoshita: merch hanya dinilai di filter Ready Stock, barang PO belum bisa difoto.");
      }
      const cards = readCards();
      const watched = observing() && categoryOf(location.href) === categoryOf(state.targetUrl);
      if (state.active && (observing() ? watched : botTab || !state.targetUrl)) {
        const fresh = [...cards.values()].map((c) => c.data).filter((c) => !sent.has(sentKey(c))).slice(0, 100);
        if (fresh.length) {
          state = await call("items", { items: fresh });
          fresh.forEach((c) => sent.add(sentKey(c)));
        }
      }
      // Tab Yukinoshita juga menunggu item yang keburu kamu tandai, supaya tetap dinilai.
      const ids = [...cards.values()].filter((c) => botTab || !c.data.marked).map((c) => c.data.itemId).slice(0, 200);
      const reply = ids.length ? await call("suggestions", { ids }) : { suggestions: {}, pending: [] };
      // Mode bayangan: tebakan tidak dikirim, supaya tidak memengaruhi penilaianmu.
      suggestions = reply.suggestions || {};
      pending = reply.pending || [];
      if (!submitting) {
        const current = readCards();
        render(current);
        if (botTab) updateBotAuto(current);
        else if (!state.targetUrl) updateAuto(current);
        else auto.style.display = skip.style.display = "none";
      }
      const where = state.targetUrl
        ? observing()
          ? `[Bayangan ${state.targetCategory}: ${watched ? "ikut mengamati" : "tab ini beda kategori, tidak diamati"}] `
          : botTab
          ? `[tab Yukinoshita: ${state.targetCategory}, halaman ${pageNumber()}${pageCount() ? ` dari ${pageCount()}` : ""}] `
          : `[Yukinoshita sedang skim ${state.targetCategory} di jendela lain] `
        : "";
      if (finished) return show(finished);
      show(
        where +
        (learning()
          ? `Yukinoshita belajar: ${state.accepted} contoh baru, batas ${state.limit} (${state.message})`
          : `Yukinoshita: ${state.judged}/${state.accepted} dinilai, batas ${state.limit} (${state.message})`) +
          (state.auto ? ` · Checked otomatis ${state.auto === "uji" ? "uji kering" : "nyala"}` : "") +
          (state.upcoming?.length ? ` · berikutnya ${state.upcoming.join(", ")}` : "") +
          (notice ? ` · ${notice}` : ""),
      );
    } catch (error) {
      const stale = /context invalidated/i.test(error.message);
      show(sessionId ? (stale ? "Extension diperbarui, muat ulang halaman ini (F5)" : `Yukinoshita terputus: ${error.message}`) : "");
    } finally {
      busy = false;
    }
  }

  window.addEventListener("message", (event) => {
    if (event.source !== window || event.data?.source !== "yukinoshita-skim") return;
    const mark = event.data.mark;
    const resolve = awaiting.get(mark?.itemId);
    call("label", { ...mark, approved: Boolean(resolve), auto: Boolean(resolve && workerJob?.auto) }).catch((error) => {
      notice = `Tanda tidak tercatat di bot: ${error.message}`;
    });
    resolve?.(mark);
  });

  // ---- Tab pekerja: menandai satu item yang kamu setujui dari riwayat ----
  async function runWorker(job) {
    const done = (ok, message, { notFound = false, siteMark = "" } = {}) => {
      notice = message;
      show(`Yukinoshita #${job.itemId}: ${message}`);
      return chrome.runtime
        .sendMessage({ route: "workerDone", itemId: job.itemId, ok, message, notFound, siteMark })
        .catch(() => {});
    };
    show(`Yukinoshita: mencari #${job.itemId}…`);
    const card = await until(() => readCards().get(job.itemId), 20000);
    if (!card) return done(false, "tidak ketemu di hasil pencarian, semua kata kunci sudah dicoba", { notFound: true });
    // Tombolnya bertanda, tapi bukan Checked atau Revision: jangan diubah dan jangan dianggap selesai.
    if (card.data.marked && !card.data.markStatus)
      return done(false, `di kyou.id sudah ada tanda lain: "${card.data.markDetail.slice(0, 120)}". Tidak diubah, cek di sana`);
    if (card.data.marked)
      return done(true, `sudah ditandai ${card.data.markStatus === "checked" ? "Checked" : "Revision"} di kyou.id, tidak diubah`, { siteMark: card.data.markStatus });
    if (job.auto && (card.data.imageUrl !== job.imageUrl || card.data.imageCount !== job.imageCount))
      return done(false, "gambarnya sudah berubah sejak dinilai, cek sendiri");
    card.root.scrollIntoView({ block: "center" });
    const checked = job.status === "checked";
    show(`Yukinoshita: menandai #${job.itemId} ${checked ? "Checked" : `Revision (${job.reasons.join(", ")})`}…`);
    submitting = true;
    try {
      const result = checked ? await markChecked(job.itemId) : await markRevision(job.itemId, job.reasons, true);
      await done(result === "ditandai", result === "ditandai" ? `ditandai ${checked ? "Checked" : "Revision"}` : "dilewati");
    } catch (error) {
      await done(false, error.message);
    } finally {
      submitting = false;
    }
  }

  // Tahu lebih awal apakah ini tab Yukinoshita atau tab pekerja.
  // Skim baru mulai setelah jelas, supaya tab pekerja tidak ikut mengirim hasil pencariannya.
  call("whoami")
    .then((reply) => {
      botTab = Boolean(reply.botSession);
      if (reply.workerJob && location.pathname === "/search") {
        workerJob = reply.workerJob;
        runWorker(workerJob);
      }
    })
    .catch(() => {})
    .finally(() => {
      setInterval(tick, 3000);
      tick();
    });
})();
