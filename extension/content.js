// Membaca kartu produk, menampilkan saran Yukinoshita, dan menandai Revision
// HANYA setelah pemilik akun menekan tombol setuju. Checked tidak pernah ditandai di sini.
(() => {
  const SUPPORTED = new Set(["prize figure", "scale figure"]);
  const COLORS = { revision: "#ff5000", checked: "#16a34a", ragu: "#6b7280" };
  const CONFIRM_TIMEOUT = 10000;
  const PAGE_PAUSE = 4000; // jeda sebelum pindah halaman, supaya tidak membebani kyou.id
  const EMPTY_LIMIT = 20000;
  const MAX_SKIPPED = 30; // halaman beres berturut-turut sebelum berhenti
  const AUTO_KEY = "yukinoshita-auto-halaman";
  let state = null;
  let sessionId = "";
  let sent = new Set();
  let busy = false;
  let submitting = false;
  let notice = "";
  let suggestions = {};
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
    "position:fixed;left:16px;bottom:16px;z-index:2147483647;background:#1d1d22;color:#fff;max-width:340px;" +
      "padding:8px 12px;border-radius:8px;font:13px sans-serif;box-shadow:0 2px 12px #0008;display:none",
  );
  const info = el("div", "");
  const approve = el(
    "button",
    "display:none;margin-top:8px;padding:6px 10px;background:#ff5000;color:#fff;border:0;border-radius:6px;" +
      "font:bold 13px sans-serif;cursor:pointer",
  );
  approve.type = "button";
  const history = el(
    "button",
    "margin-top:8px;padding:0;background:none;color:#9ecbff;border:0;font:12px sans-serif;cursor:pointer;text-decoration:underline",
    "Lihat riwayat",
  );
  history.type = "button";
  history.addEventListener("click", () => chrome.runtime.sendMessage({ route: "openHistory" }).catch(() => {}));
  const auto = el(
    "button",
    "display:none;margin:8px 8px 0 0;padding:6px 10px;background:#34343c;color:#fff;border:1px solid #55555f;" +
      "border-radius:6px;font:13px sans-serif;cursor:pointer",
  );
  auto.type = "button";
  const skip = el("button", auto.style.cssText, "Lewati halaman");
  skip.type = "button";
  const tools = el("div", "");
  tools.append(auto, skip, history);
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
  const supported = () => {
    const names = category().split(",").map((n) => n.trim().toLowerCase()).filter(Boolean);
    return names.length > 0 && names.every((n) => SUPPORTED.has(n));
  };

  // Kartu = leluhur terdekat dari tombol tanda yang punya tautan item dan gambar.
  function readCards() {
    const cards = new Map();
    for (const button of document.querySelectorAll("button")) {
      if (!/^\W*(checked|revision)$/i.test(button.textContent.trim())) continue;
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
      cards.set(itemId, {
        root,
        data: {
          itemId,
          path,
          name: image.alt || image.title,
          imageUrl: image.src,
          imageCount: Number(count[1]),
          category: category(),
          marked: [...root.querySelectorAll("button")].some((b) => /klik untuk mengubah/i.test(b.title)),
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
    approve.style.display = count || submitting ? "block" : "none";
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
    const open = [...cards.values()].filter((c) => !c.data.marked);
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

  async function markRevision(itemId, reasons) {
    const card = readCards().get(itemId);
    if (!card || card.data.marked || !suggestionFor(card)) return "dilewati";
    if (popups().length) throw new Error("tutup dulu jendela alasan yang masih terbuka");
    const open = buttonIn(card.root, /^\W*revision$/i);
    if (!open) throw new Error(`tombol Revision #${itemId} tidak ketemu`);
    open.click();
    const popup = await until(() => (popups().length === 1 ? popups()[0] : null));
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
    });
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

  async function tick() {
    if (busy || submitting || document.hidden) return;
    if (location.pathname !== "/search") return show("");
    busy = true;
    try {
      state = await call("status");
      if (!state.sessionId) return show("");
      if (state.sessionId !== sessionId) {
        sessionId = state.sessionId;
        sent = new Set();
        suggestions = {};
        rejected.clear();
        notice = "";
      }
      if (!supported()) {
        render(new Map());
        return show("Yukinoshita: buka filter Scale Figure atau Prize Figure dulu");
      }
      const cards = readCards();
      if (state.active) {
        const fresh = [...cards.values()].map((c) => c.data).filter((c) => !sent.has(c.itemId)).slice(0, 100);
        if (fresh.length) {
          state = await call("items", { items: fresh });
          fresh.forEach((c) => sent.add(c.itemId));
        }
      }
      if (state.mode === "saran") {
        const ids = [...cards.values()].filter((c) => !c.data.marked).map((c) => c.data.itemId).slice(0, 200);
        suggestions = ids.length ? (await call("suggestions", { ids })).suggestions : {};
      } else {
        suggestions = {}; // Mode bayangan: tebakan tidak boleh memengaruhi penilaianmu.
      }
      if (!submitting) {
        const current = readCards();
        render(current);
        updateAuto(current);
      }
      show(
        `Yukinoshita: ${state.judged}/${state.accepted} dinilai, batas ${state.limit} (${state.message})` +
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
    call("label", { ...mark, approved: Boolean(resolve) }).catch((error) => {
      notice = `Tanda tidak tercatat di bot: ${error.message}`;
    });
    resolve?.(mark);
  });

  setInterval(tick, 3000);
  tick();
})();
