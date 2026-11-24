# -*- coding: utf-8 -*-
"""Gate 2 回歸：同一天由多次寫入（多個組合）組裝時，實例身分不能跨組合相撞（#1/#3 的根因）。

積木 id 會跨組合共用（v1.json：notes-list 在 jot 與 free-bullets、thanks-list 在 4 個組合、prayer-list 在 3 個）。
定址要照「來源組合（tpl）」解，不能只靠 (block, n) 的 n==k——否則 put／overwrite／show／export 會打到別次寫入的那一塊，
造成無聲蓋寫、資料讀不到。全部假資料。"""

import json
import os

from conftest import PACKS, load_module

M = load_module("diary")
CONTENT = M.Content(os.path.join(PACKS, "diary", "content"))
from datetime import date   # noqa: E402


class MemStore:
    def __init__(self):
        self.data = {}

    def load(self, default=None, key=None):
        raw = self.data.get(key)
        return default if raw is None else json.loads(raw)

    def save(self, data, key=None):
        self.data[key] = json.dumps(data, ensure_ascii=False)


def _s1row(eid, day, tid, answers, closing=""):
    return {"id": eid, "entry_date": day, "template_id": tid, "title": "", "theme": "letterpress",
            "layout": "letter", "answers": answers, "closing": closing, "field_colors": {},
            "provenance": {}, "created_at": f"2026-10-0{eid}T08:00:00", "updated_at": f"2026-10-0{eid}T09:00:00"}


def _book(entries):
    st = MemStore()
    st.save({"schema": 1, "entries": entries, "revisions": [], "next_entry": len(entries) + 1,
             "next_revision": 1})
    st.save({"schema": 1, "preferences": {}, "templates": {}, "layouts": {}, "hidden_templates": [],
             "hidden_layouts": [], "seeded": ["jot", "free-bullets"], "backups": [], "vocab": {}}, key="setup")
    return M.Book(st, CONTENT)


def _no_dup_block_n(row):
    seen = set()
    for i in row["instances"]:
        k = (i["block"], i["n"])
        assert k not in seen, f"duplicate (block,n): {k}"
        seen.add(k)


# ── #1：遷移後的合併日，共用積木 id 讀/寫不相撞 ──────────────────────────

def test_migrated_merged_day_shared_block_reads_and_writes_do_not_collide():
    b = _book([_s1row(1, "2026-10-01", "jot", {"notes": ["JOT 的"]}),
               _s1row(2, "2026-10-01", "free-bullets", {"bullets": ["FREE 的"]})])
    day = date(2026, 10, 1)
    _no_dup_block_n(b.day_row(day))
    # 兩個組合各讀各的（都有 notes-list 這塊積木，但來源不同）
    assert b.get_entry_for(day, "jot").answers.get("notes") == ["JOT 的"]
    assert b.get_entry_for(day, "free-bullets").answers.get("bullets") == ["FREE 的"]
    # 寫 free-bullets 不動到 jot 那一塊
    b.write_entry_for(day, "free-bullets", answers={"bullets": ["FREE 改了"]})
    assert b.get_entry_for(day, "jot").answers.get("notes") == ["JOT 的"]
    assert b.get_entry_for(day, "free-bullets").answers.get("bullets") == ["FREE 改了"]


# ── #1 的新寫入路徑：純 schema 2，jot 然後 free-bullets 同一天 → 兩塊獨立的 notes-list ──

def test_fresh_write_same_day_two_composes_keep_independent_shared_blocks():
    b = M.Book(MemStore(), CONTENT, seed=True)
    d = M.Diary(b)
    d.put(date_="2026-10-02", template="jot", payload_raw="隨手一句", merge="fill")
    d.put(date_="2026-10-02", template="free-bullets", payload_raw='{"answers": {"bullets": ["片段一"]}}',
          merge="fields")
    row = b.day_row(date(2026, 10, 2))
    _no_dup_block_n(row)
    notes = [i for i in row["instances"] if i["block"] == "notes-list"]
    assert len(notes) == 2 and {i["tpl"] for i in notes} == {"jot", "free-bullets"}
    assert b.get_entry_for(date(2026, 10, 2), "jot").answers.get("notes") == ["隨手一句"]
    assert b.get_entry_for(date(2026, 10, 2), "free-bullets").answers.get("bullets") == ["片段一"]


