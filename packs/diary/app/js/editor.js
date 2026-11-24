// ② 編輯分頁（Phase 3）。做法照 docs/design/diary-ui：
//   左＝挑組合（switch，答案不會不見）／版型／紙色／最近的日記；
//   中＝一塊一塊填，筆色（color_set）、清單加減（answer_set row=）、積木加／刪／搬／重複（block_add／block_rm／block_move／block_repeat）；
//   右＝即時預覽（用 diary__preview 回的結構自己畫）。
// 只經 SynoxApp.read／act：不自己連線、不輪詢、不用瀏覽器儲存、字一律 textContent、樣式走 class／el.style，
// 不把資料拼成 HTML 字串、不開定時器（去抖用一次性等待）、不開新視窗、不嵌入別的頁（tests/test_apps_common.py 的規則）。
// 這個分頁自己掛在外殼（1B 的 index.html／main.js）上：不碰 ① 隨手寫、③ 積木與設定（別的分頁負責）。

const App = globalThis.SynoxApp;

// ── 小工具（建節點一律 textContent；顏色先驗證再設；richToPlain 把存檔的 HTML 轉回純文字編輯）──
function el(tag, cls, text) { return App.el(tag, cls || null, text); }

function node(tag, opts, children) {
  const e = document.createElement(tag);
  opts = opts || {};
  if (opts.cls) e.className = opts.cls;
  if (opts.text !== undefined && opts.text !== null) e.textContent = String(opts.text);
  if (opts.attrs) for (const k of Object.keys(opts.attrs)) {
    const v = opts.attrs[k];
    if (v === false || v === null || v === undefined) continue;
    if (k === "value") e.value = v; else e.setAttribute(k, v === true ? "" : String(v));
  }
  if (opts.css) for (const k of Object.keys(opts.css)) e.style.setProperty(k, opts.css[k]);
  if (opts.on) for (const k of Object.keys(opts.on)) e.addEventListener(k, opts.on[k]);
  for (const c of (children || [])) { if (c === null || c === undefined || c === false) continue; e.append(c instanceof Node ? c : document.createTextNode(String(c))); }
  return e;
}

function isHex(s) { return typeof s === "string" && /^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.test(s.trim()); }

function richToPlain(s) {
  if (s === null || s === undefined) return "";
  let t = String(s).replace(/<br\s*\/?>/gi, "\n").replace(/<\/(p|div|li)>/gi, "\n").replace(/<[^>]+>/g, "");
  t = t.replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, "&");
  return t.replace(/\n{3,}/g, "\n\n").replace(/[ \t]+$/gm, "");
}

function debounce(fn, ms) {
  let h = 0;
  return function () { const a = arguments, self = this; if (h) clearTimeout(h); h = setTimeout(() => { h = 0; fn.apply(self, a); }, ms); };
}

// ── 狀態（只在記憶體裡；重新整理就回預設，照 mobile.md §5）──
const S = {
  loaded: false, remote: false, day: "", writeSeq: -1,
  entry: null, preview: null, templates: [], layouts: [], themes: [], recent: [],
  pens: [], emojis: [], optionSets: {}, defs: {}, activeField: null, saveHint: null,
};

function addr(inst) { return String(inst.block) + "#" + (inst.n || 1); }

// 可見的實例（hidden 的不印，照 CONTRACT 6；編號跟指令端一致）
function visibleInstances() {
  const insts = (S.entry && S.entry.instances) || [];
  return insts.filter((i) => !i.hidden);
}

function mount() { return document.getElementById("editor-root"); }

// ── 讀資料 ──────────────────────────────────────────────────────
async function loadRefData() {
  const [tpls, lays, thms, pens, emojis, osets] = await Promise.all([
    App.read("templates", {}).catch(() => ({})),
    App.read("layouts", {}).catch(() => ({})),
    App.read("themes", {}).catch(() => ({})),
    App.read("vocab", { kind: "pens" }).catch(() => ({})),
    App.read("vocab", { kind: "emoji" }).catch(() => ({})),
    App.read("vocab", { kind: "option_sets" }).catch(() => ({})),
  ]);
  S.templates = (tpls && tpls.templates) || [];
  S.layouts = (lays && lays.layouts) || [];
  S.themes = (thms && thms.themes) || [];
  S.pens = (pens && pens.items) || [];
  S.emojis = (emojis && emojis.items) || [];
  S.optionSets = {};
  for (const o of ((osets && osets.items) || [])) S.optionSets[o.id] = o.options || [];
}

