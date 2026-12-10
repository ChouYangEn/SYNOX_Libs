"""信用卡帳單的 bug（計畫第 4 節）：B03 舊帳單沒繳卻顯示已繳、B04 總額 0 的帳單一直提醒、B05 同一張帳單分兩次繳同樣金額當掉。"""
import pytest

from money_engine import db
from money_engine.errors import Conflict
from money_engine.services import cards, refdata, transactions as tx

CARD = "範例 Demo"
BANK = "生活帳戶"


def _stmt(conn, closing, due, total):
    with db.write(conn) as w:
        cards.save_statement(w, card=CARD, closing_date=closing, due_date=due, total=total, lines=[])
    return conn.execute("SELECT id FROM card_statements WHERE closing_date = ?", (closing,)).fetchone()[0]


def _pay(conn, sid, amount=None, day=None):
    with db.write(conn) as w:
        return cards.pay(w, sid, from_account=BANK, amount=amount, day=day)


def test_b03_payments_go_to_the_oldest_bill_first(conn):
    """8 月 5,000 沒繳，9 月 3,000 繳了＋後來又繳 2,500：以前把結帳日之後所有繳款都算給每一張，8 月顯示已繳。"""
    aug = _stmt(conn, "2037-08-10", "2037-08-25", 5000)
    sep = _stmt(conn, "2037-09-10", "2037-09-25", 3000)
    _pay(conn, sep, day="2037-09-20")                      # 3,000（9 月那張剩下的）
    _pay(conn, sep, amount=2500, day="2037-10-05")
    a, s = cards.detail(conn, aug), cards.detail(conn, sep)
    assert a["paid_amount"] + s["paid_amount"] == 5500      # 每一筆只算一次
    assert a["paid_amount"] == 5000 and a["paid"] is True   # 先進先出：舊的那張先繳清
    assert s["paid_amount"] == 500 and s["paid"] is False   # 9 月那張其實還差 2,500
    stored = {r[0]: r[1] for r in conn.execute("SELECT id, status FROM card_statements")}
    assert stored[aug] == "paid" and stored[sep] != "paid"  # 存的 status 跟算出來的一致


def test_b03_payment_before_closing_does_not_pay_that_bill(conn):
    aug = _stmt(conn, "2037-08-10", "2037-08-25", 5000)
    _pay(conn, aug, amount=5000, day="2037-08-20")
    sep = _stmt(conn, "2037-09-10", "2037-09-25", 3000)
    assert cards.detail(conn, aug)["paid"] is True
    assert cards.detail(conn, sep)["paid_amount"] == 0      # 8/20 那筆是繳 8 月的，不能再算給 9 月


def test_b04_zero_or_credit_statement_needs_no_payment(conn, home):
    from datetime import date
    from money_engine import paths
    for total, closing in ((0, "2037-10-01"), (-300, "2037-09-01")):
        sid = _stmt(conn, closing, "2037-10-12", total)
        d = cards.detail(conn, sid)
        assert d["paid"] is True, total                    # 不用繳：不算「沒繳」
        with pytest.raises(Conflict):
            _pay(conn, sid)
    with paths.use_home(home, today=date(2037, 10, 10)):  # 到期前 2 天
        status = cards.card_status(conn, refdata.resolve_account(conn, CARD))
    assert status["alert"] is None and status["unpaid"] == 0


def test_b05_paying_the_same_partial_amount_twice(conn):
    sid = _stmt(conn, "2037-09-10", "2037-09-25", 3000)
    _pay(conn, sid, amount=1000, day="2037-09-15")
    _pay(conn, sid, amount=1000, day="2037-09-16")          # 以前：source_ref 撞唯一鍵 → IntegrityError
    d = cards.detail(conn, sid)
    assert d["paid_amount"] == 2000 and not d["paid"]
    refs = [r[0] for r in conn.execute("SELECT source_ref FROM transactions WHERE source = 'statement' ORDER BY created_at")]
    assert len(set(refs)) == 2


def test_b10_deleting_a_card_payment_unlinks_the_statement(conn):
    sid = _stmt(conn, "2037-09-10", "2037-09-25", 3000)
    t = _pay(conn, sid, day="2037-09-15")["payment"]
    with db.write(conn) as w:
        tx.delete(w, t["id"])
    row = conn.execute("SELECT paid_txn_id, status FROM card_statements WHERE id = ?", (sid,)).fetchone()
    assert row["paid_txn_id"] is None and row["status"] != "paid"
    again = _pay(conn, sid, day="2037-09-16")              # 可以再繳
    assert cards.detail(conn, sid)["paid"] and again["payment"]["amount"] == 3000
