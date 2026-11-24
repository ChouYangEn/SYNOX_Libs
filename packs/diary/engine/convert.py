"""舊日記（schema 1，一天可以好幾篇、答案是扁平 {題目 id: 答案}）→ 新日記（schema 2，一天一篇、積木實例）。

CONTRACT 第 4 節的**確定性**轉換規則，純邏輯、只用標準函式庫、只碰傳進來的 dict：

- `convert_entry`：一篇舊日記 → 一串實例＋整篇欄位（§4.3）。內建題組照凍結對照表 v1.json 的那一筆對回積木；
  對不到的題組整篇降成純文字（一塊看得到的 `kept`，§4.5）；不屬於這個題組的、形狀不對的答案進一塊 `hidden` 的 `kept`。
- `merge_day`：同一天的好幾篇 → 一篇（§4.4）：照舊編號由小到大接起來，什麼都不丟；結語、標題、編號別名照規則。
- `migrate_db`：整本主檔 schema 1 → schema 2（§4.1 的記憶體轉換；**備份由呼叫端（Book）先做**，這裡只轉不寫檔、不碰保管箱）。

轉換是**可逆的**：靠呼叫端先留的整本備份（§4.1 第 2 點）還原。這個檔不做備份、不判斷「要不要轉」，那是 Book 的事。
一個字都不丟：每一題的答案、顏色、AI 標記、結語、標題、原文都搬進新的那一篇（測試逐題核對）。
"""
from __future__ import annotations

from typing import Any

from .templates import TICK_KINDS

KEPT_BLOCK = "kept"
NOTE_BLOCK = "note"


def _rename_tick(value: Any, opt_ren: dict) -> Any:
    """勾選題的答案：把舊的選項 id 換成新的（單選＝字串、複選＝清單）。對不到的原樣留著（後面會判形狀）。"""
    if not opt_ren:
        return value
    if isinstance(value, str):
        return opt_ren.get(value, value)
    if isinstance(value, list):
        return [opt_ren.get(v, v) if isinstance(v, str) else v for v in value]
    return value


def _kept_lines(answers: dict) -> list:
    """一堆 {題目 id: 答案} → 一行一個「題目 id：內容」（清單的每一項各一行）。給降成純文字用（§4.5）。"""
    lines = []
    for fid, val in answers.items():
        if isinstance(val, list):
            for v in val:
                lines.append(f"{fid}：{v}")
        elif isinstance(val, (str, int, float)):
            s = str(val).strip()
            if s:
                lines.append(f"{fid}：{s}")
        elif val is not None:
            lines.append(f"{fid}：{val}")
    return lines


