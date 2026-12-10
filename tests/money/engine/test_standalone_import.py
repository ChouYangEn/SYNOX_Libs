"""單機版帳本（資料庫版本 36）轉成這個工具的帳本（計畫 G03、第 6 節；風險 R2、R3）。

做法：用 standalone_fixture 記一本假帳 → 改成單機版的樣子（假的舊用途代號）→ book.preview／import_from。
- 轉換後各項數字跟原本那本一模一樣（各用途實際數字、計畫、錢包、帳戶餘額、筆數）；
- 撤銷舊批次可以、撤銷後不會冒出舊代號；同一個 source_ref 重送回「已記過」；
- 壞檔、太舊、太新的單機版帳本回白話，現在這本帳不動；轉換中途出錯也整個放棄；
- 單機版雲端同步留下的狀態表與觸發器拿掉；收據檔照位置複製，缺的列出來；
- 每種會存 payload_hash 的 ingest 紀錄，算出來的值跟單機版 0.19.1 算的一樣（R2）。
今天 2037-10-10。
"""
import json
import sqlite3

import pytest

from money_engine import db
from money_engine.errors import InvalidInput
from money_engine.schemas import IngestPayload
from money_engine.services import (balances, batches, book, ingest, plans, refdata, standalone_import, stats,
                                   transactions as tx, wallet)

from .standalone_fixture import FAKE_OLD, OLD_GIVING, OLD_SAVING, downgrade, patched_old_buckets, record_book


def numbers(conn):
    s = stats.period_summary(conn, "2037-10")
    w = wallet.summary(conn)
    return {"actual": s["allocation"]["actual"], "plan": plans.get(conn, "2037-10")["buckets"],
            "wallet": {k: w[k] for k in ("balance", "free") if k in w},
            "accounts": {a["name"]: a["balance"] for a in balances.overview(conn)["accounts"]},
            "count": conn.execute("SELECT COUNT(*) FROM transactions WHERE status = 'active'").fetchone()[0]}


@pytest.fixture
def old_book(home, monkeypatch):
    """原本那本（這個工具的）→ 它的數字；以及改成單機版樣子的那個檔（放在帳本的檔案資料夾裡）。"""
    patched_old_buckets(monkeypatch)
    src = home / "原本"
    src.mkdir()
    c = db.connect(src / "book.db")
    record_book(c)
    expected = numbers(c)
    c.close()
    downgrade(src / "book.db", home / "舊帳本.db")
    return {"path": home / "舊帳本.db", "expected": expected, "src": src / "book.db"}


def test_preview_reports_and_changes_nothing(conn, old_book):
    before = book.describe(conn)
    r = book.preview(conn, "舊帳本.db")
    c = r["converted"]
    assert c["kind"] == "standalone" and c["from_version"] == 36
    assert sorted(b["to"] for b in c["buckets"]) == ["giving", "saving"]
    assert c["system_keys"]["matched"] >= 20
    assert set(c["settings"]["added"]) >= {"currency.code", "tz_offset"}
    assert "review.model" in c["settings"]["dropped"] and "import.sample" in c["settings"]["dropped"]
    assert r["incoming"]["transactions"] == old_book["expected"]["count"]
    assert book.describe(conn) == before                                      # 只檢查，什麼都沒動
    assert not list((book._tmp_dir()).iterdir())                             # 暫存的副本清掉了
    raw = sqlite3.connect(str(old_book["path"]))
    assert raw.execute("PRAGMA user_version").fetchone()[0] == 36             # 原檔不動
    raw.close()


def test_converted_numbers_are_identical(conn, old_book):
    r = book.import_from(conn, "舊帳本.db")
    assert r["converted"]["kind"] == "standalone" and r["converted"]["opens"] is True
    assert conn.execute("PRAGMA user_version").fetchone()[0] == len(db.MIGRATIONS)
    assert numbers(conn) == old_book["expected"]
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert refdata.system_category(conn, "salary")["name"] == "薪資"
    assert conn.execute("SELECT value FROM meta WHERE key = 'imported_standalone_version'").fetchone()[0] == 36