# ── #3：v1 匯入，同一天兩篇共用積木 → 併成一篇、不重複 (block,n)、別名/結語都在 ──

def test_v1_import_same_day_merges_without_collision_and_keeps_closing():
    b = M.Book(MemStore(), CONTENT, seed=True)
    doc = {"format": "synox.diary.export", "version": 1, "entries": [
        _s1row(1, "2026-10-03", "jot", {"notes": ["匯入 JOT"]}, closing="結語甲"),
        _s1row(2, "2026-10-03", "free-bullets", {"bullets": ["匯入 FREE"]}, closing="結語乙")],
        "templates": [], "layouts": []}
    counts = b.import_all(doc, replace=False)
    assert counts["entries"] == 2
    days = [r for r in b.db["entries"] if r["entry_date"] == "2026-10-03"]
    assert len(days) == 1                                   # 併成一篇
    row = days[0]
    _no_dup_block_n(row)                                    # 沒有重複的 (block,n)
    assert row.get("merged_from") and b.db["entry_alias"]   # 別名／merged_from 有填
    # 第一個不空的結語留著，第二篇的結語變一塊 note（沒丟）
    assert row["closing"] == "結語甲"
    assert any(i["block"] == "note" and i.get("answers", {}).get("text") == "結語乙" for i in row["instances"])
    # 兩篇內容各自讀得到
    assert b.get_entry_for(date(2026, 10, 3), "jot").answers.get("notes") == ["匯入 JOT"]
    assert b.get_entry_for(date(2026, 10, 3), "free-bullets").answers.get("bullets") == ["匯入 FREE"]


# ── 邊界（judge OK）：同一天同一個組合寫兩次（舊資料）→ 兩塊都留著，第一塊可定址 ──

def test_same_template_twice_in_a_day_keeps_both_first_addressable():
    b = _book([_s1row(1, "2026-10-04", "jot", {"notes": ["第一篇"]}),
               _s1row(2, "2026-10-04", "jot", {"notes": ["第二篇"]})])
    row = b.day_row(date(2026, 10, 4))
    _no_dup_block_n(row)
    notes = [i for i in row["instances"] if i["block"] == "notes-list"]
    assert len(notes) == 2                                  # 兩塊都留著（什麼都沒丟）
    # jot 的第 1 個 notes-list 可定址（第一篇）；兩塊都在日記畫面上
    assert b.get_entry_for(date(2026, 10, 4), "jot").answers.get("notes") == ["第一篇"]
    text = M.Diary(b).show(id=row["id"])[0]["entries"][0]["text"]
    assert "第一篇" in text and "第二篇" in text


# ── P1：遷移前也備份設定檔 ─────────────────────────────────────────────

def test_setup_is_backed_up_before_migration():
    st = MemStore()
    st.save({"schema": 1, "entries": [_s1row(1, "2026-10-05", "jot", {"notes": ["x"]})],
             "revisions": [], "next_entry": 2, "next_revision": 1})
    st.save({"schema": 1, "preferences": {}, "templates": {}, "layouts": {}, "hidden_templates": [],
             "hidden_layouts": [], "seeded": ["jot"], "backups": [], "vocab": {}}, key="setup")
    pre = st.load(None, key="setup")
    b = M.Book(st, CONTENT)
    info = next(x for x in b.setup["backups"] if "before-blocks" in x["name"])
    setup_backup = st.load(None, key=f"backup-{info['slot']}-setup")
    assert setup_backup is not None
    assert setup_backup.get("seeded") == pre["seeded"] and setup_backup.get("templates") == pre["templates"]
    assert "blocks" not in setup_backup or not setup_backup["blocks"]   # 轉之前還沒登記積木