async function loadDay() {
  const meta = await App.read("meta", {}).catch(() => ({}));
  if (!S.day && meta && meta.today) S.day = meta.today;
  if (meta && typeof meta.write_seq === "number") S.writeSeq = meta.write_seq;
  S.metaPending = !!(meta && meta.pending);
  S.canUndo = !!(meta && meta.undo);

  const show = await App.read("show", { date: S.day }).catch(() => ({}));
  S.entry = (show && show.entries && show.entries[0]) || null;
  const recent = await App.read("list", { n: "30" }).catch(() => ({}));
  S.recent = (recent && recent.entries) || [];

  // 每一塊積木的題目定義（label、kind、options…）：一塊讀一次、快取
  const want = new Set(visibleInstances().map((i) => i.block));
  await Promise.all([...want].filter((b) => !S.defs[b]).map(async (b) => {
    const d = await App.read("blocks", { block: b }).catch(() => null);
    if (d && d.block) S.defs[b] = d.block;
  }));
  await loadPreview();
}

async function loadPreview() {
  const pv = await App.read("preview", { date: S.day }).catch(() => null);
  S.preview = pv;
}

// ── 動作：做完重讀、重畫；錯誤由 kit 自己跳提示（DANGER 也由 kit 先問）──
async function act(name, values, opts) {
  opts = opts || {};
  setHint("儲存中…", "dirty");
  try {
    await App.act(name, Object.assign({ date: S.day }, values));
  } catch (e) {
    if (e && e.code === "cancelled") { setHint(""); return false; }
    setHint("沒存到，再試一次", "err");
    return false;
  }
  if (opts.previewOnly) { await loadPreview(); renderPreview(); }
  else { await loadDay(); render(); }
  setHint("已儲存 " + App.fmt.time(new Date().toISOString()), "ok");
  return true;
}

function setHint(text, tone) {
  if (!S.saveHint) return;
  App.clear(S.saveHint);
  S.saveHint.className = "save-hint" + (tone ? " " + tone : "");
  if (text) S.saveHint.textContent = text;
}

// ── 版面（三欄；手機四分頁靠 body[data-view]）──────────────────────
function render() {
  const root = mount();
  if (!root) return;
  App.clear(root);

  const tabbar = node("nav", { cls: "ed-tabbar", attrs: { "aria-label": "編輯的四個畫面" } }, [
    viewBtn("write", "✎ 寫"), viewBtn("tpl", "❖ 組合"), viewBtn("preview", "▤ 預覽"), viewBtn("entries", "☰ 日記"),
  ]);

  const layout = node("div", { cls: "ed-layout" }, [
    renderTplRail(), renderWrite(), renderPreviewPane(), renderEntries(),
  ]);

  root.append(tabbar, layout);
}

function viewBtn(view, label) {
  const cur = document.body.dataset.view || "write";
  return node("button", { cls: "", text: label, attrs: { type: "button", "aria-selected": String(cur === view) },
    on: { click: () => { document.body.dataset.view = view; render(); } } });
}