def convert_entry(row: dict, migrate_entry: dict | None, block_sections: dict, *,
                  closing_label: str = "給主的話", degraded_stats: dict | None = None) -> dict:
    """一篇舊日記（Entry.to_row 的形狀）→ 新日記的「一篇」（還沒跟同一天別篇合併）。

    回傳 dict：`id`、`date`、`title`、`template`、`theme`、`layout`、`instances`、`closing`、`closing_label`、
    `closing_mark`、`source_text`、`created_at`、`updated_at`、`from`（原本的編號）。

    `migrate_entry`＝v1.json 裡這個題組的那一筆（內建題組才有）；None＝題組已刪／自己做的沒存 → 整篇降成純文字（§4.5）。
    `block_sections`＝{積木 id: Section}（判斷答案形狀對不對）。"""
    stats = degraded_stats if degraded_stats is not None else {}
    old_id = int(row.get("id") or 0)
    answers = dict(row.get("answers") or {})
    field_colors = dict(row.get("field_colors") or {})
    prov = row.get("provenance") or {}
    marks_all = dict(prov.get("fields") or {})
    source_text = str(prov.get("source_text") or "")
    closing = row.get("closing") or ""
    closing_mark = marks_all.get("closing")

    base = {
        "id": old_id, "date": row.get("entry_date"), "title": row.get("title") or "",
        "theme": row.get("theme") or "letterpress", "layout": row.get("layout") or "letter",
        "closing": closing, "closing_label": closing_label,
        "source_text": source_text, "created_at": row.get("created_at"),
        "updated_at": row.get("updated_at"), "from": old_id,
    }
    if isinstance(closing_mark, dict):
        base["closing_mark"] = closing_mark

    if migrate_entry is None:
        # §4.5：題組已刪 → 一塊看得到的 kept（每個答案一行），template 留舊的
        base["template"] = row.get("template_id")
        lines = _kept_lines(answers)
        base["instances"] = [{
            "block": KEPT_BLOCK, "n": 1, "answers": {"items": lines} if lines else {"items": []},
            "author": "me", "source": None, "from": old_id,
        }]
        stats["degraded_entries"] = stats.get("degraded_entries", 0) + 1
        _stamp_tpl(base)
        return base

    base["template"] = row.get("template_id")
    m_blocks = migrate_entry.get("blocks") or []
    m_fields = migrate_entry.get("fields") or {}        # 舊題目 id -> [第幾塊, 新題目 id]
    m_options = migrate_entry.get("options") or {}      # 舊題目 id -> {舊選項 id: 新選項 id}
    # 每一塊用到的舊題目 id
    at_index: dict = {}
    for old, (idx, new) in m_fields.items():
        at_index.setdefault(idx, []).append((old, new))

    used_old: set = set()
    block_n: dict = {}
    instances = []
    ai_marked = False
    for idx, mb in enumerate(m_blocks):
        block_id = mb["block"]
        look = dict(mb.get("look") or {})
        sec = block_sections.get(block_id)
        field_kind = {f.id: f.kind for f in sec.fields} if sec else {}
        ans: dict = {}
        cols: dict = {}
        marks: dict = {}
        hidden_kept: list = []
        inst_ai = False
        for (old, new) in at_index.get(idx, []):
            used_old.add(old)
            if old not in answers:
                continue
            val = _rename_tick(answers[old], m_options.get(old, {})) if new in field_kind and \
                field_kind.get(new) in TICK_KINDS else answers[old]
            if _shape_ok(field_kind.get(new, "text"), val, sec, new):
                ans[new] = val
                if old in field_colors:
                    cols[new] = field_colors[old]
                mk = marks_all.get(old)
                if isinstance(mk, dict) and mk.get("author") == "ai":
                    marks[new] = mk
                    inst_ai = ai_marked = True
            else:
                hidden_kept.append(f"{old}：{answers[old]}")
                stats["plain_text_fields"] = stats.get("plain_text_fields", 0) + 1
        n = block_n.get(block_id, 0) + 1
        block_n[block_id] = n
        inst = {"block": block_id, "n": n, "answers": ans, "author": "ai" if inst_ai else "me",
                "source": None, "from": old_id}
        if cols:
            inst["colors"] = cols
        if marks:
            inst["marks"] = marks
        if look:
            inst["look"] = look
        instances.append(inst)
        if hidden_kept:
            instances.append({"block": KEPT_BLOCK, "n": block_n.get(KEPT_BLOCK, 0) + 1,
                              "answers": {"items": hidden_kept}, "author": "me", "source": None,
                              "from": old_id, "hidden": True})
            block_n[KEPT_BLOCK] = block_n.get(KEPT_BLOCK, 0) + 1

    # §4.3：不屬於這個題組的答案（舊換題組留下來的）→ 一塊 hidden 的 kept
    leftover = {k: v for k, v in answers.items() if k not in used_old}
    lines = _kept_lines(leftover)
    if lines:
        instances.append({"block": KEPT_BLOCK, "n": block_n.get(KEPT_BLOCK, 0) + 1,
                          "answers": {"items": lines}, "author": "me", "source": None,
                          "from": old_id, "hidden": True})
        stats["plain_text_fields"] = stats.get("plain_text_fields", 0) + len(lines)
    base["instances"] = instances
    _stamp_tpl(base)
    return base


