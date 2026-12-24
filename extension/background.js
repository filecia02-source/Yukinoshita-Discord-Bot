// Satu-satunya bagian yang bicara dengan bot di PC ini.
const ROUTES = { status: "GET", items: "POST", label: "POST", suggestions: "POST", history: "GET", stop: "POST", dismiss: "POST", dashboard: "POST", gallery: "POST", auto: "POST", review: "POST", revisi: "GET", photoDone: "POST", locate: "POST", figures: "GET" };
const BOT_TAB_KEY = "botTab"; // { sessionId, tabId }
let config;
let opening = null;

async function loadConfig() {
  if (!config) config = await (await fetch(chrome.runtime.getURL("config.local.json"))).json();
  return config;
}

async function callBot(route, body) {
  const { port, token } = await loadConfig();
  const response = await fetch(`http://127.0.0.1:${port}/skim/${route}`, {
    method: ROUTES[route],
    headers: { "Content-Type": "application/json", "X-Skim-Token": token },
    body: ROUTES[route] === "POST" ? JSON.stringify(body) : undefined,
    signal: AbortSignal.timeout(10000),
  });
  if (!response.ok) throw Object.assign(new Error(`Bot menjawab ${response.status}`), { status: response.status });
  const state = await response.json();
  if (route === "status") {
    ensureBotTab(state).catch(() => {});
    ensureGallery(state.gallery).catch(() => {});
  }
  if (route === "locate" && state.gallery) ensureGallery(state.gallery).catch(() => {});
  if (route === "status" || route === "auto") ensureAuto(state.autoMark).catch(() => {});
  return state;
}

const readBotTab = async () => (await chrome.storage.session.get(BOT_TAB_KEY))[BOT_TAB_KEY] || null;

// Sesi dengan kategori dari Discord: buka sekali jendela baru khusus Yukinoshita.
async function ensureBotTab(state) {
  if (!state?.active || !state.targetUrl || !state.targetUrl.startsWith("https://kyou.id/search?")) return;
  if (opening) return opening;
  opening = (async () => {
    const known = await readBotTab();
    if (known?.sessionId === state.sessionId) return;
    if (known?.tabId && known.sessionId === state.follows) {
      // Kategori berikutnya dari perintah yang sama: pakai jendela yang sudah ada.
      const moved = await chrome.tabs.update(known.tabId, { url: state.targetUrl }).then(() => true, () => false);
      if (moved) return void (await chrome.storage.session.set({ [BOT_TAB_KEY]: { sessionId: state.sessionId, tabId: known.tabId } }));
    }
    const win = await chrome.windows.create({ url: state.targetUrl, focused: true, state: "normal" });
    const tabId = win.tabs?.[0]?.id;
    if (tabId !== undefined) await chrome.storage.session.set({ [BOT_TAB_KEY]: { sessionId: state.sessionId, tabId } });
  })().finally(() => {
    opening = null;
  });
  return opening;
}

// ---- Tab galeri: membuka halaman item di belakang tab Yukinoshita, satu per satu, untuk membaca gambar lain dan stoknya ----
const GALLERY_KEY = "galeri"; // { tabId, itemId, imageUrl, imageCount, at }
const GALLERY_TIMEOUT = 40000;
const readGallery = async () => (await chrome.storage.session.get(GALLERY_KEY))[GALLERY_KEY] || null;
let galleryLock = Promise.resolve();
const galleryStep = (work) => (galleryLock = galleryLock.then(work, work));

const closeGallery = async (current) => {
  await chrome.storage.session.remove(GALLERY_KEY);
  if (current?.tabId) await chrome.tabs.remove(current.tabId).catch(() => {});
};

