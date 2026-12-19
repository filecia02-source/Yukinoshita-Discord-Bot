// Satu-satunya bagian yang bicara dengan bot di PC ini.
const ROUTES = { status: "GET", items: "POST", label: "POST", suggestions: "POST", history: "GET" };
let config;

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
  if (!response.ok) throw new Error(`Bot menjawab ${response.status}`);
  return response.json();
}

const openHistory = () => chrome.tabs.create({ url: chrome.runtime.getURL("riwayat.html") });
chrome.action.onClicked.addListener(openHistory);

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  if (sender.id !== chrome.runtime.id) return;
  if (message?.route === "openHistory") return void openHistory();
  if (!Object.hasOwn(ROUTES, message?.route)) return;
  callBot(message.route, message.body).then(
    (state) => sendResponse({ ok: true, state }),
    (error) => sendResponse({ ok: false, error: String(error.message || error) }),
  );
  return true;
});