def _stamp_tpl(entry: dict) -> None:
    """每一塊實例記下它來自哪個組合（原本是哪一篇寫的）。給定址用（同一個積木 id 跨組合不會相撞）；畫圖不看它。"""
    tpl = entry.get("template")
    for inst in entry.get("instances") or []:
        inst.setdefault("tpl", tpl)


def _shape_ok(kind: str, val: Any, sec, fid: str) -> bool:
    """答案的形狀配不配題型（§4.3：形狀不對 → 進 hidden 的 kept）。"""
    if kind in ("choice", "scale"):
        if not isinstance(val, str):
            return False
        opts = _opts(sec, fid)
        return val == "" or val in opts
    if kind == "multi_choice":
        if not isinstance(val, list):
            return False
        opts = _opts(sec, fid)
        return all(isinstance(v, str) and (v in opts) for v in val)
    if kind in ("list", "fill"):
        return isinstance(val, list)
    return isinstance(val, (str, int, float))


def _opts(sec, fid) -> set:
    if sec is None:
        return set()
    for f in sec.fields:
        if f.id == fid:
            return {o.id for o in f.options}
    return set()


def merge_day(entries: list) -> dict:
    """同一天的好幾篇（convert_entry 的結果，照舊編號由小到大）→ 一篇（§4.4）。什麼都不丟。"""
    entries = sorted(entries, key=lambda e: int(e.get("id") or 0))
    if len(entries) == 1:
        return entries[0]
    # 編號：最小的；其他記 merged_from
    primary = entries[0]
    ids = [int(e["id"]) for e in entries]
    base_id = min(ids)
    merged_from = [i for i in ids if i != base_id]
    # template/layout/theme：字數最多的那一篇（一樣多用編號小的）
    def weight(e):
        return (_chars(e), -int(e["id"]))
    richest = max(entries, key=weight)
    # 標題：不空、不重複，照順序用「｜」接
    titles = []
    for e in entries:
        t = (e.get("title") or "").strip()
        if t and t not in titles:
            titles.append(t)
    title = "｜".join(titles)[:120]
    # 結語：第一個不空的留在 closing；其他變成 note
    closing = ""
    closing_label = "給主的話"
    closing_mark = None
    extra_notes = []
    for e in entries:
        c = (e.get("closing") or "").strip()
        if not c:
            continue
        if not closing:
            closing = e.get("closing")
            closing_label = e.get("closing_label") or "給主的話"
            closing_mark = e.get("closing_mark")
        else:
            note = {"block": NOTE_BLOCK, "n": 0, "answers": {"text": e.get("closing")},
                    "look": {"title": e.get("closing_label") or "結語",
                             "fields": {"text": {"label": "結語"}}},
                    "author": "me", "source": None, "from": int(e["id"]), "tpl": e.get("template")}
            cm = e.get("closing_mark")
            if isinstance(cm, dict):
                note["marks"] = {"text": cm}
                note["author"] = "ai"
            extra_notes.append((e, note))
    # 實例：照順序各篇接起來；多出來的結語 note 接在它那一篇後面
    instances = []
    note_for = {id(e): note for (e, note) in extra_notes}
    for e in entries:
        instances.extend(e.get("instances") or [])
        if id(e) in note_for:
            instances.append(note_for[id(e)])
    # 重新編 n（每種積木這一篇的第幾個）
    _renumber(instances)
    # 原文：各篇照順序各成一段（內容一樣的不重複）
    texts = []
    for e in entries:
        s = (e.get("source_text") or "").strip()
        if s and s not in texts:
            texts.append(s)
    out = {
        "id": base_id, "date": primary["date"], "title": title,
        "template": richest.get("template"), "theme": richest.get("theme"), "layout": richest.get("layout"),
        "instances": instances, "closing": closing, "closing_label": closing_label,
        "source_text": "\n\n".join(texts), "merged_from": merged_from,
        "created_at": min(e.get("created_at") for e in entries),
        "updated_at": max(e.get("updated_at") for e in entries),
    }
    if isinstance(closing_mark, dict):
        out["closing_mark"] = closing_mark
    return out


