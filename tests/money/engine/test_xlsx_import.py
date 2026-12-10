"""舊試算表與手記股票總帳的匯入（M8，G16、G17；engine/services/xlsxlite.py、statements/workbook.py、stockbook.py）。

檔案用這裡的小工具現做（zipfile 寫幾個 XML；不用任何第三方套件），版面照內建的範例描述檔（workbook_sample、
stock_ledger_sample），內容全是假的（假代號 1111～5555、假店名、假金額）。檔名不加副檔名：格式照內容認（zip 開頭）。

1. xlsxlite：讀得到字、數字、共用字串、日期序號；怪檔（不是 zip、DOCTYPE、太多格子）回白話的錯。
2. 舊試算表五段：記帳（一格一筆（品項掛在那一筆底下）、小日記、借出、預設預算、逐類核對）、負債、資產（扣掉重複算的那一項）、計畫、投資；
   重跑不會多一批；試算什麼都不寫；只匯某幾段。
3. 股票總帳：照寫的數字、當沖進操盤歷史倉、最後一次歸零之後的進今年的倉、股數空著的列跳過、當沖表有日期的照記、
   心得跟著買進、資金縮水幅度進筆記、逐檔核對、重跑不會多、試算不寫。
4. 描述檔有錯會列出問題；自己的描述檔（formats/）可以換表名。
"""
from __future__ import annotations

import io
import json
import zipfile
from datetime import date, datetime

import pytest

from money_engine.errors import InvalidInput
from money_engine.services import books, debts, invest, recurring, statements, trades, xlsxlite

from ..xlsx_fake import make_xlsx

def put(home, name, data: bytes) -> str:
    (home / name).write_bytes(data)
    return name


# ── 1. xlsxlite ────────────────────────────────────────────────────────────────

def test_reads_values_strings_and_dates():
    wb = xlsxlite.load(make_xlsx({"表一": [["名字", "金額", "日期"], ["範例", 120, date(2037, 1, 5)], [None, 1.5, True]]}))
    ws = wb["表一"]
    assert wb.sheetnames == ["表一"] and ws.max_row == 3 and ws.max_column == 3
    assert ws.cell(2, 1).value == "範例" and ws.cell(2, 2).value == 120 and ws.cell(3, 2).value == 1.5
    assert ws.cell(3, 3).value is True and ws.cell(3, 1).value is None and ws.cell(2, 3).coordinate == "C2"
    assert xlsxlite.as_date(ws.cell(2, 3).value) == date(2037, 1, 5)
    assert xlsxlite.as_date(120) is None and xlsxlite.as_date("2037/1/5") == date(2037, 1, 5)
    assert ws.rows(min_row=2)[0] == ("範例", 120, ws.cell(2, 3).value)


def test_odd_files_are_refused_in_plain_words():
    with pytest.raises(InvalidInput) as e:
        xlsxlite.load(b"not a zip")
    assert "不是 xlsx" in e.value.message
    bomb = make_xlsx({"表一": [["a"]]}, {"xl/sharedStrings.xml": b'<!DOCTYPE x [<!ENTITY a "aaaa">]><sst><si><t>&a;</t></si></sst>'})
    with pytest.raises(InvalidInput) as e:
        xlsxlite.load(bomb)
    assert "不安全" in e.value.message
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("x.txt", "x")
    with pytest.raises(InvalidInput):
        xlsxlite.load(buf.getvalue())


def test_too_many_cells(monkeypatch):
    monkeypatch.setattr(xlsxlite, "MAX_CELLS", 3)
    with pytest.raises(InvalidInput) as e:
        xlsxlite.load(make_xlsx({"表一": [[1, 2], [3, 4]]}))
    assert "太多" in e.value.message


# ── 2. 舊試算表 ─────────────────────────────────────────────────────────────────

TAGS = ["[ TAGS ]", "Breakfast", "Lunch", "Drinks", "Misc", "Misc Prices", "Misc Items", "Lend", "小日記"]


