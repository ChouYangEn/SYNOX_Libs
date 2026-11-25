// ① 隨手寫分頁（Phase 3）。照 docs/design/diary-ui（wireframe／commands.md）：
//   左＝大輸入框＋符號工具列（＋ ＞ ＃ 一鍵插入）；右＝打字就更新的分段與建議（畫面自己用規則算，不叫 AI、不送伺服器）。
//   「存成今天的原文」＝compose（pending 否）；「交給 AI 整理」＝compose（pending 是，只是標記，不叫模型）。
// 日記內容不放在「讀」的網址上（讀是 GET）：即時分段在這個檔裡用跟 CONTRACT 5.1／5.2 一樣的簡單規則算，
// 正式的分段在送出時由伺服器的 compose 做。只經 SynoxApp.read／act；字一律 textContent、樣式走 class／el.style，
// 不自己連線、不輪詢、不用瀏覽器儲存、不用定時器輪流跑（去抖用一次性等待）、不開新視窗、不嵌入別的頁。
// 這個分頁自己掛在外殼上（偵測 body[data-tab]）；不碰別的分頁。
// 右側除了即時分段，也用 ./preview.js 補一個「今天這一頁長這樣」的就地預覽（Phase 3D；augment）。

import * as Preview from "./preview.js";

const App = globalThis.SynoxApp;
const CHUNK = 1800;   // 一個欄位最多 2000 字；超過就分次送（原文用空行接，結果跟一次送一樣，commands.md §7-4）
const HINT_MS = 150;

const PLUS = ["＋", "+"], GT = ["＞", ">"], HASH = ["＃", "#"];
const WS = " 　\t";

function node(tag, opts, children) {
  const e = document.createElement(tag);
  opts = opts || {};
  if (opts.cls) e.className = opts.cls;
  if (opts.text !== undefined && opts.text !== null) e.textContent = String(opts.text);
  if (opts.attrs) for (const k of Object.keys(opts.attrs)) {
    const v = opts.attrs[k];
    if (v === false || v === null || v === undefined) continue;
    e.setAttribute(k, v === true ? "" : String(v));
  }
  if (opts.on) for (const k of Object.keys(opts.on)) e.addEventListener(k, opts.on[k]);
  for (const c of (children || [])) { if (c === null || c === undefined || c === false) continue; e.append(c instanceof Node ? c : document.createTextNode(String(c))); }
  return e;
}

function debounce(fn, ms) {
  let h = 0;
  return function () { const a = arguments, self = this; if (h) clearTimeout(h); h = setTimeout(() => { h = 0; fn.apply(self, a); }, ms); };
}

// ── 即時分段（簡化版的 CONTRACT 5.1／5.2；正式的在伺服器 compose）─────────────
function lstripWs(line) { let i = 0; while (i < line.length && WS.indexOf(line[i]) >= 0) i++; return line.slice(i); }

function stepLookup(steps) {
  const m = new Map();
  for (const s of steps || []) {
    if (!s || !s.id) continue;
    m.set(String(s.id).toLowerCase(), s.id);
    if (s.label) m.set(String(s.label).toLowerCase(), s.id);
    for (const w of s.words || []) m.set(String(w).toLowerCase(), s.id);
  }
  return m;
}

