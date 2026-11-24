"""積木（Block）、組合（Compose／组合）、實例（Instance）的資料模型：載入、檢查、展開成畫圖用的舊形狀。

只用標準函式庫，不認識 SYNOX（跟 engine 的其他檔一樣）。這是 0.2.0 的資料模型層（CONTRACT 第 2、3、4 節）：

- **積木**：一段（標題＋幾題），可以放進任何組合（CONTRACT 2.1）。內建的在 `content/blocks/<id>.json`。
- **組合**：一份「用哪幾塊、照什麼順序」的清單＋整篇設定（CONTRACT 2.2）。內建的在 `content/templates/<id>.json`（新格式）。
- **實例**：某一天日記裡的某一塊（積木 id＋第幾個＋答案），CONTRACT 2.3。

為什麼有「展開」：4 個版型與卡片（engine/document.py、card.py）只認得舊的 `Template`（有 `sections` 的題組）。
所以組合＋積木要**展開回舊的題組形狀**才畫得出來；內建的 41 個組合展開出來跟 0.1.0 的題組**逐位元組一樣**
（靠凍結的對照表 `content/migrate/v1.json` 還原原本的段落 id、題目 id、選項 id——見 `expand_to_template_dict`）。
題目的選項引用詞彙表 `{"set": id}` 時，用 2B 的 `engine/vocab.py` 的 `resolve_options` 解開。

分工：這個檔是純邏輯（模型、檢查、展開、實例↔舊 Entry 的轉接）；存檔在 engine/book.py，轉換在 engine/convert.py，指令在 bridge/。
"""
from __future__ import annotations

from typing import Any

from datetime import datetime

from .templates import (FLOW_TOKENS, KINDS, REFLECTIONS, STRUCTURES, TICK_KINDS, Option, Section, TField,
                        Template, _ID_RE, parse_template)
from .document import Entry, RenderedDoc, build_document
from . import vocab as vocab_mod

# 題目覆寫（組合那一列的 `fields`）只收這五個鍵（CONTRACT 2.2；刻意不含 color——同一塊的答案形狀永遠一樣）
FIELD_OVERRIDE_KEYS = ("label", "hint", "ai_hint", "placeholder", "min_rows")
MAX_FIELDS = 12                      # 一塊最多 12 題（CONTRACT 2.1）
DEFAULT_BLOCK_COLOR = "#2f3437"
#: 組合從積木 dict 直接搬過去的整篇設定鍵（展開回舊題組時原樣帶上）
COMPOSE_META_KEYS = ("name", "description", "group", "order", "when", "minutes", "moods", "tags",
                     "default_theme", "default_layout", "closing_label", "closing_hint",
                     "closing_placeholder", "default_hidden", "structure", "reflection", "flow")


# ══════════════════════════════════════════════════════════════════════════
# 積木（Block）：載入、檢查
# ══════════════════════════════════════════════════════════════════════════

def _field_options(raw: dict, vocab_eff: dict, where: str) -> tuple[list, Any]:
    """題目的 options → (解析好的 [Option], 原始 spec)。spec 可能是 inline 清單或 {"set": id}。"""
    spec = raw.get("options")
    if spec is None or (isinstance(spec, list) and not spec):
        return [], None                                    # 沒有選項（含空清單，例如 template_dump 給非勾選題補的 []）
    opts = vocab_mod.resolve_options(spec, vocab_eff)       # 對不到的 set 會丟 ValueError（人話）
    return opts, spec


def load_block(raw: Any, vocab_eff: dict) -> Template:
    """一個積木檔（JSON dict）→ 一塊「只有一個段落」的 `Template`（方便直接餵給畫圖的程式）。

    不合就丟 ValueError（一句人話）。`vocab_eff` 是合併後的詞彙表（給 `{"set": id}` 解選項、檢查 step/reflection）。
    回傳的 Template 只有一個 `Section`（id＝積木 id），`structure` 借用來記 step、`reflection` 記 reflection——
    但真正要用積木的中介資料時走 `block_meta()`，不要靠 Template 的欄位猜。"""
    meta = block_meta(raw, vocab_eff)
    sec = _block_section(raw, vocab_eff)
    return Template(id=meta["id"], name=meta["title"], reflection=meta["reflection"], sections=[sec])