def workbook_bytes(lunch_total=200) -> bytes:
    ledger = [["範例的記帳表"], [], [], TAGS,
              ["規劃額度", 1500, 3000, 600, 900, None, None, None, None],
              ["實際總花銷", 60, lunch_total, 50, 165, None, None, None, None],
              [date(2037, 9, 1), 60, 120, 50, 45, "45；0；", "影印；郵資；", 300, "範例的一天"],
              [date(2037, 9, 2), None, 80, None, 120, "100；20；", "文具；郵票；", None, None],
              ["合計", 60, 200, 50, 165]]
    overview = [["總覽"], [],
                [None, "自借款", None, None, None, "分期"],
                [None, 1, date(2037, 9, 20), 1000, "範例借款", 1, date(2037, 11, 20), 500, "範例課程"],
                [None, 2, date(2037, 10, 20), 1000, "範例借款", 2, date(2037, 12, 20), 500, "範例課程"],
                [None, 3, date(2037, 11, 20), 1000, "範例借款", None, "總額", 1000],
                [None, None, "總額", 3000]]
    detail = [["最後統計日期", None, "表定薪資", "目前月份"],
              [date(2037, 9, 30), None, 40000, date(2037, 9, 15)],
              [],
              ["資產類別", "項目", "目前金額", None, "說明", "底線", "目標"],
              ["現金資產", "[活存] 範例銀行", 50000, None, "日常", 30000, 80000],
              [None, "預備金 ETF 一號", 20000, None, "存著不動", None, None],
              ["投資資產", "範例股票", 70000, None, "", None, None],
              ["不動產", "範例房子", 1, None, "", None, None],
              ["資產總價值", None, 140001],
              [],
              ["支出類別", "項目", "預計金額"],
              ["捐贈", "範例捐款", 4000],
              ["固定支出", "房租＋水電", 9000],
              [None, "手機", 600],
              [None, "所得稅", 1200],
              ["存錢", "緊急預備金", 5000],
              ["生活支出", "吃飯", 8000],
              ["投資", "定期定額", 3000],
              ["預計支出總計", None, 30800],
              [],
              ["原始入金額度", 100000, None, "進場日期", date(2037, 8, 1)],
              ["年化增長率(%)", 0.1],
              ["資產類別", "項目", None, "目前金額"],
              ["長期", "範例基金", None, 60000],
              [None, "範例債券", None, 40000],
              ["目前累計", None, None, 100000]]
    inv = [["投資表"], ["進場月份", "收穫", "心得"], [7, 999, "進場前"], [8, 1200, "範例心得一"], [9, -300, "#N/A"],
           [1, 500, "跨年"], ["合計"]]
    return make_xlsx({"記帳": ledger, "總覽": overview, "細項": detail, "投資": inv})


def test_workbook_all_parts(generic_home, conn):
    r = statements.run(conn, put(generic_home, "舊表", workbook_bytes()))
    assert r["kind"] == "workbook" and r["format"] == "workbook_sample" and r["batch_id"]
    led = r["parts"]["ledger"]
    assert led["days"] == 2 and led["created"] == 7 and led["notes"] == 1 and led["mismatches"] == []
    assert led["total_imported"] == led["total_expected"] == 475 and led["budgets"]["午餐"] == 3000
    misc = conn.execute("SELECT id, description FROM transactions WHERE source_ref = 'xlsx:記帳!E7'").fetchone()
    assert misc["description"] == "影印"                                               # 金額 0 的品項略過
    lend = conn.execute("SELECT kind, purpose, amount FROM transactions WHERE source_ref = 'xlsx:記帳!H7'").fetchone()
    assert tuple(lend) == ("transfer", "lend", 300)
    assert conn.execute("SELECT note FROM day_notes WHERE date = '2037-09-01'").fetchone()[0] == "範例的一天"
    dbt = {d["name"]: d for d in debts.all_debts(conn, include_done=True)}
    assert dbt["範例借款"]["periods"] == 3 and dbt["範例借款"]["principal"] == 3000 and dbt["範例借款"]["paid_count"] == 1   # 今天（2037-10-10）以前到期的算已繳
    assert dbt["範例課程"]["kind"] == "credit_loan"                                    # 沒有信用卡：先記成信貸
    acc = {a["name"]: a for a in r["parts"]["assets"]["accounts"]}
    assert acc["活存 範例銀行"]["reserve_group"] == "緊急花銷緩衝" and acc["活存 範例銀行"]["floor"] == 30000
    assert acc["證券戶（股票）"]["balance"] == 50000                                    # 70000 扣掉預備金那一檔 20000
    assert "範例房子" not in acc and "房子" not in json.dumps(acc, ensure_ascii=False)
    plan = r["parts"]["plan"]
    assert plan["income_expected"] == 40000 and plan["buckets"] == {"fixed": 10800, "saving": 5000}   # 沒開的格子（捐贈、投資）不寫
    made = {x["name"]: x for x in plan["recurring"]}
    assert made["房租"]["amount"] == 8000 and made["手機費"]["amount"] == 600 and made["薪水"]["status"] == "created"
    salary = next(x for x in recurring.all_items(conn) if x["name"] == "薪水")
    assert "所得稅" in json.dumps(salary, ensure_ascii=False)
    months = {m["month"]: m for m in r["parts"]["invest"]["months"]}
    assert set(months) == {"2037-08", "2037-09", "2038-01"} and months["2037-08"]["note"] == "範例心得一"
    assert months["2037-09"]["note"] == ""                                               # 錯誤值不當心得
    assert invest.config(conn)["capital"] == 100000
    assert r["parts"]["invest"]["holdings"] == 2 and r["parts"]["invest"]["holdings_total"] == 100000


