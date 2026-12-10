"""計畫第 4 節其餘的 bug（M3）：B13、B14、B15、B16、B19、B24，以及待驗證的 B17、B18、B20、B21、B22。

每一條先寫成會紅的測試（舊的行為），修好之後變綠。今天 2037-10-10；本期 2037-10＝10/05–11/04（剩 26 天，含今天）。
B25、B26 在 M2 已經修好（test_bugfix_relink.py、test_bugfix_ingest.py）。
"""
import json
import os
import re
from datetime import date

import pytest

from money_engine import db, paths
from money_engine.errors import InvalidInput, NotFound
from money_engine.services import (balances, batches, classify, editing, envelopes, estimate, ingest, notify, plans,
                                   refdata, settings, stats, transactions as tx)

PACK = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "packs", "money"))


def _spend(conn, amount=120, desc="範例便當", day="2037-10-08", **more):
    out = ingest.run(conn, {"records": [{"type": "expense", "amount": amount, "date": day, "desc": desc,
                                         "account": "現金", **more}]}, actor="test", source="test")
    return out["results"][0]["id"]


# ---------------------------------------------------------------- B13：修改要跟新增一樣檢查

def test_b13_update_checks_merchant_and_counterparty_like_create(conn):
    tid = _spend(conn)
    with pytest.raises(InvalidInput):
        with db.write(conn) as w:
            tx.update(w, tid, merchant="店" * 101)                    # 新增時上限 100 字；以前改的時候照收
    with pytest.raises(InvalidInput):
        with db.write(conn) as w:
            tx.update(w, tid, counterparty="人" * 101)


def test_b13_update_clamps_confidence_like_create(conn):
    tid = _spend(conn)
    with db.write(conn) as w:
        tx.update(w, tid, confidence=5)                              # 新增時夾在 0–1；以前改的時候存成 5
    assert conn.execute("SELECT confidence FROM transactions WHERE id = ?", (tid,)).fetchone()[0] == 1.0


# ---------------------------------------------------------------- B14：搜尋字裡的 % 和 _

def test_b14_search_treats_percent_and_underscore_as_plain_text(conn):
    a = _spend(conn, desc="範例折扣50%")
    _spend(conn, desc="範例500元便當")
    b = _spend(conn, desc="範例_底線")
    _spend(conn, desc="範例甲線")
    assert [t["id"] for t in tx.query(conn, text="50%")["items"]] == [a]          # 以前兩筆都撈到
    assert [t["id"] for t in tx.query(conn, text="_底")["items"]] == [b]


# ---------------------------------------------------------------- B15：同一套四捨五入

def test_b15_half_up_everywhere():
    from money_engine.services import rounding
    assert [rounding.half_up(x) for x in (0.5, 1.5, 2.5, -2.5, 2.49)] == [1, 2, 3, -3, 2]
    est = estimate.compute(cash_total=5, unverified=0, reserved_items=[], card_items=[], days_left=2,
                           plan_per_day=None, salary=None)
    assert est["per_day"] == 3                                        # 2.5 → 以前 round() 取偶數得 2


def test_b15_per_day_left_rounds_half_up(conn):
    with db.write(conn) as w:
        plans.set_plan(w, "2037-10", income_expected=40000, group_budgets={"三餐": 13})
    lv = stats.period_summary(conn, "2037-10")["living"]
    assert lv["remaining"] == 13 and lv["days_left"] == 26
    assert lv["per_day_left"] == 1                                    # 13 ÷ 26 = 0.5 → 以前是 0


def test_b15_no_bare_round_on_money_in_the_listed_places():
    """計畫列的地方（stats、balances、estimate）不再用 Python 的 round() 算金額。"""
    for name in ("stats.py", "balances.py", "estimate.py"):
        text = open(os.path.join(PACK, "engine", "services", name), encoding="utf-8").read()
        assert not re.search(r"(?<![\w.])round\(", text), name


# ---------------------------------------------------------------- B16：滾存不再只走 36 期

def test_b16_rollover_counts_every_period_back_to_the_start(conn):
    with db.write(conn) as w:
        plans.add_bucket(w, "範例格")
        plans.set_plan(w, "2034-01", income_expected=40000, buckets={"extra1": 100})
        plans.set_bucket(w, "extra1", rollover=True, rollover_from="2034-01")
    n = 0
    from money_engine.services import periods
    p = periods.shift(conn, periods.get(conn, "2037-10"), -1)
    while p.key >= "2034-01":
        n += 1
        p = periods.shift(conn, p, -1)
    assert n == 45
    assert plans.rollover_carry(conn, "extra1", "2037-10") == 100 * n   # 以前只算最近 36 期＝3,600


# ---------------------------------------------------------------- B17：只接預期的錯誤

def test_b17_setaside_source_does_not_swallow_real_errors(conn, monkeypatch):
    with db.write(conn) as w:
        plans.add_bucket(w, "範例格")
        plans.set_bucket(w, "extra1", rollover=True, rollover_from="2037-10")

    def broken(*a, **k):
        raise RuntimeError("程式錯誤")
    monkeypatch.setattr(envelopes, "_action", broken)
    with pytest.raises(RuntimeError):                                  # 以前：except Exception 吞掉，悄悄用預設帳戶
        plans._setaside_source(conn, "extra1", None, "2037-10")


