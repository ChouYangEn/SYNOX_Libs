"""指令表（bridge）：一個人、一次指令 → Book（他自己的資料）＋原本命令列的每個動作，回 (result, 一句人話)。

聊天與（之後的）畫面共用這一份（原 backend/cli.py 的 cmd_*）。"""
from __future__ import annotations

import html
import json
import re
from dataclasses import field
from datetime import date, timedelta

from ..engine import clock
from ..engine import vocab as vocab_mod
from ..engine import blocks as blocks_mod
from ..engine.errors import DiaryError
from ..engine.templates import AUTHORS, DAY_WORDS, EXPORTS, FLOW_TOKENS, MERGES, PAPERS, REFLECTIONS, STRUCTURES, Template, _ID_RE, parse_template
from ..engine.richtext import sanitize
from ..engine.document import Entry, THEMES, build_document
from ..engine.card import render_document_svg
from ..engine.minijinja import TemplateError
from ..engine.taxonomy import STYLES, categories, check_filter_values, filter_templates, image_prompt, suggest
from ..engine.prefs import DEFAULT_PALETTE, PREF_DEFAULTS, PREF_FIELDS, _UNSET, _check_prefs, pref_defaults
from ..engine.book import SHIPPED_LAYOUT_IDS, Book, _Overwrite, _PLAIN_KINDS, _is_blank, _merge, _rich, _shape, _stamp, _summary, _template_json, entry_word_count, orphan_previews, recovery_template, sanitize_answers

