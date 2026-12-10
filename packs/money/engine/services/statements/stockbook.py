"""手記的股票總帳（xlsx 檔）匯入（G17）：每一列照寫的數字記進撲滿的交易明細。

**工作表名、欄位位置、買賣的字都在描述檔**（內建的 `stock_ledger_sample` 是假的範例；自己的總帳放一份自己的描述檔）。

- 每一列照寫的記：股數、單價、價金、手續費、交易稅、淨收付，不重算。
- 當沖：同一天同一檔買賣相抵（當天歸零），而且那天有寫時間或備註裡有描述檔的 day_mark → 操盤帳戶的歷史倉。
- 其他 → 投資帳戶：每一檔照順序走，**最後一次歸零之後**還在場上的那幾列放進今年的投資倉，其餘放投資歷史倉。
- 股數空著的列（另外記在當沖表的）：當沖表有日期的照當沖表記（一組買＋賣），沒日期的寫進筆記。
- 心得表的文字跟著那一筆買進（同代號、同一天）；對不上的寫進歷史倉的筆記。資金縮水幅度那一串也寫進筆記。
- 歷史倉匯完就收倉（收倉日＝最後一筆），不算捐贈。重跑不會多：source_ref＝「<ref_prefix>:<表>:<列>」。
- 逐檔核對：匯入的淨收付加總＝總帳寫的（對不上列在 mismatches）。
"""
from __future__ import annotations

import re
from collections import defaultdict
from typing import Any

from ... import clock, db
from ...errors import InvalidInput, NotFound
from .. import xlsxlite

KIND = "stock_ledger"
TITLE = "股票總帳"
REQUIRED: tuple = ()
OPTIONAL: tuple = ()
OPTIONS = ("account",)
SOURCE = "xlsx"
COLUMNS = ("date", "product", "action", "shares", "price", "gross", "fee", "tax", "net", "note")
DAY_COLUMNS = ("product", "side", "buy_date", "buy_shares", "buy_price", "buy_fee", "sell_date", "sell_shares",
               "sell_price", "sell_fee", "tax", "reason")


def _ints(raw: Any, names) -> bool:
    return isinstance(raw, dict) and all(isinstance(raw.get(n), int) and raw[n] >= 0 for n in names)


def check(raw: dict) -> list[str]:
    from .formats import pattern_problem
    problems = []
    if raw.get("source") != "xlsx":
        problems.append("股票總帳的 source 要寫 xlsx")
    spec = raw.get("stock")
    if not isinstance(spec, dict):
        return problems + ["stock 要寫（工作表名、欄位位置、買賣的字）"]
    if not isinstance(spec.get("sheet"), str) or not spec["sheet"].strip():
        problems.append("stock.sheet 要寫總帳的工作表名")
    if not _ints(spec.get("columns"), COLUMNS):
        problems.append("stock.columns 要寫每一欄是第幾欄（從 0 起）：" + "、".join(COLUMNS))
    for key in ("buy_words", "sell_words"):
        if not isinstance(spec.get(key), list) or not spec[key]:
            problems.append(f"stock.{key} 要是清單")
    pats = spec.get("patterns")
    if not isinstance(pats, list) or not pats:
        problems.append("stock.patterns 要是正規表示式的清單（具名群組 code、name）")
    else:
        for i, p in enumerate(pats):
            problems += pattern_problem(p, f"stock.patterns[{i}]", ("code", "name"))
    day = spec.get("day_sheet")
    if day is not None and (not isinstance(day, dict) or not isinstance(day.get("name"), str)
                            or not _ints(day.get("columns"), DAY_COLUMNS)):
        problems.append("stock.day_sheet 要寫 name 與 columns（" + "、".join(DAY_COLUMNS) + "）")
    return problems


def _text(v: Any) -> str:
    return str(v if v is not None else "").strip()


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _price(v: float | None) -> str | None:
    return None if v is None else f"{v:.4f}".rstrip("0").rstrip(".")


