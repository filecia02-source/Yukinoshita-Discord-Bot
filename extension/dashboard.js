// Membaca angka KPI di team.kyou.id/mulmed/image-review dan mengirimnya ke bot di PC ini.
// Hanya membaca teks yang sudah tampil: tidak mengklik dan tidak meminta apa pun ke server.
(() => {
  const PATH = "/mulmed/image-review";
  const INTERVAL_MS = 10000;
  let lastText = "";
  let freshAt = 0;

  const send = async () => {
    if (location.pathname.replace(/\/$/, "") !== PATH) return;
    const text = (document.querySelector("main") || document.body).innerText.slice(0, 60000);
    if (!/barang ditandai|perlu fofis belum difoto/i.test(text)) return;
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
})();