def block_meta(raw: Any, vocab_eff: dict) -> dict:
    """驗證並正規化一塊積木的中介資料（不含題目）：id、title、icon、color、step、reflection、minutes、moods、tags。"""
    if not isinstance(raw, dict):
        raise ValueError("積木要是一個 JSON 物件")
    bid = str(raw.get("id") or "")
    if not _ID_RE.match(bid):
        raise ValueError(f"積木 id「{bid}」只能用英數字、- 與 _（1–64 字）")
    title = raw.get("title")
    if not isinstance(title, str) or not title:
        raise ValueError(f"積木「{bid}」要有 title")
    step = str(raw.get("step") or "events")
    if step not in FLOW_TOKENS:
        raise ValueError(f"積木「{bid}」的 step「{step}」不在 17 個步驟裡")
    refl = str(raw.get("reflection") or "none")
    if refl not in REFLECTIONS:
        raise ValueError(f"積木「{bid}」的 reflection「{refl}」不是 4 個層級之一")
    icon = raw.get("icon")
    if icon is not None and not isinstance(icon, str):
        raise ValueError(f"積木「{bid}」的 icon 要是文字或 null")
    color = raw.get("color", DEFAULT_BLOCK_COLOR)
    if not isinstance(color, str):
        raise ValueError(f"積木「{bid}」的 color 要是文字")
    minutes = raw.get("minutes", 0)
    if isinstance(minutes, bool) or not isinstance(minutes, int):
        raise ValueError(f"積木「{bid}」的 minutes 要是整數")
    moods = raw.get("moods", [])
    tags = raw.get("tags", [])
    if not (isinstance(moods, list) and all(isinstance(x, str) for x in moods)):
        raise ValueError(f"積木「{bid}」的 moods 要是文字清單")
    if not (isinstance(tags, list) and all(isinstance(x, str) for x in tags)):
        raise ValueError(f"積木「{bid}」的 tags 要是文字清單")
    return {"id": bid, "title": title, "icon": icon, "color": color, "step": step,
            "reflection": refl, "minutes": minutes, "moods": list(moods), "tags": list(tags)}


def _block_section(raw: dict, vocab_eff: dict) -> Section:
    """積木的題目 → 一個 Section（id＝積木 id）。檢查題型、選項、題目 id 不重複、最多 12 題。"""
    bid = str(raw.get("id") or "")
    meta = raw
    sec = Section(id=bid, title=str(raw.get("title")), color=str(raw.get("color", DEFAULT_BLOCK_COLOR)),
                  icon=raw.get("icon"))
    rfields = raw.get("fields", [])
    if not isinstance(rfields, list):
        raise ValueError(f"積木「{bid}」的 fields 要是清單")
    if len(rfields) > MAX_FIELDS:
        raise ValueError(f"積木「{bid}」最多 {MAX_FIELDS} 題（收到 {len(rfields)} 題）")
    seen: set = set()
    for rf in rfields:
        if not isinstance(rf, dict) or not isinstance(rf.get("id"), str) or not isinstance(rf.get("label"), str):
            raise ValueError(f"積木「{bid}」的每一題要有 id 和 label")
        fid = rf["id"]
        if not _ID_RE.match(fid):
            raise ValueError(f"積木「{bid}」的題目 id「{fid}」只能用英數字、- 與 _")
        if fid in seen:
            raise ValueError(f"積木「{bid}」裡的題目 id 重複：{fid}")
        seen.add(fid)
        kind = rf.get("kind", "text")
        if kind not in KINDS:
            raise ValueError(f"積木「{bid}」題目 {fid} 的 kind 只能是 {'、'.join(KINDS)}（收到：{kind}）")
        opts, _spec = _field_options(rf, vocab_eff, f"積木「{bid}」題目 {fid}")
        if kind in TICK_KINDS and not opts:
            raise ValueError(f"積木「{bid}」題目 {fid}（{kind}）要有 options")
        sec.fields.append(TField(
            id=fid, label=rf["label"], kind=kind, options=opts,
            pattern=_opt_str(rf, "pattern"), placeholder=_opt_str(rf, "placeholder"),
            min_rows=_opt_int(rf, "min_rows", 2), color=_opt_str(rf, "color"),
            hint=_opt_str(rf, "hint"), ai_hint=_opt_str(rf, "ai_hint")))
    return sec


