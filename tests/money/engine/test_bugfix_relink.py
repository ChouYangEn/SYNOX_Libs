"""刪掉或撤銷「連著別的東西」的交易（計畫第 4 節 B10，含 B06、B07、B25 的共用修法）。

一個共用修法：
① 刪交易（tx.delete）或撤銷讓它變成刪掉時，指向它的連結一起解開（負債排程、帳單、信用卡帳單、帳單明細），都記 audit；
② 程式自己用的固定 source_ref（bill:、debt:、stmt-pay:、adjust:、recurring:…）撞到已刪的那筆：救回來更新；撞到還在的：白話衝突；
③ 訊息來的 source_ref（聊天重送）維持「刪掉的不重新記」（test_ingest 鎖住）。
"""
import json

import pytest

from money_engine import db
from money_engine.errors import Conflict
from money_engine.services import balances, batches, bills, debts, recurring, transactions as tx


def _loan(conn):
    with db.write(conn) as w:
        d = debts.create(w, name="範例自借款", kind="self_loan", periods=3, per_period=1000, start_date="2037-09-01",
                         account="生活帳戶", lender="存錢帳戶")
    return d["id"] if "id" in d else d["debt"]["id"]


def _schedule(conn, debt_id, no=1):
    return conn.execute("SELECT status, paid_txn_id FROM debt_schedule WHERE debt_id = ? AND no = ?",
                        (debt_id, no)).fetchone()


def test_b10a_deleting_a_repayment_reopens_the_schedule(conn):
    did = _loan(conn)
    with db.write(conn) as w:
        paid = debts.pay(w, did, no=1, day="2037-09-02")
    t = paid["payment"]
    assert _schedule(conn, did)["status"] == "paid"
    with db.write(conn) as w:
        tx.delete(w, t["id"])
    row = _schedule(conn, did)
    assert row["status"] == "due" and row["paid_txn_id"] is None          # 以前：排程還是「已付」
    with db.write(conn) as w:
        again = debts.pay(w, did, no=1, day="2037-09-03")                   # 以前：「已經付過了」
    assert again["payment"]["status"] == "active" and _schedule(conn, did)["status"] == "paid"
    actives = conn.execute("SELECT COUNT(*) FROM transactions WHERE source = 'debt' AND status = 'active'").fetchone()[0]
    assert actives == 1


def test_b25_repayment_has_debt_id_in_the_audit(conn):
    did = _loan(conn)
    with db.write(conn) as w:
        t = debts.pay(w, did, no=1, day="2037-09-02")["payment"]
    after = json.loads(conn.execute("SELECT after FROM audit_log WHERE entity = 'transactions' AND entity_id = ? "
                                    "AND action = 'create'", (t["id"],)).fetchone()[0])
    assert after["debt_id"] == did                                          # 建的時候就帶，改後的快照才對


def test_b10b_deleting_a_bill_payment_lets_you_pay_again(conn):
    with db.write(conn) as w:
        b = bills.save(w, bill="電費", amount=820, period_end="2037-09-30")["bill"]
    with db.write(conn) as w:
        t = bills.pay(w, b["id"], day="2037-10-02")["payment"]
    with db.write(conn) as w:
        tx.delete(w, t["id"])
    assert conn.execute("SELECT txn_id FROM bills WHERE id = ?", (b["id"],)).fetchone()[0] is None
    with db.write(conn) as w:
        again = bills.pay(w, b["id"], day="2037-10-03")                    # 以前：「已經記過繳費了」
    assert again["payment"]["amount"] == 820 and again["payment"]["date"] == "2037-10-03"


def test_b10c_revert_bill_payment_then_pay_again(conn):
    with db.write(conn) as w:
        b = bills.save(w, bill="水費", amount=300, period_end="2037-09-30")["bill"]
    with db.write(conn) as w:
        bills.pay(w, b["id"], day="2037-10-02")
        batch = w.batch_id
    with db.write(conn) as w:
        batches.revert(w, batch)
    with db.write(conn) as w:
        again = bills.pay(w, b["id"], day="2037-10-04")                    # 以前：IntegrityError（bill:<編號> 撞唯一鍵）
    assert again["payment"]["status"] == "active" and again["payment"]["date"] == "2037-10-04"
    assert conn.execute("SELECT COUNT(*) FROM transactions WHERE source = 'bill'").fetchone()[0] == 1   # 救回原本那筆