def test_b17_setaside_undo_still_ok_when_the_txn_is_already_gone(conn, monkeypatch):
    with db.write(conn) as w:
        plans.add_bucket(w, "範例格")
        plans.set_bucket(w, "extra1", rollover=True, rollover_from="2037-10")
        r = plans.set_aside(w, "extra1", "2037-10", amount=500, to="存錢帳戶", from_account="生活帳戶")
    with db.write(conn) as w:
        tx.delete(w, r["txn_id"])                                       # 那一筆先被刪掉了：預期的那一種錯誤（找不到）
    with db.write(conn) as w:
        assert plans.set_aside(w, "extra1", "2037-10", undo=True)["set_aside"] is None
    with db.write(conn) as w:
        r = plans.set_aside(w, "extra1", "2037-10", amount=500, to="存錢帳戶", from_account="生活帳戶")

    def broken(*a, **k):
        raise RuntimeError("程式錯誤")
    monkeypatch.setattr(tx, "delete", broken)
    with pytest.raises(RuntimeError):                                  # 真的錯誤不再被吞掉
        with db.write(conn) as w:
            plans.set_aside(w, "extra1", "2037-10", undo=True)


# ---------------------------------------------------------------- B18：沒紀錄時用期別起算日，不是寫死 5 號

def test_b18_fold_bucket_uses_period_start_day(conn):
    with db.write(conn) as w:
        settings.put(w, "period_start_day", 20)
        plans.add_bucket(w, "範例格")
        r = plans.fold_bucket(w, "extra1", "固定支出")
    assert r["item"]["day_of_month"] == 20                             # 以前寫死 5（某個人自己的發薪日）


# ---------------------------------------------------------------- B19：很久以前的日期要確認

def test_b19_old_date_needs_confirm(conn):
    with pytest.raises(InvalidInput) as e:
        _spend(conn, day="2030-03-01")                                 # 以前直接記進去（打錯年也不擋）
    assert "confirm" in (e.value.hint or "")
    out = ingest.run(conn, {"confirm": True, "records": [{"type": "expense", "amount": 120, "date": "2030-03-01",
                                                          "desc": "範例便當", "account": "現金"}]}, actor="test", source="test")
    assert out["results"][0]["status"] == "created"
    _spend(conn, day="2030-06-01")                                     # 帳本已經有更早的了：不用再確認
    _spend(conn, day="2033-01-01")                                     # 五年內：不用確認


def test_b19_editing_to_an_old_date_needs_confirm(conn):
    tid = _spend(conn)
    with pytest.raises(InvalidInput):
        with db.write(conn) as w:
            editing.edit(w, tid, date="2031-10-08")
    with db.write(conn) as w:
        t = editing.edit(w, tid, date="2031-10-08", confirm=True)
    assert t["date"] == "2031-10-08"


# ---------------------------------------------------------------- B20：轉帳改類別，用途跟著改

def test_b20_transfer_purpose_follows_the_new_category(conn):
    out = ingest.run(conn, {"records": [{"type": "transfer", "amount": 3000, "date": "2037-10-08", "from": "生活帳戶",
                                         "to": "存錢帳戶", "category": "緊急預備金"}]}, actor="test", source="test")
    tid = out["results"][0]["id"]
    assert tx.get(conn, tid)["purpose"] == "saving"
    with db.write(conn) as w:
        t = editing.edit(w, tid, category="帳戶互轉")
    assert t["purpose"] == "other"                                     # 以前還是 saving，存錢那一格照樣算做到
    with db.write(conn) as w:
        t = editing.edit(w, tid, category="緊急預備金", purpose="prepay")
    assert t["purpose"] == "prepay"                                    # 自己有說用途就照說的


# ---------------------------------------------------------------- B21：推送文字的表情符號（刻意保留，寫進契約）

def test_b21_emoji_in_push_text_is_a_written_decision(conn):
    _spend(conn)
    with db.write(conn) as w:
        items = notify.due(w)
    assert items and items[0]["text"].startswith("📊")
    contract = open(os.path.join(PACK, "CONTRACT.md"), encoding="utf-8").read()
    assert "B21" in contract and "表情符號" in contract


# ---------------------------------------------------------------- B22：很久沒送的週報不再一次全送

def test_b22_stale_week_reports_are_not_sent_later(conn, home):
    _spend(conn)
    with db.write(conn) as w:
        old = notify.due(w)                                            # 10/10 這一週的週報，沒送出去
    assert [i["key"] for i in old] == ["2037-W41"]
    with paths.use_home(home, today=date(2037, 11, 7)):                # 四週後
        with db.write(conn) as w:
            keys = [i["key"] for i in notify.due(w) if i["kind"] == notify.WEEK]
    assert keys == ["2037-W45"]                                        # 以前 W41 也一起送


# ---------------------------------------------------------------- B24：記住店家也進 audit、可以撤銷

def test_b24_learning_a_merchant_is_audited_and_undone_with_the_batch(conn):
    tid = _spend(conn, desc="範例文具", merchant="範例文具行")
    with db.write(conn) as w:
        editing.edit(w, tid, category="購物")
        batch = w.batch_id
    assert conn.execute("SELECT COUNT(*) FROM merchant_aliases").fetchone()[0] >= 1
    logged = conn.execute("SELECT COUNT(*) FROM audit_log WHERE batch_id = ? AND entity = 'merchant_aliases'",
                          (batch,)).fetchone()[0]
    assert logged >= 1                                                 # 以前沒記
    assert "merchant_aliases" in batches.PRIMARY_KEYS
    with db.write(conn) as w:
        batches.revert(w, batch)
    assert conn.execute("SELECT COUNT(*) FROM merchant_aliases").fetchone()[0] == 0   # 撤銷那一批，學到的也還原


def test_b24_card_alias_is_audited(conn):
    from money_engine.services import cards
    tid = _spend(conn, desc="範例咖啡豆", merchant="範例咖啡", category="購物")
    with db.write(conn) as w:
        cards._learn_alias(w, "範例全然不同的帳單字", tx.get(w.conn, tid))
        batch = w.batch_id
    assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE batch_id = ? AND entity = 'merchant_aliases'",
                        (batch,)).fetchone()[0] == 1
