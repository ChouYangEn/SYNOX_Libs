// 就地預覽（in-screen styled preview，Phase 3D）：把一天的日記畫成「排好的那一頁」的樣子——
// 4 個版型（letter／ledger／manuscript／postcard）× 5 種紙色、每一塊的墨水色、左緣帶編號，
// 盡量貼近「傳出去那一頁」（Telegram 的 export）的樣子。② 編輯分頁的右欄、① 隨手寫分頁都用它。
//
// ── CSP 決策（這是交辦單裡的「CSP 待實測」項，結論寫在這裡與 docs/design/diary-ui/20261125-preview-csp.md）──
// 做法 A「把 render 出來的 HTML 洗掉 script 後塞進畫面」行不通，有兩個各自獨立的擋路：
//   (1) 沒有任何 web.app 的「讀」會回整頁 HTML——`preview` 讀只回純文字（text）＋每一塊的摘要（blocks），
//       `export` 指令雖然產 HTML 但不是畫面的讀、而且會產檔；要拿到 HTML 得新增一個讀（交辦說要先停下回報，不要偷加）。
//   (2) 就算拿得到，tests/test_apps_common.py 把「把 HTML 字串塞進元素」那個 DOM 屬性列為官方工具畫面的禁字，所以也塞不進去。
// 所以採做法 B：用畫面本來就有的「讀」（`show` 的積木實例＋答案、`blocks` 的題目定義、`themes` 的紙色）在前端
//   用 DOM 自己畫（跟 FDJW 的 core/document.js、core/themes.js 同一套結構，照 engine/document.py 的 build_document
//   與 content/layouts/*.j2 的樣子重畫）。全程 createElement＋textContent＋class＋el.style，富文字用 DOMParser（惰性、
//   不執行 script）解成有顏色／粗斜體的 run，完全不塞 HTML 字串進元素、不自己連線。這條路通，沒有動 appwire／pack.json／render。
//
// PNG：沒有做。畫面在 kit-first 的 CSP 下沒有可用的 html→canvas 函式庫；用 SVG foreignObject 自己序列化再進 canvas
//   會因為外部字型與 ~512KB 的檔案上限而不穩，而就地的 DOM 預覽已經滿足「看看長什麼樣」。交辦說「不要卡在 PNG」，
//   所以退回 HTML/DOM 預覽（本檔），PNG 標為未做。
//
// 跟 export 的唯一刻意不同（交辦 ⑤ 指定）：勾選題只畫「選到的」選項，後面給「＋N」把沒選到的展開；
// AI 整理過的那一塊標「AI 整理」並給「顯示原文」（走 show_source 讀）。其餘版面、紙色、墨色、結構都照 export。

// ── 5 種紙色（port 自 engine/document.py 的 THEMES／FDJW core/themes.js；紙色是程式常數、不是使用者資料，就 5 個，全列）──
const SERIF = '"Noto Serif TC", "Songti TC", "Source Han Serif TC", "PingFang TC", Georgia, "Times New Roman", serif';
const SANS = '"Noto Sans TC", "PingFang TC", "Microsoft JhengHei", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif';
const HAND = '"LXGW WenKai TC", "Kaiti TC", "DFKai-SB", STKaiti, "Noto Serif TC", serif';