def _day(v: Any) -> tuple[str | None, str | None]:
    stamp = xlsxlite.as_datetime(v)
    if stamp is None:
        return None, None
    t = stamp.strftime("%H:%M")
    return stamp.date().isoformat(), (None if t == "00:00" else t)


def parse_name(spec: dict, raw: Any) -> tuple[str, str]:
    """「範例公司(1234)」「1234 範例公司」→ (代號, 名字)；照描述檔的 patterns 一個一個試。"""
    text = _text(raw)
    for p in spec["patterns"]:
        m = re.match(p, text)
        if m:
            return m.group("code"), m.group("name").strip()
    return "", text


def _code_of(spec: dict, raw: Any) -> str:
    return parse_name(spec, raw)[0]


def _at(r: tuple, i: int | None) -> Any:
    return r[i] if i is not None and 0 <= i < len(r) else None


def read(fmt, head, body, file: str) -> dict[str, Any]:
    spec = fmt.raw["stock"]
    wb = head
    if spec["sheet"] not in wb:
        raise NotFound(f"檔案裡沒有「{spec['sheet']}」這張表", suggestions=wb.sheetnames[:5])
    col = spec["columns"]
    buy, sell = set(spec["buy_words"]), set(spec["sell_words"])
    marks_spec = spec.get("marks") or {}
    rows, placeholders, marks = [], [], []
    for i, r in enumerate(wb[spec["sheet"]].rows(min_row=2), start=2):
        action = _text(_at(r, col["action"]))
        if _at(r, col["product"]) and action in buy | sell:
            day, time = _day(_at(r, col["date"]))
            code, name = parse_name(spec, _at(r, col["product"]))
            shares, price = _num(_at(r, col["shares"])), _num(_at(r, col["price"]))
            if shares is None:                                      # 股數空著：當沖另外記在當沖表
                placeholders.append({"row": i, "date": day, "code": code, "name": name, "action": "buy" if action in buy else "sell"})
                continue
            note = _at(r, col["note"])
            rows.append({"row": i, "date": day, "time": time, "code": code, "name": name,
                         "action": "buy" if action in buy else "sell", "shares": int(round(shares)), "price": _price(price),
                         "gross": int(round(abs(_num(_at(r, col["gross"])) or 0))), "fee": int(round(_num(_at(r, col["fee"])) or 0)),
                         "tax": int(round(_num(_at(r, col["tax"])) or 0)), "net": int(round(_num(_at(r, col["net"])) or 0)),
                         "note": _text(note) if note and not isinstance(note, (int, float)) else ""})
        elif marks_spec and _num(_at(r, marks_spec.get("ratio"))) is not None and xlsxlite.as_date(_at(r, marks_spec.get("date"))):
            marks.append({"date": _day(_at(r, marks_spec["date"]))[0], "ratio": _num(_at(r, marks_spec["ratio"])),
                          "note": _text(_at(r, marks_spec.get("note")))})
    day_sheet = []
    ds = spec.get("day_sheet")
    if ds and ds["name"] in wb:
        c = ds["columns"]
        for i, r in enumerate(wb[ds["name"]].rows(min_row=2), start=2):
            if not _at(r, c["product"]) or _num(_at(r, c["buy_shares"])) is None:
                continue
            code, name = parse_name(spec, _at(r, c["product"]))
            buy_date = _day(_at(r, c["buy_date"]))[0]
            day_sheet.append({"row": i, "code": code, "name": name, "side": _text(_at(r, c["side"])), "buy_date": buy_date,
                              "buy_shares": int(_num(_at(r, c["buy_shares"])) or 0), "buy_price": _num(_at(r, c["buy_price"])),
                              "buy_fee": int(round(_num(_at(r, c["buy_fee"])) or 0)),
                              "sell_date": _day(_at(r, c["sell_date"]))[0] or buy_date,
                              "sell_shares": int(_num(_at(r, c["sell_shares"])) or 0), "sell_price": _num(_at(r, c["sell_price"])),
                              "sell_fee": int(round(_num(_at(r, c["sell_fee"])) or 0)),
                              "tax": int(round(_num(_at(r, c["tax"])) or 0)), "reason": _text(_at(r, c["reason"]))})
    texts = []
    for t in spec.get("text_sheets") or []:
        if t.get("name") not in wb:
            continue
        for i, r in enumerate(wb[t["name"]].rows(min_row=2), start=2):
            text = _text(_at(r, t.get("text")))
            if text and text not in (t.get("skip") or []) and _at(r, t.get("product", 0)):
                texts.append({"sheet": t["name"], "row": i, "code": _code_of(spec, _at(r, t.get("product", 0))),
                              "label": _text(_at(r, t.get("product", 0))), "date": _day(_at(r, t.get("date", 1)))[0], "text": text})
    return {"file": file, "rows": rows, "placeholders": placeholders, "marks": marks, "day_sheet": day_sheet, "texts": texts}