def test_no_old_bucket_ids_anywhere_after_conversion(conn, old_book):
    """R3：轉完之後整本帳（每一張表的每一欄，含 audit 的快照）找不到舊代號。"""
    book.import_from(conn, "舊帳本.db")
    assert standalone_import.leftovers(conn, FAKE_OLD) == []
    assert {r[0] for r in conn.execute("SELECT id FROM buckets")} >= {"giving", "saving"}
    for table in [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]:
        for row in conn.execute(f'SELECT * FROM "{table}"'):
            text = json.dumps(list(row), ensure_ascii=False, default=str)
            assert f'"{OLD_GIVING}"' not in text and f'"{OLD_SAVING}"' not in text, table


def test_old_batches_can_be_reverted_and_stay_on_new_ids(conn, old_book):
    book.import_from(conn, "舊帳本.db")
    results = []
    for b in batches.recent(conn, 30):
        try:
            with db.write(conn, actor="test") as w:
                batches.revert(w, b["id"])
            results.append("ok")
        except Exception as e:                                                 # 有些批次會被正確擋下（後來有人在用）
            results.append(type(e).__name__)
    assert "ok" in results
    assert not {r[0] for r in conn.execute("SELECT id FROM buckets")} & set(FAKE_OLD)
    assert standalone_import.leftovers(conn, FAKE_OLD) == []
    assert not set(plans.get(conn, "2037-10")["buckets"]) & set(FAKE_OLD)


def test_replaying_the_same_message_is_still_recognised(conn, old_book):
    book.import_from(conn, "舊帳本.db")
    out = ingest.run(conn, {"source_ref": "chat:1:1", "records": [
        {"type": "income", "amount": 50000, "desc": "薪水", "category": "薪資", "date": "2037-10-05", "account": "生活帳戶"},
        {"type": "expense", "amount": 120, "desc": "範例便當", "date": "2037-10-08", "time": "12:10"}]}, actor="synox:telegram")
    assert out["summary"]["replayed"] == 2 and out["summary"]["new"] == 0


def test_sync_leftovers_are_removed(conn, old_book, home):
    downgrade(old_book["src"], home / "同步過的.db", with_sync=True)
    r = book.import_from(conn, "同步過的.db")
    assert r["converted"]["sync_dropped"] == {"triggers": 1, "tables": 1, "meta": 1}
    assert not conn.execute("SELECT 1 FROM sqlite_master WHERE type IN ('trigger', 'table') AND name LIKE '\\_csk\\_%' ESCAPE '\\' "
                            "OR type = 'trigger'").fetchall()
    assert [r[0] for r in conn.execute("SELECT key FROM meta WHERE key LIKE 'device%'")] == []


@pytest.mark.parametrize("version, words", [(35, "比較舊的單機版"), (37, "只認得 36")])
def test_wrong_versions_are_refused_and_nothing_changes(conn, old_book, home, version, words):
    downgrade(old_book["src"], home / "別的版本.db", version=version)
    before = book.describe(conn)
    with pytest.raises(InvalidInput) as e:
        book.import_from(conn, "別的版本.db")
    assert words in e.value.message
    assert book.describe(conn) == before and not list(book.archive_dir().iterdir())


def test_a_failed_check_gives_up_and_keeps_the_current_book(conn, old_book, monkeypatch):
    calls = {"n": 0}
    real = standalone_import.snapshot

    def lying(c, mapping=None):
        calls["n"] += 1
        out = real(c, mapping)
        if calls["n"] == 2:
            out["by_kind"] = {"expense": -1}                                  # 假裝轉換後數字變了
        return out
    monkeypatch.setattr(standalone_import, "snapshot", lying)
    before = book.describe(conn)
    with pytest.raises(InvalidInput) as e:
        book.import_from(conn, "舊帳本.db")
    assert "對不起來" in e.value.message
    assert book.describe(conn) == before and not list(book._tmp_dir().iterdir())


def test_missing_system_categories_are_added_inactive(conn, old_book, home):
    c = sqlite3.connect(str(old_book["path"]))
    c.execute("UPDATE categories SET name = '範例改過名的薪水' WHERE name = '薪資'")
    c.commit()
    c.close()
    r = book.import_from(conn, "舊帳本.db")
    assert "薪資" in r["converted"]["system_keys"]["added"]
    assert refdata.system_category(conn, "salary") is None                    # 補的是停用的：照「沒有」處理（B11）
    assert conn.execute("SELECT active FROM categories WHERE system_key = 'salary'").fetchone()[0] == 0


