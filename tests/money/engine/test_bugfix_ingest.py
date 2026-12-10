"""ingest 與系統類別的 bug（計畫第 4 節）：B08 取代一筆刪掉的、B09 交易明細收不到期貨選擇權、B11／B26 系統類別不在時當掉。"""
import pytest

from money_engine import db
from money_engine.services import balances, cards, ingest, refdata, transactions as tx


def _run(conn, records, **kw):
    return ingest.run(conn, {"records": records, **({"source_ref": kw.pop("ref")} if "ref" in kw else {})},
                      actor="synox:telegram", **kw)


def test_b08_replace_a_deleted_message_revives_it(conn):
    first = _run(conn, [{"type": "expense", "amount": 100, "desc": "午餐便當", "date": "2037-10-09"}], ref="m9")
    tid = first["results"][0]["id"]
    with db.write(conn) as w:
        tx.delete(w, tid)
    again = _run(conn, [{"type": "expense", "amount": 120, "desc": "午餐便當", "date": "2037-10-09"}], ref="m9", replace=True)
    r = again["results"][0]
    assert r["status"] == "replaced" and r["id"] == tid                   # 以前：丟「找不到交易」
    t = tx.get(conn, tid)
    assert t["status"] == "active" and t["amount"] == 120


def test_message_resend_of_deleted_still_not_recorded(conn):
    """③ 訊息來的 source_ref（聊天重送、內容一樣）：刪掉的不重新記（使用者刪掉就是不要）。"""
    rec = [{"type": "expense", "amount": 100, "desc": "午餐便當", "date": "2037-10-09"}]
    tid = _run(conn, rec, ref="m10")["results"][0]["id"]
    with db.write(conn) as w:
        tx.delete(w, tid)
    r = _run(conn, rec, ref="m10")["results"][0]
    assert r["status"] == "replayed" and tx.get(conn, tid, include_deleted=True)["status"] == "deleted"


def test_b09_trade_record_takes_instrument_and_multiplier(conn):
    with db.write(conn) as w:
        refdata.add_account(w, name="範例證券", kind="securities")
    out = _run(conn, [{"type": "trade", "date": "2037-10-08", "action": "buy", "symbol": "TXF1", "name": "範例期貨",
                       "shares": 1, "price": 20000, "instrument": "future", "multiplier": 200, "account": "範例證券"}])
    r = out["results"][0]
    assert r["status"] == "created"                                       # 以前：「不認得這個欄位」整批擋下
    row = conn.execute("SELECT instrument, multiplier, gross FROM trades WHERE id = ?", (r["id"],)).fetchone()
    assert row["instrument"] == "future" and row["multiplier"] == 200 and row["gross"] == 20000 * 200


@pytest.fixture
def no_system(conn):
    """模擬舊帳本轉進來、少了某些系統類別（或被停用）：拿掉系統代號。"""
    def drop(key):
        conn.execute("UPDATE categories SET system_key = NULL WHERE system_key = ?", (key,))
    return drop


def test_b11_income_without_other_income_category(conn, no_system):
    no_system("income.other")
    r = _run(conn, [{"type": "income", "amount": 500, "desc": "說不出是什麼", "date": "2037-10-09"}])["results"][0]
    assert r["status"] == "created" and r["category"] == "薪資"           # 以前：TypeError（None["id"]）；現在用第一個收入類別


def test_b11_installment_without_big_purchase_category(conn, no_system):
    no_system("big_purchase")
    r = _run(conn, [{"type": "installment_purchase", "card": "範例 Demo", "name": "說不出是什麼", "date": "2037-10-08",
                     "total": 12000, "periods": 6}])["results"][0]
    assert r["status"] == "created"


def test_b11_card_payment_without_card_payment_category(conn, no_system):
    no_system("card_payment")
    with db.write(conn) as w:
        cards.save_statement(w, card="範例 Demo", closing_date="2037-09-25", due_date="2037-10-10", total=500, lines=[])
    sid = conn.execute("SELECT id FROM card_statements").fetchone()[0]
    with db.write(conn) as w:
        out = cards.pay(w, sid, from_account="生活帳戶", day="2037-10-01")
    assert out["payment"]["category_id"] is None and out["statement"]["paid"]


def test_b11_adjust_without_other_income_category(conn, no_system):
    no_system("income.other")
    with db.write(conn) as w:
        balances.set_snapshot(w, account="現金", balance=1000, as_of="2037-10-01")
        snap = balances.set_snapshot(w, account="現金", balance=1300, as_of="2037-10-08")
    with db.write(conn) as w:
        r = balances.adjust(w, snap["snapshot_id"])
    assert r["diff"] == 300 and r["adjustment"]["category"] == "薪資"     # 以前：TypeError


def test_system_category_returns_none_when_missing(conn, no_system):
    no_system("misc")
    assert refdata.system_category(conn, "misc") is None