export const THEMES = {
  letterpress: { id: "letterpress", name: "信箋 Letterpress", backdrop: "#efeae1", paper: "#fdfbf6", paper_edge: "#e6dfd2",
    ink: "#23262b", ink_muted: "#7b7468", hairline: "#e2dacb", accent: "#b5623c", rule: "#e8e0d0", display_font: SERIF, body_font: SERIF },
  notebook: { id: "notebook", name: "筆記本 Notebook", backdrop: "#e8ebee", paper: "#ffffff", paper_edge: "#dfe3e8",
    ink: "#22252a", ink_muted: "#767d86", hairline: "#e3e7ec", accent: "#2456b8", rule: "#d9e4f2", display_font: HAND, body_font: HAND },
  linen: { id: "linen", name: "亞麻 Linen", backdrop: "#e7e3da", paper: "#f7f4ec", paper_edge: "#ddd7c9",
    ink: "#2b2b28", ink_muted: "#7d7869", hairline: "#e0dacb", accent: "#5d7a5a", rule: "#e4dfd0", display_font: SERIF, body_font: SANS },
  dawn: { id: "dawn", name: "晨光 Dawn", backdrop: "#f3ecec", paper: "#fffaf7", paper_edge: "#f0dfd8",
    ink: "#2a2124", ink_muted: "#8a7076", hairline: "#f0dfd8", accent: "#c9705f", rule: "#f4e2dc", display_font: SERIF, body_font: SANS },
  midnight: { id: "midnight", name: "夜禱 Midnight", backdrop: "#14161c", paper: "#1e222b", paper_edge: "#2b3140",
    ink: "#e8e6e1", ink_muted: "#98a0ad", hairline: "#2e3540", accent: "#c8a86b", rule: "#2a313c", display_font: SERIF, body_font: SANS },
};
const DEFAULT_THEME = "letterpress";
const DEFAULT_SECTION_COLOR = "#2f3437";   // engine/blocks.py DEFAULT_BLOCK_COLOR
const SOURCE_COLOR = "#6b675e";            // engine/document.py SOURCE_COLOR
const AI_LABEL = "（AI 整理）";            // engine/document.py AI_LABEL
const DEFAULT_CLOSING_LABEL = "給主的話";
const WEEKDAYS_ZH = ["一", "二", "三", "四", "五", "六", "日"];
const SHIPPED_LAYOUTS = new Set(["letter", "ledger", "manuscript", "postcard"]);

// ── 小工具 ──────────────────────────────────────────────────────────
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
function clear(el) { if (el) while (el.firstChild) el.removeChild(el.firstChild); }
function isHex(s) { return typeof s === "string" && /^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$/.test(s.trim()); }
function circled(n) { n = Number(n) || 0; return (n >= 1 && n <= 20) ? String.fromCharCode(0x2460 + n - 1) : "(" + n + ")"; }

// ── 富文字 → run（顏色／粗／斜）：用 DOMParser 惰性解析（不執行 script，不塞 HTML 字串進元素），對齊 engine/richtext.py to_runs ──
function toRuns(raw, defaultColor) {
  if (raw === null || raw === undefined || raw === "") return [];
  let doc;
  try { doc = new DOMParser().parseFromString(String(raw), "text/html"); }
  catch (e) { return [{ text: String(raw), color: defaultColor || null, bold: false, italic: false }]; }
  const runs = [];
  const base = { color: defaultColor || null, bold: false, italic: false };
  walk(doc.body, base, runs);
  // 合併相鄰、同樣式、不含換行的 run（照 to_runs）
  const merged = [];
  for (const r of runs) {
    const last = merged[merged.length - 1];
    if (last && last.color === r.color && last.bold === r.bold && last.italic === r.italic
        && last.text.indexOf("\n") < 0 && r.text.indexOf("\n") < 0) last.text += r.text;
    else merged.push({ ...r });
  }
  return merged;
}
function walk(el, ctx, runs) {
  for (let n = el.firstChild; n; n = n.nextSibling) {
    if (n.nodeType === 3) { if (n.data) runs.push({ text: n.data, color: ctx.color, bold: ctx.bold, italic: ctx.italic }); continue; }
    if (n.nodeType !== 1) continue;
    const tag = n.tagName.toLowerCase();
    if (tag === "br") { runs.push({ text: "\n", color: ctx.color, bold: ctx.bold, italic: ctx.italic }); continue; }
    const next = { color: ctx.color, bold: ctx.bold, italic: ctx.italic };
    if (tag === "b" || tag === "strong") next.bold = true;
    else if (tag === "i" || tag === "em") next.italic = true;
    else if (tag === "span") { const c = colorOf(n.getAttribute("style")); if (c) next.color = c; }
    else if (tag === "div" || tag === "p" || tag === "li") { if (runs.length) runs.push({ text: "\n", color: ctx.color, bold: ctx.bold, italic: ctx.italic }); }
    walk(n, next, runs);
  }
}
function colorOf(style) {
  if (!style) return null;
  const m = /(?:^|;)\s*color\s*:\s*([^;]+)/i.exec(style);
  if (!m) return null;
  const v = m[1].trim();
  if (isHex(v)) return v.toLowerCase();
  const rgb = /^rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})/i.exec(v);
  if (rgb) { const h = (x) => Math.min(255, parseInt(x, 10)).toString(16).padStart(2, "0"); return "#" + h(rgb[1]) + h(rgb[2]) + h(rgb[3]); }
  return null;
}
function runsText(lines) { return lines.map((ln) => ln.map((r) => r.text).join("")).join("\n"); }
function splitLines(runs) {
  const lines = [[]];
  for (const run of runs) {
    if (run.text.indexOf("\n") < 0) { lines[lines.length - 1].push(run); continue; }
    const chunks = run.text.split("\n");
    chunks.forEach((chunk, i) => { if (i) lines.push([]); if (chunk) lines[lines.length - 1].push({ text: chunk, color: run.color, bold: run.bold, italic: run.italic }); });
  }
  const kept = lines.filter((ln) => ln.length);
  return kept.length ? kept : [[]];
}
function nonEmptyLines(runs) { return splitLines(runs).filter((ln) => ln.some((r) => r.text.trim())); }