def test_workbook_rerun_dry_run_and_parts(generic_home, conn):
    name = put(generic_home, "舊表", workbook_bytes())
    dry = statements.run(conn, name, dry_run=True)
    assert dry["batch_id"] is None and conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 0
    statements.run(conn, name)
    batches = conn.execute("SELECT COUNT(*) FROM batches").fetchone()[0]
    again = statements.run(conn, name)
    assert again["parts"]["ledger"]["created"] == 0 and again["parts"]["ledger"]["skipped"] == 7
    assert again["parts"]["debts"]["skipped"] == 2
    only = statements.run(conn, name, part="ledger")
    assert list(only["parts"]) == ["ledger"]
    assert conn.execute("SELECT COUNT(*) FROM transactions WHERE source = 'import'").fetchone()[0] == 7
    assert conn.execute("SELECT COUNT(*) FROM batches").fetchone()[0] >= batches
    with pytest.raises(InvalidInput) as e:
        statements.run(conn, name, part="亂寫")
    assert "不認得的 part" in e.value.message


def test_workbook_totals_that_do_not_match_are_listed(generic_home, conn):
    r = statements.run(conn, put(generic_home, "舊表", workbook_bytes(lunch_total=999)), part="ledger")
    assert r["parts"]["ledger"]["mismatches"] == [{"category": "午餐", "sheet": 999, "imported": 200}]