def classify(rows: list[dict[str, Any]], day_mark: str) -> dict[int, str]:
    """每一列放哪裡：day（操盤歷史倉）、current（今年的投資倉）、history（投資歷史倉）。"""
    key = lambda r: r["code"] or r["name"]                     # noqa: E731 — 沒寫代號的照名字分
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        groups[(r["date"], key(r))].append(r)
    where: dict[int, str] = {}
    for g in groups.values():
        bought = sum(x["shares"] for x in g if x["action"] == "buy")
        sold = sum(x["shares"] for x in g if x["action"] == "sell")
        marked = any(x["time"] or (day_mark and day_mark in x["note"]) for x in g)
        if bought and bought == sold and marked:                # 當天沒賣完、留過夜的不算當沖
            for x in g:
                where[x["row"]] = "day"
    pos: dict[str, int] = defaultdict(int)
    last_flat: dict[str, int] = {}
    order: dict[str, list[int]] = defaultdict(list)
    for r in sorted((x for x in rows if x["row"] not in where), key=lambda x: (x["date"], x["row"])):
        k = key(r)
        pos[k] += r["shares"] if r["action"] == "buy" else -r["shares"]
        order[k].append(r["row"])
        if pos[k] == 0:
            last_flat[k] = len(order[k])
    for code, seq in order.items():
        cut = last_flat.get(code, 0)
        for k, row in enumerate(seq):
            where[row] = "history" if pos[code] == 0 or k < cut else "current"
    return where


def _account(w, name: str, layer: str) -> dict[str, Any]:
    from .. import books, refdata
    try:
        acc = refdata.resolve_account(w.conn, name)
    except NotFound:
        return refdata.add_account(w, name=name, kind="securities", asset_class=layer,
                                   purpose="投資：以年為期" if layer == "invest" else "資金操盤：停損額打完就沒了")
    if (acc.get("asset_class") or "") != layer:
        raise InvalidInput(f"{acc['name']} 現在不算「{books.LAYERS[layer]}」", hint="到設定的帳戶改它的「算撲滿哪一層」，或換一個帳戶名稱")
    return acc


def _book(w, acc: dict[str, Any], name: str, *, kind: str, start: str, end: str | None) -> dict[str, Any]:
    from .. import books
    found = w.conn.execute("SELECT id FROM books WHERE account_id = ? AND name = ?", (acc["id"], name)).fetchone()
    if found:
        return books.get(w.conn, found[0])
    return books.create(w, account=acc["id"], name=name, kind=kind, start=start, end=end)


def _add(w, r: dict[str, Any], book: dict[str, Any], note: str, acc: dict[str, Any], *, day_trade: bool, ref: str):
    from .. import trades
    same = w.conn.execute("SELECT id FROM trades WHERE source = ? AND source_ref = ?", (SOURCE, ref)).fetchone()
    if same:
        return {"status": "replayed", "id": same["id"]}
    return trades.add(w, date=r["date"], action=r["action"], symbol=r["code"], name=r["name"], shares=r["shares"],
                      price=r["price"], gross=r["gross"] or None, fee=r["fee"], tax=r["tax"], net=r["net"],
                      account=acc["name"], note=note, source=SOURCE, source_ref=ref, book=book["id"],
                      time=r.get("time"), day_trade=day_trade, check=False, allow_closed=True)