// ── 題目定義：options 解開（inline 或 {set:id}，照 editor.js optionsOf）──
function optionsOf(f, optionSets) {
  if (Array.isArray(f.options)) return f.options;
  if (f.options && f.options.set) return (optionSets && optionSets[f.options.set]) || [];
  return [];
}

// ── 一題 → 畫圖用的結構（port engine/document.py _render_field / FDJW renderField）──
function renderField(f, raw, color, optionSets) {
  const rf = { id: f.id, label: f.label || f.id, kind: f.kind || "text", color, author: "user", chips: [], lines: [], numbered: false };
  const kind = rf.kind;
  if (kind === "choice" || kind === "scale") {
    const picked = typeof raw === "string" ? raw : "";
    rf.chips = optionsOf(f, optionSets).map((o) => ({ id: String(o.id), label: o.label || o.id, selected: String(o.id) === picked }));
  } else if (kind === "multi_choice") {
    const ids = new Set((Array.isArray(raw) ? raw : (raw ? [raw] : [])).map(String));
    rf.chips = optionsOf(f, optionSets).map((o) => ({ id: String(o.id), label: o.label || o.id, selected: ids.has(String(o.id)) }));
  } else if (kind === "short_text") {
    const text = typeof raw === "string" ? raw : "";
    rf.lines = text ? [[{ text, color, bold: false, italic: false }]] : [];
  } else if (kind === "fill") {
    const vals = Array.isArray(raw) ? raw.map((v) => String(v)) : [];
    const parts = String(f.pattern || "{}").split("{}");
    const runs = [];
    parts.forEach((p, i) => {
      if (p) runs.push({ text: p, color: null, bold: false, italic: false });
      if (i < parts.length - 1) { const v = i < vals.length ? vals[i] : ""; runs.push({ text: v || "＿＿＿＿", color, bold: !!v, italic: false }); }
    });
    rf.lines = vals.some(Boolean) ? splitLines(runs) : [];
  } else if (kind === "list") {
    rf.numbered = true;
    for (const item of (Array.isArray(raw) ? raw : [])) { const runs = toRuns(String(item), color); if (runs.some((r) => r.text.trim())) rf.lines.push(runs); }
  } else {
    rf.lines = nonEmptyLines(toRuns(String(raw === null || raw === undefined ? "" : raw), color));
  }
  rf.isEmpty = rf.chips.length ? !rf.chips.some((c) => c.selected) : !rf.lines.some((ln) => ln.some((r) => r.text.trim()));
  return rf;
}

function applyOverride(f, o) {
  if (!o) return f;
  return { ...f, label: o.label !== undefined ? o.label : f.label, placeholder: o.placeholder !== undefined ? o.placeholder : f.placeholder };
}