const ensureGallery = (wanted) =>
  galleryStep(async () => {
    const current = await readGallery();
    if (current?.itemId) {
      if (Date.now() - current.at < GALLERY_TIMEOUT) return;
      // Halamannya tidak selesai dimuat: lewati item ini, saran awalnya tetap berlaku.
      await callBot("gallery", { itemId: current.itemId, images: [] });
      return closeGallery(current);
    }
    if (!wanted) return current && closeGallery(current);
    if (!/^https:\/\/kyou\.id\/items\/\d+/.test(wanted.url)) return;
    const job = { itemId: wanted.itemId, imageUrl: wanted.imageUrl, imageCount: wanted.imageCount, stock: wanted.stock === true, survey: wanted.survey === true, at: Date.now() };
    if (current) {
      await chrome.storage.session.set({ [GALLERY_KEY]: { ...job, tabId: current.tabId } });
      const reused = await chrome.tabs.update(current.tabId, { url: wanted.url }).catch(() => null);
      return reused ? undefined : closeGallery(null);
    }
    const known = await readBotTab();
    const host = known?.tabId ? await chrome.tabs.get(known.tabId).catch(() => null) : null;
    if (!host && !job.survey) return; // jendela Yukinoshita sudah kamu tutup
    // Uji lokasi berjalan tanpa sesi skim, jadi jendelanya dibuka sendiri.
    const tab = host
      ? await chrome.tabs.create({ windowId: host.windowId, url: "about:blank", active: false })
      : (await chrome.windows.create({ url: "about:blank", focused: false, state: "normal" })).tabs[0];
    await chrome.storage.session.set({ [GALLERY_KEY]: { ...job, tabId: tab.id } });
    await chrome.tabs.update(tab.id, { url: wanted.url });
  });

const finishGallery = (tabId, itemId, images, stock, raw) =>
  galleryStep(async () => {
    const current = await readGallery();
    if (current?.tabId !== tabId || current.itemId !== itemId) return;
    const state = await callBot("gallery", {
      itemId,
      images: Array.isArray(images) ? images.map(String).slice(0, 40) : [],
      ...(stock === undefined ? {} : { stock, raw }),
    });
    await chrome.storage.session.set({ [GALLERY_KEY]: { tabId, survey: current.survey } });
    // Langsung ke halaman berikutnya, tidak menunggu pengecekan 30 detik. Kalau habis, tabnya ditutup giliran berikutnya.
    if (state.gallery) ensureGallery(state.gallery).catch(() => {});
  });

chrome.tabs.onRemoved.addListener(async (tabId) => {
  const gallery = await readGallery();
  if (gallery?.tabId === tabId) {
    await chrome.storage.session.remove(GALLERY_KEY);
    // Menutup jendela uji lokasi = berhenti.
    if (gallery.itemId || gallery.survey)
      callBot("gallery", { itemId: gallery.itemId || 0, images: [], stopSurvey: gallery.survey === true }).catch(() => {});
  } else if (gallery && (await readBotTab())?.tabId === tabId) await closeGallery(gallery);
  const worker = await readWorker();
  if (worker?.tabId === tabId) {
    await chrome.storage.session.remove(WORKER_KEY);
    const jobs = await readJobs();
    if (jobs[worker.itemId]?.status === "proses") finishJob(worker.itemId, false, WORKER_CLOSED);
  }
  const known = await readBotTab();
  if (known?.tabId !== tabId) return;
  // Sesinya tetap diingat, supaya jendela yang sudah kamu tutup tidak dibuka lagi.
  await chrome.storage.session.set({ [BOT_TAB_KEY]: { sessionId: known.sessionId, tabId: null } });
  callBot("stop", { sessionId: known.sessionId, reason: "tab Yukinoshita ditutup" }).catch(() => {});
});

// Cadangan kalau belum ada halaman kyou.id yang terbuka: cek sesi baru tiap 30 detik.
chrome.alarms.create("cek-sesi", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === "cek-sesi") callBot("status").then(flushMarks).catch(() => {});
});