def test_b10_undo_the_delete_puts_the_link_back(conn):
    did = _loan(conn)
    with db.write(conn) as w:
        t = debts.pay(w, did, no=1, day="2037-09-02")["payment"]
    with db.write(conn) as w:
        tx.delete(w, t["id"])
        batch = w.batch_id
    with db.write(conn) as w:
        batches.revert(w, batch)
    row = _schedule(conn, did)
    assert row["status"] == "paid" and row["paid_txn_id"] == t["id"]


def test_b10_still_active_internal_ref_is_a_plain_conflict(conn):
    with db.write(conn) as w:
        b = bills.save(w, bill="瓦斯", amount=400, period_end="2037-09-30")["bill"]
    with db.write(conn) as w:
        t = bills.pay(w, b["id"], day="2037-10-02")["payment"]
    conn.execute("UPDATE bills SET txn_id = NULL WHERE id = ?", (b["id"],))   # 假裝連結被別的方式拿掉，那筆還在
    with pytest.raises(Conflict) as e:
        with db.write(conn) as w:
            bills.pay(w, b["id"], day="2037-10-03")
    assert t["id"] in e.value.message or "已經" in e.value.message


def test_b06_adjust_twice_updates_the_same_adjustment(conn):
    with db.write(conn) as w:
        balances.set_snapshot(w, account="現金", balance=1000, as_of="2037-10-01")
        snap = balances.set_snapshot(w, account="現金", balance=1500, as_of="2037-10-08")
    with db.write(conn) as w:
        first = balances.adjust(w, snap["snapshot_id"])
    assert first["diff"] == 500
    with db.write(conn) as w:                                               # 後來才補記一筆更早的帳
        tx.create(w, kind="expense", amount=200, date="2037-10-03", account_id=1, description="補記的午餐")
    with db.write(conn) as w:
        second = balances.adjust(w, snap["snapshot_id"])                    # 以前：IntegrityError（adjust:<編號>）
    assert second["diff"] == 200
    rows = conn.execute("SELECT kind, amount, status FROM transactions WHERE source = 'balance'").fetchall()
    assert [(r["kind"], r["amount"], r["status"]) for r in rows] == [("income", 700, "active")]
    with pytest.raises(Conflict):
        with db.write(conn) as w:
            balances.adjust(w, snap["snapshot_id"])                        # 已經對上：不用再補


def test_b06_adjust_after_deleting_the_adjustment_revives_it(conn):
    with db.write(conn) as w:
        balances.set_snapshot(w, account="現金", balance=1000, as_of="2037-10-01")
        snap = balances.set_snapshot(w, account="現金", balance=900, as_of="2037-10-08")
    with db.write(conn) as w:
        t = balances.adjust(w, snap["snapshot_id"])["adjustment"]
    with db.write(conn) as w:
        tx.delete(w, t["id"])
    with db.write(conn) as w:
        again = balances.adjust(w, snap["snapshot_id"])
    assert again["adjustment"]["id"] == t["id"] and again["adjustment"]["status"] == "active"
    assert again["adjustment"]["kind"] == "expense" and again["adjustment"]["amount"] == 100


def test_b07_reposting_a_deleted_fixed_item_really_records_it(conn):
    with db.write(conn) as w:
        recurring.add(w, name="範例房租", kind="expense", amount=8000, day_of_month=6, category="房租")
    with db.write(conn) as w:
        first = recurring.post(w)
    tid = first["created"][0]["id"]
    with db.write(conn) as w:
        tx.delete(w, tid)
    assert next(i for i in recurring.status(conn) if i["name"] == "範例房租")["state"] == "到期了，還沒記"
    with db.write(conn) as w:
        again = recurring.post(w)
    assert [c["name"] for c in again["created"]] == ["範例房租"]
    assert tx.get(conn, again["created"][0]["id"])["status"] == "active"   # 以前：回報「已記」，那筆其實還是刪掉的
    assert next(i for i in recurring.status(conn) if i["name"] == "範例房租")["state"] == "已記"