// ── 一篇日記（show 的積木實例）＋題目定義 → 版面用的 doc ──
// defs: {blockId: {title, icon, color, fields:[{id,label,kind,options,pattern,color?}]}}（② 編輯分頁的 S.defs，來自 blocks 讀）
function buildDoc(entry, defs, optionSets) {
  const insts = (entry && entry.instances) || [];
  const visible = insts.filter((i) => !i.hidden);
  const sections = [];
  const palette = [];
  let aiAnywhere = false;
  visible.forEach((inst, idx) => {
    const def = defs[inst.block] || { fields: [] };
    const look = inst.look || {};
    const secColor = isHex(look.color) ? look.color : (isHex(def.color) ? def.color : DEFAULT_SECTION_COLOR);
    const title = look.title !== undefined ? look.title : (def.title || inst.block);
    const icon = look.icon !== undefined ? look.icon : def.icon;
    const fover = look.fields || {};
    const ans = inst.answers || {}, cols = inst.colors || {}, marks = inst.marks || {};
    const sec = { no: idx + 1, label: circled(idx + 1), title, color: secColor, icon: icon || null,
      key: inst.block + "#" + (inst.n || 1), block: inst.block, ai: false, fields: [] };
    for (const f0 of (def.fields || [])) {
      const f = applyOverride(f0, fover[f0.id]);
      const color = isHex(cols[f.id]) ? cols[f.id] : (isHex(f.color) ? f.color : secColor);
      const rf = renderField(f, ans[f.id], color, optionSets);
      if (rf.isEmpty) continue;
      const mk = marks[f.id];
      if (mk && mk.author === "ai") {
        rf.label = rf.label + AI_LABEL; rf.author = "ai"; sec.ai = true; aiAnywhere = true;
        sec.fields.push(rf);
        if (mk.source && String(mk.source).trim()) sec.fields.push(sourceField(String(mk.source).trim()));
      } else sec.fields.push(rf);
      if (palette.indexOf(color) < 0) palette.push(color);
    }
    if (inst.author === "ai" || inst.author === "ai-edited") sec.ai = true;
    if (!sec.fields.length) return;               // 空的一塊不印（照 build_document 的 drop_empty），但編號照可視位置算
    sections.push(sec);
    if (palette.indexOf(secColor) < 0) palette.push(secColor);
  });
  const closingLines = nonEmptyLines(toRuns(entry && entry.closing, "#22252a"));
  const body = sections.flatMap((s) => s.fields.map((f) => runsOrChips(f))).join("\n") + "\n" + runsText(closingLines);
  const wc = [...body].filter((ch) => !/\s/.test(ch)).length;
  const d = parseISO((entry && entry.date) || "");
  return {
    title: ((entry && entry.title) || "").trim(),
    entry_date: d, date_display: d ? (d.year + "．" + pad2(d.month) + "．" + pad2(d.day)) : "",
    weekday: d ? WEEKDAYS_ZH[weekdayIndex(d)] : "", template_name: (entry && entry.template_name) || "日記",
    sections, closing_lines: closingLines, closing_label: (entry && entry.closing_label) || DEFAULT_CLOSING_LABEL,
    word_count: wc, palette, has_closing: closingLines.some((ln) => ln.some((r) => r.text.trim())), ai: aiAnywhere,
  };
}
function runsOrChips(f) { return f.chips.length ? f.chips.filter((c) => c.selected).map((c) => c.label).join("、") : runsText(f.lines); }
function sourceField(text) {
  const rf = { id: "__source", label: "作者原文", kind: "text", color: SOURCE_COLOR, author: "src", chips: [], numbered: false };
  rf.lines = nonEmptyLines(toRuns(text, SOURCE_COLOR)); rf.isEmpty = !rf.lines.length; return rf;
}
function parseISO(v) { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(v || "")); return m ? { year: +m[1], month: +m[2], day: +m[3] } : null; }
function weekdayIndex(d) { return (new Date(Date.UTC(d.year, d.month - 1, d.day)).getUTCDay() + 6) % 7; }
function pad2(n) { return String(n).padStart(2, "0"); }