// 左：組合（switch）／版型／紙色
function renderTplRail() {
  const sec = node("section", { cls: "ed-tpl card" }, [node("h2", { cls: "cap", text: "組合・版型・紙色" })]);
  const curTpl = S.entry && S.entry.template;

  // 組合，照 group 分組
  const groups = {};
  for (const t of S.templates) { const g = t.group || "其他"; (groups[g] = groups[g] || []).push(t); }
  const picks = node("div", { cls: "pick-list" });
  for (const g of Object.keys(groups)) {
    picks.append(node("div", { cls: "cap grp", text: g }));
    for (const t of groups[g]) {
      picks.append(node("button", { cls: "tpl-row", attrs: { type: "button", "aria-selected": String(t.id === curTpl) },
        on: { click: () => pickTemplate(t.id) } }, [
        node("span", { cls: "tpl-main" }, [
          node("span", { cls: "tpl-name", text: t.name || t.id }),
          node("small", {}, [t.when || t.description || ""]),
        ]),
      ]));
    }
  }
  sec.append(picks);

  // 版型
  sec.append(node("div", { cls: "cap grp", text: "版型" }));
  const lays = node("div", { cls: "pick-list" });
  for (const l of S.layouts) {
    lays.append(node("button", { cls: "lay-row", attrs: { type: "button", "aria-selected": String(S.entry && S.entry.layout === l.id) },
      on: { click: () => act("layout_set", { layout: l.id }, { previewOnly: true }) } }, [
      node("span", { cls: "tpl-main" }, [node("span", { text: l.name || l.id }), node("small", {}, [l.description || ""])]),
    ]));
  }
  sec.append(lays);

  // 紙色
  sec.append(node("div", { cls: "cap grp", text: "紙張顏色" }));
  const thms = node("div", { cls: "theme-list" });
  for (const th of S.themes) {
    const swatch = (th.swatch && th.swatch[0]) || "";
    thms.append(node("button", { cls: "thm", attrs: { type: "button", "aria-selected": String(S.entry && S.entry.theme === th.id) },
      on: { click: () => act("theme_set", { theme: th.id }, { previewOnly: true }) } }, [
      node("span", { cls: "dot", css: isHex(swatch) ? { background: swatch } : null }),
      node("span", { text: th.name || th.id }),
    ]));
  }
  sec.append(thms);
  return sec;
}

async function pickTemplate(tid) {
  // 已有日記＝換組合（switch，答案一個都不留；需要 entry id）；還沒有＝compose 順便鋪這個組合（會新開一篇）
  if (S.entry && S.entry.id) await act("switch", { id: String(S.entry.id), template: tid });
  else await act("compose", { template: tid });
  if (window.matchMedia && window.matchMedia("(max-width: 820px)").matches) { document.body.dataset.view = "write"; render(); }
}

// 中：寫
function renderWrite() {
  const sec = node("section", { cls: "ed-write card editor" });

  // 頁首：日期、標題、歷史／原文、存檔狀態
  S.saveHint = node("span", { cls: "save-hint" });
  const head = node("div", { cls: "editor-head" }, [
    node("label", { cls: "field" }, [node("span", { text: "日期" }),
      node("input", { attrs: { type: "date", value: S.day }, on: { change: (e) => { S.day = e.target.value || S.day; loadDay().then(render); } } })]),
    node("label", { cls: "field" }, [node("span", { text: "標題" }),
      node("input", { attrs: { type: "text", value: (S.entry && S.entry.title) || "", placeholder: "這一天的標題" },
        on: { change: (e) => saveTitle(e.target.value) } })]),
    node("button", { cls: "btn ghost sm", text: "原文", attrs: { type: "button" }, on: { click: showSource } }),
    S.saveHint,
  ]);
  sec.append(head);

  // 筆：色點（整格換筆色，點在作用中的那一格上；color_set field=）＋圖示
  sec.append(renderPalette());

  if (!S.entry || !visibleInstances().length) {
    sec.append(node("p", { cls: "empty-note", text: "這一天還沒有內容。左邊挑一個組合開始，或按下面「＋ 加一個積木」。" }));
  } else {
    visibleInstances().forEach((inst, idx) => sec.append(renderBlock(inst, idx + 1, visibleInstances().length)));
  }

  sec.append(node("button", { cls: "add-blk", text: "＋ 加一個積木", attrs: { type: "button" }, on: { click: openBlockPicker } }));

  // 結語（組合有設結語欄才顯示）
  if (S.entry && S.entry.closing_label) {
    sec.append(node("div", { cls: "closing" }, [
      node("div", { cls: "cap", text: S.entry.closing_label }),
      node("textarea", { attrs: { rows: "3", placeholder: "…" }, on: { change: (e) => act("answer_set", { no: "closing", field: "text", value: e.target.value || "-" }, { previewOnly: true }) } }, [richToPlain(S.entry.closing)]),
    ]));
  }
  return sec;
}