class Diary:
    """一個人、一次指令：Book（他自己的資料）＋原本命令列的每個動作。"""

    def __init__(self, book: Book):
        self.book = book

    # ── 共用 ───────────────────────────────────────────────────────
    def day(self, raw) -> date:
        word = str(raw or "").strip().lower()
        if word in DAY_WORDS:
            t = clock.now()
            if t.hour < self.book.prefs()["day_start_hour"]:
                t -= timedelta(days=1)
            return (t - timedelta(days=DAY_WORDS[word])).date()
        try:
            return date.fromisoformat(str(raw or "").strip())
        except ValueError:
            raise DiaryError(f"日期要寫成 YYYY-MM-DD、today 或 yesterday（收到：{raw}）") from None

    def template_or_fail(self, template_id) -> Template:
        t = self.book.get_template(str(template_id or "").strip())
        if t is None:
            raise DiaryError(f"找不到題組：{template_id}（/diary_templates 看全部）")
        return t

    def row_by_id(self, raw) -> dict:
        """編號 → 這一篇的 row（schema 2）。舊編號（併掉的）照 entry_alias 轉到現在的那一篇（§4.4）。"""
        try:
            entry_id = int(str(raw).strip().lstrip("#"))
        except ValueError:
            raise DiaryError(f"編號要是數字（收到：{raw}）") from None
        row = self.book.row_by_id(entry_id)
        if row is None:
            alias = (self.book.db.get("entry_alias") or {}).get(str(entry_id))
            if alias is not None:
                row = self.book.row_by_id(int(alias))
        if row is None:
            raise DiaryError(f"找不到日記 #{entry_id}（/diary_list 看編號）")
        return row

    def find_row(self, *, id=None, date_=None, template=None) -> dict:
        """一篇的 row：給編號＝那一篇；給日期＝那一天（一天一篇；template 只是相容舊寫法，不再分篇）。"""
        if id:
            return self.row_by_id(id)
        if not date_:
            raise DiaryError("要給編號，或日期")
        row = self.book.day_row(self.day(date_))
        if row is None:
            if template:
                raise DiaryError(f"{date_} 還沒有用「{template}」寫的日記")
            raise DiaryError(f"{date_} 還沒有日記")
        return row

    # ── 題組 ──────────────────────────────────────────────────────
    def templates(self, *, tid="", brief=True, structure="", reflection="", flow="", tag=""):
        if tid:
            t = self.template_or_fail(tid)
            data = _template_json(t, brief)
            lines = [f"{t.name}（{t.id}）：{data['fields']} 題"]
            if not brief:
                for s in t.sections:
                    for f in s.fields:
                        extra = "／".join(o.label for o in f.options) if f.options else (f.pattern or "")
                        lines.append(f"• {f.label}（{f.id}，{f.kind}）" + (f"：{extra}" if extra else ""))
            return {"template": data}, "\n".join(lines)
        problem = check_filter_values(structure=structure, reflection=reflection, flow=flow)
        if problem:
            raise DiaryError(problem)
        chosen = filter_templates(self.book.all_templates(), structure=structure, reflection=reflection, flow=flow,
                                  tag=tag)
        items = [_template_json(t, brief) for t in chosen]
        text = "\n".join(
            f"{t['group']}｜{t['name']}（{t['id']}）約 {t['minutes'] or '?'} 分鐘｜{STRUCTURES[t['structure']]}・"
            f"{REFLECTIONS[t['reflection']]}・{'→'.join(FLOW_TOKENS[f] for f in t['flow'])}：{t['when'] or t['description']}"
            for t in items)
        filters = {k: v for k, v in (("structure", structure), ("reflection", reflection), ("flow", flow),
                                     ("tag", tag)) if v}
        return {"templates": items, "count": len(items), **({"filters": filters} if filters else {})}, \
            text or "沒有符合的題組。"

    def suggest(self, text: str, limit: int = 5):
        if not str(text or "").strip():
            raise DiaryError("要給一段話：把想記的那段話放進來")
        prefs = self.book.prefs()
        rules = self.book.content.json("suggest.json", {})
        if not isinstance(rules, dict) or not isinstance(rules.get("signals"), dict):
            rules = {"signals": {}, "length": {"short": 40, "long": 300}, "faith_penalty": 4}
        result = suggest(text, self.book.all_templates(), rules=rules, faith=prefs["suggest_faith"],
                         default_id=prefs["template_id"] or "", limit=max(1, min(20, int(limit or 5))))
        lines = [f"{i + 1}. {s['name']}（{s['id']}）{s['score']} 分：" + "；".join(s["why"])
                 for i, s in enumerate(result["suggestions"])]
        if result["signals"]:
            lines.append("看到的線索：" + "、".join(f"{s['label']}（{'、'.join(s['words'])}）" for s in result["signals"]))
        return result, "\n".join(lines)

    def categories(self):
        cats = categories(self.book.all_templates())
        text = "\n".join(f"{name}：" + "、".join(f"{c['label']}（{len(c['templates'])}）" for c in cats[name] if c["templates"])
                         for name in ("structure", "reflection", "flow", "groups", "tags"))
        return cats, text

    def tpl_restore(self, tid: str):
        tid = str(tid or "").strip()
        if not tid.replace("-", "").replace("_", "").isalnum():
            raise DiaryError("題組 id 只能是英數字、- 和 _")
        if not self.book.restore_template(tid):
            raise DiaryError(f"{tid} 不是內建題組，沒有可以放回的版本")
        t = self.book.get_template(tid)
        return {"template": _template_json(t, True) if t else {"id": tid}}, f"放回了內建的「{t.name if t else tid}」（{tid}）"

    def tpl_save(self, raw_json: str):
        try:
            raw = json.loads(raw_json)
        except ValueError as e:
            raise DiaryError(f"題組要是一個 JSON 物件（{e}）") from None
        if not isinstance(raw, dict):
            raise DiaryError("題組要是一個 JSON 物件")
        tid = str(raw.get("id") or "")
        if not _ID_RE.match(tid):
            raise DiaryError("題組 id 只能使用英數字、- 與 _。")
        try:
            t = parse_template(raw)
        except ValueError as e:
            raise DiaryError(f"題組不合：{e}") from None
        existed = self.book.get_template(tid) is not None
        self.book.save_template(t)
        return {"template": _template_json(t, True), "created": not existed}, \
            f"{'改好了' if existed else '新增了'}題組「{t.name}」（{t.id}，{sum(len(s.fields) for s in t.sections)} 題）"

    def tpl_rm(self, tid: str, force: bool = False):
        tid = str(tid or "").strip()
        if self.book.get_template(tid) is None:
            raise DiaryError(f"找不到題組：{tid}")
        in_use = self.book.entries_using_template(tid)
        if in_use and not force:
            raise DiaryError(f"有 {in_use} 篇日記還在用這個題組。內容不會不見，但刪掉之後那些日記只會看到純文字。"
                             f"確定要刪就加 force=yes 再一次。")
        self.book.delete_template(tid)
        shipped = tid in self.book.content.templates()
        return {"deleted": tid, "entries_using": in_use}, \
            f"刪掉了題組 {tid}" + ("（內建的：/diary_tpl_restore 拿得回來）" if shipped else "")

    # ── 版型 ──────────────────────────────────────────────────────
    def layouts(self):
        items = self.book.all_layouts()
        keys = ("id", "name", "description", "tags", "default_theme", "card_paper")
        items = [{k: x[k] for k in keys} for x in items]
        return {"layouts": items}, "\n".join(f"{x['name']}（{x['id']}）：{x['description']}" for x in items)

    def themes(self):
        items = [{"id": t.id, "name": t.name, "tags": list(t.tags), "swatch": [t.paper, t.ink, t.accent, t.backdrop]}
                 for t in THEMES.values()]
        return {"themes": items}, "\n".join(f"{t['name']}（{t['id']}）：{'、'.join(t['tags'])}" for t in items)

    def layout_rm(self, lid: str):
        lid = str(lid or "").strip()
        if not self.book.delete_layout(lid):
            raise DiaryError(f"找不到版型：{lid}")
        return {"deleted": lid}, f"刪掉了版型 {lid}" + \
            ("（內建的：/diary_layout_restore 拿得回來）" if lid in SHIPPED_LAYOUT_IDS else "")

    def layout_restore(self, lid: str):
        lid = str(lid or "").strip()
        if not self.book.restore_layout(lid):
            raise DiaryError(f"{lid} 不是內建版型，沒有可以還原的版本。")
        return {"restored": lid}, f"放回了內建版型 {lid}"

    # ── 詞彙表（第 2.4 節：心情、標籤、步驟、反思層級、選項組、墨水色、圖示、人名） ──
    def vocab(self, kind: str = ""):
        v = self.book.vocab()
        kind = str(kind or "").strip()
        if kind:
            if kind not in vocab_mod.VOCAB_KINDS:
                raise DiaryError(f"詞彙類別只能是：{'、'.join(vocab_mod.VOCAB_KINDS)}")
            items = v.get(kind, [])
            return {"kind": kind, "items": items}, _vocab_text(kind, items)
        counts = vocab_mod.summary(v)
        text = "詞彙表：" + "、".join(f"{k}（{counts[k]}）" for k in vocab_mod.VOCAB_KINDS)
        return {"summary": counts, "vocab": v}, text

    def vocab_add(self, kind: str, value: str, alias: str = ""):
        kind = str(kind or "").strip()
        res = self.book.add_vocab(kind, value, str(alias or ""))     # 不合會丟 DiaryError
        name = _entry_name(kind, res["entry"])
        return res, f"詞彙表加好了：{kind}「{name}」"

    def vocab_rm(self, kind: str, value: str):
        kind = str(kind or "").strip()
        plan = self.book.remove_vocab(kind, str(value or ""))        # 不合會丟 DiaryError
        verb = "藏起來了（內建的，/diary_vocab_add 可以加回來）" if plan["action"] == "hide" else "拿掉了"
        return plan, f"詞彙表的 {kind}「{str(value).strip()}」{verb}"

    # ── 積木庫（第 2.1、7.3 節：blocks 讀、block_save、block_delete、block_restore） ──
    def _block_detail(self, bid: str, raw: dict) -> dict:
        meta = blocks_mod.block_meta(raw, self.book.vocab())
        fields = []
        for f in raw.get("fields") or []:
            opts = f.get("options")
            if isinstance(opts, dict) and "set" in opts:
                extra = f"（選項組 {opts['set']}）"
            elif isinstance(opts, list):
                extra = "／".join(str(o.get("label", "")) for o in opts)
            else:
                extra = f.get("pattern") or ""
            fields.append({"id": f.get("id"), "label": f.get("label"), "kind": f.get("kind", "text"),
                           "options": opts, "pattern": f.get("pattern")})
            meta.setdefault("_lines", []).append(
                f"• {f.get('label')}（{f.get('id')}，{f.get('kind', 'text')}）" + (f"：{extra}" if extra else ""))
        lines = meta.pop("_lines", [])
        return {"block": {**meta, "fields": fields}, "_text": f"{meta['title']}（{bid}）：{len(fields)} 題\n" + "\n".join(lines)}

    def blocks(self, *, block="", step="", tag="", q="", own=""):
        block = str(block or "").strip()
        if block:
            raw = self.book.get_block_raw(block)
            if raw is None:
                raise DiaryError(f"找不到積木：{block}（/diary_blocks 看有哪些）")
            d = self._block_detail(block, raw)
            return {"block": d["block"]}, d["_text"]
        metas = self.book.block_metas()
        steps = {s.strip() for s in str(step or "").replace("，", ",").split(",") if s.strip()}
        tags = {s.strip() for s in str(tag or "").replace("，", ",").split(",") if s.strip()}
        needle = str(q or "").strip()
        only_own = str(own or "").strip().lower() in ("1", "yes", "y", "true", "是", "要")
        out = []
        for m in metas:
            if steps and m["step"] not in steps:
                continue
            if tags and not (set(m.get("tags") or []) & tags):
                continue
            if needle and needle not in m["id"] and needle not in m["title"]:
                continue
            if only_own and m["origin"] != "custom":
                continue
            out.append(m)
        text = "\n".join(f"{m['title']}（{m['id']}，{m['step']}）{m['fields']} 題"
                         + ("　自己做的" if m["origin"] == "custom" else "") for m in out)
        filters = {k: v for k, v in (("step", step), ("tag", tag), ("q", q), ("own", own)) if v}
        return {"blocks": out, "count": len(out), **({"filters": filters} if filters else {})}, \
            text or "沒有符合的積木。"

    def block_save(self, json_raw="", frm="", bid="", title=""):
        frm = str(frm or "").strip()
        new_id = str(bid or "").strip()
        new_title = str(title or "").strip()
        if frm:
            src = self.book.get_block_raw(frm)
            if src is None:
                raise DiaryError(f"找不到要複製的積木：{frm}（/diary_blocks 看有哪些）")
            raw = json.loads(json.dumps(src, ensure_ascii=False))     # 深拷貝
            if not new_id:
                raise DiaryError("複製一塊積木要給新的 id（id=…）")
            raw["id"] = new_id
            if new_title:
                raw["title"] = new_title
        else:
            try:
                raw = json.loads(json_raw)
            except ValueError as e:
                raise DiaryError(f"積木要是一個 JSON 物件（{e}）") from None
            if not isinstance(raw, dict):
                raise DiaryError("積木要是一個 JSON 物件")
            if new_id:
                raw["id"] = new_id
            if new_title:
                raw["title"] = new_title
        meta, existed = self.book.save_block(raw)
        return {"block": meta, "created": not existed}, \
            f"{'改好了' if existed else '新增了'}積木「{meta['title']}」（{meta['id']}，{len(raw.get('fields') or [])} 題）"

    def block_delete(self, block, force=False):
        bid = str(block or "").strip()
        if self.book.get_block_raw(bid) is None:
            raise DiaryError(f"找不到積木：{bid}（/diary_blocks 看有哪些）")
        usage = self.book.block_usage(bid)
        total = usage["entries"] + usage["composes"]
        if total and not force:
            raise DiaryError(f"還有 {usage['entries']} 篇日記、{usage['composes']} 個組合在用這塊積木。"
                             f"內容不會不見，但用到它的地方只會畫成純文字。確定要刪就加 force=yes 再一次。")
        plan = self.book.delete_block(bid)
        return {"deleted": bid, "action": plan["action"], "usage": usage}, \
            f"刪掉了積木 {bid}" + ("（內建的：/diary_block_restore 拿得回來）" if plan["builtin"] else "")

    def block_restore(self, block):
        bid = str(block or "").strip()
        if not self.book.restore_block(bid):
            raise DiaryError(f"{bid} 不是內建積木，沒有可以放回的版本")
        raw = self.book.get_block_raw(bid)
        name = raw.get("title") if isinstance(raw, dict) else bid
        return {"restored": bid}, f"放回了內建積木「{name}」（{bid}）"

    # ── 寫入（原 cmd_entry_put） ────────────────────────────────────
    def put(self, *, date_, template, payload_raw, merge="fill", fmt="plain", overwrite="", author="user",
            title=None):
        book = self.book
        day = self.day(date_)
        t = self.template_or_fail(template)
        ai = author == "ai"
        if merge not in MERGES:
            raise DiaryError(f"merge 只能是 {'、'.join(MERGES)}")
        if author not in AUTHORS:
            raise DiaryError("author 只能是 user 或 ai")
        if ai and merge == "append":
            raise DiaryError("AI 整理的版本不能接在作者的字後面（merge=append）：會混成一段。用 fill（只填空的）或點名要換的題目")
        payload = self._payload(payload_raw, t)
        plain_field = payload.pop("_plain_field", None)
        if plain_field and ai:
            raise DiaryError("AI 整理的版本要給 JSON（answers＋作者原文 source_text），不收純文字：純文字一律當作者自己的話")
        if title:
            payload["title"] = title
        fields = t.field_map()
        ow = _Overwrite(overwrite or "", set(fields))
        source_text = str(payload.get("source_text") or "").strip()
        sources = {str(k): str(v).strip() for k, v in (payload.get("sources") or {}).items() if str(v).strip()}
        if ai and not (source_text or sources):
            raise DiaryError("AI 整理的版本一定要附作者原文：JSON 裡的 source_text（整篇）或 sources（每一題）。"
                             "AI 整理的版本永遠跟原文一起存。")
        existing = book.get_entry_for(day, t.id)
        stored = dict(existing.answers) if existing else {}
        provenance = dict(existing.provenance) if existing and isinstance(existing.provenance, dict) else {}
        marks = dict(provenance.get("fields") or {})
        stamp = _stamp()
        changed: dict = {}
        filled, kept, protected, overwritten, ignored = [], [], [], [], []

        def decide(field_id, old) -> str:
            if _is_blank(old) or field_id in ow:
                return "replace"
            if field_id == plain_field and fields[field_id].kind == "list":
                return "append"
            if merge == "fill":
                return "keep"
            if ai:
                return "protect"
            return "append" if merge == "append" else "replace"

        def mark(field_id):
            if ai:
                marks[field_id] = {"author": "ai", "at": stamp, **({"source": sources[field_id]} if field_id in sources else {})}
            else:
                marks.pop(field_id, None)

        for field_id, value in payload.get("answers", {}).items():
            f = fields.get(str(field_id))
            if f is None:
                ignored.append({"field": str(field_id), "why": "這個題組沒有這一題"})
                continue
            shaped, why = _shape(f, value, fmt)
            if shaped is None:
                if why != "空的":
                    ignored.append({"field": f.id, "why": why})
                continue
            if why:
                ignored.append({"field": f.id, "why": why})
            verdict = decide(f.id, stored.get(f.id))
            if verdict == "keep":
                kept.append(f.id)
                continue
            if verdict == "protect":
                protected.append(f.id)
                continue
            if verdict == "replace" and not _is_blank(stored.get(f.id)):
                overwritten.append(f.id)
            changed[f.id] = _merge(f, stored.get(f.id), shaped, verdict)
            filled.append(f.id)
            mark(f.id)

        closing_in = str(payload.get("closing") or "")
        closing = None
        if closing_in.strip():
            new = _rich(closing_in) if fmt == "plain" else closing_in
            old = existing.closing if existing else ""
            verdict = decide("closing", old)
            if verdict == "keep":
                kept.append("closing")
            elif verdict == "protect":
                protected.append("closing")
            else:
                if verdict == "replace" and not _is_blank(old):
                    overwritten.append("closing")
                closing = sanitize(f"{old}<br><br>{new}" if verdict == "append" else new)
                filled.append("closing")
                mark("closing")
        title_in = str(payload.get("title") or "").strip()[:120]
        theme = str(payload.get("theme") or "") or None
        layout = str(payload.get("layout") or "") or None

        new_provenance = None
        if ai and filled:
            kept_text = str(provenance.get("source_text") or "").strip()
            if source_text and source_text not in kept_text:
                kept_text = f"{kept_text}\n\n{source_text}".strip()
            new_provenance = {**provenance, "fields": marks, **({"source_text": kept_text} if kept_text else {})}
        elif marks != (provenance.get("fields") or {}):
            new_provenance = {**provenance, "fields": marks}

        book.snapshot_if_stale("cli")
        # 一天一篇：寫進那一天那唯一的一篇（put/put_ai/overwrite 的合併結果透過扁平 view 寫回積木實例）。
        is_new_day = existing is None
        prefs = book.prefs()
        use = prefs["use_as_default"]
        default_theme = (prefs["theme"] if use and prefs["theme"] in THEMES else None) or t.default_theme
        default_layout = (prefs["layout"] if use and prefs["layout"] and book.layout_exists(prefs["layout"])
                          else None) or t.default_layout
        title_arg = title_in if (title_in and (is_new_day or merge != "fill" or not existing.title)) else None
        row, created = book.write_entry_for(
            day, t.id,
            answers=sanitize_answers(t, {**stored, **changed}) if (changed or is_new_day) else None,
            closing=closing,
            title=title_arg,
            theme=(theme if theme in THEMES else (default_theme if is_new_day else None)),
            layout=(layout or (default_layout if is_new_day else None)),
            provenance=new_provenance)
        entry = book.get_entry_for(day, t.id)

        result = {"entry": book.row_summary(row, t.name), "created": created, "author": author, "filled": filled,
                  "kept": kept, "protected": protected, "overwritten": overwritten, "ignored": ignored}
        if plain_field:
            result["plain_text_field"] = plain_field
        verb = "新增" if created else "更新"
        text = f"{verb}了 {entry.entry_date} 的「{t.name}」（#{entry.id}）：填了 {len(filled)} 題"
        if plain_field and plain_field in filled:
            text = f"{verb}了 {entry.entry_date} 的「{t.name}」（#{entry.id}）：記進「{fields[plain_field].label}」"
            if isinstance(changed.get(plain_field), list):
                text += f"（現在 {len(changed[plain_field])} 則）"
        elif plain_field and plain_field in kept:
            text = (f"沒有寫進去：{entry.entry_date} 的「{t.name}」的「{fields[plain_field].label}」已經有寫了"
                    f"（要換掉用 /diary_overwrite 點名 {plain_field}）")
            kept = []
        if ai and filled:
            text += "（標為 AI 整理、附作者原文）"
        if overwritten:
            text += f"，其中 {len(overwritten)} 題換掉了原本的答案"
        if kept:
            text += f"，{len(kept)} 題原本就有寫、沒有動"
        if protected:
            text += f"，{len(protected)} 題是作者自己寫的、沒有動（要換要點名 overwrite）"
        if ignored:
            text += f"，{len(ignored)} 題略過"
        return result, text

    def _payload(self, raw, template: Template) -> dict:
        raw = str(raw or "")
        if not raw.strip():
            raise DiaryError("內容是空的：直接給要記的話（寫進第一題），或一個 JSON 物件，例如 {\"answers\": {\"fact\": \"今天…\"}}")
        if not raw.lstrip().startswith("{"):
            target = next((f for f in template.field_map().values() if f.kind in _PLAIN_KINDS), None)
            if target is None:
                raise DiaryError(f"「{template.name}」沒有可以直接打字的題目：要給 JSON，例如 {{\"answers\": {{\"題目 id\": 答案}}}}")
            return {"answers": {target.id: raw.strip()}, "_plain_field": target.id}
        try:
            payload = json.loads(raw)
        except ValueError as e:
            raise DiaryError(f"內容不是 JSON：{e}") from None
        if not isinstance(payload, dict):
            raise DiaryError("內容要是一個 JSON 物件（{...}）")
        if not isinstance(payload.get("answers", {}), dict):
            raise DiaryError("answers 要是一個物件：{\"題目 id\": 答案}")
        sources = payload.get("sources", {})
        if sources and not isinstance(sources, dict):
            raise DiaryError("sources 要是一個物件：{\"題目 id\": \"這一題的原文\"}")
        return payload

    # ── 讀出（一天一篇；畫圖吃實例清單）──────────────────────────────
    def _day_json(self, row: dict) -> dict:
        doc = self.book.render_day(row)
        summary = self.book.row_summary(row)
        summary["template_name"] = doc.template_name       # 題組已刪時會是「…（題組已刪除）」
        return {**summary, "text": doc.to_plain_text(), "closing": row.get("closing", ""),
                "instances": row.get("instances") or [], "source_text": row.get("source_text", ""),
                "hidden_answers": _hidden_previews(row)}

    def show(self, *, id=None, date_=None, template=None):
        if id:
            row = self.row_by_id(id)
            rows, day = [row], row["entry_date"]
        else:
            d = self.day(date_ or "today")
            day = d.isoformat()
            row = self.book.day_row(d)
            rows = [row] if row else []
        items = [self._day_json(r) for r in rows]
        texts = []
        for i in items:
            extra = ""
            if i["hidden_answers"]:
                extra = f"\n（另外還留著 {len(i['hidden_answers'])} 題不屬於這個題組的內容，換回原本的題組就看得到）"
            texts.append(f"#{i['id']}　{i['template_name']}\n{i['text']}{extra}")
        return {"date": day, "entries": items, "count": len(items)}, "\n\n".join(texts) or f"{day} 還沒有日記。"

    def list_(self, limit: int = 30):
        limit = max(1, min(int(limit or 30), 500))
        items = []
        for row in self.book.list_days(limit=limit):
            s = self.book.row_summary(row)
            s["is_empty"] = self.book.row_word_count(row) == 0 and not (row.get("title") or "").strip()
            items.append(s)
        text = "\n".join(f"{i['date']}　{i['template_name']}　{i['chars']} 字（#{i['id']}）" + ("　空白" if i["is_empty"] else "")
                         for i in items)
        return {"entries": items}, text or "還沒有任何日記。"

    # ── 改、刪、歷史、垃圾桶 ─────────────────────────────────────
    def set_title(self, entry_id, title: str):
        row = self.row_by_id(entry_id)
        title = str(title or "").strip()[:120]
        row["title"] = title
        row["updated_at"] = _stamp()
        self.book.touch_db()
        return {"entry": self.book.row_summary(row)}, \
            (f"#{row['id']} 的標題改成「{title}」" if title else f"#{row['id']} 的標題清掉了")

    def switch(self, entry_id, template_id):
        """換組合（CONTRACT 7.2）：照新組合排、缺的補空的；原本的每一塊都留著（排在後面）。答案一個都不動。"""
        row = self.row_by_id(entry_id)
        t = self.template_or_fail(template_id)
        self.book.switch_entry(row["id"], t.id)
        row = self.book.row_by_id(row["id"])
        previews = _hidden_previews(row)
        text = f"#{row['id']} 換成「{t.name}」"
        if previews:
            text += f"；原本有 {len(previews)} 題這個題組沒有，內容還留著（換回原本的題組就會出現）"
        return {"entry": self.book.row_summary(row, t.name), "hidden_answers": previews}, text

    def rm(self, entry_id):
        row = self.row_by_id(entry_id)
        t = self.book.get_template(row.get("template_id"))
        name = t.name if t else row.get("template_id")
        self.book.delete_entry(row["id"])
        return {"deleted": row["id"]}, \
            f"🗑 刪掉了 {row['entry_date']}「{name}」（#{row['id']}）。在垃圾桶裡：/diary_undelete {row['id']} 救得回來。"

    def tidy(self):
        gone = []
        for row in list(self.book.list_days(limit=100_000)):
            if self.book.row_word_count(row) == 0 and not (row.get("title") or "").strip():
                self.book.delete_entry(row["id"])
                gone.append(row["id"])
        text = f"清掉了 {len(gone)} 筆完全空白的日記（在垃圾桶裡，救得回來）。" if gone else "沒有完全空白的日記。"
        return {"deleted": gone}, text

    def history(self, entry_id):
        row = self.row_by_id(entry_id)
        revs = self.book.list_revisions(row["id"])
        reasons = {"edit": "改之前", "delete": "刪之前", "restore": "還原之前", "import": "匯入之前"}
        text = "\n".join(f"版本 {r['id']}　{r['created_at'].replace('T', ' ')}　{reasons.get(r['reason'], r['reason'])}　"
                         f"{r['char_count']} 字" for r in revs)
        return {"entry_id": row["id"], "revisions": revs}, \
            (f"#{row['id']} 的歷史版本（/diary_restore 版本號 放回去）：\n" + text) if revs else f"#{row['id']} 還沒有歷史版本。"

    def restore(self, revision_id):
        try:
            rid = int(str(revision_id).strip())
        except ValueError:
            raise DiaryError("版本號要是數字（/diary_history 看）") from None
        row = self.book.restore_revision(rid)
        if row is None:
            raise DiaryError(f"找不到這個版本 #{rid}")
        return {"entry": self.book.row_summary(row)}, \
            f"#{row['id']} 放回了版本 {rid}（換掉的那一份也留了一個版本，按錯了也回得來）"

    def trash(self):
        items = self.book.list_trash()
        text = "\n".join(f"#{i['entry_id']}　{i['entry_date']}　{i['title'] or i['template_id']}　{i['char_count']} 字　"
                         f"刪於 {i['created_at'].replace('T', ' ')}" for i in items)
        return {"trash": items}, ("垃圾桶（/diary_undelete 編號 救回來）：\n" + text) if items else "垃圾桶是空的。"

    def undelete(self, entry_id):
        try:
            eid = int(str(entry_id).strip().lstrip("#"))
        except ValueError:
            raise DiaryError("編號要是數字（/diary_trash 看）") from None
        row = self.book.undelete_entry(eid)
        if row is None:
            raise DiaryError("垃圾桶裡沒有這一篇。")
        return {"entry": self.book.row_summary(row)}, f"救回來了：{row['entry_date']}（#{row['id']}）"

    def purge(self, entry_id):
        try:
            eid = int(str(entry_id).strip().lstrip("#"))
        except ValueError:
            raise DiaryError("編號要是數字（/diary_trash 看）") from None
        if not self.book.purge_trash(eid):
            raise DiaryError("垃圾桶裡沒有這一篇（還沒刪的日記不能永久刪除）。")
        return {"purged": eid}, f"#{eid} 永久刪除了（連歷史版本一起），救不回來。"

    # ── 備份 ──────────────────────────────────────────────────────
    def backups(self):
        st = self.book.stats()
        items = [{k: b[k] for k in ("name", "created_at", "automatic", "size_bytes", "entries") if k in b}
                 for b in self.book.backups()]
        lines = [f"日記 {st['entries']} 篇、歷史版本 {st['revisions']} 份、垃圾桶 {st['trash']} 篇、備份 {len(items)} 份"]
        lines += [f"{b['name']}　{b['created_at'].replace('T', ' ')}　{'自動' if b['automatic'] else '手動'}　{b.get('entries', '?')} 篇"
                  for b in items]
        return {"status": st, "backups": items}, "\n".join(lines)

    def backup(self):
        info = self.book.snapshot("manual", manual=True)
        if info is None:
            raise DiaryError("還沒有任何日記，沒有東西可以備份。")
        return {"backup": info}, f"備份好了：{info['name']}（手動的備份不會被自動清掉）"

    def backup_restore(self, name):
        info = self.book.restore_backup(str(name or "").strip())
        return {"restored": info["name"]}, f"整本日記還原成 {info['name']}（還原前的樣子也備份了一份）"

    def backup_rm(self, name):
        info = self.book.delete_backup(str(name or "").strip())
        return {"deleted": info["name"]}, f"刪掉了備份 {info['name']}"

    # ── 設定、起始組合 ───────────────────────────────────────────
    def describe_settings(self) -> list:
        prefs = self.book.prefs()
        blank = dict(pref_defaults(), palette=[dict(p) for p in DEFAULT_PALETTE])
        return [{"key": k, "value": prefs[k], "default": blank[k], "what": what, "how": how}
                for k, (what, how) in PREF_FIELDS.items()]

    @staticmethod
    def setting_row(row: dict) -> str:
        return f"{row['key']} = {json.dumps(row['value'], ensure_ascii=False)}　（{row['what']}；{row['how']}）"

    def settings(self, key=""):
        rows = self.describe_settings()
        if key:
            row = next((r for r in rows if r["key"] == key), None)
            if row is None:
                raise DiaryError(f"沒有這個設定：{key}（有：{'、'.join(PREF_FIELDS)}）")
            return row, self.setting_row(row)
        return {"settings": rows}, "\n".join(self.setting_row(r) for r in rows)

    def settings_set(self, key: str, value: str):
        key, value = str(key or "").strip(), str(value if value is not None else "")
        checks = {
            "template_id": (lambda v: self.book.get_template(v) is not None, "沒有這個題組（/diary_templates 看全部）"),
            "layout": (self.book.layout_exists, "沒有這個版型（/diary_layouts 看全部）"),
            "theme": (lambda v: v in THEMES, f"紙張顏色只有 {'、'.join(THEMES)}"),
            "card_paper": (lambda v: v in PAPERS, f"紙只有 {'、'.join(PAPERS)}"),
        }
        if key not in PREF_FIELDS:
            raise DiaryError(f"沒有這個設定：{key}（有：{'、'.join(PREF_FIELDS)}）")
        if key in checks and value not in ("", "default", "null", "none"):
            ok, why = checks[key]
            if not ok(value):
                raise DiaryError(f"{key} 的值不對：{why}（收到：{value}）")
        if value == "default":
            new = [dict(p) for p in DEFAULT_PALETTE] if key == "palette" else PREF_DEFAULTS[key]
        else:
            try:
                new = json.loads(value)
            except ValueError:
                new = value
            if key in ("template_id", "layout", "theme", "card_paper") and new in _UNSET:
                new = None
            if key in ("template_id", "layout", "theme", "card_paper", "image_style", "preset") and \
                    isinstance(new, (int, float)) and not isinstance(new, bool):
                new = value                  # 例如題組 id 是數字樣子：當成字
            if key == "card_width" and isinstance(new, int) and not 480 <= new <= 2400:
                raise DiaryError("card_width 要在 480 到 2400 之間")
        try:
            data = {**self.book.prefs(), key: new}
            _check_prefs(data)
        except ValueError as e:
            raise DiaryError(f"{key} 的值不對：{e}（{PREF_FIELDS[key][1]}）") from None
        if key == "palette" and not new:
            raise DiaryError("palette 不能是空的")
        prefs = self.book.save_prefs(data)
        row = next(r for r in self.describe_settings() if r["key"] == key)
        return {**row, "saved": True, "settings": prefs}, "改好了：" + self.setting_row(row)

    def setup_status(self):
        prefs = self.book.prefs()
        st = self.book.stats()
        tids = [t.id for t in self.book.all_templates()]
        more = self.book.available_templates()
        table = self.book.preset_table()
        result = {"preset": prefs["preset"], "presets": {k: v.get("label", k) for k, v in table.items()},
                  "templates": len(tids), "template_ids": tids, "entries": st["entries"], "preferences": prefs,
                  "available": [{"id": t.id, "name": t.name, "group": t.group or "其他", "when": t.when} for t in more]}
        text = (f"日記存在 SYNOX 保管箱（加密、只有你的）\n起始組合：{prefs['preset'] or '（沒跑過 /diary_setup_init）'}\n"
                f"題組：{len(tids)} 個；日記：{st['entries']} 篇")
        if more:
            text += "\n還沒拿出來的內建題組（/diary_tpl_restore <id>）：" + "、".join(f"{t.name}（{t.id}）" for t in more)
        return result, text

    def setup_init(self, preset: str):
        table = self.book.preset_table()
        if preset not in table:
            raise DiaryError(f"沒有這個起始組合：{preset}（有：{'、'.join(table) or '沒有'}）")
        before = sorted(t.id for t in self.book.all_templates())
        # 原 init_preset：只裝「還沒處理過」的內建題組（只加不刪；已經處理過、刻意沒裝的要 /diary_tpl_restore）
        added = self.book.install_seeds(keep=self.book._preset_templates(preset))
        prefs = self.book.prefs()
        changes = {"preset": preset}
        for key, value in (table[preset].get("settings") or {}).items():
            if key in PREF_FIELDS and prefs.get(key) == PREF_DEFAULTS.get(key):
                changes[key] = value
        prefs = self.book.save_prefs({**prefs, **changes})
        result = {"preset": preset, "label": table[preset].get("label", preset),
                  "templates_added": sorted(set(added) - set(before)),
                  "templates_now": sorted(t.id for t in self.book.all_templates()), "already_had": before,
                  "settings": {k: prefs[k] for k in changes}}
        text = (f"用「{result['label']}」設好了：裝了 {len(result['templates_added'])} 個題組"
                f"（原本就有 {len(before)} 個，一個都沒動），現在共 {len(result['templates_now'])} 個；"
                f"設定：{json.dumps(result['settings'], ensure_ascii=False)}")
        return result, text

    # ── 輸出 ──────────────────────────────────────────────────────
    def export(self, *, id=None, date_=None, template=None, fmt="both", layout=None, theme=None, width=None,
               paper=None, gift_cover=False, gift_message=""):
        """→ (result, text, files)；files＝[(檔名, 內容)]（原 cmd_export；寫檔與傳送由呼叫的人做）。"""
        if fmt not in EXPORTS:
            raise DiaryError(f"format 只能是 {'、'.join(EXPORTS)}")
        row = self.find_row(id=id, date_=date_, template=template)
        prefs = self.book.prefs()
        if theme and theme not in THEMES:
            raise DiaryError(f"沒有這種紙張顏色：{theme}（{'／'.join(THEMES)}）")
        if layout and not self.book.layout_exists(layout):
            raise DiaryError(f"沒有這個版型：{layout}（/diary_layouts 看全部）")
        if paper and paper not in PAPERS:
            raise DiaryError(f"紙只有 {'、'.join(PAPERS)}")
        doc = self.book.render_day(row, layout=layout, theme=theme)
        tname = doc.template_name
        stem = re.sub(r"[^0-9A-Za-z._-]+", "-", f"{row['entry_date']}-{row.get('template_id')}-{row['id']}")
        result = {"entry": self.book.row_summary(row, tname), "layout": doc.layout, "theme": doc.theme}
        files = []
        if fmt in ("both", "html"):
            try:
                page = self.book.render_html(doc, gift_cover=gift_cover, gift_message=gift_message)
            except TemplateError as e:
                raise DiaryError(f"版型 {doc.layout} 有錯：{e}") from None
            files.append((f"{stem}.html", page))
            result["html"] = f"{stem}.html"
        if fmt in ("both", "card"):
            chosen = self.book.get_layout(doc.layout)
            paper = paper or prefs["card_paper"] or (chosen["card_paper"] if chosen else "ruled")
            try:
                w = int(width) if width not in (None, "") else int(prefs["card_width"] or 1080)
            except ValueError:
                raise DiaryError("寬度要是整數（480–2400）") from None
            w = max(480, min(2400, w))
            svg = render_document_svg(doc, width=w, paper=paper)
            m = re.search(r'height="(\d+)', svg)
            files.append((f"{stem}.svg", svg))
            result.update(svg=f"{stem}.svg", width=w, height=int(m.group(1)) if m else 0, paper=paper)
        names = "、".join(n for n, _ in files)
        return result, f"輸出了 {row['entry_date']} 的「{tname}」：{names}", files

    def image_prompt(self, *, id=None, date_=None, template=None, style=None):
        row = self.find_row(id=id, date_=date_, template=template)
        style = style or self.book.prefs()["image_style"]
        result = image_prompt(self.book.render_day(row), style)
        text = (f"🎨 {STYLES.get(style, STYLES['watercolor'])[0]}\n中文：{result['prompt_zh']}\n\nEnglish: {result['prompt_en']}\n\n"
                f"不要：{result['negative_prompt']}")
        return result, text


