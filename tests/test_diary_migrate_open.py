# -*- coding: utf-8 -*-
"""Phase 2A（live）：第一次打開就遷移（schema 1 → 2，CONTRACT §4.1）。

全部假資料。驗：先整本備份再轉、備份寫不進去就不轉、只轉一次（idempotent）、什麼都不丟（round-trip）、
同一天多篇併成一篇（§4.4）、舊編號照 entry_alias 找得到那一天、可逆（備份就是 schema 1 的原樣）。"""

import json
import os

import pytest

from conftest import PACKS, load_module

M = load_module("diary")
CONTENT = M.Content(os.path.join(PACKS, "diary", "content"))


class MemStore:
    def __init__(self, fail_on=()):
        self.data = {}
        self.fail_on = fail_on

    def load(self, default=None, key=None):
        raw = self.data.get(key)
        return default if raw is None else json.loads(raw)

    def save(self, data, key=None):
        if any((key or "").startswith(p) for p in self.fail_on):
            raise OSError("boom")
        self.data[key] = json.dumps(data, ensure_ascii=False)


def _schema1_row(eid, day, tid, answers, title="", closing="", provenance=None):
    return {"id": eid, "entry_date": day, "template_id": tid, "title": title, "theme": "letterpress",
            "layout": "letter", "answers": answers, "closing": closing, "field_colors": {},
            "provenance": provenance or {}, "created_at": f"2026-10-0{eid}T08:00:00",
            "updated_at": f"2026-10-0{eid}T09:00:00"}


def seeded_old_db(rows):
    store = MemStore()
    store.save({"schema": 1, "entries": rows, "revisions": [], "next_entry": len(rows) + 1,
                "next_revision": 1})
    store.save({"schema": 1, "preferences": {}, "templates": {}, "layouts": {}, "hidden_templates": [],
                "hidden_layouts": [], "seeded": ["jot", "three-lines", "quick-checkin"], "backups": [],
                "vocab": {}}, key="setup")
    return store


# ── 第一次打開：先備份再轉 ────────────────────────────────────────────

def test_first_open_backs_up_then_converts_to_schema_2():
    rows = [_schema1_row(1, "2026-10-01", "jot", {"notes": ["第一則", "第二則"]}, title="舊標題")]
    store = seeded_old_db(rows)
    before = store.load(None)                                 # schema 1 的原樣（還沒轉）
    assert before["schema"] == 1

    book = M.Book(store, CONTENT)                             # 打開就遷移
    assert book.db["schema"] == 2
    # 整本備份在轉之前就做了（名字帶 before-blocks），而且備份內容＝原本的 schema 1
    backs = [b for b in book.setup["backups"] if "before-blocks" in b["name"]]
    assert len(backs) == 1
    backup = store.load(None, key=f"backup-{backs[0]['slot']}")
    assert backup["schema"] == 1 and backup["entries"][0]["answers"]["notes"] == ["第一則", "第二則"]
    # 轉成實例、什麼都沒掉
    entry = book.db["entries"][0]
    assert "instances" in entry and "answers" not in entry
    notes = next(i for i in entry["instances"] if i["block"] == "notes-list")
    assert notes["answers"]["notes"] == ["第一則", "第二則"]
    assert entry["title"] == "舊標題"
    assert book.db["migration"]["old_entries"] == 1 and book.db["migration"]["new_entries"] == 1


def test_backup_failure_aborts_and_leaves_schema_1():
    rows = [_schema1_row(1, "2026-10-01", "jot", {"notes": ["x"]})]
    store = seeded_old_db(rows)
    store.fail_on = ("backup-",)                              # 備份寫不進去
    with pytest.raises(M.DiaryError):
        M.Book(store, CONTENT)
    assert store.load(None)["schema"] == 1                    # 沒轉：維持 schema 1


def test_migration_is_idempotent():
    rows = [_schema1_row(1, "2026-10-01", "jot", {"notes": ["一"]})]
    store = seeded_old_db(rows)
    M.Book(store, CONTENT)                                    # 第一次：轉
    n_backups = len(store.load(None, key="setup")["backups"])
    snap = json.dumps(store.load(None), ensure_ascii=False)
    M.Book(store, CONTENT)                                    # 第二次：schema 2 → 不動
    assert len(store.load(None, key="setup")["backups"]) == n_backups
    assert json.dumps(store.load(None), ensure_ascii=False) == snap


def test_round_trip_every_old_answer_survives_render():
    rows = [_schema1_row(1, "2026-10-01", "three-lines", {"fact": "下雨", "feel": "平靜", "thanks": "有傘可借"})]
    store = seeded_old_db(rows)
    book = M.Book(store, CONTENT)
    d = M.Diary(book)
    text = d.show(id=1)[0]["entries"][0]["text"]
    assert "下雨" in text and "平靜" in text and "有傘可借" in text


# ── 同一天多篇 → 一篇（§4.4）──────────────────────────────────────────

def test_multi_entry_day_merges_and_old_ids_still_resolve():
    rows = [
        _schema1_row(1, "2026-10-01", "jot", {"notes": ["隨手記的一句"]}, closing="結語甲"),
        _schema1_row(2, "2026-10-01", "three-lines", {"fact": "整理進三行"}, title="乙標題", closing="結語乙"),
    ]
    store = seeded_old_db(rows)
    book = M.Book(store, CONTENT)
    # 一天一篇：10-01 只剩一篇
    assert len([r for r in book.db["entries"] if r["entry_date"] == "2026-10-01"]) == 1
    merged = book.day_row(M.Book.date_of("2026-10-01"))
    blocks = [i["block"] for i in merged["instances"]]
    assert "notes-list" in blocks and "three-lines-three" in blocks       # 兩篇的積木都在
    assert merged["id"] == 1 and book.db["entry_alias"].get("2") == 1       # 用最小編號、舊編號 2 → 1
    # 第一個不空的結語留著；另一篇的結語變一塊 note，什麼都沒掉
    assert merged["closing"] == "結語甲"
    assert any(i["block"] == "note" and i.get("answers", {}).get("text") == "結語乙" for i in merged["instances"])
    # 舊編號 #2 照 alias 找得到這一天
    d = M.Diary(book)
    assert d.show(id=2)[0]["entries"][0]["id"] == 1
    text = d.show(id=1)[0]["entries"][0]["text"]
    assert "隨手記的一句" in text and "整理進三行" in text


def test_backup_restore_of_schema1_backup_reconverts():
    rows = [_schema1_row(1, "2026-10-01", "jot", {"notes": ["原始"]})]
    store = seeded_old_db(rows)
    book = M.Book(store, CONTENT)
    name = next(b["name"] for b in book.setup["backups"] if "before-blocks" in b["name"])
    book.restore_backup(name)                                 # 還原 schema 1 的備份 → 馬上再轉
    assert book.db["schema"] == 2
    notes = next(i for i in book.day_row(M.Book.date_of("2026-10-01"))["instances"] if i["block"] == "notes-list")
    assert notes["answers"]["notes"] == ["原始"]