function saveTitle(title) {
  if (!S.entry || !S.entry.id) return;   // 還沒存過的新日記：先寫個積木才會有 id
  act("title", { id: String(S.entry.id), title: title || "" }, { previewOnly: true });
}

function renderPalette() {
  const bar = node("div", { cls: "palette-bar" }, [node("span", { cls: "lbl", text: "筆" })]);
  for (const p of S.pens) {
    const hex = p.hex;
    bar.append(node("button", { cls: "sw", attrs: { type: "button", title: (p.name || "") + " " + (hex || "") },
      css: isHex(hex) ? { background: hex } : null, on: { click: () => applyPen(hex) } }));
  }
  if (S.emojis.length) {
    bar.append(node("span", { cls: "pal-sep" }));
    bar.append(node("span", { cls: "lbl", text: "圖示" }));
    const pick = node("select", { cls: "", on: { change: (e) => { const v = e.target.value; e.target.selectedIndex = 0; if (v) applyEmoji(v); } } });
    pick.append(node("option", { attrs: { value: "" }, text: "☺" }));
    pick.append(node("option", { attrs: { value: "-" }, text: "（拿掉）" }));
    for (const em of S.emojis) pick.append(node("option", { attrs: { value: em }, text: em }));
    bar.append(pick);
  }
  return bar;
}

function applyPen(hex) {
  const a = S.activeField;
  if (!a) { App.toast("先點一下要換顏色的那一格"); return; }
  act("color_set", { no: a.no, color: hex, field: a.field }, { previewOnly: false });
}
function applyEmoji(em) {
  const a = S.activeField;
  if (!a) { App.toast("先點一下要換圖示的那一塊的某一格"); return; }
  act("emoji_set", { no: a.no, emoji: em });
}

function renderBlock(inst, no, total) {
  const def = S.defs[inst.block] || {};
  const look = inst.look || {};
  const color = isHex(look.color) ? look.color : (isHex(def.color) ? def.color : null);
  const title = look.title || def.title || inst.block;
  const icon = look.icon !== undefined ? look.icon : def.icon;
  const author = inst.author || "me";
  const authorLabel = author === "me" ? "我寫的" : (author === "ai" ? "AI 整理" : "AI 整理・自己改過");
  const authorCls = author === "me" ? "ok" : "warn";

  const tools = node("div", { cls: "blk-tools" }, [
    toolBtn("↑", "上移", no <= 1, () => act("block_move", { no: addr(inst), to: String(no - 1) })),
    toolBtn("↓", "下移", no >= total, () => act("block_move", { no: addr(inst), to: String(no + 1) })),
    toolBtn("⧉", "再來一份一樣的", false, () => act("block_repeat", { no: addr(inst) })),
    toolBtn("✕", S.remote ? "刪除（請在電腦上或聊天裡做）" : "拿掉這一塊", S.remote, () => act("block_rm", { no: addr(inst) })),
  ]);

  const head = node("div", { cls: "blk-head" }, [
    node("span", { cls: "blk-no", text: circled(no), css: color ? { "--sec": color } : null }),
    icon ? node("span", { text: icon }) : null,
    node("span", { cls: "blk-title", text: title }),
    node("span", { cls: "badge " + authorCls, text: authorLabel }),
    def.step ? node("span", { cls: "badge", text: def.step }) : null,
    tools,
  ]);

  const body = node("div", { cls: "blk-body" });
  const fields = def.fields || [];
  if (!fields.length) body.append(node("p", { cls: "count-note", text: "這一塊沒有可以填的題目。" }));
  for (const f of fields) body.append(renderField(inst, no, f));

  const blk = node("div", { cls: "blk", css: color ? { "--sec": color } : null }, [head]);
  if (author !== "me") blk.append(node("div", { cls: "ai-note", text: "AI 整理過；作者原本的留著（到「原文」看那一段）。" }));
  blk.append(body);
  return blk;
}

