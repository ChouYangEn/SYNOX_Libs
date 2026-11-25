// 路由／深連結表（外殼）。
// 每個大分頁對一個 <section> 與一組子分頁（深連結 #<tab> 或 #<tab>/<sub>）。
// `reads` 是切到那一頁時會讀一次的唯讀指令（名字要在 pack.json web.app.reads、
// 而且是現在就有的指令）——真正把資料畫出來是 Phase 2／3，外殼只確認讀得到。
// 這裡只有資料，沒有副作用。

export const TABS = ["jot", "editor", "blocks"];

export const ROUTES = {
  jot: {
    section: "tab-jot",
    subs: [],
    reads: ["settings"],
  },
  editor: {
    section: "tab-editor",
    subs: ["setup", "preview", "entries"],
    reads: ["settings", "list", "templates", "layouts", "themes"],
  },
  blocks: {
    section: "tab-blocks",
    subs: ["vocab", "library", "templates", "settings", "recovery"],
    reads: ["templates", "setup", "backups", "trash"],
  },
};

// "#editor/setup" -> {tab:"editor", sub:"setup"}；認不得的回預設的 jot。
export function parseHash(hash) {
  const raw = String(hash || "").replace(/^#/, "");
  const [tab, sub] = raw.split("/");
  if (!ROUTES[tab]) return { tab: "jot", sub: "" };
  const route = ROUTES[tab];
  const ok = sub && route.subs.includes(sub) ? sub : "";
  return { tab, sub: ok };
}

export function hashFor(tab, sub) {
  return sub ? `#${tab}/${sub}` : `#${tab}`;
}