// ---- Tab pekerja: menandai saran yang kamu setujui dari riwayat, satu per satu ----
// jobs: { [itemId]: { itemId, name, reasons, status: menunggu|proses|ok|gagal, message } }
const JOBS_KEY = "jobs";
const WORKER_KEY = "worker"; // { tabId, windowId, itemId }
const WORKER_CLOSED = "jendela penanda Yukinoshita ditutup";
let lock = Promise.resolve();
const locked = (work) => (lock = lock.then(work, work));
const readJobs = async () => (await chrome.storage.session.get(JOBS_KEY))[JOBS_KEY] || {};
const readWorker = async () => (await chrome.storage.session.get(WORKER_KEY))[WORKER_KEY] || null;
// Kata kunci dari yang paling lengkap. Label sale seperti "[Susuharai SALE]" tidak ikut terindeks
// pencarian kyou.id, jadi selalu dibuang. Kartu tetap dipilih berdasarkan ID, bukan nama.
const searchQueries = (name) => {
  const clean = (text) => text.replace(/\s+/g, " ").trim();
  const noTags = clean(name.replace(/\[[^\]]*\]/g, " "));
  const noSize = clean(noTags.replace(/\([^)]*\)/g, " "));
  const firstPart = clean(noSize.split(" - ")[0]);
  return [...new Set([noTags, noSize, firstPart].filter((q) => q.length >= 3))];
};
const searchUrl = (name) => {
  const url = new URL("https://kyou.id/search");
  url.search = new URLSearchParams({ q: name, page: "1,40", sort: "newest" }).toString();
  return url.href;
};

// ---- Tanda yang gagal terkirim (bot belum jalan) disimpan, lalu dikirim ulang dengan jam aslinya ----
const PENDING_KEY = "tandaTertunda"; // { [itemId]: body + markedAt }
const MAX_PENDING = 2000;
const readPending = async () => (await chrome.storage.local.get(PENDING_KEY))[PENDING_KEY] || {};

async function sendMark(body) {
  const mark = { ...body, markedAt: new Date().toISOString() };
  try {
    return await callBot("label", mark);
  } catch (error) {
    if (error.status === 400) throw error; // isinya ditolak, mengulang tidak ada gunanya
    await locked(async () => {
      const pending = await readPending();
      if (Object.keys(pending).length < MAX_PENDING) pending[mark.itemId] = mark;
      await chrome.storage.local.set({ [PENDING_KEY]: pending });
    });
    throw new Error("bot belum jalan, tandanya disimpan dan dikirim nanti");
  }
}

const flushMarks = () =>
  locked(async () => {
    const pending = await readPending();
    if (!Object.keys(pending).length) return;
    try {
      for (const [itemId, mark] of Object.entries(pending)) {
        await callBot("label", mark).catch((error) => {
          if (error.status !== 400) throw error;
        });
        delete pending[itemId];
      }
    } finally {
      await chrome.storage.local.set({ [PENDING_KEY]: pending });
    }
  });

const addJobs = (items) =>
  locked(async () => {
    const jobs = await readJobs();
    for (const item of items) {
      const itemId = Number(item?.itemId);
      const mark = item?.mark === "checked" ? "checked" : "revision";
      const reasons = mark === "revision" && Array.isArray(item?.reasons) ? item.reasons.map(String).filter(Boolean).slice(0, 10) : [];
      if (!Number.isInteger(itemId) || itemId <= 0 || typeof item.name !== "string") continue;
      if (mark === "revision" && !reasons.length) continue;
      if (["menunggu", "proses", "ok"].includes(jobs[itemId]?.status)) continue;
      jobs[itemId] = { itemId, name: item.name.slice(0, 300), mark, reasons, status: "menunggu", message: "", at: Date.now() };
      if (item.auto === true && mark === "checked")
        Object.assign(jobs[itemId], { auto: true, imageUrl: item.imageUrl, imageCount: item.imageCount });
    }
    await chrome.storage.session.set({ [JOBS_KEY]: jobs });
  }).then(nextJob);

// ---- Checked otomatis: bot memberi satu item, hasilnya dilaporkan, baru item berikutnya ----
// Kalau /skim aksi:Stop, bot berhenti memberi item, jadi paling banyak satu yang sedang berjalan.
async function ensureAuto(wanted) {
  if (!wanted) return;
  const jobs = await readJobs();
  const known = jobs[wanted.itemId];
  // Sudah dikerjakan, tapi laporannya belum sampai ke bot.
  if (known?.status === "ok" || (known?.auto && known.status === "gagal")) return reportAuto(known);
  // Yang kamu setujui sendiri didahulukan.
  if (Object.values(jobs).some((j) => ["menunggu", "proses"].includes(j.status))) return;
  await addJobs([{ ...wanted, mark: "checked", auto: true }]);
}