function toolBtn(sym, title, disabled, fn) {
  return node("button", { cls: "icon-btn", text: sym, attrs: { type: "button", title: title, disabled: disabled ? true : false },
    on: { click: () => { if (!disabled) fn(); } } });
}

function renderField(inst, no, f) {
  const ans = (inst.answers || {})[f.id];
  const wrap = node("div", { cls: "fld" }, [node("span", { cls: "lbl", text: f.label || f.id })]);
  const focusTrack = { on: { focus: () => { S.activeField = { no: addr(inst), field: f.id }; } } };
  const kind = f.kind || "text";

  if (kind === "list") {
    const rows = Array.isArray(ans) ? ans : (ans ? [ans] : []);
    const list = node("div", { cls: "" });
    rows.forEach((v, i) => list.append(listRow(inst, no, f, i + 1, richToPlain(v))));
    list.append(listRow(inst, no, f, rows.length + 1, ""));   // 永遠留一行空的可以接著打
    wrap.append(list);
  } else if (kind === "choice" || kind === "scale") {
    const sel = ans ? String(ans) : "";
    wrap.append(renderOpts(inst, no, f, [sel], false));
  } else if (kind === "multi_choice") {
    const sel = Array.isArray(ans) ? ans.map(String) : (ans ? [String(ans)] : []);
    const picked = node("span", { cls: "count-note", text: sel.length ? ("已選 " + sel.length) : "" });
    wrap.append(renderOpts(inst, no, f, sel, true, picked), picked);
  } else if (kind === "fill") {
    wrap.append(renderFill(inst, no, f, ans));
  } else if (kind === "short_text") {
    wrap.append(node("input", { cls: "short", attrs: { type: "text", value: richToPlain(ans), placeholder: f.placeholder || f.hint || "" },
      on: Object.assign({ change: (e) => saveField(inst, no, f, e.target.value) }, focusTrackOn(inst, no, f)) }));
  } else {
    const ta = node("textarea", { cls: "rich", attrs: { rows: "3", placeholder: f.placeholder || f.hint || "" },
      on: Object.assign({ change: (e) => saveField(inst, no, f, e.target.value) }, focusTrackOn(inst, no, f)) }, [richToPlain(ans)]);
    wrap.append(ta);
  }
  return wrap;
}

function focusTrackOn(inst, no, f) {
  return { focus: () => { S.activeField = { no: addr(inst), field: f.id }; } };
}

function listRow(inst, no, f, rowNo, value) {
  const input = node("input", { attrs: { type: "text", value: value, placeholder: "一行一項" },
    on: { focus: () => { S.activeField = { no: addr(inst), field: f.id }; },
      change: (e) => {
        const v = e.target.value;
        if (!v.trim() && rowNo > countRows(inst, f)) return;    // 多出來的空白行沒打字就不送
        // 清單加／減是結構變動：整塊重畫，才會長出新的一行空的接著打
        act("answer_set", { no: addr(inst), field: f.id, row: String(rowNo), value: v.trim() ? v : "-" });
      } } });
  const del = node("button", { cls: "icon-btn del", text: "✕", attrs: { type: "button", title: "刪這一行" },
    on: { click: () => act("answer_set", { no: addr(inst), field: f.id, row: String(rowNo), value: "-" }) } });
  return node("div", { cls: "list-row" }, [node("span", { cls: "no", text: rowNo }), input, del]);
}
function countRows(inst, f) { const a = (inst.answers || {})[f.id]; return Array.isArray(a) ? a.length : (a ? 1 : 0); }

function optionsOf(f) {
  if (Array.isArray(f.options)) return f.options;
  if (f.options && f.options.set) return S.optionSets[f.options.set] || [];
  return [];
}