def test_attachments_are_copied_and_missing_ones_listed(conn, old_book, home):
    c = sqlite3.connect(str(old_book["path"]))
    tid = c.execute("SELECT id FROM transactions LIMIT 1").fetchone()[0]
    for rel in ("2037/10/aaaa.png", "2037/10/bbbb.png"):
        c.execute("INSERT INTO attachments (txn_id, sha256, path, mime, original_name, size, created_at) VALUES "
                  "(?, ?, ?, 'image/png', '範例.png', 3, '2037-10-08T12:00:00')", (tid, rel[-9:-4] * 8, rel))
    c.commit()
    c.close()
    moved = home / "搬家"                                                      # .db 跟舊的 attachments/ 放在同一個資料夾
    (moved / "attachments" / "2037" / "10").mkdir(parents=True)
    old_book["path"].rename(moved / "舊帳本.db")
    (moved / "attachments" / "2037" / "10" / "aaaa.png").write_bytes(b"abc")
    dry = book.preview(conn, "搬家/舊帳本.db")["attachments"]
    assert (dry["total"], dry["found"], dry["copied"], dry["missing_count"]) == (2, 1, 0, 1)
    r = book.import_from(conn, "搬家/舊帳本.db")["attachments"]
    assert (r["copied"], r["missing"]) == (1, ["2037/10/bbbb.png"])
    assert (book.paths.data_dir() / "attachments" / "2037" / "10" / "aaaa.png").read_bytes() == b"abc"


def test_the_real_table_has_two_hashed_old_ids_only():
    """真的舊代號只放雜湊（不把個人用語寫進 repo）：兩個，分別換成 giving、saving。"""
    table = standalone_import.OLD_BUCKETS
    assert sorted(table.values()) == ["giving", "saving"]
    assert all(len(k) == 24 and int(k, 16) >= 0 for k in table)


# ---------------------------------------------------------------- R2：payload_hash 跟單機版一樣

# 值是單機版 0.19.1 用同樣的紀錄算出來的（它的 schemas＋transactions.payload_hash）；只放前 24 碼（整串 32 碼會被隱私檢查當成 id）。
R2_SAMPLES = [
    ({"type": "expense", "amount": 120, "date": "2030-01-14", "time": "12:10", "desc": "範例便當", "category": "午餐",
      "account": "現金", "merchant": "範例便當店", "items": [{"name": "雞腿", "amount": 120, "qty": 1}]},
     "2854ce04fd3002f7bc6212c1"),
    ({"type": "income", "amount": 32000, "date": "2030-01-05", "desc": "薪水", "category": "薪資", "account": "生活帳戶"},
     "bc54b023e742747831b9aab0"),
    ({"type": "transfer", "amount": 3000, "date": "2030-01-06", "from": "生活帳戶", "to": "存錢帳戶", "purpose": "saving"},
     "85594d5a9902c9934535f599"),
    ({"type": "card_statement", "card": "範例卡", "closing_date": "2030-01-10", "due_date": "2030-01-25", "total": 900,
      "lines": [{"date": "2030-01-08", "desc": "範例店", "amount": 900}]}, "0db188479285186696e913ed"),
    ({"type": "installment_purchase", "name": "範例家電", "card": "範例卡", "date": "2030-01-08", "total": 12000, "periods": 6},
     "4dc7211dda90381761853939"),
    ({"type": "iou", "direction": "lend", "who": "小明", "amount": 300, "date": "2030-01-10"},
     "3ac7b5ea3b3cdea86a798e2e"),
]


@pytest.mark.parametrize("record, expected", R2_SAMPLES, ids=[r["type"] for r, _ in R2_SAMPLES])
def test_r2_payload_hash_matches_the_standalone_app(record, expected):
    rec = IngestPayload.model_validate({"records": [record]}).records[0]
    assert tx.payload_hash(rec.model_dump(by_alias=True)).startswith(expected)