// 回 {segments:[{text, step|null, explicit, quote}], tags:[...]}
function segmentLive(text, steps) {
  const look = stepLookup(steps);
  const segs = [], tags = [];
  let cur = null;
  const flush = () => { if (cur && cur.lines.length) segs.push({ text: cur.lines.join("\n").trim(), step: cur.step, explicit: cur.explicit, quote: cur.quote }); cur = null; };
  for (const raw of String(text || "").replace(/\r/g, "").split("\n")) {
    const line = lstripWs(raw);
    if (!line.trim()) { flush(); continue; }                  // 空行＝邊界
    if (line[0] === "\\") {                                   // 跳脫：真的要用符號開頭
      if (!cur) cur = { lines: [], step: null, explicit: false, quote: false };
      cur.lines.push(line.slice(1)); continue;
    }
    if (HASH.indexOf(line[0]) >= 0) {                         // 標籤行：不算內容
      for (const t of line.split(/[\s　]+/)) {
        const name = t.replace(/^[＃#]/, "").trim();
        if (name && HASH.indexOf(t[0]) >= 0 && tags.indexOf(name) < 0) tags.push(name);
      }
      continue;
    }
    if (PLUS.indexOf(line[0]) >= 0) {                         // 新的一塊（可帶步驟）
      flush();
      let body = line.slice(1).trim(), step = null;
      const m = body.match(/^([^\s　：:]+)[\s　：:]*([\s\S]*)$/);
      if (m && look.has(m[1].toLowerCase())) { step = look.get(m[1].toLowerCase()); body = m[2]; }
      cur = { lines: body ? [body] : [], step, explicit: !!step, quote: false };
      continue;
    }
    if (GT.indexOf(line[0]) >= 0) {                           // 引用：前面有一塊＝屬於它，不然自己成一塊
      const q = line.slice(1).trim();
      if (!cur) cur = { lines: [], step: null, explicit: false, quote: true };
      cur.lines.push(q); continue;
    }
    if (!cur) cur = { lines: [], step: null, explicit: false, quote: false };
    cur.lines.push(line);
  }
  flush();
  return { segments: segs.filter((s) => s.text), tags };
}

// 送出前把太長的原文在空行（或換行）處切成幾份，每份 ≤ CHUNK
function chunkText(text, size) {
  size = size || CHUNK;
  const out = [];
  let rest = String(text || "").trim();
  while (rest.length > size) {
    let cut = rest.lastIndexOf("\n\n", size);
    if (cut < size / 2) cut = rest.lastIndexOf("\n", size);
    if (cut < size / 2) cut = size;
    out.push(rest.slice(0, cut).trim());
    rest = rest.slice(cut).trim();
  }
  if (rest) out.push(rest);
  return out;
}

// ── 狀態（只在記憶體裡）──
const S = { loaded: false, day: "", steps: [], stepLabel: {}, ta: null, panel: null, saved: null, status: null,
  pending: false, busy: false, savedSource: "", savedSegs: [], page: null };

function mount() { return document.getElementById("jot-root"); }

async function loadMeta() {
  const meta = await App.read("meta", {}).catch(() => ({}));
  if (meta && meta.today) S.day = meta.today;
  S.pending = !!(meta && meta.pending);
}

async function loadSteps() {
  const v = await App.read("vocab", { kind: "steps" }).catch(() => ({}));
  S.steps = (v && v.items) || [];
  S.stepLabel = {};
  for (const s of S.steps) S.stepLabel[s.id] = s.label || s.id;
}

async function loadSaved() {
  const src = await App.read("show_source", { date: S.day }).catch(() => null);
  S.savedSource = (src && src.source_text) || "";
  S.savedSegs = (src && src.segments) || [];
}

function setStatus(text, tone) {
  if (!S.status) return;
  App.clear(S.status);
  S.status.className = "save-hint" + (tone ? " " + tone : "");
  if (text) S.status.textContent = text;
}

// 在游標處插入符號：符號放在行首（不在行首就先換行）
function insertSymbol(sym) {
  const ta = S.ta;
  if (!ta) return;
  const v = ta.value, a = ta.selectionStart, b = ta.selectionEnd;
  const atLineStart = a === 0 || v[a - 1] === "\n";
  const ins = (atLineStart ? "" : "\n") + sym;
  ta.value = v.slice(0, a) + ins + v.slice(b);
  const pos = a + ins.length;
  ta.focus();
  ta.setSelectionRange(pos, pos);
  renderLive();
}

function renderLive() {
  const p = S.panel;
  if (!p) return;
  App.clear(p);
  const res = segmentLive(S.ta ? S.ta.value : "", S.steps);
  p.append(node("h3", { cls: "cap", text: "分段與建議（打字就更新）" }));
  if (!res.segments.length && !res.tags.length) {
    p.append(node("p", { cls: "muted", text: "還沒有內容。空一行就分一段；行首的 ＋ 是新的一塊、＞ 是引用、＃ 是標籤。" }));
    return;
  }
  const list = node("ol", { cls: "jot-segs" });
  for (const s of res.segments) {
    const step = s.step ? S.stepLabel[s.step] || s.step : (s.quote ? "引用" : "自動建議");
    list.append(node("li", { cls: "jot-seg" + (s.explicit ? " explicit" : "") }, [
      node("span", { cls: "badge", text: step }),
      node("span", { cls: "jot-seg-text", text: s.text.length > 80 ? s.text.slice(0, 80) + "…" : s.text }),
    ]));
  }
  p.append(list);
  if (res.tags.length) p.append(node("p", { cls: "jot-tags" }, res.tags.map((t) => node("span", { cls: "badge", text: "＃" + t }))));
  p.append(node("p", { cls: "note", text: "這只是預看；按下按鈕後，正式的分段與放進哪一塊由日記本照規則決定。" }));
}

function renderSaved() {
  const box = S.saved;
  if (!box) return;
  App.clear(box);
  box.append(node("h3", { cls: "cap", text: "今天已存的原文（" + (S.day || "") + "）" }));
  box.append(node("div", { cls: "pv-text jot-saved", text: S.savedSource || "（今天還沒有存過原文）" }));
  if (S.pending) box.append(node("p", { cls: "note", text: "已標成「等 AI 整理」：到聊天跟 AI 說「整理今天的日記」。" }));
}

// 今天已經有排好的積木了嗎？（只讀 show 的實例，不管 hidden——有實例就代表這一天已經在某個組合底下了。）
async function dayHasInstances() {
  const show = await App.read("show", { date: S.day }).catch(() => null);
  const entry = (show && show.entries && show.entries[0]) || null;
  return !!(entry && (entry.instances || []).length);
}

// 把輸入框的字分次送進 compose（只有最後一份帶 pending）；成功才清空輸入框
async function submit(pending) {
  if (S.busy) return;
  const text = S.ta.value.trim();
  if (!text && !pending) { setStatus("輸入框是空的", "err"); return; }
  const parts = text ? chunkText(text) : [""];
  S.busy = true;
  setStatus("儲存中…", "dirty");
  // 只有「還沒有任何積木的全新一天」才指定 template:"jot"（＝這是隨手寫的一天）；
  // 已經在別的組合底下（例如 day-review）就不要帶 template，免得 compose 觸發 switch_entry 把那一天重新鋪版、
  // 蓋掉 template_id／closing_label、打亂積木順序（bridge/diary.py compose 的 switch 條件）。只接在後面。
  let asJot = false;
  try {
    asJot = !(await dayHasInstances());
  } catch (e) {
    asJot = false;   // 讀不到就保守：不帶 template，只追加（絕不重塑既有的一天）
  }
  try {
    for (let i = 0; i < parts.length; i++) {
      const last = i === parts.length - 1;
      const params = { date: S.day, text: parts[i], pending: pending && last ? "yes" : "no" };
      if (asJot) params.template = "jot";
      await App.act("compose", params);
    }
  } catch (e) {
    S.busy = false;
    setStatus("沒存到，再試一次", "err");
    return;
  }
  S.busy = false;
  S.ta.value = "";
  await loadMeta(); await loadSaved();
  renderSaved(); renderLive(); renderPagePreview();
  const when = App.fmt.time(new Date().toISOString());
  setStatus(pending ? "已存，並標成等 AI 整理 " + when : "已存成今天的原文 " + when, "ok");
}

async function showSource() {
  await loadSaved();
  renderSaved();
  const back = node("div", { cls: "synox-modal" });
  const close = () => { if (back.parentNode) back.parentNode.removeChild(back); };
  const segs = (S.savedSegs || []).map((s) => node("li", {}, [node("span", { cls: "badge", text: S.stepLabel[s.step] || s.step || "" }), " " + (s.text || "")]));
  const box = node("div", { cls: "card", attrs: { role: "dialog", "aria-modal": "true" } }, [
    node("h2", { cls: "cap", text: "原文與分段（" + S.day + "）" }),
    node("div", { cls: "pv-text", text: S.savedSource || "（這一天還沒有原文）" }),
    segs.length ? node("ol", { cls: "jot-segs" }, segs) : null,
    node("button", { cls: "btn ghost", text: "關閉", attrs: { type: "button" }, on: { click: close } }),
  ]);
  back.append(box);
  back.addEventListener("click", (ev) => { if (ev.target === back) close(); });
  document.body.appendChild(back);
}

function render() {
  const root = mount();
  if (!root) return;
  App.clear(root);
  S.ta = node("textarea", { cls: "jot-input", attrs: { rows: "14", "aria-label": "今天的原文", placeholder: "想到什麼就寫：空一行分一段，行首 ＋ 是新的一塊、＞ 是引用、＃ 是標籤", spellcheck: "false" } });
  S.ta.addEventListener("input", debounce(renderLive, HINT_MS));
  S.status = node("span", { cls: "save-hint" });
  S.panel = node("div", { cls: "jot-live" });
  S.saved = node("div", { cls: "jot-savedbox" });

  const bar = node("div", { cls: "jot-bar", attrs: { role: "toolbar", "aria-label": "插入符號" } },
    [["＋", "新的一塊"], ["＞", "引用"], ["＃", "標籤"]].map(([sym, tip]) =>
      node("button", { cls: "btn ghost jot-sym", text: sym, attrs: { type: "button", title: tip, "aria-label": "插入 " + sym + "（" + tip + "）" }, on: { click: () => insertSymbol(sym) } })));

  const write = node("section", { cls: "card jot-write" }, [
    node("h2", { cls: "cap", text: "隨手寫" }),
    node("p", { cls: "note", text: "把今天想到的直接打進來。每按一次存，就接在今天原文的後面。" }),
    bar, S.ta,
    node("div", { cls: "jot-actions" }, [
      node("button", { cls: "btn", text: "存成今天的原文", attrs: { type: "button" }, on: { click: () => submit(false) } }),
      node("button", { cls: "btn primary", text: "交給 AI 整理", attrs: { type: "button" }, on: { click: () => submit(true) } }),
      node("button", { cls: "btn ghost", text: "看已存的原文", attrs: { type: "button" }, on: { click: showSource } }),
      S.status,
    ]),
    node("p", { cls: "note", text: "「交給 AI 整理」只是做記號，不會馬上叫 AI；到聊天說「整理今天的日記」才會整理。" }),
    S.saved,
  ]);
  S.page = node("div", { cls: "jot-page" });
  const side = node("section", { cls: "card jot-side" }, [S.panel,
    node("div", { cls: "jot-pagebox" }, [node("h3", { cls: "cap", text: "今天這一頁長這樣" }), S.page])]);
  root.append(node("div", { cls: "jot-layout" }, [write, side]));
  renderLive(); renderSaved(); renderPagePreview();
}

// 就地預覽今天這一頁（讀 show／blocks／option_sets，用 preview.js 畫）。存完或切進分頁時更新。
async function renderPagePreview() {
  if (!S.page) return;
  let data = null;
  try { data = await Preview.loadForDay(App, S.day); } catch (e) { data = null; }
  if (!S.page) return;
  if (!data || !data.entry) { App.clear(S.page); S.page.append(node("p", { cls: "note", text: "存了今天的原文、或到「② 編輯」填了積木，這裡會出現排好的一頁。" })); return; }
  Preview.renderInto(S.page, { entry: data.entry, defs: data.defs, optionSets: data.optionSets, app: App, day: S.day });
}

async function ensureLoaded() {
  if (S.loaded) return;
  S.loaded = true;
  try { await loadMeta(); await Promise.all([loadSteps(), loadSaved()]); } catch (e) { /* 讀不到就畫空的 */ }
  render();
}

function onTabMaybe() { if (document.body.dataset.tab === "jot") ensureLoaded(); }

function boot() {
  const obs = new MutationObserver(onTabMaybe);
  obs.observe(document.body, { attributes: true, attributeFilter: ["data-tab"] });
  onTabMaybe();
}

if (App && typeof App.ready === "function") App.ready(boot);