function renderOpts(inst, no, f, selected, multi, countEl) {
  const box = node("div", { cls: "opts" });
  const sel = new Set(selected.filter(Boolean));
  for (const o of optionsOf(f)) {
    const on = sel.has(String(o.id));
    box.append(node("button", { cls: "opt-pill", text: o.label || o.id, attrs: { type: "button", "aria-pressed": String(on) },
      on: { click: () => {
        S.activeField = { no: addr(inst), field: f.id };
        if (multi) {
          if (on) sel.delete(String(o.id)); else sel.add(String(o.id));
          act("answer_set", { no: addr(inst), field: f.id, value: [...sel].join(",") || "-" });
        } else {
          act("answer_set", { no: addr(inst), field: f.id, value: on ? "-" : String(o.id) });
        }
      } } }));
  }
  return box;
}

function renderFill(inst, no, f, ans) {
  const pattern = String(f.pattern || "");
  const parts = pattern.split("{}");
  const vals = Array.isArray(ans) ? ans.map(richToPlain) : (typeof ans === "string" ? ans.split("\n") : []);
  const line = node("div", { cls: "fill-line" });
  const inputs = [];
  parts.forEach((p, i) => {
    if (p) line.append(document.createTextNode(p));
    if (i < parts.length - 1) {
      const inp = node("input", { cls: "blank", attrs: { type: "text", value: vals[i] || "" },
        on: { focus: () => { S.activeField = { no: addr(inst), field: f.id }; },
          change: () => act("answer_set", { no: addr(inst), field: f.id, value: inputs.map((x) => x.value).join("\n") }, { previewOnly: true }) } });
      inputs.push(inp); line.append(inp);
    }
  });
  if (!parts.length || parts.length === 1) {   // 沒有 pattern 時退回單行
    const inp = node("input", { cls: "short", attrs: { type: "text", value: vals[0] || "" },
      on: { change: (e) => saveField(inst, no, f, e.target.value) } });
    return inp;
  }
  return line;
}

function saveField(inst, no, f, value) {
  act("answer_set", { no: addr(inst), field: f.id, value: value && value.trim() ? value : "-" }, { previewOnly: true });
}

// 右：預覽（照 diary__preview 的結構自己畫；每一塊帶編號）
function renderPreviewPane() {
  const sec = node("section", { cls: "ed-preview card" }, [node("h2", { cls: "cap", text: "預覽" })]);
  S.previewHost = node("div", { cls: "preview" });
  sec.append(S.previewHost);
  renderPreview();
  sec.append(node("p", { cls: "pv-foot", text: "實際輸出以傳出去的那一頁為準。到 SYNOX 的聊天說「把今天做成一頁」可以匯出。" }));
  return sec;
}

function renderPreview() {
  if (!S.previewHost) return;
  App.clear(S.previewHost);
  const pv = S.preview;
  if (!pv || !pv.blocks || !pv.blocks.length) {
    S.previewHost.append(node("p", { cls: "empty-note", text: "寫了字，這裡會出現排好的一頁。" }));
    return;
  }
  const th = S.themes.find((t) => t.id === pv.theme);
  const page = node("div", { cls: "page" });
  if (th && th.swatch) {
    if (isHex(th.swatch[0])) page.style.setProperty("--pv-paper", th.swatch[0]);
    if (isHex(th.swatch[1])) page.style.setProperty("--pv-ink", th.swatch[1]);
    if (isHex(th.swatch[2])) page.style.setProperty("--pv-accent", th.swatch[2]);
  }
  page.append(node("div", { cls: "pv-head" }, [
    node("div", { cls: "pv-date", text: pv.date || S.day }),
    S.entry && S.entry.title ? node("div", { cls: "pv-title", text: S.entry.title }) : null,
  ]));
  for (const b of pv.blocks) {
    page.append(node("div", { cls: "pv-blk" }, [
      node("span", { cls: "pv-no", text: b.label || circled(b.no) }),
      node("span", { cls: "pv-ttl", text: b.title }),
      b.ai ? node("span", { cls: "pv-ai", text: "AI" }) : null,
      b.empty ? node("div", { cls: "pv-text", text: "（還沒寫）" }) : null,
    ]));
  }
  if (pv.text) page.append(node("div", { cls: "pv-text", text: pv.text }));
  S.previewHost.append(page);
}

