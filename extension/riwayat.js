const list = document.getElementById("list");
const count = document.getElementById("count");
const search = document.getElementById("search");
const filter = document.getElementById("filter");
let items = [];
let visible = [];

const node = (tag, className, text) => {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text) element.textContent = text;
  return element;
};

const FILTERS = {
  semua: () => true,
  beda: (i) => i.mark && i.status !== "ragu" && i.mark !== i.status,
  belum: (i) => !i.mark,
  saran: (i) => i.mark && i.markSource === "saran",
};

function render() {
  const query = search.value.trim().toLowerCase();
  const matches = FILTERS[filter.value] || ((i) => i.status === filter.value);
  visible = items.filter((i) => matches(i) && (!query || `${i.itemId} ${i.name}`.toLowerCase().includes(query)));
  count.textContent = `${visible.length} dari ${items.length} item`;
  list.replaceChildren(
    ...visible.map((i) => {
      const card = node("article");
      const image = node("img");
      image.src = i.imageUrl;
      image.alt = "";
      image.loading = "lazy";
      const body = node("div");
      const link = node("a", "", i.name);
      link.href = i.url;
      link.target = "_blank";
      link.rel = "noreferrer";
      body.append(
        link,
        node("p", "meta", `#${i.itemId} · ${i.judgedAt.slice(0, 16).replace("T", " ")}`),
        node("span", `tag ${i.status}`, `Dia: ${i.status}`),
        node("span", `tag ${i.mark || ""}`, i.mark ? `Kamu: ${i.mark}` : "Belum ditandai"),
      );
      const reason = [i.reasons.join(", "), i.note].filter(Boolean).join(" — ");
      if (reason) body.append(node("p", "meta", reason));
      card.append(image, body);
      return card;
    }),
  );
}

async function load() {
  count.textContent = "Memuat…";
  try {
    const reply = await chrome.runtime.sendMessage({ route: "history" });
    if (!reply?.ok) throw new Error(reply?.error || "tidak ada jawaban");
    items = reply.state.items;
    render();
    if (!items.length) list.append(node("p", "", "Belum ada item yang dinilai."));
  } catch (error) {
    count.textContent = `Tidak bisa memuat. Pastikan Yukinoshita jalan di PC ini. (${error.message})`;
  }
}

search.addEventListener("input", render);
filter.addEventListener("change", render);
document.getElementById("copy").addEventListener("click", async () => {
  await navigator.clipboard.writeText(visible.map((i) => i.itemId).join("\n"));
  count.textContent = `${visible.length} item ID disalin`;
});
load();