const reportAuto = (job) =>
  callBot("auto", {
    itemId: job.itemId,
    ok: job.status === "ok",
    message: job.message,
    mark: job.siteMark || "",
    closed: job.message === WORKER_CLOSED,
  });

// Buka item berikutnya di tab pekerja. Jendelanya dibuka di belakang, statusnya terlihat di riwayat.
const nextJob = () =>
  locked(async () => {
    const jobs = await readJobs();
    const worker = await readWorker();
    if (Object.values(jobs).some((j) => j.status === "proses")) return;
    const job = Object.values(jobs)
      .filter((j) => j.status === "menunggu")
      .sort((a, b) => a.at - b.at)[0];
    if (!job) {
      // Antrean habis: tutup jendela pekerja. Kalau item terakhir gagal, biarkan terbuka untuk dicek.
      if (worker && jobs[worker.itemId]?.status === "ok") {
        await chrome.storage.session.remove(WORKER_KEY);
        await chrome.windows.remove(worker.windowId).catch(() => {});
      }
      return;
    }
    job.status = "proses";
    job.attempt = 0;
    await chrome.storage.session.set({ [JOBS_KEY]: jobs });
    const url = searchUrl(searchQueries(job.name)[0] || job.name);
    try {
      if (worker) {
        await chrome.tabs.update(worker.tabId, { url });
        await chrome.storage.session.set({ [WORKER_KEY]: { ...worker, itemId: job.itemId } });
        return;
      }
    } catch {} // tab pekerja sudah ditutup, buka yang baru
    // Tidak diminimize: Chrome menghentikan sebagian proses halaman yang tidak terlihat.
    const win = await chrome.windows.create({ url, focused: false, state: "normal" });
    await chrome.storage.session.set({ [WORKER_KEY]: { tabId: win.tabs[0].id, windowId: win.id, itemId: job.itemId } });
  });

// Kartu tidak ada di hasil pencarian: coba kata kunci berikutnya sebelum menyerah.
const retrySearch = (itemId) =>
  locked(async () => {
    const jobs = await readJobs();
    const worker = await readWorker();
    const job = jobs[itemId];
    const queries = job ? searchQueries(job.name) : [];
    if (!job || job.status !== "proses" || !worker || (job.attempt || 0) + 1 >= queries.length) return false;
    job.attempt = (job.attempt || 0) + 1;
    await chrome.storage.session.set({ [JOBS_KEY]: jobs });
    await chrome.tabs.update(worker.tabId, { url: searchUrl(queries[job.attempt]) });
    return true;
  });

const finishJob = (itemId, ok, message, siteMark = "") =>
  locked(async () => {
    const jobs = await readJobs();
    const job = jobs[itemId];
    if (!job || job.status !== "proses") return;
    job.status = ok ? "ok" : "gagal";
    job.message = String(message || "").slice(0, 200);
    job.siteMark = siteMark;
    await chrome.storage.session.set({ [JOBS_KEY]: jobs });
    // Tanda yang ternyata sudah ada juga dicatat bot, supaya itemnya keluar dari daftar persetujuan.
    return job.auto || siteMark ? job : null;
  })
    .then((auto) => auto && reportAuto(auto).catch(() => {}))
    .then(() => setTimeout(nextJob, 800));

const MAX_FIGURE_PHOTOS = 60;
const takePhotos = (message, sender) =>
  locked(async () => {
    const { kolaseAktif } = await chrome.storage.local.get("kolaseAktif");
    if (!kolaseAktif || kolaseAktif.itemId !== message.itemId) throw new Error("itemnya sudah ditutup");
    const key = `foto:${kolaseAktif.itemId}`;
    const photos = (await chrome.storage.local.get(key))[key] || [];
    const known = new Set(photos.map((p) => p.url));
    const urls = (Array.isArray(message.urls) ? message.urls : []).filter((url) => typeof url === "string" && url.startsWith("https://") && url.length < 1000 && !known.has(url));
    const added = [...new Set(urls)].slice(0, MAX_FIGURE_PHOTOS - photos.length);
    const title = String(message.title || "").slice(0, 200);
    await chrome.storage.local.set({ [key]: [...photos, ...added.map((url) => ({ url, page: sender.tab?.url || sender.url, title }))] });
    return { added: added.length };
  });

