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
from .document import Entry, RenderedDoc, THEMES, build_document, get_theme
from .minijinja import doc_context, render_layout, theme_context
from .prefs import DEFAULT_PALETTE, PREF_DEFAULTS, _check_prefs, clean_prefs, pref_defaults
from . import vocab as vocab_mod
from . import blocks as blocks_mod
from . import convert as convert_mod

SCHEMA = 1            # setup 檔的版本（沒在用於遷移）
DB_SCHEMA = 2         # 主檔（日記）的版本：2＝一天一篇、積木實例（CONTRACT 2.3）。schema 1 第一次打開時遷移（§4.1）
# ══════════════════════════════════════════════════════════════════════════
# 一個人的日記本（原 storage.py、backup.py、template_registry.py、layout_registry.py、seed_manager.py）
# ══════════════════════════════════════════════════════════════════════════

MAX_EDIT_REVISIONS = 40
MAX_UNDO = 20                            # 最近幾次寫入可以 undo（CONTRACT 2.3）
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
    return {"schema": DB_SCHEMA, "entries": [], "revisions": [], "next_entry": 1, "next_revision": 1,
            "entry_alias": {}, "undo": [], "write_seq": 0}


#: 編號定址（CONTRACT 6）：①..⑳，第 21 塊起寫成 (21)
CIRCLED = "①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳"
_FULL_DIGITS = "０１２３４５６７８９"


def circled(i: int) -> str:
    """1-based 位置 → 編號標記（CONTRACT 6）。"""
    return CIRCLED[i - 1] if 1 <= i <= len(CIRCLED) else f"({i})"


def parse_index(raw) -> int | None:
    """`2`、`②`、`(21)`、`（21）`、全形數字 → 整數位置；看不懂回 None。"""
    s = "".join(str(_FULL_DIGITS.index(c)) if c in _FULL_DIGITS else c for c in str(raw or "").strip())
    if not s:
        return None
    if len(s) == 1 and s in CIRCLED:
        return CIRCLED.index(s) + 1
    s2 = s.strip("()（） 　")
    if s2.isdigit():
        return int(s2)
    return None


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


def _clone(obj):
    """深拷貝（只處理 JSON 可序列化的 row／dict，避免相依 copy 模組）。"""
    return json.loads(json.dumps(obj, ensure_ascii=False))