// ── 把 run 畫成節點（顏色／粗／斜，用 el.style；字一律 textContent）──
function runSpan(r) {
  const s = node("span", { text: r.text });
  if (isHex(r.color)) s.style.color = r.color;
  if (r.bold) s.style.fontWeight = "600";
  if (r.italic) s.style.fontStyle = "italic";
  return s;
}
function lineNodes(line) { return (line.length ? line : [{ text: "" }]).map(runSpan); }

// 勾選題：只畫選到的；沒選到的收在「＋N」後面（交辦 ⑤）
function chipField(f, chipCls) {
  const box = node("div", { cls: "dv-chips" });
  const picked = f.chips.filter((c) => c.selected);
  const rest = f.chips.filter((c) => !c.selected);
  for (const c of picked) box.append(node("span", { cls: chipCls + " on", text: c.label }));
  if (rest.length) {
    const hidden = rest.map((c) => node("span", { cls: chipCls + " off", css: { display: "none" }, text: c.label }));
    for (const h of hidden) box.append(h);
    let open = false;
    const more = node("button", { cls: "dv-more", attrs: { type: "button", "aria-expanded": "false" }, text: "＋" + rest.length });
    more.addEventListener("click", () => {
      open = !open;
      for (const h of hidden) h.style.display = open ? "" : "none";
      more.textContent = open ? "收起" : "＋" + rest.length;
      more.setAttribute("aria-expanded", String(open));
    });
    box.append(more);
  }
  return box;
}

function fieldBody(f, opts) {
  opts = opts || {};
  if (f.chips.length) {
    if (opts.chipsAsText) {   // ledger 左欄：直接寫選到的字（本來就只有選到的）
      const picked = f.chips.filter((c) => c.selected).map((c) => c.label).join("、");
      return node("span", { cls: "dv-idx-a" + (picked ? "" : " none"), text: picked || "—" });
    }
    return chipField(f, opts.chipCls || "dv-chip");
  }
  if (f.numbered) {
    const tag = opts.listTag || "ol";
    const list = node(tag, { cls: "dv-lines" });
    for (const line of f.lines) list.append(node("li", {}, lineNodes(line)));
    return list;
  }
  const b = node("div", { cls: "dv-fbody" });
  for (const line of f.lines) b.append(node("p", {}, lineNodes(line)));
  return b;
}

// 一塊的抬頭（左緣編號＋圖示＋標題＋AI 標記＋顯示原文），各版型共用
function secHead(sec, ctx, extraCls) {
  const bits = [node("span", { cls: "dv-no", text: sec.label })];
  if (sec.icon) bits.push(node("span", { cls: "dv-icon", css: { background: sec.color }, text: sec.icon }));
  bits.push(node("h2", { cls: "dv-sec-title", text: sec.title }));
  if (sec.ai) {
    bits.push(node("span", { cls: "dv-ai", text: "AI 整理" }));
    if (ctx && ctx.app && ctx.day) bits.push(sourceToggle(sec, ctx));
  }
  return node("div", { cls: "dv-sec-head" + (extraCls ? " " + extraCls : "") }, bits);
}
function sourceToggle(sec, ctx) {
  const btn = node("button", { cls: "dv-src-btn", attrs: { type: "button" }, text: "顯示原文" });
  let panel = null, loaded = false;
  btn.addEventListener("click", async () => {
    if (panel && panel.parentNode) { panel.parentNode.removeChild(panel); panel = null; btn.textContent = "顯示原文"; return; }
    btn.textContent = "讀取中…";
    let data = null;
    try { data = await ctx.app.read("show_source", { date: ctx.day, no: sec.key }); } catch (e) { data = null; }
    btn.textContent = "隱藏原文";
    panel = node("div", { cls: "dv-src-panel" });
    if (data && data.segment && data.segment.text) panel.append(node("p", { cls: "dv-src-seg" }, ["這一段的原文：", data.segment.text]));
    const orig = data && data.original && data.original.answers;
    if (orig) {
      const parts = [];
      for (const v of Object.values(orig)) { const arr = Array.isArray(v) ? v : [v]; for (const x of arr) { const t = toPlain(String(x)); if (t) parts.push(t); } }
      if (parts.length) panel.append(node("p", { cls: "dv-src-orig" }, ["AI 整理前作者寫的：", parts.join(" / ")]));
    }
    if (!panel.firstChild) panel.append(node("p", { cls: "dv-src-seg muted", text: "（沒有單獨的原文）" }));
    loaded = true;
    btn.parentNode.parentNode.insertBefore(panel, btn.parentNode.nextSibling);
  });
  return btn;
}
function toPlain(raw) { return toRuns(raw).map((r) => r.text).join("").trim(); }