def _hidden_previews(row: dict) -> list:
    """這一篇裡「收起來不印」的實例（換組合時被藏的）每一題的預覽：{field_id, preview}（給 show 的提醒、switch 的回覆）。"""
    out = []
    for inst in row.get("instances") or []:
        if not inst.get("hidden"):
            continue
        for fid, val in (inst.get("answers") or {}).items():
            if isinstance(val, list):
                text = " / ".join(t for t in (sanitize(str(v)) for v in val) if t.strip())
            else:
                text = sanitize(str(val))
            text = re.sub(r"<[^>]+>", "", text).strip()
            if text:
                out.append({"field_id": f"{inst.get('block')}-{inst.get('n', 1)}-{fid}",
                            "preview": text[:80] + ("…" if len(text) > 80 else "")})
    return out


# ── 詞彙表：把一筆／一類整理成一句人話 ────────────────────────────────
def _entry_name(kind: str, entry) -> str:
    if kind == "pens":
        return f"{entry['name']}（{entry['hex']}）"
    if kind == "people":
        extra = "；聽錯寫法：" + "、".join(entry["aliases"]) if entry.get("aliases") else ""
        return entry["name"] + extra
    if kind == "option_sets":
        return f"{entry['id']}（{entry['label']}）：" + "、".join(o["label"] for o in entry["options"])
    return str(entry)


def _vocab_text(kind: str, items: list) -> str:
    if not items:
        return f"{kind}：（還沒有）"
    if kind == "steps":
        return "\n".join(f"{s['id']}（{s['label']}）→ {s['block'] or '（未指定積木）'}"
                         + ("；＋" + "、".join(s["words"]) if s.get("words") else "") for s in items)
    if kind == "reflection":
        return "\n".join(f"{r['id']}（{r['label']}）" for r in items)
    if kind == "option_sets":
        return "\n".join(f"{s['id']}（{s['label']}）：" + "、".join(o["label"] for o in s["options"]) for s in items)
    if kind == "pens":
        return "、".join(f"{p['name']}（{p['hex']}）" for p in items)
    if kind == "people":
        return "、".join(p["name"] + ("／" + "、".join(p["aliases"]) if p.get("aliases") else "") for p in items)
    return "、".join(str(x) for x in items)
