// Membaca tanda Checked / Revision yang KAMU kirim, setelah server kyou.id menerimanya.
// Permintaan aslinya diteruskan tanpa diubah.
(() => {
  const isMark = (method, url) => {
    try {
      const u = new URL(url, location.href);
      return method === "POST" && u.hostname === "api.kyou.id" && u.pathname === "/v2/admin/image-review/mark";
    } catch {
      return false;
    }
  };
  const report = (body) => {
    try {
      const { itemId, status, reasons } = JSON.parse(body);
      window.postMessage({ source: "yukinoshita-skim", mark: { itemId, status, reasons } }, location.origin);
    } catch {}
  };

  const originalFetch = window.fetch;
  window.fetch = async function (input, init) {
    let body = null;
    try {
      const request = input instanceof Request ? input : null;
      const method = (init?.method || request?.method || "GET").toUpperCase();
      if (isMark(method, request ? request.url : String(input)))
        body = init?.body ?? (request ? await request.clone().text() : null);
    } catch {}
    const response = await originalFetch.apply(this, arguments);
    if (body && response.ok) report(body);
    return response;
  };

  const { open, send } = XMLHttpRequest.prototype;
  const marks = new WeakSet();
  XMLHttpRequest.prototype.open = function (method, url) {
    if (isMark(String(method).toUpperCase(), String(url))) marks.add(this);
    else marks.delete(this);
    return open.apply(this, arguments);
  };
  XMLHttpRequest.prototype.send = function (body) {
    if (marks.has(this))
      this.addEventListener("load", () => {
        if (this.status >= 200 && this.status < 300) report(body);
      }, { once: true });
    return send.apply(this, arguments);
  };
})();
