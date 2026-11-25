// ③ 積木與設定分頁（Phase 3）。四個分區（外殼的 #subnav 切換）：
//   詞彙（心情、標籤、選項組、筆、圖示、人名）／積木庫（內建＋自己的，複製、改標題、刪、還原）／
//   組合庫（把積木組成組合存起來、刪、拿回內建的）／設定（幾點換日、預設組合與版型、備份）。
// 只經 SynoxApp.read／act：不自己連線、不輪詢、不用瀏覽器儲存、字一律 textContent、樣式走 class／el.style，
// 不把資料拼成 HTML 字串、不開定時器、不開新視窗、不嵌入別的頁（tests/test_apps_common.py 的規則）。
// 這個分頁自己掛在外殼上（看 body[data-tab] 與 #subnav 的 aria-selected），不改 main.js／routes.js。
// DANGER 的動作（刪積木、刪組合、還原備份）由 kit 先問；手機入口（ctx.me.remote）上這幾顆直接停用。

const App = globalThis.SynoxApp;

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
const ID_RE = /^[A-Za-z0-9_-]{1,64}$/;

const S = {
  loaded: false, remote: false, sub: "vocab", busy: false,
  vocab: {}, blocks: [], templates: [], layouts: [], themes: [], setup: {}, settings: {}, backups: [], stats: {},
  selBlock: "", selDetail: null, filter: "all",
  compose: { id: "", name: "", when: "", layout: "", theme: "", rows: [] },
  // 救回分區：垃圾桶（刪掉的整天）、最近的日記（挑一天看歷史版本）、目前攤開歷史的那一天
  trashItems: [], recentDays: [], histFor: "", histName: "", histRevs: [],
};

function mount() { return document.getElementById("settings-root"); }

// ── 讀 ─────────────────────────────────────────────────────────
async function loadAll() {
  const [v, b, t, st, se, bk, ly, th, tr, ls] = await Promise.all([
    App.read("vocab", {}).catch(() => ({})),
    App.read("blocks", {}).catch(() => ({})),
    App.read("templates", {}).catch(() => ({})),
    App.read("setup", {}).catch(() => ({})),
    App.read("settings", {}).catch(() => ({})),
    App.read("backups", {}).catch(() => ({})),
    App.read("layouts", {}).catch(() => ({})),
    App.read("themes", {}).catch(() => ({})),
    App.read("trash", {}).catch(() => ({})),
    App.read("list", { n: "30" }).catch(() => ({})),
  ]);
  S.vocab = (v && v.vocab) || {};
  S.blocks = (b && b.blocks) || [];
  S.templates = (t && t.templates) || [];
  S.setup = st || {};
  S.settings = {};
  for (const r of ((se && se.settings) || [])) S.settings[r.key] = r.value;
  S.backups = (bk && bk.backups) || [];
  S.stats = (bk && bk.status) || {};
  S.layouts = (ly && ly.layouts) || [];
  S.themes = (th && th.themes) || [];
  S.trashItems = (tr && tr.trash) || [];
  S.recentDays = (ls && ls.entries) || [];
  if (S.selBlock) {
    const d = await App.read("blocks", { block: S.selBlock }).catch(() => null);
    S.selDetail = d && d.block ? d.block : null;
    if (!S.selDetail) S.selBlock = "";
  }
  if (S.histFor) {
    const h = await App.read("history", { id: String(S.histFor) }).catch(() => null);
    S.histRevs = (h && h.revisions) || [];
  }
}

// ── 動作：做完重讀、重畫；錯誤由 kit 自己跳提示（DANGER 也由 kit 先問）──
async function act(name, values, opts) {
  opts = opts || {};
  if (S.busy) return false;
  S.busy = true;
  try {
    await App.act(name, values, opts.quiet ? { quiet: true } : undefined);
  } catch (e) {
    S.busy = false;
    if (e && e.code === "cancelled") return false;
    if (opts.onError) return opts.onError(e);
    return false;
  }
  S.busy = false;
  if (opts.after) opts.after();
  await loadAll();
  render();
  if (opts.done) App.toast(opts.done);
  return true;
}

