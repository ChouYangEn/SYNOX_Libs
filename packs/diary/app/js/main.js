// 日記畫面的進入點（外殼）。
// 做法照記帳本（packs/money/app）與 ADR-0003：只經 SYNOX 的共用元件 SynoxApp.read／act，
// 不自己連線、不輪詢、不用瀏覽器的儲存、字一律 textContent、樣式走 class。
// 這一版是外殼：把三個大分頁的骨架接起來、照深連結路由、進每一頁讀一次設定（確認讀得通）；
// 真正的分頁內容（填積木、預覽、詞彙…）是 Phase 2／3。
import { ROUTES, parseHash, hashFor } from "./routes.js";

const App = globalThis.SynoxApp;

function byId(id) { return document.getElementById(id); }

// 切大分頁：只改畫面（body[data-tab]）與各分頁按鈕的 aria-selected，不送任何請求。
function selectTab(tab) {
  document.body.dataset.tab = tab;
  const tabs = byId("tabs");
  if (tabs) {
    for (const b of tabs.querySelectorAll("button")) {
      b.setAttribute("aria-selected", String(b.dataset.go === tab));
    }
  }
}

function selectSub(sub) {
  const nav = byId("subnav");
  if (!nav) return;
  const chosen = sub || "vocab";
  let label = "";
  for (const b of nav.querySelectorAll("button")) {
    const on = b.dataset.sub === chosen;
    b.setAttribute("aria-selected", String(on));
    if (on) label = b.textContent;
  }
  const title = byId("sub-title");
  if (title && label) title.textContent = label;
}

// 進到一頁時讀一次它宣告的第一個讀（外殼：確認資料通得過；內容的畫面是 Phase 2／3）。
// 讀失敗不擋畫面，只在頁首那一行說一聲。
async function refresh(tab) {
  const route = ROUTES[tab];
  if (!route || !route.reads.length) return;
  try {
    const data = await App.read(route.reads[0], {});
    showDayline(data);
  } catch (e) {
    const line = byId("dayline");
    if (line) {
      App.clear(line);
      const span = App.el("span", "muted", (e && e.message) || "讀取失敗");
      line.appendChild(span);
    }
  }
}

// settings 的讀裡有「幾點換日 / 記在哪一天」的字；外殼先把它放在頁首那一行。
function showDayline(data) {
  const line = byId("dayline");
  if (!line) return;
  App.clear(line);
  let text = "日記本";
  if (data && typeof data === "object") {
    if (typeof data.today === "string") text = `記在 ${data.today}`;
    else if (typeof data.text === "string" && data.text) text = data.text.split("\n")[0];
  }
  line.appendChild(App.el("span", "", text));
}

function go(tab, sub, push) {
  selectTab(tab);
  if (tab === "blocks") selectSub(sub);
  if (push) {
    const want = hashFor(tab, sub);
    if (location.hash !== want) location.hash = want;
  }
  refresh(tab);
}

function fromHash(push) {
  const { tab, sub } = parseHash(location.hash);
  go(tab, sub, push);
}

function wireNav() {
  const tabs = byId("tabs");
  if (tabs) {
    tabs.addEventListener("click", (ev) => {
      const b = ev.target.closest("button[data-go]");
      if (b) go(b.dataset.go, "", true);
    });
  }
  const sub = byId("subnav");
  if (sub) {
    sub.addEventListener("click", (ev) => {
      const b = ev.target.closest("button[data-sub]");
      if (b) go("blocks", b.dataset.sub, true);
    });
  }
  window.addEventListener("hashchange", () => fromHash(false));
}

// 有從 SYNOX 打開才動（共用元件備好 ctx 之後）。
if (App && typeof App.ready === "function") {
  wireNav();
  App.ready(() => fromHash(false));
} else {
  const line = byId("dayline");
  if (line) { line.textContent = "請從 SYNOX 的工具頁打開這個畫面。"; }
}