def _opt_str(raw: dict, key: str):
    v = raw.get(key)
    if v is None:
        return None
    if not isinstance(v, str):
        raise ValueError(f"{key} 要是文字或 null")
    return v


def _opt_int(raw: dict, key: str, default: int) -> int:
    v = raw.get(key, default)
    if isinstance(v, bool) or not isinstance(v, int):
        raise ValueError(f"{key} 要是整數")
    return v


def load_blocks(raws: dict, vocab_eff: dict) -> dict:
    """{id: 積木 dict} → {id: Section}（只拿畫圖要的段落；中介資料用 block_meta 另外取）。壞掉的積木丟 ValueError。"""
    out = {}
    for bid, raw in raws.items():
        block_meta(raw, vocab_eff)                  # 驗證中介資料
        out[bid] = _block_section({**raw, "id": raw.get("id") or bid}, vocab_eff)
    return out


# ══════════════════════════════════════════════════════════════════════════
# 組合（Compose）→ 舊的 Template（有 sections）：展開，給畫圖用
# ══════════════════════════════════════════════════════════════════════════

def _apply_overrides(sec: Section, ref: dict) -> Section:
    """把組合那一列的覆寫（title、icon、color、fields 的五個鍵）套到段落上，回一個新的 Section。"""
    title = ref.get("title", sec.title)
    color = ref.get("color", sec.color)
    icon = ref.get("icon", sec.icon)
    fover = ref.get("fields") or {}
    fields = []
    for f in sec.fields:
        o = fover.get(f.id) or {}
        fields.append(TField(
            id=f.id, label=o.get("label", f.label), kind=f.kind, options=list(f.options),
            pattern=f.pattern, color=f.color,
            placeholder=o.get("placeholder", f.placeholder),
            min_rows=int(o["min_rows"]) if "min_rows" in o else f.min_rows,
            hint=o.get("hint", f.hint), ai_hint=o.get("ai_hint", f.ai_hint)))
    return Section(id=sec.id, title=title, color=color, icon=icon, fields=fields)


def _section_to_raw(sec: Section) -> dict:
    """Section → 舊題組檔裡那個段落的原始 dict（只放有值的鍵，照 0.1.0 的寫法，好跟原檔逐鍵比對）。"""
    out: dict = {"id": sec.id, "title": sec.title}
    if sec.color and sec.color != DEFAULT_BLOCK_COLOR:
        out["color"] = sec.color
    elif sec.color == DEFAULT_BLOCK_COLOR:
        out["color"] = sec.color
    if sec.icon is not None:
        out["icon"] = sec.icon
    fields = []
    for f in sec.fields:
        rf: dict = {"id": f.id, "label": f.label}
        if f.kind != "text":
            rf["kind"] = f.kind
        if f.options:
            rf["options"] = [{"id": o.id, "label": o.label} for o in f.options]
        if f.pattern is not None:
            rf["pattern"] = f.pattern
        if f.placeholder is not None:
            rf["placeholder"] = f.placeholder
        if f.min_rows != 2:
            rf["min_rows"] = f.min_rows
        if f.color is not None:
            rf["color"] = f.color
        if f.hint is not None:
            rf["hint"] = f.hint
        if f.ai_hint is not None:
            rf["ai_hint"] = f.ai_hint
        fields.append(rf)
    out["fields"] = fields
    return out