def run(conn, fmt, data: dict[str, Any], *, account: Any = None, dry_run: bool = False, actor: str = "import") -> dict[str, Any]:
    from .. import books, trades
    spec = fmt.raw["stock"]
    rows = data["rows"]
    if not rows:
        raise InvalidInput(f"「{spec['sheet']}」沒有可以匯入的列")
    where = classify(rows, spec.get("day_mark", ""))
    prefix = spec.get("ref_prefix") or fmt.id
    names = spec.get("books") or {}
    accounts = spec.get("accounts") or {}
    texts_by = defaultdict(list)
    for t in data["texts"]:
        texts_by[(t["code"], t["date"])].append(t)
    used: set[tuple[str, int]] = set()
    year = clock.today().year
    report: dict[str, Any] = {"kind": KIND, "format": fmt.id, "file": data["file"], "dry_run": dry_run, "rows": len(rows),
                              "created": 0, "replayed": 0, "by_book": defaultdict(int), "placeholders": data["placeholders"],
                              "mismatches": [], "undated_day_trades": [], "texts_unmatched": []}
    with db.write(conn, actor=actor, source=SOURCE, command="import_statement stock_ledger", dry_run=dry_run) as w:
        inv = _account(w, str(account or accounts.get("invest") or "證券-投資"), "invest")
        trd = _account(w, str(accounts.get("trading") or "證券-操盤"), "trading")
        dates = sorted(r["date"] for r in rows)
        hist_inv = _book(w, inv, names.get("invest_history", "投資歷史倉"), kind="history", start=dates[0], end=None)
        hist_trd = _book(w, trd, names.get("trading_history", "操盤歷史倉"), kind="history", start=dates[0], end=None)
        current = None
        if any(v == "current" for v in where.values()):
            current = _book(w, inv, names.get("current", "{year} 投資").replace("{year}", str(year)), kind="real",
                            start=f"{year}-01-01", end=f"{year}-12-31")
        target = {"history": hist_inv, "current": current, "day": hist_trd}
        expected: dict[str, int] = defaultdict(int)
        for r in sorted(rows, key=lambda x: (x["date"], x["row"])):
            spot = where[r["row"]]
            book = target[spot]
            note = r["note"]
            if r["action"] == "buy":
                for t in texts_by.get((r["code"], r["date"]), []):
                    if (t["sheet"], t["row"]) not in used:
                        used.add((t["sheet"], t["row"]))
                        note = (note + "\n" if note else "") + f"心得（{t['sheet']}）：{t['text']}"
            t = _add(w, r, book, note, inv if spot != "day" else trd, day_trade=spot == "day",
                     ref=f"{prefix}:{spec['sheet']}:{r['row']}")
            report["created" if t["status"] == "created" else "replayed"] += 1
            report["by_book"][book["name"]] += 1
            expected[r["code"]] += r["net"]
        ds_name = (spec.get("day_sheet") or {}).get("name", "")
        for d in data["day_sheet"]:
            if not d["buy_date"]:
                report["undated_day_trades"].append(d)
                continue
            for leg in ("buy", "sell"):
                shares, price = d[f"{leg}_shares"], d[f"{leg}_price"] or 0
                gross, fee = int(round(shares * price)), d[f"{leg}_fee"]
                tax = d["tax"] if leg == "sell" else 0
                net = -(gross + fee) if leg == "buy" else gross - fee - tax
                r = {"date": d["sell_date"] if leg == "sell" else d["buy_date"], "time": None, "code": d["code"],
                     "name": d["name"], "action": leg, "shares": shares, "price": _price(price), "gross": gross, "fee": fee,
                     "tax": tax, "net": net}
                note = f"當沖表（{d['side']}）：{d['reason']}" if leg == "buy" and d["reason"] else ""
                t = _add(w, r, hist_trd, note, trd, day_trade=True, ref=f"{prefix}:{ds_name}:{d['row']}:{leg}")
                report["created" if t["status"] == "created" else "replayed"] += 1
                report["by_book"][hist_trd["name"]] += 1
        report["texts_unmatched"] = [t for t in data["texts"] if (t["sheet"], t["row"]) not in used]
        _notes(w, hist_inv, hist_trd, data, report)
        for code, want in expected.items():                    # 逐檔核對：匯入的淨收付＝總帳寫的
            got = w.conn.execute("SELECT COALESCE(SUM(net), 0) FROM trades WHERE source = ? AND source_ref LIKE ? "
                                 "AND (symbol = ? OR (symbol = '' AND ? = ''))",
                                 (SOURCE, f"{prefix}:{spec['sheet']}:%", code, code)).fetchone()[0]
            if got != want:
                report["mismatches"].append({"code": code, "sheet": want, "imported": got})
        books.recheck(w)
        for b in (hist_inv, hist_trd):
            if books.get(w.conn, b["id"])["status"] == "open":
                last = w.conn.execute("SELECT MAX(date) FROM trades WHERE book_id = ?", (b["id"],)).fetchone()[0]
                books.close(w, b["id"], day=last or dates[-1])
        report["open_positions"] = [{"symbol": i["symbol"], "name": i["name"], "shares": i["shares"], "cost": i["cost"]}
                                    for i in trades.positions(w.conn, account=inv["name"])["items"] if i["shares"]]
        report["books"] = [{"name": b["name"], "kind": b["kind_name"], "status": b["status_name"], "result": b["result"],
                            "trades": b["trades"]} for b in books.list_books(w.conn, include_archived=True)
                           if b["account_id"] in (inv["id"], trd["id"])]
        report["batch_id"] = None if dry_run or not w.changes else w.batch_id
    report["by_book"] = dict(report["by_book"])
    return report