def _rename_val(value, mapping: dict):
    """勾選題答案換選項 id（單選＝字串、複選＝清單）；mapping 空的就原樣回。"""
    if not mapping:
        return value
    if isinstance(value, str):
        return mapping.get(value, value)
    if isinstance(value, list):
        return [mapping.get(v, v) if isinstance(v, str) else v for v in value]
    return value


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
        self._migrate_if_needed()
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

    # ── 第一次打開時遷移（schema 1 → 2；§4.1）──────────────────────────
    def _migrate_if_needed(self) -> None:
        """主檔還是 schema 1 就地升級：先整本備份、再轉；備份寫不進去＝不轉。只做一次（schema 2 就跳過）。

        轉換是確定性的、可逆的（靠那份備份還原）。只動記憶體裡的 self.db，轉完才 commit。"""
        if self.db.get("schema") == DB_SCHEMA:
            return
        if not self.db.get("entries"):
            self.db["schema"] = DB_SCHEMA
            self.db.setdefault("entry_alias", {})
            self.touch_db()
            self.commit()
            return
        # 1) 先整本備份（手動等級、名字帶 before-blocks）；設定檔（自己的題組在裡面）另存一份在旁邊（§4.1 第 2 點）；寫不進去就不轉
        setup_before = _clone(self.setup)              # 轉之前的設定檔（還沒登記積木、還沒加 before-blocks 備份之前）
        try:
            info = self.snapshot("before-blocks", manual=True)
            if info is not None:
                self.store.save(setup_before, key=f"backup-{info['slot']}-setup")
            self.commit()
        except Exception as exc:                       # noqa: BLE001 保管箱寫入失敗
            raise DiaryError("還沒辦法升級日記本（備份寫不進去，請稍後再試）。") from exc
        # 2) 自己存過的題組：各做一份對照，並把它的段落登記成自己的積木
        user_maps: dict = {}
        for tid, raw in (self.setup.get("templates") or {}).items():
            mentry, blocks = convert_mod.user_template_map(tid, raw)
            user_maps[tid] = mentry
            for bid, braw in blocks.items():
                self.setup.setdefault("blocks", {}).setdefault(bid, braw)
        # 3) 記憶體裡全部轉完才存（中途出錯＝什麼都不動，維持 schema 1）
        closing_labels = {t.id: t.closing_label for t in self.all_templates()}
        result = convert_mod.migrate_db(self.db["entries"], self.content.migrate(), user_maps,
                                        self.block_sections(), closing_labels=closing_labels)
        self.db["entries"] = [self._store_row(r) for r in result["entries"]]
        self.db["entry_alias"] = result["entry_alias"]
        self.db["migration"] = {**result["stats"], "at": _stamp(), "from_schema": self.db.get("schema", 1)}
        self.db["schema"] = DB_SCHEMA
        self.db["next_entry"] = max([int(r["id"]) for r in self.db["entries"]] + [0]) + 1
        self.touch_db()
        self.touch_setup()
        self.commit()

    @staticmethod
    def _store_row(conv: dict) -> dict:
        """convert.py 的輸出（date／template 鍵）→ 主檔存檔用的 row（entry_date／template_id 鍵，跟 0.1.0 一樣）。"""
        row = dict(conv)
        row["entry_date"] = row.pop("date", None)
        row["template_id"] = row.pop("template", None)
        row.pop("from", None)
        row.setdefault("created_at", _stamp())
        row.setdefault("updated_at", _stamp())
        return row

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

    # ══════════════════════════════════════════════════════════════════
    # 日記（schema 2：一天一篇、積木實例；CONTRACT 2.3、4）
    # ──────────────────────────────────────────────────────────────────
    # 主檔存的是「一天一篇」的 row：{id, entry_date, template_id, title, theme, layout, instances, closing,
    # closing_label, closing_mark?, source_text?, merged_from?, created_at, updated_at}。
    # put／put_ai／overwrite 的合併邏輯還是跑在「扁平 answers（舊題目 id）」上——get_entry_for 把這一天、這個組合
    # 的那幾塊積木攤成扁平 view 給它讀，write_entry_for 把算完的結果寫回實例。這樣既是一天一篇、又重用久經測試的合併邏輯。
    # 畫圖一律用 entry_to_document（吃實例清單，逐位元組跟 0.1.0 一樣）。
    # ══════════════════════════════════════════════════════════════════
    def _rows(self) -> list:
        return self.db["entries"]

    def _row(self, entry_id: int) -> dict | None:
        return next((r for r in self._rows() if r["id"] == entry_id), None)

    def row_by_id(self, entry_id: int) -> dict | None:
        return self._row(entry_id)

    def day_row(self, day: date) -> dict | None:
        """這一天那唯一的一篇（一天一篇）。"""
        iso = day.isoformat() if hasattr(day, "isoformat") else str(day)
        rows = [r for r in self._rows() if r.get("entry_date") == iso]
        rows.sort(key=lambda r: r["id"])
        return rows[0] if rows else None

    def list_days(self, limit: int = 100, offset: int = 0) -> list:
        rows = sorted(self._rows(), key=lambda r: (r.get("entry_date"), r["id"]), reverse=True)
        return rows[offset:offset + limit]

    # 相容舊名字（現在回 row，不是扁平 Entry）
    def list_entries(self, limit: int = 100, offset: int = 0) -> list:
        return self.list_days(limit, offset)

    def list_entries_on(self, day: date) -> list:
        row = self.day_row(day)
        return [row] if row else []

    # ── 組合 → 這一篇的哪幾塊（定址；CONTRACT 7.3）─────────────────────
    def _addressing(self, template_id: str) -> dict | None:
        """回 {"seq": [(積木 id, 第幾個, look)], "fields": {舊題目 id:[第幾塊,新題目 id]}, "options": {...}}。

        內建組合用 content/migrate/v1.json；自己存過的題組當場算（user_template_map）；都對不到回 None。"""
        mig = self.content.migrate().get(template_id)
        if mig is None:
            raw = (self.setup.get("templates") or {}).get(template_id)
            if raw is None:
                return None
            mig, _blocks = convert_mod.user_template_map(template_id, raw)
        seq, counts = [], {}
        for b in mig["blocks"]:
            bid = b["block"]
            counts[bid] = counts.get(bid, 0) + 1
            seq.append((bid, counts[bid], b.get("look") or {}))
        return {"seq": seq, "fields": mig.get("fields") or {}, "options": mig.get("options") or {}}

    def _register_user_blocks(self, template_id: str) -> None:
        if template_id in self.content.migrate():
            return
        raw = (self.setup.get("templates") or {}).get(template_id)
        if raw is None:
            return
        _m, blocks = convert_mod.user_template_map(template_id, raw)
        changed = False
        for bid, braw in blocks.items():
            if bid not in (self.setup.get("blocks") or {}):
                self.setup.setdefault("blocks", {})[bid] = braw
                changed = True
        if changed:
            self.touch_setup()

    def _instances_for(self, row: dict, template_id: str, *, create: bool) -> tuple:
        """回 (addr, [每一塊 section 的實例])。

        定址照**來源組合**：這個組合第 k 個 `bid`，對到這一篇裡「`tpl==template_id` 且 `block==bid`」的第 k 個（照文件順序）——
        不跟別次寫入（別的組合）同 id 的積木相撞。`n` 只是這一篇裡同 id 積木的唯一編號（CONTRACT 2.3 的身分），不拿來跨組合定址。
        create=True 時缺的補上空的（stamp 這個組合的 `tpl`、配一個全篇唯一的 `n`）。"""
        addr = self._addressing(template_id)
        if addr is None:
            return None, []
        if create:
            self._register_user_blocks(template_id)
        row.setdefault("instances", [])
        targets = []
        for (bid, k, look) in addr["seq"]:
            mine = [x for x in row["instances"] if x.get("block") == bid and x.get("tpl") == template_id]
            inst = mine[k - 1] if len(mine) >= k else None
            if inst is None and create:
                n = max((x.get("n", 0) for x in row["instances"] if x.get("block") == bid), default=0) + 1
                inst = {"block": bid, "n": n, "tpl": template_id, "answers": {}, "author": "me", "source": None}
                if look:
                    inst["look"] = look
                row["instances"].append(inst)
            targets.append(inst)
        return addr, targets

    def _new_row(self, day: date, template_id: str) -> dict:
        stamp = _stamp()
        entry_id = int(self.db["next_entry"])
        self.db["next_entry"] = entry_id + 1
        t = self.get_template(template_id)
        row = {"id": entry_id, "entry_date": day.isoformat(), "template_id": template_id, "title": "",
               "theme": (t.default_theme if t else "letterpress"), "layout": (t.default_layout if t else "letter"),
               "instances": [], "closing": "", "closing_label": (t.closing_label if t else "給主的話"),
               "source_text": "", "created_at": stamp, "updated_at": stamp}
        self._rows().append(row)
        return row

    # ══════════════════════════════════════════════════════════════════
    # 積木編輯（Phase 3）：編號定址、實例增刪搬移、人名、undo（CONTRACT 5–7）
    # ══════════════════════════════════════════════════════════════════
    def visible_instances(self, row: dict) -> list:
        """這一篇會印出來的實例（hidden 的不算）：編號①②③… 就是照這個順序（CONTRACT 6）。"""
        return [i for i in (row.get("instances") or []) if not i.get("hidden")]

    def block_step(self, block_id: str) -> str:
        raw = self.get_block_raw(block_id)
        if not isinstance(raw, dict):
            return "events"
        try:
            return blocks_mod.block_meta(raw, self.vocab())["step"]
        except (ValueError, DiaryError):
            return "events"

    def step_block_map(self) -> dict:
        """{步驟 id: 預設放哪一塊積木 id}（詞彙表 steps[].block；CONTRACT 5.3）。"""
        out = {}
        for s in self.vocab().get("steps") or []:
            sid, bid = str(s.get("id") or ""), str(s.get("block") or "")
            if sid and bid:
                out[sid] = bid
        return out

    def block_title_of(self, inst: dict) -> str:
        """實例現在印出來的標題（look 覆寫優先，否則積木的標題）。"""
        look = inst.get("look") or {}
        if look.get("title"):
            return str(look["title"])
        sec = self.block_sections().get(inst.get("block"))
        return sec.title if sec else str(inst.get("block") or "")

    def inst_is_ai(self, inst: dict) -> bool:
        if inst.get("author") in ("ai", "ai-edited"):
            return True
        return any(isinstance(m, dict) and m.get("author") == "ai"
                   for m in (inst.get("marks") or {}).values())

    def numbered_blocks(self, row: dict) -> list:
        """每一塊的編號摘要（給回覆的「①感恩 ②發生的事…」與畫面的 data；CONTRACT 9.2）。"""
        secs = self.block_sections()
        out = []
        for i, inst in enumerate(self.visible_instances(row), start=1):
            sec = secs.get(inst.get("block"))
            empty = self._block_empty(inst, sec) if sec else not (inst.get("answers") or {})
            out.append({"no": i, "label": circled(i), "key": f"{inst.get('block')}#{inst.get('n', 1)}",
                        "block": inst.get("block"), "title": self.block_title_of(inst),
                        "author": inst.get("author") or "me", "ai": self.inst_is_ai(inst),
                        "chars": self._inst_chars(inst, sec), "empty": empty})
        return out

    def numbered_text(self, row: dict) -> str:
        """「①感恩事項 ②發生的事 ③代禱」（AI 整理的後面標「AI」；CONTRACT 9.2 第 3 段）。"""
        parts = [f"{b['label']}{b['title']}" + ("（AI）" if b["ai"] else "")
                 for b in self.numbered_blocks(row)]
        return " ".join(parts) if parts else "（還沒有任何一塊）"

    def _inst_chars(self, inst: dict, sec) -> int:
        fk = {f.id: f.kind for f in sec.fields} if sec else {}
        n = 0
        for fid, val in (inst.get("answers") or {}).items():
            if fk.get(fid) in TICK_KINDS:
                continue
            vals = val if isinstance(val, list) else [val]
            n += sum(len([c for c in to_plain(str(v)) if not c.isspace()]) for v in vals)
        return n

    def _block_empty(self, inst: dict, sec) -> bool:
        ans = inst.get("answers") or {}
        return all(_is_blank(ans.get(f.id)) for f in sec.fields) if sec else not ans

    def resolve_address(self, row: dict, no) -> tuple:
        """編號／身分 → ("closing", None) 或 ("instance", inst)。找不到丟 DiaryError（附現在的編號清單）。"""
        s = str(no or "").strip()
        if s.lower() == "closing" or s == "結語":
            return ("closing", None)
        hint = "；現在是 " + self.numbered_text(row)
        if "#" in s:
            bid, _, nraw = s.partition("#")
            try:
                nn = int(str(nraw).strip())
            except ValueError:
                raise DiaryError(f"身分要寫成「積木id#第幾個」（收到：{no}）") from None
            inst = next((i for i in (row.get("instances") or [])
                         if i.get("block") == bid.strip() and int(i.get("n", 1)) == nn and not i.get("hidden")), None)
            if inst is None:
                raise DiaryError(f"找不到 {bid.strip()}#{nn}{hint}")
            return ("instance", inst)
        n = parse_index(s)
        vis = self.visible_instances(row)
        if n is None:
            raise DiaryError(f"編號看不懂：{no}（寫 2、②、(21) 或 積木id#第幾個）{hint}")
        if not 1 <= n <= len(vis):
            raise DiaryError(f"找不到第 {n} 塊：這一天只有 {len(vis)} 塊{hint}")
        return ("instance", vis[n - 1])

    def resolve_field(self, inst: dict, field):
        """題目 id，或 1、2…＝這一塊的第幾題 → TField。找不到丟 DiaryError。"""
        sec = self.block_sections().get(inst.get("block"))
        if sec is None or not sec.fields:
            raise DiaryError(f"這一塊（{inst.get('block')}）沒有可以改的題目")
        s = str(field or "").strip()
        exact = next((f for f in sec.fields if f.id == s), None)
        if exact is not None:
            return exact
        n = parse_index(s)
        if n is None and s.isdigit():
            n = int(s)
        if n is not None and 1 <= n <= len(sec.fields):
            return sec.fields[n - 1]
        ids = "、".join(f.id for f in sec.fields)
        raise DiaryError(f"這一塊沒有這一題：{field}（有：{ids}）")

    def insert_instance(self, row: dict, block_id: str, *, at=None, look=None) -> dict:
        """加一塊實例（配一個全篇唯一的 n），放在第 `at` 個（1-based，可視範圍；預設最後）。回那個實例。"""
        insts = row.setdefault("instances", [])
        n = max((int(x.get("n", 0)) for x in insts if x.get("block") == block_id), default=0) + 1
        inst = {"block": block_id, "n": n, "answers": {}, "author": "me", "source": None}
        if look:
            inst["look"] = dict(look)
        vis = self.visible_instances(row)
        if at is None or at > len(vis):
            insts.append(inst)
        else:
            anchor = vis[max(1, at) - 1]
            insts.insert(insts.index(anchor), inst)
        return inst

    def visible_index(self, row: dict, inst: dict) -> int:
        """實例在可視清單裡的 1-based 位置（搬動／回覆用）。"""
        vis = self.visible_instances(row)
        return next((i for i, x in enumerate(vis, start=1) if x is inst), len(vis))

    def apply_people(self, text: str) -> tuple:
        """照詞彙表 people 把聽錯的寫法換成對的寫法（CONTRACT 5.3）。回 (新字, [換成的名字])。"""
        changed: list = []
        pairs = []
        for p in self.vocab().get("people") or []:
            name = str(p.get("name") or "")
            for a in p.get("aliases") or []:
                if a and name:
                    pairs.append((str(a), name))
        pairs.sort(key=lambda x: -len(x[0]))
        for alias, name in pairs:
            if alias and alias != name and alias in text:
                text = text.replace(alias, name)
                if name not in changed:
                    changed.append(name)
        return text, changed

    # ── undo（最近 20 次寫入之前的樣子；CONTRACT 2.3、7.3）─────────────
    def _bump_seq(self) -> int:
        self.db["write_seq"] = int(self.db.get("write_seq", 0)) + 1
        return self.db["write_seq"]

    def push_undo(self, entry_id: int, before) -> int:
        """記一次寫入前的樣子（before＝那一篇的深拷貝；None＝這次寫入新建了這一篇）。只留最近 MAX_UNDO 次。"""
        seq = self._bump_seq()
        undo = self.db.setdefault("undo", [])
        undo.append({"seq": seq, "entry_id": int(entry_id), "before": before, "at": _stamp()})
        if len(undo) > MAX_UNDO:
            del undo[:-MAX_UNDO]
        self.touch_db()
        return seq

    def can_undo(self) -> bool:
        return bool(self.db.get("undo"))

    def undo_last(self) -> dict | None:
        """把最近一次寫入還原（可以連按）。回 {entry_id, removed, row?}；沒得還原回 None。"""
        undo = self.db.get("undo") or []
        if not undo:
            return None
        rec = undo.pop()
        self._bump_seq()
        eid, before = int(rec["entry_id"]), rec.get("before")
        cur = self._row(eid)
        if before is None:
            self.db["entries"] = [r for r in self._rows() if r["id"] != eid]
            self.touch_db()
            return {"entry_id": eid, "removed": True}
        if cur is None:
            self._rows().append(_clone(before))
        else:
            cur.clear()
            cur.update(_clone(before))
        self.touch_db()
        return {"entry_id": eid, "removed": False, "row": self._row(eid)}

    # ── compose 的擺放（CONTRACT 5.3；切段在 engine/segment.py）────────
    def place_segments(self, row: dict, template_id: str, segments: list) -> dict:
        """把切好的段落照 §5.3 放進這一篇的積木（已經放過的不再放）。回 {placed, people}。"""
        secs = self.block_sections()
        step_block = self.step_block_map()
        # 哪些段已經放過（§5.3「已經放過的段落不會再放一次」）：記在這一篇上（notes-list 一塊收好幾段，
        # 單一的 source 記不住，所以用這一份清單）。相容舊資料：沒有這份就用各實例的 source 補一次。
        done = set(row.get("composed") or [])
        if "composed" not in row:
            done |= {inst.get("source") for inst in (row.get("instances") or []) if inst.get("source") is not None}
        report = {"placed": [], "people": []}
        for idx, seg in enumerate(segments):
            if idx in done:
                continue
            step = seg.get("step") or "events"
            text = seg.get("text") or ""
            quotes = list(seg.get("quotes") or [])
            if not text.strip() and quotes:
                step, text, quotes = "quote", quotes[0], quotes[1:]
            text, changed = self.apply_people(text)
            for c in changed:
                if c not in report["people"]:
                    report["people"].append(c)
            if step == "events":
                inst = self._notes_instance(row, step_block)
                self._append_line(inst, text, secs)
                if inst.get("source") is None:        # 隨手記收好幾段：source 記第一段
                    inst["source"] = idx
            else:
                inst = self._empty_block_for_step(row, step)
                if inst is None:
                    bid = step_block.get(step) or step_block.get("events") or "notes-list"
                    inst = self.insert_instance(row, bid)
                self._fill_first_field(inst, text, quotes, secs)
                inst["source"] = idx
            inst["author"] = "me"
            done.add(idx)
            report["placed"].append({"source": idx, "block": inst["block"], "n": inst["n"], "step": step})
        row["composed"] = sorted(i for i in done if i is not None)
        return report

    def _notes_instance(self, row: dict, step_block: dict) -> dict:
        bid = step_block.get("events") or "notes-list"
        for inst in self.visible_instances(row):
            if inst.get("block") == bid:
                return inst
        return self.insert_instance(row, bid)

    def _empty_block_for_step(self, row: dict, step: str) -> dict | None:
        secs = self.block_sections()
        for inst in self.visible_instances(row):
            if inst.get("source") is not None:
                continue
            if self.block_step(inst.get("block")) == step and self._block_empty(inst, secs.get(inst.get("block"))):
                return inst
        return None

    def _first_field(self, sec):
        return next((f for f in sec.fields if f.kind in _PLAIN_KINDS), None) if sec else None

    def _append_line(self, inst: dict, text: str, secs: dict) -> None:
        sec = secs.get(inst.get("block"))
        f = self._first_field(sec)
        if f is None or not text.strip():
            return
        ans = inst.setdefault("answers", {})
        if f.kind == "list":
            rows = list(ans.get(f.id) or [])
            rows += [_rich(ln) for ln in text.replace("\r\n", "\n").split("\n") if ln.strip()]
            ans[f.id] = rows
        else:
            shaped, _ = _shape(f, text, "plain")
            if shaped is not None:
                ans[f.id] = shaped

    def _fill_first_field(self, inst: dict, text: str, quotes: list, secs: dict) -> None:
        sec = secs.get(inst.get("block"))
        if sec is None:
            return
        ans = inst.setdefault("answers", {})
        quote_field = next((f for f in sec.fields if f.id in ("passage", "verse", "quote", "line")
                            and _is_blank(ans.get(f.id))), None)
        if quotes and quote_field is not None:
            shaped, _ = _shape(quote_field, quotes[0], "plain")
            if shaped is not None:
                ans[quote_field.id] = shaped
            quotes = quotes[1:]
        if quotes:
            text = (text + "\n" + "\n".join("＞" + q for q in quotes)).strip()
        f = self._first_field(sec)
        if f is not None and text.strip() and _is_blank(ans.get(f.id)):
            shaped, _ = _shape(f, text, "plain")
            if shaped is not None:
                ans[f.id] = shaped

    # ── 扁平 view（給 put 的合併邏輯讀）↔ 實例（寫回）─────────────────
    def _flat_view(self, row: dict, template_id: str) -> Entry:
        addr = self._addressing(template_id)
        answers, colors, marks = {}, {}, {}
        if addr:
            _a, targets = self._instances_for(row, template_id, create=False)
            for old_fid, (i, new_fid) in addr["fields"].items():
                inst = targets[i] if i < len(targets) else None
                if not isinstance(inst, dict):
                    continue
                ans = inst.get("answers") or {}
                if new_fid in ans:
                    rev = {v: k for k, v in (addr["options"].get(old_fid) or {}).items()}
                    answers[old_fid] = _rename_val(ans[new_fid], rev)
                if new_fid in (inst.get("colors") or {}):
                    colors[old_fid] = inst["colors"][new_fid]
                mk = (inst.get("marks") or {}).get(new_fid)
                if isinstance(mk, dict):
                    marks[old_fid] = mk
        cm = row.get("closing_mark")
        if isinstance(cm, dict):
            marks["closing"] = cm
        prov = {"fields": marks}
        if row.get("source_text"):
            prov["source_text"] = row["source_text"]
        return Entry.from_row({"id": row["id"], "entry_date": row["entry_date"], "template_id": template_id,
                               "title": row.get("title", ""), "theme": row.get("theme", "letterpress"),
                               "layout": row.get("layout", "letter"), "answers": answers, "closing": row.get("closing", ""),
                               "field_colors": colors, "provenance": prov,
                               "created_at": row["created_at"], "updated_at": row["updated_at"]})

    def get_entry_for(self, day: date, template_id: str) -> Entry | None:
        """這一天、照這個組合看到的扁平 Entry（舊題目 id）；沒有這一天＝None。給 put 讀現況。"""
        row = self.day_row(day)
        return self._flat_view(row, template_id) if row is not None else None

    def write_entry_for(self, day: date, template_id: str, *, answers=None, closing=None, title=None,
                        theme=None, layout=None, provenance=None) -> tuple:
        """把這個組合的扁平答案／結語／標題寫進這一天那唯一的一篇（缺的積木補上；一天一篇）。回 (row, created)。"""
        row = self.day_row(day)
        created = row is None
        if created:
            row = self._new_row(day, template_id)
        pre = None if created else _clone(row)
        addr, targets = self._instances_for(row, template_id, create=True)
        row["template_id"] = template_id
        t = self.get_template(template_id)
        if t is not None:
            row.setdefault("closing_label", t.closing_label)
        if answers is not None and addr is not None:
            for old_fid, (i, new_fid) in addr["fields"].items():
                inst = targets[i]
                if old_fid in answers:
                    val = _rename_val(answers[old_fid], addr["options"].get(old_fid) or {})
                    inst.setdefault("answers", {})[new_fid] = val
        marks = provenance.get("fields") if isinstance(provenance, dict) else None
        if marks is not None and addr is not None:
            for old_fid, (i, new_fid) in addr["fields"].items():
                inst = targets[i]
                mk = marks.get(old_fid)
                if isinstance(mk, dict):
                    inst.setdefault("marks", {})[new_fid] = mk
                    inst["author"] = "ai"
                else:
                    (inst.get("marks") or {}).pop(new_fid, None)
            cm = marks.get("closing")
            if isinstance(cm, dict):
                row["closing_mark"] = cm
            src = provenance.get("source_text")
            if src:
                row["source_text"] = str(src)
        if closing is not None:
            row["closing"] = closing
        if title is not None:
            row["title"] = str(title)[:120]
        if theme is not None and theme in THEMES:
            row["theme"] = theme
        if layout is not None:
            row["layout"] = layout
        if pre is not None and self._should_snapshot(pre, self._row_chars(row)):
            self._snapshot(pre, "edit")
        row["updated_at"] = _stamp()
        self.touch_db()
        return row, created

    def create_entry(self, *, entry_date: date, template_id: str, title="", theme="letterpress", layout="letter",
                     answers=None, closing="", field_colors=None, provenance=None, created_at=None) -> Entry:
        """相容舊的扁平 API（匯入、測試用）：把扁平答案寫進那一天那一篇（一天一篇，同一天就接上去）。"""
        row, _created = self.write_entry_for(self.date_of(entry_date), template_id, answers=answers or {},
                                             closing=closing or "", title=title or None,
                                             theme=theme, layout=layout, provenance=provenance)
        if created_at:
            row["created_at"] = created_at
            self.touch_db()
        return self._flat_view(row, template_id)

    @staticmethod
    def date_of(value):
        return value if isinstance(value, date) else date.fromisoformat(str(value))

    def switch_entry(self, entry_id: int, template_id: str) -> dict | None:
        """換組合（CONTRACT 7.2 switch）：照新組合的順序把它的積木排到前面、缺的補空的；原本的每一塊都留著（排在後面）。答案一個都不動。"""
        row = self._row(entry_id)
        if row is None:
            return None
        pre = _clone(row)
        addr, targets = self._instances_for(row, template_id, create=True)
        if addr is None:
            return None
        front_ids = {id(inst) for inst in targets}
        rest = [inst for inst in row["instances"] if id(inst) not in front_ids]
        for inst in targets:
            inst.pop("hidden", None)                       # 回到新組合裡的積木：拿出來顯示
        for inst in rest:
            inst["hidden"] = True                          # 新組合沒有的：留著但不印（CONTRACT 2.3 的 hidden；換回去就出現）
        row["instances"] = targets + rest
        row["template_id"] = template_id
        t = self.get_template(template_id)
        if t is not None:
            row["closing_label"] = t.closing_label
        if self._should_snapshot(pre, self._row_chars(row)):
            self._snapshot(pre, "edit")
        row["updated_at"] = _stamp()
        self.touch_db()
        return row

    # ── 畫圖（吃實例清單；題組已刪＝降成純文字 §4.5）───────────────────
    def render_day(self, row: dict, *, layout=None, theme=None) -> RenderedDoc:
        t = self.get_template(row.get("template_id"))
        if t is None:
            return self._recovery_doc(row, layout=layout, theme=theme)
        norm = {**row, "date": row.get("entry_date"), "template": row.get("template_id")}
        if layout:
            norm["layout"] = layout
        if theme:
            norm["theme"] = theme
        return blocks_mod.entry_to_document(norm, self.block_sections(), template_name=t.name,
                                            closing_label=row.get("closing_label") or t.closing_label)

    def _recovery_doc(self, row: dict, *, layout=None, theme=None) -> RenderedDoc:
        answers: dict = {}
        for inst in row.get("instances") or []:
            if inst.get("hidden"):
                continue
            for fid, val in (inst.get("answers") or {}).items():
                answers[f"{inst.get('block')}-{inst.get('n', 1)}-{fid}"] = val
        e = Entry.from_row({"id": row["id"], "entry_date": row["entry_date"], "template_id": row.get("template_id") or "",
                            "title": row.get("title", ""), "theme": theme or row.get("theme", "letterpress"),
                            "layout": layout or row.get("layout", "letter"), "answers": answers,
                            "closing": row.get("closing", ""), "field_colors": {}, "provenance": {},
                            "created_at": row["created_at"], "updated_at": row["updated_at"]})
        return build_document(e, recovery_template(e))

    # ── 字數、歷史、垃圾桶（schema 2 的 row）────────────────────────────
    def _row_chars(self, row: dict) -> int:
        t = self.get_template(row.get("template_id"))
        kinds = {f.id: f.kind for f in t.field_map().values()} if t else {}
        n = len([c for c in to_plain(row.get("closing") or "") if not c.isspace()])
        secs = self.block_sections()
        for inst in row.get("instances") or []:
            sec = secs.get(inst.get("block"))
            fk = {f.id: f.kind for f in sec.fields} if sec else {}
            for fid, val in (inst.get("answers") or {}).items():
                if fk.get(fid) in TICK_KINDS:
                    continue
                if isinstance(val, list):
                    n += sum(len([c for c in to_plain(str(v)) if not c.isspace()]) for v in val)
                else:
                    n += len([c for c in to_plain(str(val)) if not c.isspace()])
        return n

    def row_word_count(self, row: dict) -> int:
        return self._row_chars(row)

    def _snapshot(self, row: dict, reason: str) -> None:
        rev_id = int(self.db["next_revision"])
        self.db["next_revision"] = rev_id + 1
        self.db["revisions"].append({
            "id": rev_id, "entry_id": row["id"], "entry_date": row.get("entry_date"), "title": row.get("title", ""),
            "template_id": row.get("template_id"), "char_count": self._row_chars(row), "reason": reason,
            "created_at": _stamp(), "row": _clone(row)})
        edits = [r for r in self.db["revisions"] if r["reason"] == "edit" and r["entry_id"] == row["id"]]
        if len(edits) > MAX_EDIT_REVISIONS:
            drop = {r["id"] for r in sorted(edits, key=lambda r: r["id"], reverse=True)[MAX_EDIT_REVISIONS:]}
            self.db["revisions"] = [r for r in self.db["revisions"] if r["id"] not in drop]
        self.touch_db()

    def _should_snapshot(self, pre_row: dict, new_len: int) -> bool:
        old_len = self._row_chars(pre_row)
        if old_len == 0:
            return False
        if new_len < old_len:
            return True
        mine = [r for r in self.db["revisions"] if r["entry_id"] == pre_row["id"]]
        if not mine:
            return True
        last = max(mine, key=lambda r: r["id"])
        age = (clock.now() - datetime.fromisoformat(last["created_at"])).total_seconds()
        return age >= SNAPSHOT_INTERVAL_SECONDS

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
        return [{k: r.get(k) for k in keys} for r in rows]

    def list_trash(self) -> list:
        live = {r["id"] for r in self._rows()}
        latest: dict = {}
        for r in self.db["revisions"]:
            if r["reason"] == "delete" and (r["entry_id"] not in latest or r["id"] > latest[r["entry_id"]]["id"]):
                latest[r["entry_id"]] = r
        keys = ("id", "entry_id", "entry_date", "title", "template_id", "char_count", "created_at")
        rows = sorted((r for eid, r in latest.items() if eid not in live), key=lambda r: r["id"], reverse=True)
        return [{k: r.get(k) for k in keys} for r in rows]

    def _rev_to_row(self, rev: dict) -> dict:
        """一個歷史版本 → schema 2 的 row。新版本直接存了 row；舊格式（schema 1，扁平 answers）照 §4.6 當場轉。"""
        if isinstance(rev.get("row"), dict):
            return _clone(rev["row"])
        old = {"id": rev["entry_id"], "entry_date": rev.get("entry_date"), "template_id": rev.get("template_id"),
               "title": rev.get("title", ""), "theme": rev.get("theme", "letterpress"),
               "layout": rev.get("layout", "letter"), "answers": rev.get("answers") or {},
               "closing": rev.get("closing", ""), "field_colors": rev.get("field_colors") or {},
               "provenance": rev.get("provenance") or {}, "created_at": rev.get("created_at"),
               "updated_at": rev.get("created_at")}
        tid = old["template_id"]
        mentry = self._addressing(tid)
        mig = self.content.migrate().get(tid)
        if mig is None and tid in (self.setup.get("templates") or {}):
            mig, _b = convert_mod.user_template_map(tid, self.setup["templates"][tid])
        conv = convert_mod.convert_entry(old, mig, self.block_sections(),
                                         closing_label=(self.get_template(tid).closing_label
                                                        if self.get_template(tid) else "給主的話"))
        return self._store_row(conv)

    def restore_revision(self, revision_id: int) -> dict | None:
        rev = next((r for r in self.db["revisions"] if r["id"] == revision_id), None)
        if rev is None:
            return None
        restored = self._rev_to_row(rev)
        current = self._row(rev["entry_id"])
        if current is not None:
            self._snapshot(current, "restore")
            current.clear()
            current.update(restored)
            current["id"] = rev["entry_id"]
            current["updated_at"] = _stamp()
        else:
            restored["id"] = rev["entry_id"]
            restored["updated_at"] = _stamp()
            self._rows().append(restored)
            self.db["next_entry"] = max(int(self.db["next_entry"]), rev["entry_id"] + 1)
        self.touch_db()
        return self._row(rev["entry_id"])

    def undelete_entry(self, entry_id: int) -> dict | None:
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
        return sum(1 for r in self._rows() if r.get("template_id") == template_id)

    def row_ai_fields(self, row: dict) -> list:
        out = []
        for inst in row.get("instances") or []:
            for fid, mk in (inst.get("marks") or {}).items():
                if isinstance(mk, dict) and mk.get("author") == "ai":
                    out.append(f"{inst.get('block')}-{inst.get('n', 1)}-{fid}")
        if isinstance(row.get("closing_mark"), dict) and row["closing_mark"].get("author") == "ai":
            out.append("closing")
        return sorted(out)

    def row_summary(self, row: dict, template_name: str | None = None) -> dict:
        t = self.get_template(row.get("template_id"))
        return {"id": row["id"], "date": row.get("entry_date"), "template": row.get("template_id"),
                "template_name": template_name or (t.name if t else row.get("template_id")),
                "title": row.get("title", ""), "layout": row.get("layout", "letter"),
                "theme": row.get("theme", "letterpress"), "chars": self._row_chars(row),
                "ai_fields": self.row_ai_fields(row), "updated_at": row.get("updated_at")}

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
        self._migrate_if_needed()          # 還原的是舊格式（schema 1）的話，馬上轉（§4.6）
        return info

    def delete_backup(self, name: str) -> dict:
        info = self._backup(name)
        self.store.save({}, key=f"backup-{info['slot']}")
        self.setup["backups"] = [b for b in self.setup["backups"] if b["name"] != name]
        self.touch_setup()
        return info

    # ── 匯出全部／匯入（原 backup.export_all／import_all；schema 2 存實例）─
    def export_all(self) -> dict:
        """「匯出全部」：format 是 EXPORT_FORMAT。entries 是 schema 2 的 row（實例）；envelope version 仍是 1（匯入用結構認）。"""
        layouts = []
        for x in self.all_layouts():
            src = self.layout_source(f"{x['id']}.html.j2")
            meta = {k: x[k] for k in ("name", "description", "tags", "default_theme", "card_paper")}
            layouts.append({"id": x["id"], "html": src or "", "meta": meta})
        return {"format": EXPORT_FORMAT, "version": EXPORT_VERSION, "exported_at": _stamp(),
                "entries": [_clone(r) for r in self.list_days(limit=100_000)],
                "templates": [template_dump(t) for t in self.all_templates()],
                "layouts": layouts, "preferences": self.prefs()}

    def _entry_to_convert(self, raw: dict, fresh_id: int) -> dict:
        """匯入的一列 → merge_day 吃的 convert-shape（date/template/instances…）。

        schema 2（有 instances）直接搬；schema 1（扁平）照 §4 轉（內建照對照、自己的題組照 user_template_map、刪掉的降純文字）。"""
        if isinstance(raw.get("instances"), list):
            conv = {"id": fresh_id, "date": raw.get("entry_date"), "template": raw.get("template_id"),
                    "title": raw.get("title", ""), "theme": raw.get("theme", "letterpress"),
                    "layout": raw.get("layout", "letter"), "instances": _clone(raw["instances"]),
                    "closing": raw.get("closing", ""), "closing_label": raw.get("closing_label", "給主的話"),
                    "source_text": raw.get("source_text", ""),
                    "created_at": raw.get("created_at") or _stamp(), "updated_at": raw.get("updated_at") or _stamp()}
            if isinstance(raw.get("closing_mark"), dict):
                conv["closing_mark"] = raw["closing_mark"]
            return conv
        tid = raw.get("template_id")
        mig = self.content.migrate().get(tid)
        if mig is None and tid in (self.setup.get("templates") or {}):
            self._register_user_blocks(tid)
            mig, _b = convert_mod.user_template_map(tid, self.setup["templates"][tid])
        t = self.get_template(tid)
        src = {"id": fresh_id, "entry_date": raw.get("entry_date"), "template_id": tid,
               "title": raw.get("title", ""), "theme": raw.get("theme", "letterpress"),
               "layout": raw.get("layout", "letter"), "answers": raw.get("answers") or {},
               "closing": raw.get("closing", ""), "field_colors": raw.get("field_colors") or {},
               "provenance": raw.get("provenance") or {},
               "created_at": raw.get("created_at") or _stamp(), "updated_at": raw.get("updated_at") or _stamp()}
        conv = convert_mod.convert_entry(src, mig, self.block_sections(),
                                         closing_label=(t.closing_label if t else "給主的話"))
        conv["id"] = fresh_id
        return conv

    def _row_to_convert(self, row: dict) -> dict:
        out = _clone(row)
        out["date"] = out.pop("entry_date", None)
        out["template"] = out.pop("template_id", None)
        return out

    def _store_merged(self, existing_row: dict | None, merged: dict) -> None:
        """merge_day 的結果（convert-shape）→ 存進主檔：有現成那一天就換掉它的內容（保留它的編號），沒有就新增；併掉的舊編號記進 entry_alias。"""
        store = self._store_row(merged)
        if existing_row is not None:
            rid = existing_row["id"]
            existing_row.clear()
            existing_row.update(store)
            existing_row["id"] = rid
            surviving = rid
        else:
            self._rows().append(store)
            surviving = store["id"]
        for old in merged.get("merged_from") or []:
            self.db.setdefault("entry_alias", {})[str(old)] = surviving
        self.touch_db()

    def import_all(self, document: dict, *, replace: bool = False) -> dict:
        if not is_export(document):
            raise DiaryError(f"這不是每日日記「匯出全部」的檔案（format 要是 {EXPORT_FORMAT}）。")
        self.snapshot("before-import")
        counts = {"entries": 0, "templates": 0, "layouts": 0, "skipped_entries": 0}
        if replace:
            for r in list(self.list_days(limit=100_000)):
                self.delete_entry(r["id"])
        # 題組先匯入：這樣自己存過的題組的日記才找得到它的積木（schema 1 → 實例要靠對照）
        for tpl in document.get("templates", []) or []:
            if not isinstance(tpl, dict) or not tpl.get("id") or not _ID_RE.match(str(tpl.get("id"))):
                continue
            try:
                self.save_template(parse_template(tpl))
            except ValueError:
                continue
            counts["templates"] += 1
        existing = {(r.get("entry_date"), r.get("title", ""), r.get("template_id")) for r in self.list_days(100_000)}
        # 照日期分組，一天一篇：同一天的好幾篇照 §4.4 併成一篇（不是直接 extend，避免 (block,n) 相撞、也不丟結語）
        groups: dict = {}
        order: list = []
        fresh = int(self.db["next_entry"])
        for raw in document.get("entries", []) or []:
            if not isinstance(raw, dict):
                counts["skipped_entries"] += 1
                continue
            key = (raw.get("entry_date"), raw.get("title", ""), raw.get("template_id"))
            if key in existing:
                counts["skipped_entries"] += 1
                continue
            try:
                date.fromisoformat(str(raw["entry_date"]))
                if not isinstance(raw.get("template_id"), str) or not raw["template_id"]:
                    raise ValueError("template_id")
                if not isinstance(raw.get("instances"), list):
                    for k in ("answers", "field_colors", "provenance"):
                        if raw.get(k) is not None and not isinstance(raw[k], dict):
                            raise ValueError(k)
                conv = self._entry_to_convert(raw, fresh)
                fresh += 1
            except (KeyError, ValueError, TypeError):
                counts["skipped_entries"] += 1
                continue
            day_iso = raw["entry_date"]
            if day_iso not in groups:
                groups[day_iso] = []
                order.append(day_iso)
            groups[day_iso].append(conv)
            counts["entries"] += 1
            existing.add(key)
        self.db["next_entry"] = fresh
        for day_iso in order:
            existing_row = self.day_row(date.fromisoformat(day_iso))
            full = ([self._row_to_convert(existing_row)] if existing_row is not None else []) + groups[day_iso]
            merged = convert_mod.merge_day(full) if len(full) > 1 else full[0]
            self._store_merged(existing_row, merged)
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