def _renumber(instances: list) -> None:
    seen: dict = {}
    for inst in instances:
        b = inst.get("block")
        seen[b] = seen.get(b, 0) + 1
        inst["n"] = seen[b]


def _chars(entry: dict) -> int:
    n = 0
    for inst in entry.get("instances") or []:
        for v in (inst.get("answers") or {}).values():
            if isinstance(v, str):
                n += len([c for c in v if not c.isspace()])
            elif isinstance(v, list):
                n += sum(len([c for c in str(x) if not c.isspace()]) for x in v)
    n += len([c for c in (entry.get("closing") or "") if not c.isspace()])
    return n


def user_template_map(tid: str, raw: dict) -> tuple:
    """使用者自己存的題組（0.1.0 的 sections 格式）→ (對照表 entry, {積木 id: 積木 dict})（§4.2 的「自己存過的題組」那一條）。

    每個段落變成他自己的一塊積木，id＝`<題組 id>-<段落 id>`，題目 id／選項／字樣全部不變（不改名、不抽選項組）。"""
    m_blocks, m_fields = [], {}
    blocks: dict = {}
    for i, s in enumerate((raw or {}).get("sections") or []):
        sid = str(s.get("id") or f"s{i}")
        bid = f"{tid}-{sid}"
        fields = []
        for f in s.get("fields") or []:
            nf = {k: v for k, v in dict(f).items() if not (k == "options" and not v)}   # 丟掉非勾選題的 options:[]
            fields.append(nf)
        blocks[bid] = {"id": bid, "title": s.get("title", sid), "icon": s.get("icon"),
                       "color": s.get("color", "#2f3437"), "step": "events", "reflection": "none",
                       "fields": fields}
        m_blocks.append({"section": sid, "block": bid, "look": {}})
        for f in s.get("fields") or []:
            if isinstance(f, dict) and isinstance(f.get("id"), str):
                m_fields[f["id"]] = [i, f["id"]]
    return {"blocks": m_blocks, "fields": m_fields, "options": {}}, blocks


def migrate_db(entries: list, migrate_map: dict, user_template_maps: dict, block_sections: dict,
               closing_labels: dict | None = None) -> dict:
    """整本的 entries（schema 1 的 rows）→ schema 2（§4.1）。回 {"entries", "entry_alias", "stats"}。

    `migrate_map`＝v1.json（內建題組）；`user_template_maps`＝{題組 id: 自己存過的題組對照}（見 user_template_map）；
    都對不到＝題組已刪 → 降成純文字（§4.5）。備份、要不要轉、寫檔都由呼叫端（Book）處理。"""
    closing_labels = closing_labels or {}
    stats: dict = {"old_entries": len(entries), "degraded_entries": 0, "plain_text_fields": 0, "merged_days": 0}
    by_date: dict = {}
    for row in entries:
        tid = row.get("template_id")
        mentry = user_template_maps.get(tid) or migrate_map.get(tid)    # 自己存過的優先（§4.2）
        conv = convert_entry(row, mentry, block_sections, closing_label=closing_labels.get(tid, "給主的話"),
                             degraded_stats=stats)
        by_date.setdefault(row.get("entry_date"), []).append(conv)
    new_entries = []
    alias: dict = {}
    for day, group in sorted(by_date.items()):
        merged = merge_day(group)
        if len(group) > 1:
            stats["merged_days"] += 1
            for old in merged.get("merged_from", []):
                alias[str(old)] = merged["id"]
        new_entries.append(merged)
    stats["new_entries"] = len(new_entries)
    return {"entries": new_entries, "entry_alias": alias, "stats": stats}