def _restore_original_ids(raw_sec: dict, section_id: str, renames: dict, opt_renames: dict) -> dict:
    """內建組合展開回原本的段落：換回原本的段落 id、題目 id、選項 id（對照表 v1.json 的反向）。

    renames＝{新題目 id: 舊題目 id}（這一塊這一列的）；opt_renames＝{舊題目 id: {新選項 id: 舊選項 id}}。"""
    raw_sec = dict(raw_sec)
    raw_sec["id"] = section_id
    fields = []
    for rf in raw_sec["fields"]:
        rf = dict(rf)
        new_id = rf["id"]
        old_id = renames.get(new_id, new_id)
        rf["id"] = old_id
        rev = opt_renames.get(old_id)
        if rev and rf.get("options"):
            rf["options"] = [{"id": rev.get(o["id"], o["id"]), "label": o["label"]} for o in rf["options"]]
        fields.append(rf)
    raw_sec["fields"] = fields
    return raw_sec


def expand_to_template_dict(compose: dict, blocks: dict, vocab_eff: dict, migrate: dict | None = None) -> dict:
    """組合（新格式 dict）→ 舊題組檔的原始 dict（有 `sections`）。

    `blocks`＝{積木 id: Section}（load_blocks 的結果）。`migrate`＝這個組合在 `content/migrate/v1.json` 裡的那一筆
    （內建的 41 個有；自己做的組合是 None）。有 migrate＝還原原本的段落 id／題目 id／選項 id（逐位元組還原 0.1.0 的題組）。

    自己做的組合（migrate=None）：段落 id 用「積木 id」（同一塊出現多次就加 `-2`、`-3`…），題目 id 用積木的 id。"""
    cid = str(compose.get("id") or "")
    out: dict = {"id": cid}
    for k in COMPOSE_META_KEYS:
        if k in compose:
            out[k] = compose[k]
    refs = compose.get("blocks") or []
    if not isinstance(refs, list):
        raise ValueError(f"組合「{cid}」的 blocks 要是清單")
    m_blocks = (migrate or {}).get("blocks") or []
    m_fields = (migrate or {}).get("fields") or {}        # 舊題目 id -> [第幾塊, 新題目 id]
    m_options = (migrate or {}).get("options") or {}      # 舊題目 id -> {舊選項 id: 新選項 id}
    sections = []
    used_ids: dict = {}
    index = 0
    for ref in refs:
        if not isinstance(ref, dict) or not isinstance(ref.get("use"), str):
            raise ValueError(f"組合「{cid}」的每一列要有 use（積木 id）")
        base = blocks.get(ref["use"])
        if base is None:
            raise ValueError(f"組合「{cid}」用到找不到的積木「{ref['use']}」")
        repeat = int(ref.get("repeat", 1) or 1)
        if repeat < 1 or repeat > 9:
            raise ValueError(f"組合「{cid}」的 repeat 要在 1–9")
        for _ in range(repeat):
            sec = _apply_overrides(base, ref)
            raw_sec = _section_to_raw(sec)
            if migrate is not None:
                minfo = m_blocks[index]
                section_id = minfo["section"]
                renames = {new: old for old, (i, new) in m_fields.items() if i == index}
                opt_rev = {old: {new: oldopt for oldopt, new in mapping.items()}
                           for old, mapping in m_options.items() if any(fo == old for fo in _fields_at(m_fields, index))}
                raw_sec = _restore_original_ids(raw_sec, section_id, renames, opt_rev)
            else:
                sid = ref["use"]
                n = used_ids.get(sid, 0) + 1
                used_ids[sid] = n
                raw_sec["id"] = sid if n == 1 else f"{sid}-{n}"
            sections.append(raw_sec)
            index += 1
    out["sections"] = sections
    return out


def _fields_at(m_fields: dict, index: int) -> set:
    """對照表裡，第 index 塊用到的所有舊題目 id（給選項反向對照挑出該塊的題目）。"""
    return {old for old, (i, _new) in m_fields.items() if i == index}