// ── 版面：套紙色的 CSS 變數到頁面根節點 ─────────────────────────────
function applyTheme(page, themeId) {
  const t = THEMES[themeId] || THEMES[DEFAULT_THEME];
  const map = { "--paper": t.paper, "--paper-edge": t.paper_edge, "--ink": t.ink, "--ink-muted": t.ink_muted,
    "--hairline": t.hairline, "--accent": t.accent, "--rule": t.rule, "--backdrop": t.backdrop,
    "--display": t.display_font, "--body": t.body_font };
  for (const k of Object.keys(map)) page.style.setProperty(k, map[k]);
}

function header(doc, kind) {
  const meta = [node("span", { text: "週" + doc.weekday }), node("span", { text: doc.word_count + " 字" })];
  if (doc.palette.length) {
    const dots = node("span", { cls: "dv-dots" });
    for (const c of doc.palette.slice(0, 6)) dots.append(node("i", { css: isHex(c) ? { background: c } : null }));
    meta.push(dots);
  }
  return node("header", { cls: "dv-head" }, [
    node("div", { cls: "dv-kicker", text: doc.template_name }),
    node("h1", { cls: "dv-date", text: doc.date_display }),
    doc.title ? node("p", { cls: "dv-title", text: doc.title }) : null,
    node("div", { cls: "dv-meta" }, meta),
    node("div", { cls: "dv-rule" }),
  ]);
}

function closingBlock(doc) {
  if (!doc.has_closing) return null;
  const c = node("div", { cls: "dv-closing" }, [node("span", { cls: "dv-flabel", text: doc.closing_label })]);
  for (const line of doc.closing_lines) c.append(node("p", {}, lineNodes(line)));
  return c;
}

function fieldBlock(f, bodyOpts) {
  return node("div", { cls: "dv-field" + (f.author === "src" ? " dv-src-field" : "") }, [
    node("span", { cls: "dv-flabel", text: f.label }),
    fieldBody(f, bodyOpts),
  ]);
}

// letter／manuscript／postcard：每一塊一個 section，欄位一題一塊
function buildStacked(doc, ctx, bodyOpts) {
  const out = [];
  for (const sec of doc.sections) {
    const body = node("div", { cls: "dv-sec-body" });
    for (const f of sec.fields) body.append(fieldBlock(f, bodyOpts));
    out.push(node("section", { cls: "dv-sec", css: { "--sec": sec.color } }, [secHead(sec, ctx), body]));
  }
  const closing = closingBlock(doc);
  if (closing) out.push(closing);
  return out;
}

// ledger：左欄＝勾選題的登記簿，右欄＝文字題
function buildLedger(doc, ctx) {
  const index = node("aside", { cls: "dv-index" });
  let anyTicked = false;
  for (const sec of doc.sections) {
    const ticked = sec.fields.filter((f) => f.chips.length);
    if (!ticked.length) continue;
    anyTicked = true;
    const grp = node("div", { cls: "dv-idx-group", css: { "--sec": sec.color } }, [node("h3", { text: sec.title })]);
    for (const f of ticked) grp.append(node("div", { cls: "dv-idx-row" }, [node("span", { cls: "dv-idx-q", text: f.label }), fieldBody(f, { chipsAsText: true })]));
    index.append(grp);
  }
  if (!anyTicked) index.append(node("h3", { text: "今日" }), node("div", { cls: "dv-idx-group", css: { "--sec": doc.palette[0] || "#888" } }, [
    node("div", { cls: "dv-idx-row" }, [node("span", { cls: "dv-idx-q", text: "篇幅" }), node("span", { cls: "dv-idx-a", text: doc.word_count + " 字" })]),
  ]));
  const bodyCol = node("div", { cls: "dv-body-col" });
  for (const sec of doc.sections) {
    const prose = sec.fields.filter((f) => !f.chips.length);
    if (!prose.length) continue;
    const body = node("div", { cls: "dv-sec-body" });
    for (const f of prose) body.append(fieldBlock(f, { listTag: "ol" }));
    bodyCol.append(node("section", { cls: "dv-sec", css: { "--sec": sec.color } }, [secHead(sec, ctx), body]));
  }
  const closing = closingBlock(doc);
  if (closing) bodyCol.append(closing);
  return [node("div", { cls: "dv-cols" }, [index, bodyCol])];
}

