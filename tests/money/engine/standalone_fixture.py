"""測試用的「單機版帳本（資料庫版本 36）」：不靠單機版，用這個工具自己的引擎記一本假帳，再改成單機版的樣子。

兩邊的資料表只差三件事（計畫第 6 節；實際比對過單機版 0.19.1 建的帳本）：
- 類別沒有 system_key 欄（也沒有它的唯一索引）；
- 兩個用途代號不一樣——真的舊代號只以雜湊放在 standalone_import.OLD_BUCKETS（去識別化），測試用假的舊代號
  OLD_GIVING／OLD_SAVING，並用 `patched_old_buckets` 換掉對照表；
- 設定少幣別與時差、多 review.model 與 import.*；user_version 是 36。
另外可以加上單機版雲端同步留下的狀態表與觸發器（with_sync=True）。

資料一律是假的（「範例便當店」「現金」「120」）。今天 2037-10-10。
"""
from __future__ import annotations

import json
import shutil
import sqlite3

from money_engine import db
from money_engine.services import (cards, ingest, moves, plans, recurring, refdata, standalone_import)

OLD_GIVING, OLD_SAVING = "oldgive", "oldsave"           # 假的舊代號
FAKE_OLD = {OLD_GIVING: "giving", OLD_SAVING: "saving"}


def patched_old_buckets(monkeypatch):
    monkeypatch.setattr(standalone_import, "OLD_BUCKETS",
                        {standalone_import._hash(old): new for old, new in FAKE_OLD.items()})


def record_book(conn) -> None:
    """一本有各種東西的假帳：薪水、支出、刷卡、轉進綁用途的帳戶、期計畫、固定項目、額度挪用、信用卡帳單。"""
    ingest.run(conn, {"source_ref": "chat:1:1", "records": [
        {"type": "income", "amount": 50000, "desc": "薪水", "category": "薪資", "date": "2037-10-05", "account": "生活帳戶"},
        {"type": "expense", "amount": 120, "desc": "範例便當", "date": "2037-10-08", "time": "12:10"},
        {"type": "expense", "amount": 5000, "desc": "範例捐款", "category": "定期捐款", "date": "2037-10-06"},
        {"type": "expense", "amount": 900, "desc": "範例火鍋", "date": "2037-10-07", "account": "範例 Demo"}]},
        actor="synox:telegram")
    with db.write(conn, actor="test") as w:
        refdata.update_account(w, refdata.resolve_account(conn, "存錢帳戶")["id"], bucket="saving")
    ingest.run(conn, {"records": [{"type": "transfer", "amount": 3000, "from": "生活帳戶", "to": "存錢帳戶",
                                   "purpose": "saving", "date": "2037-10-07"}]}, actor="test")
    with db.write(conn, actor="test") as w:
        plans.set_plan(w, "2037-10", income_expected=50000,
                       buckets={"giving": 5000, "fixed": 12000, "saving": 5000, "living": 15000, "invest": 5000, "debt": 0})
    with db.write(conn, actor="test") as w:
        recurring.add(w, name="範例房租", kind="expense", amount=8000, day_of_month=6, category="房租")
        recurring.post(w)
    with db.write(conn, actor="test") as w:
        moves.move(w, from_bucket="saving", to_bucket="giving", amount=500)
    with db.write(conn, actor="test") as w:
        cards.save_statement(w, card="範例 Demo", closing_date="2037-10-08", due_date="2037-10-23", total=900,
                             lines=[{"date": "2037-10-07", "desc": "範例火鍋店", "amount": 900}])


def downgrade(src_path, dest_path, *, with_sync: bool = False, version: int = standalone_import.VERSION) -> None:
    """把這個工具的帳本複製一份，改成單機版的樣子。"""
    shutil.copyfile(src_path, dest_path)
    c = sqlite3.connect(str(dest_path), isolation_level=None)
    try:
        c.execute("PRAGMA foreign_keys = OFF")
        c.execute("BEGIN")
        standalone_import._rename_buckets(c, {new: old for old, new in FAKE_OLD.items()})
        for aid, before, after in c.execute("SELECT id, before, after FROM audit_log WHERE entity = 'categories'").fetchall():
            out = []
            for text in (before, after):
                if text:
                    data = json.loads(text)
                    data.pop("system_key", None)
                    text = json.dumps(data, ensure_ascii=False)
                out.append(text)
            c.execute("UPDATE audit_log SET before = ?, after = ? WHERE id = ?", (out[0], out[1], aid))
        c.execute("DROP INDEX ux_category_system_key")
        c.execute("ALTER TABLE categories DROP COLUMN system_key")
        c.execute("DELETE FROM settings WHERE key LIKE 'currency.%' OR key = 'tz_offset'")
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('review.model', '\"範例模型\"')")
        c.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('import.sample', '\"範例\"')")
        if with_sync:
            c.execute("CREATE TABLE _csk_meta(k TEXT PRIMARY KEY, v TEXT)")
            c.execute("INSERT INTO _csk_meta VALUES ('device', '範例裝置')")
            c.execute("INSERT INTO meta (key, value) VALUES ('device_seq', 3)")
            c.execute("CREATE TRIGGER trg_sample_sync AFTER UPDATE ON transactions BEGIN "
                      "INSERT OR REPLACE INTO _csk_meta VALUES ('dirty', NEW.id); END")
        c.execute(f"PRAGMA user_version = {int(version)}")
        c.execute("COMMIT")
    finally:
        c.close()