def _notes(w, hist_inv, hist_trd, data, report) -> None:
    """歷史倉的筆記（只在還空著時寫）：資金縮水幅度、對不上的心得、沒日期的當沖、股數空著的列。"""
    from .. import books
    lines = ["從手記的股票總帳匯入；歷史倉收倉不算捐贈。"]
    if data["marks"]:
        lines.append("資金狀態（資金縮水幅度）：")
        lines += [f"- {m['date']} {m['ratio'] * 100:+.1f}%" + (f"　{m['note']}" if m["note"] else "") for m in data["marks"]]
    if report["texts_unmatched"]:
        lines.append("對不上交易的心得：")
        lines += [f"- {t['label']} {t['date'] or ''}：{t['text']}" for t in report["texts_unmatched"]]
    tlines = ["手記時代的當沖（總帳同一天有時間或寫了當沖的那一組、當沖表）。"]
    if report["undated_day_trades"]:
        tlines.append("當沖表裡沒有日期、沒匯入的：")
        tlines += [f"- {d['name']}({d['code']}) {d['side']} 買 {d['buy_shares']} @ {d['buy_price']}、賣 {d['sell_shares']} @ "
                   f"{d['sell_price']}" + (f"：{d['reason']}" if d["reason"] else "") for d in report["undated_day_trades"]]
    if data["placeholders"]:
        tlines.append("總帳裡股數空著的列（另外記在當沖表；沒有數字的等對帳單補）：")
        seen = defaultdict(list)
        for p in data["placeholders"]:
            seen[(p["date"], p["code"], p["name"])].append("買" if p["action"] == "buy" else "賣")
        tlines += [f"- {d} {n}({c})：{'、'.join(a)}" for (d, c, n), a in seen.items()]
    for b, text in ((hist_inv, "\n".join(lines)), (hist_trd, "\n".join(tlines))):
        if not books.get(w.conn, b["id"])["note"]:
            books.update(w, b["id"], note=text[:4000])