// 刪除有「還在用」的擋：第一次不加 force，被擋就用 kit 的確認框問一次，答應再加 force=yes。
function deleteWithForce(name, values, okText) {
  return act(name, values, {
    quiet: true, done: okText,
    onError: async (e) => {
      const msg = (e && (e.error || e.message)) || "";
      if (msg.indexOf("force") >= 0) {
        const yes = await App.confirmBox(msg.replace(/確定要刪就加 force=yes 再一次。?/, "").trim() + " 還是要刪嗎？", "還是刪");
        if (yes) return act(name, Object.assign({}, values, { force: "yes" }), { done: okText });
        return false;
      }
      App.toast(msg || "沒成功", "bad");
      return false;
    },
  });
}

// ── 小零件 ─────────────────────────────────────────────────────
function btn(text, onClick, cls, disabled, title) {
  return node("button", { cls: "btn " + (cls || ""), text, attrs: { type: "button", disabled: !!disabled, title: title || false }, on: { click: onClick } });
}
function dangerBtn(text, onClick) {
  return btn(text, onClick, "danger", S.remote, S.remote ? "請在電腦上或聊天裡做" : false);
}
function field(label, input, hint) {
  return node("label", { cls: "field" }, [node("span", { text: label }), input, hint ? node("small", { cls: "muted", text: hint }) : null]);
}
function input(value, attrs) { return node("input", { attrs: Object.assign({ type: "text", value: value || "" }, attrs || {}) }); }
function select(options, current, onChange) {
  const s = node("select", {}, options.map((o) => node("option", { text: o.label, attrs: { value: o.value, selected: String(o.value) === String(current) } })));
  s.value = current === null || current === undefined ? "" : String(current);
  if (onChange) s.addEventListener("change", () => onChange(s.value));
  return s;
}
function chip(text, onRemove, css) {
  const kids = [node("span", { text })];
  if (onRemove) kids.push(node("button", { cls: "chip-x", text: "✕", attrs: { type: "button", "aria-label": "拿掉 " + text }, on: { click: onRemove } }));
  return node("span", { cls: "chip", css: css || null }, kids);
}
function card(title, note, kids) {
  return node("section", { cls: "card st-card" }, [node("h3", { cls: "cap", text: title }), note ? node("p", { cls: "note", text: note }) : null].concat(kids || []));
}

// ── 詞彙 ───────────────────────────────────────────────────────
function vocabCard(kind, title, note, items, renderItem, addRow) {
  const list = node("div", { cls: "chips" }, (items || []).map(renderItem));
  if (!(items || []).length) list.append(node("span", { cls: "muted", text: "（沒有）" }));
  return card(title, note, [list, addRow]);
}

function addRow(kind, placeholder, build) {
  const i = input("", { placeholder, "aria-label": placeholder });
  const go = () => { const v = (i.value || "").trim(); if (!v) return; act("vocab_add", Object.assign({ kind }, build ? build(v) : { value: v }), { done: "加好了" }); };
  i.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { ev.preventDefault(); go(); } });
  return node("div", { cls: "row st-add" }, [i, btn("＋ 加入", go, "primary")]);
}

function rmVocab(kind, value) { return () => act("vocab_rm", { kind, value }, { done: "拿掉了" }); }