// 左下：最近的日記
function renderEntries() {
  const sec = node("section", { cls: "ed-entries card" }, [node("h2", { cls: "cap", text: "最近的日記" })]);
  if (!S.recent.length) { sec.append(node("p", { cls: "empty-note", text: "還沒有日記。" })); return sec; }
  const list = node("div", { cls: "pick-list" });
  for (const e of S.recent) {
    const on = String(e.date) === String(S.day);
    list.append(node("button", { cls: "ent-row" + (on ? " on" : ""), attrs: { type: "button" },
      on: { click: () => { S.day = e.date; loadDay().then(() => {
        if (window.matchMedia && window.matchMedia("(max-width: 820px)").matches) document.body.dataset.view = "write";
        render();
      }); } } }, [
      node("span", { cls: "tpl-main" }, [node("span", { text: (e.title || e.template_name || e.template || "（未命名）") }),
        node("small", {}, [(e.date || "") + "　" + (e.chars || 0) + " 字"])]),
    ]));
  }
  sec.append(list);
  return sec;
}

// 加一個積木：列出積木庫，點一個 → block_add
async function openBlockPicker() {
  let data = null;
  try { data = await App.read("blocks", {}); } catch (e) { return; }
  const items = (data && data.blocks) || [];
  const back = node("div", { cls: "synox-modal" });
  const box = node("div", { cls: "card", attrs: { role: "dialog", "aria-modal": "true" } }, [node("h2", { cls: "cap", text: "加一個積木" })]);
  const close = () => { if (back.parentNode) back.parentNode.removeChild(back); };
  const list = node("div", { cls: "pick-list" });
  for (const m of items) {
    list.append(node("button", { cls: "tpl-row", attrs: { type: "button" },
      on: { click: async () => { close(); await act("block_add", { block: m.id }); } } }, [
      node("span", { cls: "tpl-main" }, [node("span", { text: (m.icon ? m.icon + " " : "") + (m.title || m.id) }),
        node("small", {}, [(m.step || "") + "　" + (m.fields || 0) + " 題" + (m.origin === "custom" ? "　我的" : "")])]),
    ]));
  }
  box.append(list);
  box.append(node("button", { cls: "btn ghost", text: "取消", attrs: { type: "button" }, on: { click: close } }));
  back.append(box);
  back.addEventListener("click", (ev) => { if (ev.target === back) close(); });
  document.body.appendChild(back);
}

async function showSource() {
  let data = null;
  try { data = await App.read("show_source", { date: S.day }); } catch (e) { return; }
  const back = node("div", { cls: "synox-modal" });
  const close = () => { if (back.parentNode) back.parentNode.removeChild(back); };
  const box = node("div", { cls: "card", attrs: { role: "dialog", "aria-modal": "true" } }, [
    node("h2", { cls: "cap", text: "原文（" + (data.date || S.day) + "）" }),
    node("div", { cls: "pv-text", text: (data && data.source_text) || "（這一天還沒有原文）" }),
    node("button", { cls: "btn ghost", text: "關閉", attrs: { type: "button" }, on: { click: close } }),
  ]);
  back.append(box);
  back.addEventListener("click", (ev) => { if (ev.target === back) close(); });
  document.body.appendChild(back);
}

// 編號 → ①②③…（跟指令端 circled 一致，超過 20 用 (21)）
function circled(n) {
  n = Number(n) || 0;
  if (n >= 1 && n <= 20) return String.fromCharCode(0x2460 + n - 1);
  return "(" + n + ")";
}

// ── 掛上外殼：編輯分頁變成作用中時才載入／重畫（偵測 body[data-tab]）──
async function ensureLoaded() {
  if (S.loaded) return;
  S.loaded = true;
  try { await loadRefData(); await loadDay(); } catch (e) { /* 讀失敗：下面畫空狀態 */ }
  render();
}

function onTabMaybe() {
  if (document.body.dataset.tab === "editor") ensureLoaded();
}

function boot(ctx) {
  S.remote = !!(ctx && ctx.me && ctx.me.remote);
  const obs = new MutationObserver(onTabMaybe);
  obs.observe(document.body, { attributes: true, attributeFilter: ["data-tab"] });
  onTabMaybe();
}

if (App && typeof App.ready === "function") App.ready(boot);