def test_own_descriptor_can_rename_the_sheets(generic_home, conn):
    raw = json.loads((statements.files.BUILTIN / "workbook_sample.json").read_text(encoding="utf-8"))
    raw.update(id="my_sheet", header=["我的記帳"])
    raw["sheets"] = {"ledger": "我的記帳"}
    for key in ("debts", "assets", "plan", "invest"):
        raw.pop(key)
    (generic_home / "formats").mkdir()
    (generic_home / "formats" / "my_sheet.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    data = xlsxlite.load(workbook_bytes())
    ledger_rows = [list(x) for x in data["記帳"].rows()]
    name = put(generic_home, "我的表", make_xlsx({"我的記帳": ledger_rows}))
    r = statements.run(conn, name)
    assert r["format"] == "my_sheet" and list(r["parts"]) == ["ledger"] and r["parts"]["ledger"]["created"] == 7


def test_broken_descriptor_is_listed():
    from money_engine.services.statements import formats
    bad = {"schema": 1, "id": "bad_book", "kind": "workbook", "title": "壞的", "source": "xlsx", "header": ["x"],
           "sheets": {"nope": "x"}, "ledger": {"tags": []}}
    fmt, problems = formats.parse(json.dumps(bad), origin="user", file="bad.json", adapters=statements.ADAPTERS)
    assert fmt is None and any("sheets" in p for p in problems) and any("ledger.tags" in p for p in problems)


# ── 3. 股票總帳 ─────────────────────────────────────────────────────────────────

def stock_bytes() -> bytes:
    head = ["日期", "股名", "操作", "股數", "單價", "金額", "手續費", "交易稅", "總金額", None, None, "備註"]
    rows = [
        [datetime(2035, 1, 5), "範例一號(1111)", "買入", 50, 80.3, -4015, 3, 0, -4018],
        [datetime(2035, 2, 1), "範例一號(1111)", "賣出", 50, 86.8, 4340, 1, 6, 4333],
        [datetime(2035, 3, 1), "2222 範例二號", "買入", 20, 50, -1000, 1, 0, -1001],
        [datetime(2035, 10, 11, 9, 30), "3333 範例三號", "賣出", 20, 140, 2800, 1, 8, 2791, None, None, "沖一下"],
        [datetime(2035, 10, 11, 10, 46), "3333 範例三號", "買入", 20, 139, -2780, 1, 0, -2781, None, None, "沖一下"],
        [datetime(2035, 12, 4), "4444 範例四號", "買入", "-", "-", "-", "-", "-", "-"],
        [datetime(2036, 5, 22), "範例五號(5555)", "買入", 100, 165.1, -16510, 0, 0, -16510],
        [datetime(2037, 9, 17), "2222 範例二號", "賣出", 20, 51, 1020, 1, 3, 1016],
        [datetime(2037, 9, 18), "2222 範例二號", "買入", 10, 52, -520, 1, 0, -521],
        [datetime(2035, 10, 13, 9, 10), "範例六號(6666)", "買入", 20, 40, -800, 1, 0, -801, None, None, "沖"],   # 留過夜：不算當沖
        [datetime(2035, 10, 24), "範例六號(6666)", "賣出", 20, 41, 820, 1, 2, 817],
    ]
    ledger = [head] + rows + [[None] * 11 + ["資金縮水幅度"], [None] * 11 + [-0.4, date(2035, 9, 15)],
                              [None] * 11 + [0.1015, date(2037, 9, 14), "回正"]]
    day = [["股名", None, None, "操作", "買入日", "買股數", "買價", "買手續費", "賣出日", "賣股數", "賣價", "賣手續費", "稅", None, "原因"],
           ["4444 範例四號", None, None, "做多", date(2035, 12, 4), 1000, 33.1, 84, date(2035, 12, 4), 1000, 33.45, 56, 98, None, "小賠離場"],
           ["7777 範例七號", None, None, "做多", None, 4000, 33.9, 115, None, 4000, 34.1, 116, 203, None, "仍有追高"]]
    texts = [["股名", "日期", "心得"], ["範例五號(5555)", date(2036, 5, 22), "長期單"], ["範例八號(8888)", date(2035, 11, 29), "對不上的心得"]]
    return make_xlsx({"進出紀錄": ledger, "當沖": day, "心得": texts})


def test_stock_ledger_sorts_into_books_and_is_idempotent(home, conn):
    name = put(home, "總帳", stock_bytes())
    r = statements.run(conn, name)
    assert r["kind"] == "stock_ledger" and r["rows"] == 10 and r["created"] == 12 and not r["mismatches"]
    assert r["by_book"] == {"投資歷史倉": 6, "操盤歷史倉": 4, "2037 投資": 2}
    assert len(r["placeholders"]) == 1
    t = {x["source_ref"]: x for x in trades.all_trades(conn, limit=50)}
    short = t["stock:進出紀錄:5"]
    assert short["day_trade"] == 1 and short["time"] == "09:30" and short["account"] == "證券-操盤"
    assert t["stock:進出紀錄:8"]["note"].startswith("心得（心得）：長期單")
    assert t["stock:進出紀錄:2"]["net"] == -4018 and t["stock:進出紀錄:2"]["fee"] == 3
    assert t["stock:進出紀錄:11"]["day_trade"] == 0 and t["stock:進出紀錄:11"]["account"] == "證券-投資"
    hist = books.resolve(conn, "投資歷史倉")
    assert hist["status"] == "closed" and hist["kind"] == "history" and hist["tithe_amount"] == 0
    assert "-40.0%" in hist["note"] and "對不上的心得" in hist["note"]
    day = books.resolve(conn, "操盤歷史倉")
    assert "範例七號" in day["note"] and "範例四號" in day["note"]
    assert books.resolve(conn, "2037 投資")["status"] == "open"
    assert {p["symbol"]: p["shares"] for p in r["open_positions"]} == {"5555": 100, "2222": 10}
    again = statements.run(conn, name)
    assert again["created"] == 0 and again["replayed"] == 12 and again["batch_id"] is None


def test_stock_ledger_dry_run_writes_nothing(home, conn):
    r = statements.run(conn, put(home, "總帳", stock_bytes()), dry_run=True)
    assert r["created"] == 12 and r["batch_id"] is None
    assert conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 0
    assert conn.execute("SELECT COUNT(*) FROM books").fetchone()[0] == 0


def test_parse_name_uses_the_descriptor_patterns():
    from money_engine.services.statements import stockbook
    spec = statements.get("stock_ledger_sample").raw["stock"]
    assert stockbook.parse_name(spec, "範例一號(1111)") == ("1111", "範例一號")
    assert stockbook.parse_name(spec, "2222 範例二號") == ("2222", "範例二號")
    assert stockbook.parse_name(spec, "範例 (3333)") == ("3333", "範例")
    assert stockbook.parse_name(spec, "範例ETF(4444ETF)") == ("4444", "範例ETF")
    assert stockbook.parse_name(spec, "沒有代號") == ("", "沒有代號")