function renderVocab() {
  const v = S.vocab || {};
  const wrap = node("div", { cls: "st-grid" });
  wrap.append(vocabCard("moods", "心情", "積木與日記可以挑的心情詞。", v.moods, (m) => chip(m, rmVocab("moods", m)), addRow("moods", "新的心情")));
  wrap.append(vocabCard("tags", "標籤", "給積木與組合分類用。", v.tags, (t) => chip(t, rmVocab("tags", t)), addRow("tags", "新的標籤")));

  // 筆：色點＋名字
  const penAdd = (() => {
    const hex = node("input", { attrs: { type: "text", value: "#", "aria-label": "顏色（#rrggbb）", maxlength: "7", size: "8" } });
    const nm = input("", { placeholder: "名字", "aria-label": "筆的名字" });
    const go = () => {
      const h = (hex.value || "").trim();
      if (!/^#[0-9a-fA-F]{6}$/.test(h)) { App.toast("顏色要像 #22252a（# 加六碼）"); return; }
      act("vocab_add", { kind: "pens", value: h + " " + ((nm.value || "").trim() || h) }, { done: "加好了" });
    };
    return node("div", { cls: "row st-add" }, [hex, nm, btn("＋ 加入", go, "primary")]);
  })();
  wrap.append(vocabCard("pens", "筆（墨水色）", "最多 24 色；② 編輯的筆色就是這裡。", v.pens, (p) => {
    const dot = node("span", { cls: "dot", css: isHex(p.hex) ? { background: p.hex } : null });
    const c = chip((p.name || p.hex), rmVocab("pens", p.hex));
    c.prepend(dot);
    return c;
  }, penAdd));

  wrap.append(vocabCard("emoji", "圖示", "積木上的小圖示候選。", v.emoji, (e) => chip(e, rmVocab("emoji", e)), addRow("emoji", "新的圖示")));

  // 人名：名字 ＋ 聽錯的寫法
  const ppl = (() => {
    const nm = input("", { placeholder: "對的寫法", "aria-label": "對的寫法" });
    const al = input("", { placeholder: "聽錯的寫法（逗號分開）", "aria-label": "聽錯的寫法" });
    const go = () => { const n = (nm.value || "").trim(); if (!n) return; act("vocab_add", { kind: "people", value: n, alias: (al.value || "").trim() }, { done: "加好了" }); };
    return node("div", { cls: "row st-add" }, [nm, al, btn("＋ 加入", go, "primary")]);
  })();
  wrap.append(vocabCard("people", "人名與專有名詞", "語音轉文字常聽錯的名字，之後整理時會照這裡改。", v.people, (p) =>
    chip(p.name + ((p.aliases || []).length ? "（" + p.aliases.join("、") + "）" : ""), rmVocab("people", p.name)), ppl));

  // 選項組：id、名稱、各選項
  const osAdd = (() => {
    const id = input("", { placeholder: "代號（英數字）", "aria-label": "選項組代號" });
    const lb = input("", { placeholder: "名稱", "aria-label": "選項組名稱" });
    const op = input("", { placeholder: "選項（逗號分開）", "aria-label": "選項" });
    const go = () => {
      const sid = (id.value || "").trim();
      const labels = (op.value || "").split(/[,，、]/).map((x) => x.trim()).filter(Boolean);
      if (!ID_RE.test(sid)) { App.toast("代號只能用英數字、- 與 _"); return; }
      if (!labels.length) { App.toast("至少要有一個選項"); return; }
      const json = JSON.stringify({ id: sid, label: (lb.value || "").trim() || sid, options: labels.map((l, n) => ({ id: "o" + (n + 1), label: l })) });
      act("vocab_add", { kind: "option_sets", value: json }, { done: "加好了" });
    };
    return node("div", { cls: "row st-add" }, [id, lb, op, btn("＋ 加入", go, "primary")]);
  })();
  wrap.append(vocabCard("option_sets", "選項組", "積木的單選／多選題可以共用的選項。還有積木在用的不能拿掉。", v.option_sets, (o) =>
    chip((o.label || o.id) + "：" + (o.options || []).map((x) => x.label).join("／"), rmVocab("option_sets", o.id)), osAdd));

  // 固定的兩個（只看）
  wrap.append(card("步驟與反思層級", "引擎固定，不能加減。", [
    node("div", { cls: "chips" }, (v.steps || []).map((s) => chip(s.label || s.id))),
    node("div", { cls: "chips" }, (v.reflection || []).map((r) => chip(r.label || r.id))),
  ]));
  return wrap;
}

// ── 積木庫 ─────────────────────────────────────────────────────
const STEP_LABEL = () => { const m = {}; for (const s of (S.vocab.steps || [])) m[s.id] = s.label; return m; };
const REFL_LABEL = () => { const m = {}; for (const s of (S.vocab.reflection || [])) m[s.id] = s.label; return m; };

function blockRow(b) {
  const steps = STEP_LABEL(), refl = REFL_LABEL();
  return node("button", { cls: "tpl-row blk-row", attrs: { type: "button", "aria-selected": String(S.selBlock === b.id) },
    on: { click: () => selectBlock(b.id) } }, [
    node("span", { cls: "blk-bar", css: isHex(b.color) ? { background: b.color } : null }),
    node("span", { cls: "tpl-main" }, [
      node("span", { text: (b.icon ? b.icon + " " : "") + (b.title || b.id) }),
      node("small", {}, [(steps[b.step] || b.step) + "・" + (refl[b.reflection] || b.reflection) + "・" + (b.minutes ? b.minutes + " 分鐘" : "—") + "・" + b.fields + " 題"]),
    ]),
    node("span", { cls: "badge " + (b.origin === "custom" ? "write" : "read"), text: b.origin === "custom" ? "我的" : "內建" }),
  ]);
}

async function selectBlock(id) {
  S.selBlock = id;
  const d = await App.read("blocks", { block: id }).catch(() => null);
  S.selDetail = d && d.block ? d.block : null;
  render();
}

function fieldLine(f) {
  let extra = "";
  if (Array.isArray(f.options)) extra = f.options.map((o) => o.label).join("／");
  else if (f.options && f.options.set) extra = "選項組 " + f.options.set;
  else if (f.pattern) extra = f.pattern;
  return node("li", {}, [node("b", { text: f.label || f.id }), node("span", { cls: "muted", text: "　" + (f.kind || "text") + (extra ? "：" + extra : "") })]);
}

function renderBlockDetail() {
  const d = S.selDetail;
  const meta = S.blocks.find((b) => b.id === S.selBlock);
  if (!d || !meta) return card("積木", null, [node("p", { cls: "placeholder", text: "點左邊一塊積木看內容。" })]);
  const steps = STEP_LABEL(), refl = REFL_LABEL();
  const own = meta.origin === "custom";
  const facts = node("dl", { cls: "kv" }, [
    node("dt", { text: "步驟" }), node("dd", { text: steps[d.step] || d.step }),
    node("dt", { text: "反思層級" }), node("dd", { text: refl[d.reflection] || d.reflection }),
    node("dt", { text: "約幾分鐘" }), node("dd", { text: d.minutes ? d.minutes + " 分鐘" : "沒寫" }),
    node("dt", { text: "心情" }), node("dd", { text: (d.moods || []).join("、") || "—" }),
    node("dt", { text: "標籤" }), node("dd", { text: (d.tags || []).join("、") || "—" }),
  ]);
  const kids = [facts, node("h4", { cls: "cap", text: "每一題（" + (d.fields || []).length + "）" }),
    node("ul", { cls: "fieldlist" }, (d.fields || []).map(fieldLine))];

  const acts = node("div", { cls: "row st-acts" });
  // 複製一份來改（內建與自己的都行）
  const nid = input("", { placeholder: "新積木的代號", "aria-label": "新積木的代號" });
  const ntitle = input("", { placeholder: "新標題（可不填）", "aria-label": "新標題" });
  kids.push(node("div", { cls: "st-copy" }, [
    node("h4", { cls: "cap", text: "複製一份來改" }),
    node("div", { cls: "row" }, [nid, ntitle, btn("複製成我的", () => {
      const v = (nid.value || "").trim();
      if (!ID_RE.test(v)) { App.toast("代號只能用英數字、- 與 _"); return; }
      act("block_save", { from: d.id, id: v, title: (ntitle.value || "").trim() }, { done: "複製好了", after: () => { S.selBlock = v; } });
    }, "primary")]),
  ]));

  if (own) {
    const t = input(d.title || "", { "aria-label": "標題" });
    kids.push(node("div", { cls: "st-copy" }, [
      node("h4", { cls: "cap", text: "改標題" }),
      node("div", { cls: "row" }, [t, btn("存", () => {
        const v = (t.value || "").trim();
        if (!v) { App.toast("標題不能空白"); return; }
        act("block_save", { from: d.id, id: d.id, title: v }, { done: "存好了" });
      }, "primary")]),
      node("p", { cls: "note", text: "其他欄位（題目、步驟、顏色…）要改整塊的話，請到聊天用 /diary_block_save。" }),
    ]));
  }
  // 還原成內建（改過的內建、或被我覆蓋的）／刪除
  acts.append(btn("還原成內建", () => act("block_restore", { block: d.id }, { done: "放回內建的了" })));
  if (own) acts.append(dangerBtn("刪除這個積木", () => deleteWithForce("block_delete", { block: d.id }, "刪掉了")));
  else acts.append(dangerBtn("藏起這個內建積木", () => deleteWithForce("block_delete", { block: d.id }, "藏起來了（可以還原）")));
  kids.push(acts);
  return card((d.icon ? d.icon + " " : "") + (d.title || d.id), d.id, kids);
}

function renderLibrary() {
  const filters = [["all", "全部"], ["custom", "我的"], ["shipped", "內建"]];
  const bar = node("div", { cls: "row" }, filters.map(([k, l]) =>
    node("button", { cls: "btn ghost", text: l, attrs: { type: "button", "aria-selected": String(S.filter === k) }, on: { click: () => { S.filter = k; render(); } } })));
  const shown = S.blocks.filter((b) => S.filter === "all" || b.origin === S.filter);
  const list = node("div", { cls: "pick-list" }, shown.map(blockRow));
  if (!shown.length) list.append(node("p", { cls: "muted", text: "沒有積木。" }));
  return node("div", { cls: "st-split" }, [card("積木庫", "內建的與自己做的。點一塊看內容。", [bar, list]), renderBlockDetail()]);
}

// ── 組合庫 ─────────────────────────────────────────────────────
function renderTemplates() {
  const rows = S.templates.map((t) => node("div", { cls: "tpl-row st-trow" }, [
    node("span", { cls: "tpl-main" }, [node("span", { text: t.name || t.id }), node("small", {}, [t.id + "・" + (t.group || "其他") + "・" + t.fields + " 題"])]),
    dangerBtn("刪除", () => deleteWithForce("tpl_rm", { template: t.id }, "刪掉了")),
  ]));
  const list = node("div", { cls: "pick-list" }, rows);
  if (!rows.length) list.append(node("p", { cls: "muted", text: "還沒有組合。" }));

  // 拿一個內建的回來
  const avail = (S.setup && S.setup.available) || [];
  let restore = null;
  if (avail.length) {
    let pick = avail[0].id;
    const sel = select(avail.map((a) => ({ value: a.id, label: a.name + "（" + a.id + "）" })), pick, (v) => { pick = v; });
    restore = node("div", { cls: "st-copy" }, [node("h4", { cls: "cap", text: "拿一個內建的組合" }),
      node("div", { cls: "row" }, [sel, btn("放回來", () => act("tpl_restore", { template: pick }, { done: "放回來了" }))])]);
  }
  const left = card("組合庫", "自己組的與內建的組合。刪掉的內建組合可以放回來；寫過的日記不會不見。", [list, restore]);

  // 組一個新的組合
  const C = S.compose;
  const idI = input(C.id, { placeholder: "代號（英數字）", "aria-label": "組合代號" });
  const nameI = input(C.name, { placeholder: "名稱", "aria-label": "組合名稱" });
  const whenI = input(C.when, { placeholder: "什麼時候用（一句話）", "aria-label": "什麼時候用" });
  const keep = () => { C.id = idI.value; C.name = nameI.value; C.when = whenI.value; };
  [idI, nameI, whenI].forEach((i) => i.addEventListener("input", keep));
  const lay = select([{ value: "", label: "（預設版型）" }].concat(S.layouts.map((l) => ({ value: l.id, label: l.name || l.id }))), C.layout, (v) => { C.layout = v; });
  const thm = select([{ value: "", label: "（預設紙色）" }].concat(S.themes.map((t) => ({ value: t.id, label: t.name || t.id }))), C.theme, (v) => { C.theme = v; });

  const seq = node("ol", { cls: "compose-list" }, C.rows.map((r, n) => {
    const b = S.blocks.find((x) => x.id === r.use);
    const rep = node("input", { attrs: { type: "number", min: "1", max: "9", value: String(r.repeat || 1), "aria-label": "連放幾個" }, cls: "rep" });
    rep.addEventListener("change", () => { r.repeat = Math.max(1, Math.min(9, parseInt(rep.value, 10) || 1)); });
    return node("li", { cls: "row" }, [
      node("span", { text: (b ? (b.icon ? b.icon + " " : "") + b.title : r.use) }), rep,
      btn("↑", () => { if (n > 0) { C.rows.splice(n - 1, 0, C.rows.splice(n, 1)[0]); render(); } }, "ghost", n === 0),
      btn("↓", () => { if (n < C.rows.length - 1) { C.rows.splice(n + 1, 0, C.rows.splice(n, 1)[0]); render(); } }, "ghost", n === C.rows.length - 1),
      btn("✕", () => { C.rows.splice(n, 1); render(); }, "ghost"),
    ]);
  }));
  if (!C.rows.length) seq.append(node("li", { cls: "muted", text: "從右邊挑積木加進來。" }));

  const pool = node("div", { cls: "pick-list pool" }, S.blocks.map((b) =>
    node("button", { cls: "tpl-row", attrs: { type: "button" }, on: { click: () => { keep(); C.rows.push({ use: b.id, repeat: 1 }); render(); } } }, [
      node("span", { cls: "blk-bar", css: isHex(b.color) ? { background: b.color } : null }),
      node("span", { cls: "tpl-main" }, [node("span", { text: (b.icon ? b.icon + " " : "") + b.title }), node("small", {}, [(STEP_LABEL()[b.step] || b.step) + "・" + b.fields + " 題"])]),
      node("span", { cls: "muted", text: "＋" }),
    ])));

  const save = btn("存這個組合", () => {
    keep();
    if (!ID_RE.test((C.id || "").trim())) { App.toast("組合代號只能用英數字、- 與 _"); return; }
    if (!(C.name || "").trim()) { App.toast("要有名稱"); return; }
    if (!C.rows.length) { App.toast("至少放一塊積木"); return; }
    const o = { id: C.id.trim(), name: C.name.trim(), when: (C.when || "").trim(),
      blocks: C.rows.map((r) => (r.repeat > 1 ? { use: r.use, repeat: r.repeat } : { use: r.use })) };
    if (C.layout) o.default_layout = C.layout;
    if (C.theme) o.default_theme = C.theme;
    act("tpl_save", { json: JSON.stringify(o) }, { done: "存好了", after: () => { S.compose = { id: "", name: "", when: "", layout: "", theme: "", rows: [] }; } });
  }, "primary");

  const build = card("組一個新的組合", "挑積木、排順序、存起來；② 編輯的左欄也會多這一個。", [
    field("代號", idI), field("名稱", nameI), field("什麼時候用", whenI),
    node("div", { cls: "row" }, [field("版型", lay), field("紙色", thm)]),
    node("h4", { cls: "cap", text: "積木的順序" }), seq,
    node("h4", { cls: "cap", text: "可以加進來的積木" }), pool,
    node("div", { cls: "row" }, [save]),
  ]);
  return node("div", { cls: "st-split" }, [left, build]);
}

// ── 設定 ───────────────────────────────────────────────────────
function settingRow(label, key, control) { return node("div", { cls: "st-setting" }, [node("span", { text: label }), control]); }

function renderSettings() {
  const P = S.settings;
  const setv = (key) => (v) => act("settings_set", { key, value: v === "" ? "default" : v }, { done: "改好了" });
  const hour = select(Array.from({ length: 24 }, (_, h) => ({ value: String(h), label: h === 0 ? "0 點（午夜換日）" : h + " 點" })), String(P.day_start_hour || 0), setv("day_start_hour"));
  const tpl = select([{ value: "", label: "（不指定）" }].concat(S.templates.map((t) => ({ value: t.id, label: t.name || t.id }))), P.template_id || "", setv("template_id"));
  const lay = select([{ value: "", label: "（不指定）" }].concat(S.layouts.map((l) => ({ value: l.id, label: l.name || l.id }))), P.layout || "", setv("layout"));
  const thm = select([{ value: "", label: "（不指定）" }].concat(S.themes.map((t) => ({ value: t.id, label: t.name || t.id }))), P.theme || "", setv("theme"));
  const paper = select([{ value: "", label: "（跟版型）" }, { value: "ruled", label: "橫線" }, { value: "grid", label: "方格" }, { value: "plain", label: "空白" }, { value: "dotted", label: "點點" }], P.card_paper || "", setv("card_paper"));
  const useDef = select([{ value: "true", label: "套用" }, { value: "false", label: "不套用" }], String(P.use_as_default !== false), setv("use_as_default"));

  const prefs = card("偏好", "改了馬上存；「不指定」＝放回預設。", [
    settingRow("幾點換日（熬夜寫的人用）", "day_start_hour", hour),
    settingRow("預設組合（新的一天先用哪個）", "template_id", tpl),
    settingRow("預設版型", "layout", lay),
    settingRow("預設紙張顏色", "theme", thm),
    settingRow("卡片的紙", "card_paper", paper),
    settingRow("新日記套用上面的預設", "use_as_default", useDef),
    node("p", { cls: "note", text: "起始組合：" + ((S.setup && S.setup.preset) || "（還沒挑）") + "；題組 " + ((S.setup && S.setup.templates) || 0) + " 個。換起始組合請在聊天用 /diary_setup_init。" }),
  ]);

  const st = S.stats || {};
  const rows = S.backups.map((b) => node("div", { cls: "tpl-row st-trow" }, [
    node("span", { cls: "tpl-main" }, [node("span", { text: App.fmt.time ? App.fmt.time(b.created_at) : b.created_at }),
      node("small", {}, [(b.automatic ? "自動" : "手動") + "・" + (b.entries !== undefined ? b.entries + " 篇" : "")])]),
    dangerBtn("還原", () => act("backup_restore", { name: b.name }, { done: "還原好了（還原前的樣子也備份了）" })),
  ]));
  const list = node("div", { cls: "pick-list" }, rows);
  if (!rows.length) list.append(node("p", { cls: "muted", text: "還沒有備份。" }));
  const bk = card("備份", "日記 " + (st.entries || 0) + " 篇、歷史版本 " + (st.revisions || 0) + " 份、垃圾桶 " + (st.trash || 0) + " 篇。還原前會自動再備份一份現況。", [
    node("div", { cls: "row" }, [btn("現在備份一份", () => act("backup", {}, { done: "備份好了" }), "primary")]), list]);
  return node("div", { cls: "st-split" }, [prefs, bk]);
}

// ── 救回：垃圾桶（整天 undelete）＋歷史版本（restore）───────────────────────
async function selectHistoryDay(id) {
  S.histFor = String(id);
  const e = S.recentDays.find((x) => String(x.id) === String(id));
  S.histName = e ? ((e.title || e.template_name || e.template || "") + "　" + (e.date || "")) : String(id);
  const h = await App.read("history", { id: String(id) }).catch(() => null);
  S.histRevs = (h && h.revisions) || [];
  render();
}

const REASON_ZH = { edit: "改之前", delete: "刪之前", restore: "還原之前", import: "匯入之前" };

function renderRecovery() {
  const when = (t) => (App.fmt && App.fmt.time ? App.fmt.time(t) : String(t || "").replace("T", " "));

  // 垃圾桶：刪掉的整天，救回來（undelete，WRITE——不會覆蓋現有的，純粹拿回來）
  const trashRows = S.trashItems.map((i) => node("div", { cls: "tpl-row st-trow" }, [
    node("span", { cls: "tpl-main" }, [
      node("span", { text: (i.title || i.template_id || "（未命名）") }),
      node("small", {}, [(i.entry_date || "") + "　" + (i.char_count || 0) + " 字　刪於 " + when(i.created_at)]),
    ]),
    btn("救回來", () => act("undelete", { id: String(i.entry_id) }, { done: "救回來了" }), "primary"),
  ]));
  const trashList = node("div", { cls: "pick-list" }, trashRows);
  if (!trashRows.length) trashList.append(node("p", { cls: "muted", text: "垃圾桶是空的。" }));
  const trashCard = card("垃圾桶", "刪掉的整天在這裡；救回來就回到日記列表（連歷史版本一起）。", [trashList]);

  // 歷史版本：先挑一天，再把它放回某個版本（restore，WRITE——會換掉現在的內容，但換掉的那一份也會留一版）
  const dayRows = S.recentDays.map((e) => node("button", {
    cls: "tpl-row" + (String(e.id) === String(S.histFor) ? " on" : ""), attrs: { type: "button" },
    on: { click: () => selectHistoryDay(e.id) } }, [
    node("span", { cls: "tpl-main" }, [node("span", { text: (e.title || e.template_name || e.template || "（未命名）") }),
      node("small", {}, [(e.date || "") + "　" + (e.chars || 0) + " 字"])]),
  ]));
  const dayList = node("div", { cls: "pick-list" }, dayRows);
  if (!dayRows.length) dayList.append(node("p", { cls: "muted", text: "還沒有日記。" }));

  let revBox;
  if (!S.histFor) {
    revBox = node("p", { cls: "placeholder", text: "點左邊一天，看它的歷史版本。" });
  } else {
    const revRows = S.histRevs.map((r) => node("div", { cls: "tpl-row st-trow" }, [
      node("span", { cls: "tpl-main" }, [node("span", { text: "版本 " + r.id + "　" + (REASON_ZH[r.reason] || r.reason) }),
        node("small", {}, [when(r.created_at) + "　" + (r.char_count || 0) + " 字"])]),
      btn("放回這一版", async () => {
        const yes = await App.confirmBox("把「" + S.histName + "」換成版本 " + r.id + "？（現在的內容也會先留一版，換錯了回得來。）", "放回去");
        if (yes) act("restore", { revision: String(r.id) }, { done: "放回去了" });
      }, "primary"),
    ]));
    const revList = node("div", { cls: "pick-list" }, revRows);
    if (!revRows.length) revList.append(node("p", { cls: "muted", text: "這一天還沒有歷史版本。" }));
    revBox = node("div", {}, [node("h4", { cls: "cap", text: S.histName }), revList]);
  }
  const histCard = node("div", { cls: "st-split" }, [
    card("挑一天", "改過、刪過的日記都會留版本。點一天看它的版本。", [dayList]),
    card("歷史版本", null, [revBox]),
  ]);

  return node("div", {}, [trashCard, histCard]);
}

// ── 版面 ───────────────────────────────────────────────────────
function render() {
  const root = mount();
  if (!root) return;
  const y = window.scrollY;
  App.clear(root);
  const titles = { vocab: "詞彙", library: "積木庫", templates: "組合庫", settings: "設定", recovery: "救回" };
  root.append(node("h2", { cls: "cap st-title", text: titles[S.sub] || "" }));
  if (S.sub === "library") root.append(renderLibrary());
  else if (S.sub === "templates") root.append(renderTemplates());
  else if (S.sub === "settings") root.append(renderSettings());
  else if (S.sub === "recovery") root.append(renderRecovery());
  else root.append(renderVocab());
  window.scrollTo(0, y);
}

// ── 掛上外殼：③ 變成作用中、或分區換了，就載入／重畫（外殼只改 aria-selected 與 data-tab）──
function currentSub() {
  const nav = document.getElementById("subnav");
  const on = nav && nav.querySelector('button[aria-selected="true"]');
  return (on && on.dataset.sub) || "vocab";
}

async function onChange() {
  if (document.body.dataset.tab !== "blocks") return;
  const sub = currentSub();
  if (!S.loaded) {
    S.loaded = true;
    S.sub = sub;
    try { await loadAll(); } catch (e) { /* 讀失敗：畫空狀態 */ }
    render();
    return;
  }
  if (sub !== S.sub) { S.sub = sub; render(); }
}

function boot(ctx) {
  S.remote = !!(ctx && ctx.me && ctx.me.remote);
  const obs = new MutationObserver(onChange);
  obs.observe(document.body, { attributes: true, attributeFilter: ["data-tab"] });
  const nav = document.getElementById("subnav");
  if (nav) obs.observe(nav, { attributes: true, attributeFilter: ["aria-selected"], subtree: true });
  onChange();
}

if (App && typeof App.ready === "function") App.ready(boot);