# ══════════════════════════════════════════════════════════════════════════
# 實例（Instance）→ 畫圖：build_document_from_instances（CONTRACT 2.3、4.3；「render 吃實例清單」）
# ══════════════════════════════════════════════════════════════════════════
#
# 4 個版型與卡片只認得舊的 Entry（扁平 answers）＋Template（sections）。所以一篇由實例組成的日記要畫出來，
# 就地組一份「只給這一篇用的」Template＋Entry：每一塊實例 → 一個段落，題目用**唯一的鍵**（block＋第幾個＋題目 id），
# 這樣同一種積木放好幾個也不會互相蓋到答案。答案、顏色、AI 標記、原文、結語都照實例搬。
# 題目 id 不會出現在輸出裡，所以這樣畫出來跟 0.1.0 的扁平畫法**逐位元組一樣**（tests 驗證）。

def _inst_key(index: int, fid: str) -> str:
    return f"b{index}\u0000{fid}"            # 絕不跟真的題目 id 相撞（含 NUL），只在這份暫時的 Entry 裡用


def _section_for_instance(block_sec: Section, look: dict, index: int) -> Section:
    """一塊實例 → 一個段落：套 look 覆寫（title/icon/color/fields 的字），題目 id 換成唯一鍵。"""
    look = look or {}
    fover = look.get("fields") or {}
    fields = []
    for f in block_sec.fields:
        o = fover.get(f.id) or {}
        fields.append(TField(
            id=_inst_key(index, f.id), label=o.get("label", f.label), kind=f.kind, options=list(f.options),
            pattern=f.pattern, color=f.color,
            placeholder=o.get("placeholder", f.placeholder),
            min_rows=int(o["min_rows"]) if "min_rows" in o else f.min_rows,
            hint=o.get("hint", f.hint), ai_hint=o.get("ai_hint", f.ai_hint)))
    return Section(id=f"b{index}", title=look.get("title", block_sec.title),
                   color=look.get("color", block_sec.color),
                   icon=look.get("icon", block_sec.icon), fields=fields)


def entry_to_document(entry: dict, block_sections: dict, *, template_name: str,
                      closing_label: str = "給主的話") -> RenderedDoc:
    """一篇實例日記（CONTRACT 2.3 的 dict）＋{積木 id: Section} → RenderedDoc（經 build_document，所以輸出與 0.1.0 一樣）。

    `entry` 的鍵照 CONTRACT 2.3：`date`、`title`、`instances`、`closing`、`closing_label`、`closing_mark`、
    `source_text`、`theme`、`layout`、`id`。`hidden` 的實例不畫。缺的積木畫成 `kept`（交給呼叫端先補）。"""
    sections: list = []
    answers: dict = {}
    field_colors: dict = {}
    marks: dict = {}
    visible = 0
    for inst in entry.get("instances") or []:
        if inst.get("hidden"):
            continue
        block_sec = block_sections.get(inst.get("block"))
        if block_sec is None:
            continue                       # 積木被刪了：呼叫端應先換成 kept；這裡保守略過
        sec = _section_for_instance(block_sec, inst.get("look"), visible)
        sections.append(sec)
        ians = inst.get("answers") or {}
        icols = inst.get("colors") or {}
        imarks = inst.get("marks") or {}
        for f in block_sec.fields:
            key = _inst_key(visible, f.id)
            if f.id in ians:
                answers[key] = ians[f.id]
            if f.id in icols:
                field_colors[key] = icols[f.id]
            if f.id in imarks:
                marks[key] = imarks[f.id]
        visible += 1
    closing_mark = entry.get("closing_mark")
    if isinstance(closing_mark, dict):
        marks["closing"] = closing_mark
    tmpl = Template(id=str(entry.get("template") or ""), name=template_name, sections=sections,
                    closing_label=entry.get("closing_label") or closing_label)
    now = datetime(2000, 1, 1)
    row = {"id": int(entry.get("id") or 0), "entry_date": entry["date"],
           "template_id": tmpl.id, "title": entry.get("title") or "",
           "theme": entry.get("theme") or "letterpress", "layout": entry.get("layout") or "letter",
           "answers": answers, "closing": entry.get("closing") or "", "field_colors": field_colors,
           "provenance": {"fields": marks, "source_text": entry.get("source_text") or ""},
           "created_at": now.isoformat(), "updated_at": now.isoformat()}
    e = Entry.from_row(row)
    return build_document(e, tmpl)
