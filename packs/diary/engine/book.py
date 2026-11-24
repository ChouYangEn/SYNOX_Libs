"""一個人的日記本（原 storage.py、backup.py、template_registry.py、layout_registry.py、seed_manager.py）：
存檔、歷史、垃圾桶、備份、undo、匯出匯入，加上把答案整理成輸出用的形狀的純函式。只用標準函式庫，不認識 SYNOX。"""
from __future__ import annotations

import hashlib
import html
import json
import re
from datetime import date, datetime, timedelta

from . import clock
from .errors import DiaryError
from .templates import PAPERS, Section, TField, TICK_KINDS, Template, _ID_RE, parse_template, template_dump
from .richtext import sanitize, to_plain
from .document import Entry, RenderedDoc, THEMES, get_theme
from .minijinja import doc_context, render_layout, theme_context
from .prefs import DEFAULT_PALETTE, PREF_DEFAULTS, _check_prefs, clean_prefs, pref_defaults
from . import vocab as vocab_mod
from . import blocks as blocks_mod

SCHEMA = 1
# ══════════════════════════════════════════════════════════════════════════
# 一個人的日記本（原 storage.py、backup.py、template_registry.py、layout_registry.py、seed_manager.py）
# ══════════════════════════════════════════════════════════════════════════

MAX_EDIT_REVISIONS = 40
SNAPSHOT_INTERVAL_SECONDS = 180
KEEP_AUTOMATIC = 20
ROLLING_INTERVAL = timedelta(hours=6)
MAX_LIST_ROWS = 40
MAX_TEXT_CHARS = 20_000
EXPORT_FORMAT = "synox.diary.export"
EXPORT_VERSION = 1
#: 「匯出全部」的檔裡一定是 list 的鍵（至少要有一個；只放題組的短檔也算）
EXPORT_LISTS = ("entries", "templates", "layouts")
#: 內建的版型 id、找不到時的後備（原在 content 載入器旁邊；檔案讀取移到 pack.py，這些純常數留在引擎）
SHIPPED_LAYOUT_IDS = ("letter", "ledger", "manuscript", "postcard")
FALLBACK_LAYOUT = "letter"