const openHistory = () => chrome.tabs.create({ url: chrome.runtime.getURL("riwayat.html") });
chrome.action.onClicked.addListener(openHistory);

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (sender.id !== chrome.runtime.id) return;
  if (message?.route === "openHistory") return void openHistory();
  if (message?.route === "whoami") {
    // Tab Yukinoshita = tab yang dibuka extension untuk sesi ini. Tab pekerja = tab untuk menandai.
    Promise.all([readBotTab(), readWorker(), readJobs()]).then(([known, worker, jobs]) => {
      const tabId = sender.tab?.id;
      const job = worker?.tabId === tabId ? jobs[worker.itemId] : null;
      sendResponse({
        ok: true,
        state: {
          botSession: known && known.tabId === tabId ? known.sessionId : "",
          workerJob: job?.status === "proses" ? {
                  itemId: job.itemId,
                  status: job.mark || "revision",
                  reasons: job.reasons,
                  auto: job.auto === true,
                  imageUrl: job.imageUrl,
                  imageCount: job.imageCount,
                }
              : null,
        },
      });
    });
    return true;
  }
  if (message?.route === "galleryJob") {
    readGallery().then((job) => sendResponse({ ok: true, state: job?.itemId && job.tabId === sender.tab?.id ? job : null }));
    return true;
  }
  if (message?.route === "galleryDone") {
    finishGallery(sender.tab?.id, message.itemId, message.images, message.stock, message.raw).catch(() => {});
    return void sendResponse({ ok: true, state: {} });
  }
  if (message?.route === "takePhotos") {
    // Dari tombol "Ambil foto dari halaman ini": hanya untuk item yang sedang kamu kerjakan di Kolase figure.
    takePhotos(message, sender).then(
      (state) => sendResponse({ ok: true, state }),
      (error) => sendResponse({ ok: false, error: String(error.message || error) }),
    );
    return true;
  }
  if (message?.route === "approve") {
    // Hanya dari halaman riwayat extension, bukan dari halaman web.
    if (sender.tab && !sender.url?.startsWith(chrome.runtime.getURL(""))) return;
    const chosen = (Array.isArray(message.items) ? message.items : []).slice(0, 200).map((item) => ({ ...item, auto: false }));
    addJobs(chosen).then(
      () => sendResponse({ ok: true, state: {} }),
      (error) => sendResponse({ ok: false, error: String(error.message || error) }),
    );
    return true;
  }
  if (message?.route === "jobs") {
    readJobs().then((jobs) => sendResponse({ ok: true, state: { jobs } }));
    return true;
  }
  if (message?.route === "workerDone") {
    readWorker().then((worker) => {
      if (worker?.tabId === sender.tab?.id && worker.itemId === message.itemId) {
        const retry = message.notFound ? retrySearch(message.itemId) : Promise.resolve(false);
        retry.then((retried) => retried || finishJob(message.itemId, message.ok === true, message.message, message.siteMark));
      }
      sendResponse({ ok: true, state: {} });
    });
    return true;
  }
  if (!Object.hasOwn(ROUTES, message?.route) || ["gallery", "auto"].includes(message.route)) return;
  // Hanya dari halaman Mode Revisi, bukan dari halaman web.
  if (["photoDone", "locate"].includes(message.route) && !sender.url?.startsWith(chrome.runtime.getURL(""))) return;
  (message.route === "label" ? sendMark(message.body) : callBot(message.route, message.body)).then(
    (state) => sendResponse({ ok: true, state }),
    (error) => sendResponse({ ok: false, error: String(error.message || error) }),
  );
  return true;
});