// ── 主進入點：把一天畫成一頁，塞進 host ──────────────────────────────
// opts: { entry, defs, optionSets, layout?, theme?, app?, day? }
export function renderInto(host, opts) {
  if (!host) return;
  clear(host);
  opts = opts || {};
  const entry = opts.entry;
  if (!entry || !(entry.instances && entry.instances.some((i) => !i.hidden)) && !(entry.closing || "").trim()) {
    host.append(node("p", { cls: "dv-empty", text: "寫了字，這裡會出現排好的一頁。" }));
    return;
  }
  const doc = buildDoc(entry, opts.defs || {}, opts.optionSets || {});
  if (!doc.sections.length && !doc.has_closing) {
    host.append(node("p", { cls: "dv-empty", text: "這一天的積木都還沒寫字。" }));
    return;
  }
  let layout = opts.layout || entry.layout || "letter";
  if (!SHIPPED_LAYOUTS.has(layout)) layout = "letter";     // 自己做的版型退回 letter（交辦範圍是 4 個內建版型）
  const theme = opts.theme || entry.theme || DEFAULT_THEME;
  const ctx = { app: opts.app || null, day: opts.day || entry.date || null };

  const page = node("div", { cls: "dv-page dv-" + layout });
  applyTheme(page, theme);
  page.append(header(doc, layout));
  let bodyOpts = {};
  let blocks;
  if (layout === "ledger") blocks = buildLedger(doc, ctx);
  else {
    if (layout === "postcard") bodyOpts = { listTag: "ul", chipCls: "dv-chip" };
    else bodyOpts = { listTag: "ol", chipCls: "dv-chip" };
    blocks = buildStacked(doc, ctx, bodyOpts);
  }
  const bodyWrap = node("div", { cls: "dv-body" }, blocks);
  page.append(bodyWrap);
  host.append(page);
}

// ① 隨手寫分頁要用時，順手把需要的資料讀齊（show 的實例＋每塊的題目定義＋選項組）。
// ② 編輯分頁已經有這些（S.entry／S.defs／S.optionSets），直接呼叫 renderInto 就好。
export async function loadForDay(App, day) {
  const show = await App.read("show", { date: day }).catch(() => ({}));
  const entry = (show && show.entries && show.entries[0]) || null;
  const defs = {};
  const optionSets = {};
  if (entry) {
    // 結語抬頭用組合自己的（CONTRACT 2.3 closing_label）；show 不帶這個欄位，所以照 entry.template 讀一次組合補上，
    // buildDoc 才拿得到真正的 closing_label（不是寫死的「給主的話」）。讀不到就讓 buildDoc 退回預設。
    if (entry.closing_label == null && entry.template) {
      const tpl = await App.read("template", { template: entry.template }).catch(() => null);
      if (tpl && tpl.template && tpl.template.closing_label) entry.closing_label = tpl.template.closing_label;
    }
    const want = [...new Set((entry.instances || []).filter((i) => !i.hidden).map((i) => i.block))];
    await Promise.all(want.map(async (b) => { const d = await App.read("blocks", { block: b }).catch(() => null); if (d && d.block) defs[b] = d.block; }));
    const osets = await App.read("vocab", { kind: "option_sets" }).catch(() => ({}));
    for (const o of ((osets && osets.items) || [])) optionSets[o.id] = o.options || [];
  }
  return { entry, defs, optionSets };
}