def fingerprint(text: str) -> str:
    """sha256（換行先統一成 LF；原 seed_manager.fingerprint）。"""
    return hashlib.sha256(text.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def is_export(document) -> bool:
    """匯入認得的檔：這一版匯出的（format＝EXPORT_FORMAT），或原本的每日日記程式匯出的舊檔——它的 format 是另一個
    「….export」名字，用結構認：format 以 .export 結尾、version 是 1、entries／templates／layouts 至少有一個是 list。"""
    if not isinstance(document, dict):
        return False
    fmt = document.get("format")
    if fmt == EXPORT_FORMAT:
        return True
    return (isinstance(fmt, str) and fmt.endswith(".export") and document.get("version") == EXPORT_VERSION
            and any(isinstance(document.get(key), list) for key in EXPORT_LISTS))


_SAFE_BACKUP = re.compile(r"^[A-Za-z0-9._-]+$")


def empty_db() -> dict:
    return {"schema": SCHEMA, "entries": [], "revisions": [], "next_entry": 1, "next_revision": 1}


def empty_setup() -> dict:
    return {"schema": SCHEMA, "preferences": {}, "templates": {}, "layouts": {}, "hidden_templates": [],
            "hidden_layouts": [], "seeded": [], "backups": [], "vocab": {}, "blocks": {}, "hidden_blocks": []}


def _plain_length(answers: dict, closing: str) -> int:
    parts = [to_plain(closing)]
    for value in answers.values():
        if isinstance(value, str):
            parts.append(to_plain(value))
        elif isinstance(value, list):
            parts.extend(to_plain(str(v)) for v in value)
    return len([c for c in "".join(parts) if not c.isspace()])


def _stamp() -> str:
    return clock.now().isoformat(timespec="seconds")


class Book:
    """一個人的日記本：保管箱裡的主檔＋設定。所有讀寫都經過它（不會碰到別人的 store）。"""

    def __init__(self, store, content: Content, *, seed: bool = True):
        self.store = store
        self.content = content
        db = store.load(None)
        self.db = db if isinstance(db, dict) else empty_db()
        for k, v in empty_db().items():
            self.db.setdefault(k, v)
        setup = store.load(None, key="setup")
        self.setup = setup if isinstance(setup, dict) else empty_setup()
        for k, v in empty_setup().items():
            self.setup.setdefault(k, v)
        self._db_dirty = self._setup_dirty = False
        self._builtin_vocab = None
        if seed:
            self.install_seeds()

    # ── 存檔 ────────────────────────────────────────────────────────
    def touch_db(self):
        self._db_dirty = True

    def touch_setup(self):
        self._setup_dirty = True

    def commit(self):
        if self._db_dirty:
            self.store.save(self.db)
        if self._setup_dirty:
            self.store.save(self.setup, key="setup")
        self._db_dirty = self._setup_dirty = False

    # ── 設定 ────────────────────────────────────────────────────────
    def prefs(self) -> dict:
        try:
            prefs = _check_prefs(self.setup.get("preferences") or {})
        except ValueError:
            prefs = pref_defaults()
        if not prefs["palette"]:
            prefs["palette"] = [dict(p) for p in DEFAULT_PALETTE]
        return prefs

    def save_prefs(self, data: dict) -> dict:
        prefs = clean_prefs(data)
        self.setup["preferences"] = prefs
        self.touch_setup()
        return prefs

    # ── 詞彙表（內建在 content/vocab.json，自己加的、藏的在 setup['vocab']；第 2.4 節） ──
    def builtin_vocab(self) -> dict:
        """內建詞彙表（讀一次就快取，壞了就回空的一份，不讓整個工具掛掉）。"""
        if self._builtin_vocab is None:
            try:
                self._builtin_vocab = vocab_mod.load_vocab(self.content.json("vocab.json", {}))
            except ValueError:
                self._builtin_vocab = vocab_mod.blank()
        return self._builtin_vocab

    def vocab(self) -> dict:
        """內建＋自己加的（扣掉藏的）＝最終的詞彙表。"""
        return vocab_mod.merge(self.builtin_vocab(), self.setup.get("vocab") or {})

    def _in_use_sets(self) -> set:
        """還有哪些 option_set 被題組／積木用 `{"set": id}` 引用（刪的時候要擋）。"""
        return vocab_mod.referenced_set_ids(self.all_templates())

    def check_set(self, set_id: str) -> str | None:
        """`{"set": id}` 對不對得到詞彙表（給組合／積木存檔檢查用）。對得到回 None。"""
        return vocab_mod.check_set(set_id, self.vocab())

    def add_vocab(self, kind: str, value: str, alias: str = "") -> dict:
        """加一個詞（存進 setup['vocab']['added']）。回 {"kind", "entry"}；不合丟 DiaryError。"""
        try:
            entry = vocab_mod.prepare_add(kind, value, alias, self.vocab())
        except ValueError as e:
            raise DiaryError(str(e)) from None
        store = self.setup.setdefault("vocab", {})
        added = store.setdefault("added", {}).setdefault(kind, [])
        hidden = store.setdefault("hidden", {}).setdefault(kind, [])
        key = vocab_mod._key_of(kind, entry)
        # 如果這個詞原本被藏起來（內建的），加回來就是把它從 hidden 拿掉
        hidden_keys = [str(h).lower() if kind == "pens" else str(h) for h in hidden]
        if key in hidden_keys:
            store["hidden"][kind] = [h for h, hk in zip(hidden, hidden_keys) if hk != key]
        elif key not in {vocab_mod._key_of(kind, it) for it in added}:
            added.append(entry)
        self.touch_setup()
        return {"kind": kind, "entry": entry}

    def remove_vocab(self, kind: str, value: str) -> dict:
        """拿掉一個詞：內建的→藏起來，自己加的→刪掉。回 plan_remove 的結果；不行丟 DiaryError。"""
        try:
            plan = vocab_mod.plan_remove(kind, value, self.builtin_vocab(), self.setup.get("vocab") or {},
                                         self._in_use_sets())
        except ValueError as e:
            raise DiaryError(str(e)) from None
        store = self.setup.setdefault("vocab", {})
        if plan["action"] == "hide":
            hidden = store.setdefault("hidden", {}).setdefault(kind, [])
            if plan["key"] not in [str(h).lower() if kind == "pens" else str(h) for h in hidden]:
                hidden.append(plan["key"])
        else:
            added = store.setdefault("added", {}).get(kind, [])
            store["added"][kind] = [it for it in added if vocab_mod._key_of(kind, it) != plan["key"]]
        self.touch_setup()
        return plan

    # ── 積木庫（內建在 content/blocks/，自己做的、藏的在 setup['blocks']／['hidden_blocks']；第 2.1 節） ──
    def all_blocks_raw(self) -> dict:
        """{積木 id: 原始 dict}：內建（扣掉藏的）＋自己做的（同 id 蓋過內建）。"""
        hidden = set(self.setup.get("hidden_blocks") or [])
        out = {bid: raw for bid, raw in self.content.blocks_raw().items() if bid not in hidden}
        for bid, raw in (self.setup.get("blocks") or {}).items():
            out[bid] = raw
        return out

    def get_block_raw(self, block_id):
        return self.all_blocks_raw().get(str(block_id or "").strip())

    def block_sections(self) -> dict:
        """{積木 id: Section}（內建＋自己做的；畫圖、展開組合用）。壞掉的積木丟 DiaryError。"""
        try:
            return blocks_mod.load_blocks(self.all_blocks_raw(), self.vocab())
        except ValueError as e:
            raise DiaryError(str(e)) from None

    def block_metas(self) -> list:
        """每一塊的中介資料（給 blocks 讀用）；壞掉的積木跳過，不讓整個清單掛掉。"""
        builtin = set(self.content.blocks_raw())
        own = set(self.setup.get("blocks") or {})
        metas = []
        for bid, raw in self.all_blocks_raw().items():
            try:
                m = blocks_mod.block_meta(raw, self.vocab())
            except (ValueError, DiaryError):
                continue
            m["fields"] = len(raw.get("fields") or [])
            m["origin"] = "custom" if bid in own or bid not in builtin else "shipped"
            metas.append(m)
        metas.sort(key=lambda m: (m["origin"] != "shipped", m["id"]))
        return metas

    def save_block(self, raw) -> tuple:
        """新增或修改自己的積木：驗證（連題目、`{"set": id}`）後存進 setup['blocks']；同 id 藏起來的內建積木會取消藏。

        回 (block_meta, existed)；不合丟 DiaryError。"""
        if not isinstance(raw, dict):
            raise DiaryError("積木要是一個 JSON 物件")
        try:
            meta = blocks_mod.block_meta(raw, self.vocab())
            blocks_mod.load_block(raw, self.vocab())          # 連題目一起驗（含 option {"set": id}）
        except ValueError as e:
            raise DiaryError(str(e)) from None
        bid = meta["id"]
        existed = bid in self.all_blocks_raw()
        self.setup.setdefault("blocks", {})[bid] = raw
        hb = self.setup.setdefault("hidden_blocks", [])
        if bid in hb:
            hb.remove(bid)
        self.touch_setup()
        return meta, existed

    def block_usage(self, block_id: str) -> dict:
        """這塊積木還有誰在用：日記的實例（schema 2 之後才有）、自己做的組合（有 blocks 清單的）。給刪之前擋。"""
        bid = str(block_id or "")
        entries = sum(1 for r in self._rows()
                      for inst in (r.get("instances") or []) if inst.get("block") == bid)
        composes = sum(1 for raw in (self.setup.get("templates") or {}).values()
                       for ref in (raw.get("blocks") or []) if isinstance(ref, dict) and ref.get("use") == bid)
        return {"entries": entries, "composes": composes}

    def delete_block(self, block_id: str) -> dict:
        """刪掉一塊自己的積木（內建的→藏起來）。回 {"id","action","builtin"}；找不到丟 DiaryError。"""
        bid = str(block_id or "").strip()
        if self.get_block_raw(bid) is None:
            raise DiaryError(f"找不到積木：{bid}（/diary_blocks 看有哪些）")
        builtin = bid in self.content.blocks_raw()
        self.setup.setdefault("blocks", {}).pop(bid, None)
        action = "drop"
        if builtin:
            hb = self.setup.setdefault("hidden_blocks", [])
            if bid not in hb:
                hb.append(bid)
            action = "hide"
        self.touch_setup()
        return {"id": bid, "action": action, "builtin": builtin}

    def restore_block(self, block_id: str) -> bool:
        """把一塊內建積木放回（或還原成內建的版本）；只動那一塊，不碰日記。"""
        bid = str(block_id or "").strip()
        if bid not in self.content.blocks_raw():
            return False
        self.setup.setdefault("blocks", {}).pop(bid, None)
        hb = self.setup.setdefault("hidden_blocks", [])
        if bid in hb:
            hb.remove(bid)
        self.touch_setup()
        return True

    # ── 內建題組：第一次用時「裝」哪些（原 install_seeds；只記哪些裝了、哪些刻意不裝） ──
    def preset_table(self) -> dict:
        raw = self.content.json("presets.json", {})
        return {k: v for k, v in raw.items() if isinstance(v, dict) and not k.startswith("_")} \
            if isinstance(raw, dict) else {}

    def _preset_templates(self, name: str):
        chosen = self.preset_table().get(name, {}).get("templates", "all")
        return None if chosen == "all" or not isinstance(chosen, list) else {str(t) for t in chosen}

    def install_seeds(self, keep=None) -> list:
        """還沒處理過的內建題組：照起始組合（沒跑過 setup init＝全部，但標了 default_hidden 的不裝）
        決定裝不裝；不裝的記進 hidden_templates，之後也不會自己跑出來（/diary_tpl_restore 拿回來）。"""
        seeded = set(self.setup["seeded"])
        hidden = list(self.setup["hidden_templates"])
        if keep is None:
            name = self.prefs()["preset"]
            keep = self._preset_templates(name) if name else None
        added = []
        for tid, raw in self.content.templates().items():
            if tid in seeded:
                continue
            seeded.add(tid)
            wanted = (tid in keep) if keep is not None else not raw.get("default_hidden")
            if wanted:
                if tid in hidden:
                    continue
                added.append(tid)
            elif tid not in hidden and tid not in self.setup["templates"]:
                hidden.append(tid)
        if seeded != set(self.setup["seeded"]) or hidden != self.setup["hidden_templates"]:
            self.setup["seeded"] = sorted(seeded)
            self.setup["hidden_templates"] = hidden
            self.touch_setup()
        return added

    # ── 題組 ────────────────────────────────────────────────────────
    def all_templates(self) -> list:
        raws: dict = {}
        hidden = set(self.setup["hidden_templates"])
        seeded = set(self.setup["seeded"])          # 還沒「裝」過的內建題組不算（原本：還沒複製進 data/templates/）
        for tid, raw in self.content.templates().items():
            if tid in seeded and tid not in hidden:
                raws[tid] = raw
        for tid, raw in (self.setup["templates"] or {}).items():
            raws[tid] = raw
        out = []
        for tid, raw in raws.items():
            try:
                t = parse_template({**raw, "id": raw.get("id") or tid})
            except ValueError:
                continue
            out.append((t.order, tid, t))
        out.sort(key=lambda x: (x[0], x[1]))
        return [t for _, _, t in out]

    def get_template(self, template_id) -> Template | None:
        return next((t for t in self.all_templates() if t.id == template_id), None)

    def save_template(self, t: Template) -> Template:
        self.setup["templates"][t.id] = template_dump(t)
        if t.id in self.setup["hidden_templates"]:
            self.setup["hidden_templates"].remove(t.id)
        self.touch_setup()
        return t

    def delete_template(self, template_id: str) -> bool:
        if self.get_template(template_id) is None:
            return False
        self.setup["templates"].pop(template_id, None)
        if template_id in self.content.templates() and template_id not in self.setup["hidden_templates"]:
            self.setup["hidden_templates"].append(template_id)
        self.touch_setup()
        return True

    def restore_template(self, template_id: str) -> bool:
        """把內建題組放回（或還原成）內建的版本；只動那一個題組，不碰日記。"""
        if template_id not in self.content.templates():
            return False
        self.setup["templates"].pop(template_id, None)
        if template_id in self.setup["hidden_templates"]:
            self.setup["hidden_templates"].remove(template_id)
        if template_id not in self.setup["seeded"]:
            self.setup["seeded"].append(template_id)
        self.touch_setup()
        return True

    def available_templates(self) -> list:
        """內建、但這個人現在沒有的題組（刪掉的、起始組合沒裝的、預設不出現的）。"""
        have = {t.id for t in self.all_templates()}
        out = []
        for tid, raw in self.content.templates().items():
            if tid not in have:
                t = parse_template(raw)
                out.append(t)
        out.sort(key=lambda t: (t.order, t.id))
        return out

    # ── 版型 ────────────────────────────────────────────────────────
    def layout_source(self, name: str) -> str | None:
        """版型檔（例 letter.html.j2、_tokens.css.j2）：自己的優先，再來是內建（原 FileSystemLoader 的順序）。"""
        if name.endswith(".html.j2"):
            own = (self.setup["layouts"] or {}).get(name[:-len(".html.j2")])
            if isinstance(own, dict) and isinstance(own.get("html"), str):
                return own["html"]
        if "/" in name or "\\" in name or ".." in name:
            return None
        return self.content.text(f"layouts/{name}")

    def all_layouts(self) -> list:
        metas: dict = {}
        hidden = set(self.setup["hidden_layouts"])
        for lid in self.content.layout_ids():
            if lid not in hidden:
                metas[lid] = self.content.json(f"layouts/{lid}.json", {})
        for lid, own in (self.setup["layouts"] or {}).items():
            if isinstance(own, dict):
                metas[lid] = own.get("meta") or {}
        out = []
        for lid, meta in metas.items():
            meta = dict(meta) if isinstance(meta, dict) else {}
            meta["id"] = lid
            meta.setdefault("name", lid)
            meta["origin"] = "shipped" if lid in SHIPPED_LAYOUT_IDS else "custom"
            if meta.get("card_paper", "ruled") not in PAPERS:
                continue
            out.append({"id": lid, "name": str(meta["name"]), "description": str(meta.get("description", "")),
                        "tags": list(meta.get("tags", [])), "default_theme": str(meta.get("default_theme", "letterpress")),
                        "card_paper": meta.get("card_paper", "ruled"), "origin": meta["origin"]})
        order = {name: i for i, name in enumerate(SHIPPED_LAYOUT_IDS)}
        out.sort(key=lambda x: (order.get(x["id"], 100), x["name"]))
        return out

    def get_layout(self, layout_id) -> dict | None:
        wanted = layout_id or FALLBACK_LAYOUT
        layouts = self.all_layouts()
        found = next((x for x in layouts if x["id"] == wanted), None)
        if found:
            return found
        return next((x for x in layouts if x["id"] == FALLBACK_LAYOUT), None) or (layouts[0] if layouts else None)

    def layout_exists(self, layout_id: str) -> bool:
        return any(x["id"] == layout_id for x in self.all_layouts())

    def delete_layout(self, layout_id: str) -> bool:
        if not self.layout_exists(layout_id):
            return False
        self.setup["layouts"].pop(layout_id, None)
        if layout_id in self.content.layout_ids() and layout_id not in self.setup["hidden_layouts"]:
            self.setup["hidden_layouts"].append(layout_id)
        self.touch_setup()
        return True

    def restore_layout(self, layout_id: str) -> bool:
        if layout_id not in self.content.layout_ids():
            return False
        self.setup["layouts"].pop(layout_id, None)
        if layout_id in self.setup["hidden_layouts"]:
            self.setup["hidden_layouts"].remove(layout_id)
        self.touch_setup()
        return True

    def render_html(self, doc: RenderedDoc, *, layout=None, gift_cover=False, gift_message="") -> str:
        chosen = self.get_layout(layout or doc.layout)
        layout_id = chosen["id"] if chosen else FALLBACK_LAYOUT
        ctx = {"doc": doc_context(doc), "t": theme_context(get_theme(doc.theme)), "layout": chosen,
               "gift_cover": bool(gift_cover), "gift_message": (gift_message or "").strip()}
        return render_layout(self.layout_source, f"{layout_id}.html.j2", ctx)

    # ── 日記（原 storage.py） ───────────────────────────────────────
    def _rows(self) -> list:
        return self.db["entries"]

    def _row(self, entry_id: int) -> dict | None:
        return next((r for r in self._rows() if r["id"] == entry_id), None)

    def get_entry(self, entry_id: int) -> Entry | None:
        row = self._row(entry_id)
        return Entry.from_row(row) if row else None

    def get_entry_for(self, day: date, template_id: str) -> Entry | None:
        rows = [r for r in self._rows() if r["entry_date"] == day.isoformat() and r["template_id"] == template_id]
        rows.sort(key=lambda r: (r["updated_at"], r["id"]), reverse=True)
        return Entry.from_row(rows[0]) if rows else None

    def get_entry_by_date(self, day: date) -> Entry | None:
        rows = [r for r in self._rows() if r["entry_date"] == day.isoformat()]
        rows.sort(key=lambda r: (r["updated_at"], r["id"]), reverse=True)
        return Entry.from_row(rows[0]) if rows else None

    def list_entries_on(self, day: date) -> list:
        rows = sorted((r for r in self._rows() if r["entry_date"] == day.isoformat()), key=lambda r: r["id"])
        return [Entry.from_row(r) for r in rows]

    def list_entries(self, limit: int = 100, offset: int = 0) -> list:
        rows = sorted(self._rows(), key=lambda r: (r["entry_date"], r["id"]), reverse=True)
        return [Entry.from_row(r) for r in rows[offset:offset + limit]]

    def create_entry(self, *, entry_date: date, template_id: str, title="", theme="letterpress", layout="letter",
                     answers=None, closing="", field_colors=None, provenance=None, created_at=None) -> Entry:
        stamp = _stamp()
        entry_id = int(self.db["next_entry"])
        self.db["next_entry"] = entry_id + 1
        row = {"id": entry_id, "entry_date": entry_date.isoformat(), "title": title, "template_id": template_id,
               "theme": theme if theme in THEMES else "letterpress", "layout": layout or "letter",
               "answers": answers or {}, "closing": closing or "", "field_colors": field_colors or {},
               "provenance": provenance or {}, "created_at": created_at or stamp, "updated_at": stamp}
        self._rows().append(row)
        self.touch_db()
        return Entry.from_row(row)

    def _snapshot(self, row: dict, reason: str) -> None:
        rev_id = int(self.db["next_revision"])
        self.db["next_revision"] = rev_id + 1
        self.db["revisions"].append({
            "id": rev_id, "entry_id": row["id"], "entry_date": row["entry_date"], "title": row["title"],
            "template_id": row["template_id"], "theme": row["theme"], "layout": row["layout"],
            "answers": row["answers"], "closing": row["closing"], "field_colors": row["field_colors"],
            "provenance": row.get("provenance") or {},
            "char_count": _plain_length(row["answers"], row["closing"]), "reason": reason, "created_at": _stamp()})
        edits = [r for r in self.db["revisions"] if r["reason"] == "edit" and r["entry_id"] == row["id"]]
        if len(edits) > MAX_EDIT_REVISIONS:
            drop = {r["id"] for r in sorted(edits, key=lambda r: r["id"], reverse=True)[MAX_EDIT_REVISIONS:]}
            self.db["revisions"] = [r for r in self.db["revisions"] if r["id"] not in drop]
        self.touch_db()

    def _should_snapshot(self, row: dict, new_len: int) -> bool:
        old_len = _plain_length(row["answers"], row["closing"])
        if old_len == 0:
            return False
        if new_len < old_len:
            return True
        mine = [r for r in self.db["revisions"] if r["entry_id"] == row["id"]]
        if not mine:
            return True
        last = max(mine, key=lambda r: r["id"])
        age = (clock.now() - datetime.fromisoformat(last["created_at"])).total_seconds()
        return age >= SNAPSHOT_INTERVAL_SECONDS

    def update_entry(self, entry_id: int, updates: dict, expected_updated_at=None) -> Entry | None:
        """updates：只放要改的欄位（entry_date 是 date、其他照存檔格式）。比 expected_updated_at 新就不寫（原 StaleWriteError）。"""
        row = self._row(entry_id)
        if row is None:
            return None
        if expected_updated_at is not None and expected_updated_at.replace(microsecond=0).isoformat() != \
                datetime.fromisoformat(row["updated_at"]).replace(microsecond=0).isoformat():
            raise DiaryError("這篇日記在別的地方被改過了（可能是另一個分頁）。請重新載入，避免蓋掉比較新的內容。")
        clean = {k: v for k, v in updates.items() if v is not None}
        if not clean:
            return Entry.from_row(row)
        if "entry_date" in clean:
            clean["entry_date"] = clean["entry_date"].isoformat()
        new_len = _plain_length(clean.get("answers", row["answers"]), clean.get("closing", row["closing"]))
        if self._should_snapshot(row, new_len):
            self._snapshot(row, "edit")
        row.update(clean)
        row["updated_at"] = _stamp()
        self.touch_db()
        return Entry.from_row(row)

    def delete_entry(self, entry_id: int) -> bool:
        row = self._row(entry_id)
        if row is None:
            return False
        self._snapshot(row, "delete")
        self.db["entries"] = [r for r in self._rows() if r["id"] != entry_id]
        self.touch_db()
        return True

    def list_revisions(self, entry_id: int) -> list:
        keys = ("id", "entry_id", "entry_date", "title", "template_id", "char_count", "reason", "created_at")
        rows = sorted((r for r in self.db["revisions"] if r["entry_id"] == entry_id), key=lambda r: r["id"], reverse=True)
        return [{k: r[k] for k in keys} for r in rows]

    def list_trash(self) -> list:
        live = {r["id"] for r in self._rows()}
        latest: dict = {}
        for r in self.db["revisions"]:
            if r["reason"] == "delete" and (r["entry_id"] not in latest or r["id"] > latest[r["entry_id"]]["id"]):
                latest[r["entry_id"]] = r
        keys = ("id", "entry_id", "entry_date", "title", "template_id", "char_count", "created_at")
        rows = sorted((r for eid, r in latest.items() if eid not in live), key=lambda r: r["id"], reverse=True)
        return [{k: r[k] for k in keys} for r in rows]

    def restore_revision(self, revision_id: int) -> Entry | None:
        rev = next((r for r in self.db["revisions"] if r["id"] == revision_id), None)
        if rev is None:
            return None
        keys = ("entry_date", "title", "template_id", "theme", "layout", "answers", "closing", "field_colors",
                "provenance")
        current = self._row(rev["entry_id"])
        if current is not None:
            self._snapshot(current, "restore")
            for k in keys:
                current[k] = rev[k]
            current["updated_at"] = _stamp()
        else:
            row = {"id": rev["entry_id"], **{k: rev[k] for k in keys}, "created_at": rev["created_at"],
                   "updated_at": _stamp()}
            self._rows().append(row)
            self.db["next_entry"] = max(int(self.db["next_entry"]), rev["entry_id"] + 1)
        self.touch_db()
        return self.get_entry(rev["entry_id"])

    def undelete_entry(self, entry_id: int) -> Entry | None:
        revs = [r for r in self.db["revisions"] if r["entry_id"] == entry_id and r["reason"] == "delete"]
        if not revs or self._row(entry_id) is not None:
            return None
        return self.restore_revision(max(revs, key=lambda r: r["id"])["id"])

    def purge_trash(self, entry_id: int) -> bool:
        if self._row(entry_id) is not None:
            return False
        before = len(self.db["revisions"])
        self.db["revisions"] = [r for r in self.db["revisions"] if r["entry_id"] != entry_id]
        self.touch_db()
        return len(self.db["revisions"]) < before

    def stats(self) -> dict:
        return {"entries": len(self._rows()), "revisions": len(self.db["revisions"]), "trash": len(self.list_trash())}

    def entries_using_template(self, template_id: str) -> int:
        return sum(1 for r in self._rows() if r["template_id"] == template_id)

    # ── 整份備份（原 backup.py：data/backups/*.sqlite3 → 保管箱的 diary.backup-<槽>） ──
    def backups(self) -> list:
        return sorted(self.setup["backups"], key=lambda b: b["created_at"], reverse=True)

    def snapshot(self, reason: str = "auto", *, manual: bool = False) -> dict | None:
        if not self.db["entries"] and not self.db["revisions"]:
            return None                       # 原本：資料庫還不存在就不備份
        safe_reason = re.sub(r"[^a-z0-9-]+", "-", reason.lower()).strip("-") or "auto"
        stamp = clock.now().strftime("%Y%m%d-%H%M%S")
        name = f"{'manual-' if manual else ''}journal-{stamp}-{safe_reason}"
        used = {b["slot"] for b in self.setup["backups"]}
        if manual:
            slot = next(f"m{i}" for i in range(10_000) if f"m{i}" not in used)
        else:
            autos = sorted((b for b in self.setup["backups"] if b["automatic"]), key=lambda b: b["created_at"])
            free = [f"a{i}" for i in range(KEEP_AUTOMATIC) if f"a{i}" not in used]
            if free:
                slot = free[0]
            else:
                slot = autos[0]["slot"]
                self.setup["backups"] = [b for b in self.setup["backups"] if b["slot"] != slot]
        while any(b["name"] == name for b in self.setup["backups"]):
            name += "-1"
        payload = json.loads(json.dumps(self.db, ensure_ascii=False))
        self.store.save(payload, key=f"backup-{slot}")
        info = {"name": name, "slot": slot, "created_at": clock.now().isoformat(timespec="seconds"),
                "automatic": not manual, "size_bytes": len(json.dumps(payload, ensure_ascii=False).encode("utf-8")),
                "entries": len(payload["entries"])}
        self.setup["backups"].append(info)
        self.touch_setup()
        return info

    def snapshot_if_stale(self, reason: str = "rolling") -> dict | None:
        autos = [b for b in self.setup["backups"] if b["automatic"]]
        newest = max(autos, key=lambda b: b["created_at"], default=None)
        if newest and clock.now() - datetime.fromisoformat(newest["created_at"]) < ROLLING_INTERVAL:
            return None
        return self.snapshot(reason)

    def _backup(self, name: str) -> dict:
        if not _SAFE_BACKUP.match(name or ""):
            raise DiaryError("備份名稱不合法。")
        found = next((b for b in self.setup["backups"] if b["name"] == name), None)
        if found is None:
            raise DiaryError("找不到這個備份（/diary_backups 看有哪些）。")
        return found

    def restore_backup(self, name: str) -> dict:
        info = self._backup(name)
        data = self.store.load(None, key=f"backup-{info['slot']}")
        if not isinstance(data, dict) or "entries" not in data:
            raise DiaryError("這個備份讀不到內容。")
        self.snapshot("before-restore")
        self.db = data
        for k, v in empty_db().items():
            self.db.setdefault(k, v)
        self.touch_db()
        return info

    def delete_backup(self, name: str) -> dict:
        info = self._backup(name)
        self.store.save({}, key=f"backup-{info['slot']}")
        self.setup["backups"] = [b for b in self.setup["backups"] if b["name"] != name]
        self.touch_setup()
        return info

    # ── 匯出全部／匯入（原 backup.export_all／import_all） ─────────────
    def export_all(self) -> dict:
        """「匯出全部」：format 是 EXPORT_FORMAT（舊程式匯出的檔，匯入時照 is_export 的規則也認得）。"""
        layouts = []
        for x in self.all_layouts():
            src = self.layout_source(f"{x['id']}.html.j2")
            meta = {k: x[k] for k in ("name", "description", "tags", "default_theme", "card_paper")}
            layouts.append({"id": x["id"], "html": src or "", "meta": meta})
        return {"format": EXPORT_FORMAT, "version": EXPORT_VERSION, "exported_at": _stamp(),
                "entries": [e.to_row() for e in self.list_entries(limit=100_000)],
                "templates": [template_dump(t) for t in self.all_templates()],
                "layouts": layouts, "preferences": self.prefs()}

    def import_all(self, document: dict, *, replace: bool = False) -> dict:
        if not is_export(document):
            raise DiaryError(f"這不是每日日記「匯出全部」的檔案（format 要是 {EXPORT_FORMAT}）。")
        self.snapshot("before-import")
        counts = {"entries": 0, "templates": 0, "layouts": 0, "skipped_entries": 0}
        if replace:
            for entry in self.list_entries(limit=100_000):
                self.delete_entry(entry.id)
        existing = {(e.entry_date.isoformat(), e.title, e.template_id) for e in self.list_entries(limit=100_000)}
        for raw in document.get("entries", []) or []:
            if not isinstance(raw, dict):
                counts["skipped_entries"] += 1
                continue
            key = (raw.get("entry_date"), raw.get("title", ""), raw.get("template_id"))
            if key in existing:
                counts["skipped_entries"] += 1
                continue
            try:
                day = date.fromisoformat(str(raw["entry_date"]))
                if not isinstance(raw.get("template_id"), str) or not raw["template_id"]:
                    raise ValueError("template_id")
                for k in ("answers", "field_colors", "provenance"):
                    if raw.get(k) is not None and not isinstance(raw[k], dict):
                        raise ValueError(k)
                created = raw.get("created_at")
                created = datetime.fromisoformat(created).isoformat(timespec="seconds") if created else None
                self.create_entry(entry_date=day, template_id=raw["template_id"], title=str(raw.get("title") or ""),
                                  theme=str(raw.get("theme") or "letterpress"), layout=str(raw.get("layout") or "letter"),
                                  answers=raw.get("answers") or {}, closing=str(raw.get("closing") or ""),
                                  field_colors=raw.get("field_colors") or {}, provenance=raw.get("provenance") or {},
                                  created_at=created)
                counts["entries"] += 1
                existing.add(key)
            except (KeyError, ValueError, TypeError):
                counts["skipped_entries"] += 1
        for tpl in document.get("templates", []) or []:
            if not isinstance(tpl, dict) or not tpl.get("id") or not _ID_RE.match(str(tpl.get("id"))):
                continue
            try:
                self.save_template(parse_template(tpl))
            except ValueError:
                continue
            counts["templates"] += 1
        for layout in document.get("layouts", []) or []:
            lid = layout.get("id") if isinstance(layout, dict) else None
            if not lid or not _ID_RE.match(str(lid)) or not isinstance(layout.get("html"), str):
                continue
            meta = layout.get("meta") if isinstance(layout.get("meta"), dict) else {}
            if lid in SHIPPED_LAYOUT_IDS and fingerprint(layout["html"]) == fingerprint(
                    self.content.text(f"layouts/{lid}.html.j2") or ""):
                if lid in self.setup["hidden_layouts"]:
                    self.restore_layout(lid)
                counts["layouts"] += 1
                continue                       # 跟內建一樣的不另外存（內建更新時跟著更新）
            self.setup["layouts"][lid] = {"html": layout["html"], "meta": meta}
            self.touch_setup()
            counts["layouts"] += 1
        if isinstance(document.get("preferences"), dict):
            try:
                self.save_prefs({**self.prefs(), **{k: v for k, v in document["preferences"].items()
                                                    if k in PREF_DEFAULTS}})
            except ValueError:
                pass
        return counts
def _rich(text: str) -> str:
    return html.escape(text.strip(), quote=False).replace("\r\n", "\n").replace("\n", "<br>")


def _lines(value) -> list:
    if isinstance(value, list):
        return [str(v) for v in value if v is not None and str(v).strip()]
    if value is None:
        return []
    return [ln for ln in str(value).replace("\r\n", "\n").split("\n") if ln.strip()]


def _option(f: TField, value) -> str | None:
    text = str(value or "").strip()
    for o in f.options:
        if text in (o.id, o.label):
            return o.id
    return None


def _shape(f: TField, value, fmt: str):
    kind = f.kind
    if kind in ("choice", "scale"):
        picked = _option(f, value)
        if picked is None:
            return None, ("不是這一題的選項" if str(value or "").strip() else "空的")
        return picked, None
    if kind == "multi_choice":
        raw = value if isinstance(value, list) else str(value or "").replace("，", "、").replace(",", "、").split("、")
        picked = [p for p in (_option(f, v) for v in raw) if p]
        unknown = [str(v) for v in raw if str(v).strip() and _option(f, v) is None]
        if not picked:
            return None, "不是這一題的選項" if unknown else "空的"
        return list(dict.fromkeys(picked)), ("有幾個不是選項，略過：" + "、".join(unknown)) if unknown else None
    if kind == "short_text":
        text = "、".join(_lines(value)) if isinstance(value, list) else str(value or "").strip()
        return (text, None) if text else (None, "空的")
    if kind == "fill":
        blanks = max((f.pattern or "").count("{}"), 1)
        items = [str(v).strip() for v in value] if isinstance(value, list) else [str(value or "").strip()]
        items = (items + [""] * blanks)[:blanks]
        return (items, None) if any(items) else (None, "空的")
    if kind == "list":
        items = _lines(value)
        if fmt == "plain":
            items = [_rich(i) for i in items]
        return (items, None) if items else (None, "空的")
    text = "\n".join(_lines(value)) if isinstance(value, list) else str(value or "")
    if not text.strip():
        return None, "空的"
    return (_rich(text) if fmt == "plain" else text), None


def _is_blank(value) -> bool:
    if value is None:
        return True
    if isinstance(value, list):
        return not any(to_plain(str(v)).strip() for v in value)
    return not to_plain(str(value)).strip()


def _merge(f: TField, old, new, mode: str):
    if mode != "append" or _is_blank(old):
        return new
    if f.kind in ("list", "multi_choice"):
        return list(old) + [v for v in new if f.kind == "list" or v not in old]
    if f.kind == "text":
        return f"{old}<br><br>{new}"
    if f.kind == "short_text":
        return f"{old}；{new}"
    return new


class _Overwrite:
    def __init__(self, raw: str, known: set):
        self.all = raw.strip().lower() == "all"
        self.ids = set() if self.all else {v.strip() for v in raw.split(",") if v.strip()}
        unknown = sorted(self.ids - known - {"closing"})
        if unknown:
            raise DiaryError(f"要換掉的題目這個題組沒有：{'、'.join(unknown)}（/diary_template 看每一題的 id）")

    def __contains__(self, field_id: str) -> bool:
        return self.all or field_id in self.ids


def sanitize_answers(template: Template, answers: dict, *, keep_extra: bool = True) -> dict:
    """每個答案整理成那一題要的形狀、清掉不安全的 HTML；這個題組沒有的題目**留著**（原 services.sanitize_answers）。"""
    fields = template.field_map()
    clean: dict = {}
    for field_id, value in answers.items():
        tf = fields.get(field_id)
        if tf is None:
            if keep_extra:
                if isinstance(value, str):
                    cleaned = sanitize(value)[:MAX_TEXT_CHARS]
                    if cleaned:
                        clean[field_id] = cleaned
                elif isinstance(value, list):
                    items = [sanitize(str(v))[:MAX_TEXT_CHARS] for v in value[:MAX_LIST_ROWS]
                             if isinstance(v, (str, int, float))]
                    items = [i for i in items if i]
                    if items:
                        clean[field_id] = items
            continue
        if tf.kind in ("choice", "scale"):
            if isinstance(value, str) and value in {o.id for o in tf.options}:
                clean[field_id] = value
        elif tf.kind == "multi_choice":
            valid = {o.id for o in tf.options}
            if isinstance(value, list):
                clean[field_id] = [v for v in value if v in valid]
        elif tf.kind == "short_text":
            if isinstance(value, str):
                clean[field_id] = value.strip()[:300]
        elif tf.kind == "fill":
            blanks = (tf.pattern or "").count("{}")
            if isinstance(value, list):
                clean[field_id] = [str(v).strip()[:300] for v in value[:max(blanks, 1)]]
        elif tf.kind == "list":
            if isinstance(value, list):
                clean[field_id] = [sanitize(str(v))[:MAX_TEXT_CHARS] for v in value[:MAX_LIST_ROWS]]
        else:
            if isinstance(value, str):
                clean[field_id] = sanitize(value)[:MAX_TEXT_CHARS]
    return clean


def recovery_template(entry: Entry) -> Template:
    """題組被刪掉了：每一個答案照純文字放在同一段，日記照樣讀得到、輸出得了（原 services.recovery_template）。"""
    fields = [TField(id=fid, label=fid, kind="list" if isinstance(value, list) else "text")
              for fid, value in entry.answers.items()]
    return Template(id=entry.template_id, name=f"{entry.template_id}（題組已刪除）",
                    description="原本的題組已經不在了，以下是這篇保留下來的內容。", structure="one-part",
                    sections=[Section(id="recovered", title="保留下來的內容", color="#6b675e", fields=fields)])


def _template_json(t: Template, brief: bool = False) -> dict:
    out = {"id": t.id, "name": t.name, "description": t.description, "group": t.group or "其他", "order": t.order,
           "when": t.when, "minutes": t.minutes, "moods": t.moods, "tags": t.tags, "structure": t.structure,
           "reflection": t.reflection, "flow": t.flow, "default_layout": t.default_layout,
           "default_theme": t.default_theme, "closing_label": t.closing_label,
           "fields": sum(len(s.fields) for s in t.sections)}
    if brief:
        return out
    out["sections"] = [{"id": s.id, "title": s.title, "fields": [
        {"id": f.id, "label": f.label, "kind": f.kind,
         **({"options": [{"id": o.id, "label": o.label} for o in f.options]} if f.options else {}),
         **({"pattern": f.pattern, "blanks": (f.pattern or "").count("{}")} if f.pattern else {}),
         **({"hint": f.hint} if f.hint else {}),
         **({"ai_hint": f.ai_hint} if f.ai_hint else {})} for f in s.fields]} for s in t.sections]
    return out


def _ai_fields(entry: Entry) -> list:
    marks = entry.provenance.get("fields", {}) if isinstance(entry.provenance, dict) else {}
    if not isinstance(marks, dict):
        return []
    return sorted(k for k, v in marks.items() if isinstance(v, dict) and v.get("author") == "ai")


def _summary(entry: Entry, template: Template | None = None) -> dict:
    def count(value) -> int:
        if isinstance(value, list):
            return sum(len(to_plain(str(v)).strip()) for v in value)
        return len(to_plain(str(value or "")).strip())

    kinds = {f.id: f.kind for f in template.field_map().values()} if template else {}
    chars = count(entry.closing) + sum(count(v) for k, v in entry.answers.items() if kinds.get(k) not in TICK_KINDS)
    return {"id": entry.id, "date": entry.entry_date.isoformat(), "template": entry.template_id,
            "template_name": template.name if template else entry.template_id, "title": entry.title,
            "layout": entry.layout, "theme": entry.theme, "chars": chars, "ai_fields": _ai_fields(entry),
            "updated_at": entry.updated_at.isoformat(timespec="seconds")}


def entry_word_count(entry: Entry, template: Template | None) -> int:
    """編輯器清單用的字數（勾選題不算；原 routers/entries._entry_word_count）。"""
    kinds = {fid: f.kind for fid, f in template.field_map().items()} if template else {}
    parts = [to_plain(entry.closing)]
    for field_id, value in entry.answers.items():
        if kinds.get(field_id) in TICK_KINDS:
            continue
        if isinstance(value, str):
            parts.append(to_plain(value))
        elif isinstance(value, list):
            parts.extend(to_plain(str(v)) for v in value)
    return len([c for c in "".join(parts) if not c.isspace()])


def orphan_answers(template: Template, answers: dict) -> dict:
    known = set(template.field_map())
    return {k: v for k, v in answers.items() if k not in known}


def orphan_previews(template: Template, entry: Entry) -> list:
    out = []
    for field_id, value in orphan_answers(template, entry.answers).items():
        if isinstance(value, list):
            text = " / ".join(t for t in (to_plain(str(v)) for v in value) if t.strip())
        else:
            text = to_plain(str(value))
        text = text.strip()
        if text:
            out.append({"field_id": field_id, "preview": text[:80] + ("…" if len(text) > 80 else "")})
    return out


#: 純文字寫得進去的題型（一段字只放進第一個這種題目）
_PLAIN_KINDS = ("list", "text", "short_text")
