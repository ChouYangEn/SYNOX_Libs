"""舊試算表（xlsx 檔）匯入：一個活頁簿分成幾個 part，各自寫進帳本（G16）。

**表名、標籤名、哪個字算哪一格都在描述檔**（程式裡不寫任何人自己的試算表長什麼樣子）：內建的 `workbook_sample` 是假的範例，
自己的試算表就在自己檔案資料夾的 formats/ 放一份描述檔（同樣的鍵，換成自己表上的字）。

    part＝ledger   記帳表：逐日逐類別的格子 → 支出（每一格一筆）；借出 → 應收轉帳；小日記；雜支的品項；
                   「規劃額度」那一列 → 細項的預設預算；「實際總花銷」那一列 → 逐類核對（對不上的列在 mismatches）
    part＝debts    總覽表的負債區塊（自借款、分期）→ 負債與排程（今天以前到期的當作已付；日期跳回去就照第一期每月推算）
    part＝assets   細項表的資產區塊 → 帳戶（備用金群組、底線／目標）＋最後統計日期的核對餘額
    part＝plan     細項表的支出計畫 → 期計畫的各格分配＋固定項目（薪水含扣繳、房租、描述檔列的固定項目）
    part＝invest   投資表的每月收穫與心得 → 投資月損益；細項表的入金、進場日、年化 → 投資設定；證券配置 → 部位快照
    不給 part＝全部（描述檔沒寫的那一段跳過）

規則（跟單機版一樣）：每一格一筆、source＝import、source_ref＝「xlsx:<表>!<格>」：重跑不會多；舊表沒記付款方式 → 記在
描述檔的 unknown_account；沒有時間 → 空著。整個匯入是一批寫入（可以整批復原）；試算（dry_run）什麼都不寫。
"""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from ... import clock, db
from ...errors import InvalidInput, NotFound
from .. import xlsxlite

KIND = "workbook"
TITLE = "舊試算表"
REQUIRED: tuple = ()
OPTIONAL: tuple = ()
OPTIONS = ("part",)
PARTS = ("ledger", "debts", "assets", "plan", "invest")
SHEETS = ("ledger", "overview", "detail", "invest")


def _strmap(raw: Any) -> bool:
    return isinstance(raw, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in raw.items())


def check(raw: dict) -> list[str]:
    problems = []
    if raw.get("source") != "xlsx":
        problems.append("舊試算表的 source 要寫 xlsx")
    sheets = raw.get("sheets")
    if not _strmap(sheets) or not sheets or set(sheets) - set(SHEETS):
        problems.append("sheets 要是「ledger／overview／detail／invest → 工作表名字」的物件")
    led = raw.get("ledger")
    if led is not None and (not isinstance(led, dict) or not _strmap(led.get("tags")) or not led.get("tags")):
        problems.append("ledger.tags 要是「表上的欄名 → 類別」的物件")
    plan = raw.get("plan")
    if plan is not None and (not isinstance(plan, dict) or not _strmap(plan.get("buckets") or {})):
        problems.append("plan.buckets 要是「表上的類別 → 格子代號」的物件")
    debts = raw.get("debts")
    if debts is not None and (not isinstance(debts, dict) or not _strmap(debts.get("blocks"))
                              or set(debts["blocks"].values()) - {"self_loan", "card_installment", "credit_loan"}):
        problems.append("debts.blocks 要是「區塊標題 → self_loan／card_installment／credit_loan」的物件")
    return problems


def read(fmt, head, body, file: str) -> dict[str, Any]:
    """head＝xlsxlite.Workbook（xlsx 的 adapter 拿整個活頁簿，不是一張表）。"""
    return {"file": file, "book": head}


def _text(v: Any) -> str:
    return str(v if v is not None else "").strip()


def _num(value: Any) -> int:
    if value is None or value == "" or isinstance(value, (str, bool)):
        return 0
    return int(round(float(value)))


def _sheet(fmt, wb, key: str):
    name = (fmt.raw.get("sheets") or {}).get(key)
    if not name:
        raise InvalidInput(f"描述檔「{fmt.id}」沒寫 sheets.{key}")
    if name not in wb:
        raise NotFound(f"檔案裡沒有工作表「{name}」", suggestions=wb.sheetnames[:5])
    return wb[name]


def _ensure_account(w, name: str, kind: str, purpose: str) -> dict[str, Any]:
    from .. import refdata
    for a in refdata.accounts(w.conn, include_inactive=True):
        if a["name"] == name:
            return a
    return refdata.add_account(w, name=name, kind=kind, purpose=purpose)


def _items(prices: Any, names: Any, sep: str) -> list[dict[str, Any]]:
    """品項金額「120；45；0；」與品項名字「影印；郵資；」配對；金額 0 的略過。"""
    ps = [p.strip() for p in _text(prices).split(sep)]
    ns = [n.strip() for n in _text(names).split(sep)]
    return [{"name": n[:100], "amount": int(round(float(p)))} for p, n in zip(ps, ns)
            if re.fullmatch(r"-?\d+(\.\d+)?", p) and float(p) != 0 and n]


# ── ledger ─────────────────────────────────────────────────────────────────────

def import_ledger(w, fmt, wb) -> dict[str, Any]:
    from .. import notes, periods, plans, refdata, transactions as tx
    spec = fmt.raw.get("ledger") or {}
    ws = _sheet(fmt, wb, "ledger")
    marker = spec.get("marker", "[ TAGS ]")
    tags: dict[str, str] = spec["tags"]
    lend_tag = spec.get("lend_tag")
    header_row = next((r for r in range(1, 11) if _text(ws.cell(r, 1).value) == marker), None)
    if header_row is None:
        raise InvalidInput(f"工作表「{ws.title}」找不到「{marker}」那一列")
    columns = {_text(ws.cell(header_row, c).value): c for c in range(2, ws.max_column + 1) if _text(ws.cell(header_row, c).value)}
    if not any(t in columns for t in tags):
        raise InvalidInput(f"工作表「{ws.title}」的欄名一個都認不得", hint="描述檔 ledger.tags 的欄名要跟表上一樣")
    note_col = columns.get(spec.get("note_tag", ""))
    price_col, name_col = columns.get(spec.get("item_prices", "")), columns.get(spec.get("item_names", ""))
    items_tag, sep = spec.get("items_tag"), spec.get("separator", "；")
    budget_row, actual_row = header_row + 1, header_row + 2
    unknown = _ensure_account(w, spec.get("unknown_account", "未指定（舊表匯入）"), "cash", "舊試算表沒有記付款方式")
    cats = {tag: refdata.find_category(w.conn, name) for tag, name in tags.items()}
    lend_cat = refdata.system_category(w.conn, "lend")
    report: dict[str, Any] = {"sheet": ws.title, "created": 0, "skipped": 0, "notes": 0, "days": 0, "first_date": None,
                              "last_date": None, "imported": {}, "expected": {}, "budgets": {}, "mismatches": [],
                              "missing_categories": sorted({n for t, n in tags.items() if cats[t] is None})}

    def seen(ref: str) -> bool:
        return w.conn.execute("SELECT 1 FROM transactions WHERE source = 'import' AND source_ref = ? AND item_idx = 0",
                              (ref,)).fetchone() is not None

    lend_word = lend_cat["name"] if lend_cat else "借出"
    lend_account = None
    for row in range(actual_row + 1, ws.max_row + 1):
        day = xlsxlite.as_date(ws.cell(row, 1).value)
        if day is None or isinstance(ws.cell(row, 1).value, str):
            if report["days"]:
                break                                         # 日期區結束（後面是月統計）
            continue
        report["days"] += 1
        report["first_date"] = report["first_date"] or day.isoformat()
        report["last_date"] = day.isoformat()
        for tag, col in columns.items():
            if tag not in tags and tag != lend_tag:
                continue
            amount = _num(ws.cell(row, col).value)
            if amount == 0:
                continue
            ref = f"xlsx:{ws.title}!{ws.cell(row, col).coordinate}"
            key = tags.get(tag, lend_word)
            report["imported"][key] = report["imported"].get(key, 0) + amount
            if seen(ref):
                report["skipped"] += 1
                continue
            if tag == lend_tag:
                lend_account = lend_account or _ensure_account(w, spec.get("lend_account", "借出（舊表）"), "receivable",
                                                               "舊試算表的借出")
                tx.create(w, kind="transfer", amount=abs(amount), date=day, account_id=unknown["id"],
                          to_account_id=lend_account["id"], purpose="lend", category_id=lend_cat["id"] if lend_cat else None,
                          description=f"{lend_word}（舊表）", source="import", source_ref=ref)
            else:
                items = _items(ws.cell(row, price_col).value, ws.cell(row, name_col).value, sep) \
                    if tag == items_tag and price_col and name_col else []
                tx.create(w, kind="expense", amount=amount, date=day, account_id=unknown["id"],
                          category_id=cats[tag]["id"] if cats[tag] else None, items=items,
                          description="、".join(i["name"] for i in items)[:200], source="import", source_ref=ref)
            report["created"] += 1
        if note_col:
            text = _text(ws.cell(row, note_col).value)
            if text:
                r = notes.put(w, day, text)
                report["notes"] += 1 if r["changed"] else 0
    for tag, col in columns.items():                          # 規劃額度 → 細項預設預算；實際總花銷 → 核對
        if tag not in tags:
            continue
        name = tags[tag]
        expected = _num(ws.cell(actual_row, col).value)
        if expected:
            report["expected"][name] = expected
        budget = _num(ws.cell(budget_row, col).value)
        if budget > 0 and cats[tag] and cats[tag]["default_budget"] != budget:
            refdata.update_category(w, cats[tag]["id"], default_budget=budget)
            report["budgets"][name] = budget
    for name in sorted((set(report["expected"]) | set(report["imported"])) - {lend_word}):
        if report["expected"].get(name, 0) != report["imported"].get(name, 0):
            report["mismatches"].append({"category": name, "sheet": report["expected"].get(name, 0),
                                         "imported": report["imported"].get(name, 0)})
    report["total_imported"] = sum(v for k, v in report["imported"].items() if k != lend_word)
    report["total_expected"] = sum(report["expected"].values())
    if report["first_date"] and report["budgets"]:
        period = periods.period_for(w.conn, date.fromisoformat(report["first_date"]))
        plan = plans.set_plan(w, period.key, group_budgets=plans.default_group_budgets(w.conn), source="import")
        report["plan"] = {"period": period.key, "living_budget": plan.get("living_budget")}
    return report


# ── debts ──────────────────────────────────────────────────────────────────────

def _debt_blocks(ws, spec) -> list[dict[str, Any]]:
    blocks = []
    total_word = spec.get("total_word", "總額")
    for cell in ws.cells():
        kind = spec["blocks"].get(_text(cell.value))
        if not kind:
            continue
        r0, c0 = cell.row, cell.column
        rows = []
        for r in range(r0 + 1, min(r0 + 80, ws.max_row + 1)):
            no, due, amount, why = (ws.cell(r, c0 + k).value for k in range(4))
            if _text(due) == total_word or (no is None and due is None):
                break
            day = xlsxlite.as_date(due) if not isinstance(due, str) or "/" in due or "-" in due else None
            if isinstance(no, (int, float)) and not isinstance(no, bool) and no >= 1 and _num(amount) > 0 and day:
                rows.append({"no": int(no), "due": day, "amount": _num(amount), "why": _text(why)})
        if rows:
            names = [x["why"] for x in rows if x["why"]]
            blocks.append({"kind": kind, "cell": cell.coordinate, "rows": rows,
                           "name": max(sorted(set(names)), key=names.count) if names else _text(cell.value),
                           "first_due": rows[0]["due"], "periods": len(rows), "principal": sum(x["amount"] for x in rows),
                           "per_period": rows[-1]["amount"], "dates_ok": all(b["due"] > a["due"] for a, b in zip(rows, rows[1:]))})
    return blocks


def import_debts(w, fmt, wb) -> dict[str, Any]:
    from .. import debts, refdata
    spec = fmt.raw.get("debts") or {}
    ws = _sheet(fmt, wb, "overview")
    card = next((a for a in refdata.accounts(w.conn) if a["kind"] == "credit_card"), None)
    report: dict[str, Any] = {"sheet": ws.title, "created": [], "skipped": 0, "notes": []}
    for b in _debt_blocks(ws, spec):
        kind, account = b["kind"], spec.get("account")
        if kind == "card_installment":
            if card is None:
                kind, account = "credit_loan", None
                report["notes"].append(f"「{b['name']}」沒有信用卡帳戶可掛，先記成信貸")
            else:
                account = card["name"]
        if kind == "credit_loan":
            account = None
        if not b["dates_ok"]:
            report["notes"].append(f"「{b['name']}」舊表後段的還款日期有跳回去的情形，改用第一期 {b['first_due']} 每月推算")
        r = debts.create(w, name=b["name"], kind=kind, periods=b["periods"], principal=b["principal"],
                         per_period=b["per_period"], start_date=b["first_due"].isoformat(), account=account,
                         nature="positive", paid_before=clock.today().isoformat(),
                         note="舊試算表匯入（今天以前到期的期數當作已付）" + ("；借自哪個帳戶舊表沒寫" if kind == "self_loan" else ""),
                         source="import", source_ref=f"xlsx:{ws.title}!{b['cell']}")
        if r["status"] == "replayed":
            report["skipped"] += 1
            continue
        d = r["debt"]
        report["created"].append({"id": d["id"], "name": d["name"], "kind": d["kind_label"], "per_period": d["per_period"],
                                  "periods": d["periods"], "paid_count": d["paid_count"], "remaining": d["remaining"]})
    return report


# ── assets ─────────────────────────────────────────────────────────────────────

def _find_head(ws, first: str, second: str, gap: int, min_row: int = 1, max_row: int | None = None):
    found = None
    for cell in ws.cells(min_row, max_row):
        if _text(cell.value) == first and _text(ws.cell(cell.row, cell.column + gap).value) == second:
            found = cell
    return found


def _clean_name(text: str) -> str:
    return re.sub(r"\[(.+?)\]\s*", r"\1 ", text).strip()


def import_assets(w, fmt, wb) -> dict[str, Any]:
    from .. import balances, refdata
    spec = fmt.raw.get("assets") or {}
    ws = _sheet(fmt, wb, "detail")
    as_of = None
    for r in range(1, 4):
        for c in range(1, 8):
            if _text(ws.cell(r, c).value) == spec.get("date_label", "最後統計日期"):
                as_of = xlsxlite.as_date(ws.cell(r + 1, c).value)
    as_of = (as_of or clock.today()).isoformat()
    head = _find_head(ws, spec.get("head", "資產類別"), spec.get("amount", "目前金額"), 2)
    if head is None:
        raise InvalidInput(f"「{ws.title}」找不到資產區塊（「{spec.get('head', '資產類別')}」「{spec.get('amount', '目前金額')}」那一列）")
    r0, c0 = head.row, head.column
    items, group = [], None
    for r in range(r0 + 1, r0 + 30):
        label = _text(ws.cell(r, c0).value)
        if label.startswith(spec.get("end", "資產總價值")):
            break
        group = label or group
        name = _text(ws.cell(r, c0 + 1).value)
        if name:
            items.append({"group": group, "name": name, "amount": _num(ws.cell(r, c0 + 2).value),
                          "note": _text(ws.cell(r, c0 + 4).value), "floor": _num(ws.cell(r, c0 + 5).value) or None,
                          "target": _num(ws.cell(r, c0 + 6).value) or None})
    report: dict[str, Any] = {"sheet": ws.title, "as_of": as_of, "accounts": [], "notes": []}
    renames = spec.get("renames") or []
    for it in items:
        if it["amount"] == 0 and not it["floor"] and it["group"] not in (spec.get("keep_zero_groups") or []):
            continue
        if it["group"] and any(word in it["group"] for word in spec.get("skip_groups") or []):
            continue
        name, amount, kind, purpose = _clean_name(it["name"]), it["amount"], "bank", it["note"]
        reserve = next((g for word, g in (spec.get("reserve_words") or {}).items() if word in name), None)
        if it["group"] == spec.get("securities_group") or any(wd in name for wd in spec.get("securities_words") or []):
            kind = "securities"
        rule = next((x for x in renames if x.get("contains", "\0") in name
                     and (not x.get("group") or x["group"] == it["group"])), None)
        if rule:
            name, kind, purpose = rule.get("name", name), rule.get("kind", kind), rule.get("purpose", purpose)
            minus = rule.get("minus") or []
            part = next((x["amount"] for x in items if minus and x is not it and all(m in x["name"] for m in minus)), 0)
            if part:
                amount -= part
                report["notes"].append(f"「{it['name']}」{it['amount']:,} 含「{'＋'.join(minus)}」那一項，扣掉 {part:,} 避免重複算")
        existing = next((a for a in refdata.accounts(w.conn, include_inactive=True) if a["name"] == name), None)
        fields = {"purpose": purpose, "reserve_group": reserve, "floor_amount": it["floor"], "target_amount": it["target"]}
        if existing:
            refdata.update_account(w, existing["id"], **{k: v for k, v in fields.items() if v})
            status = "updated"
        else:
            refdata.add_account(w, name=name, kind=kind, **fields)
            status = "created"
        snap = balances.set_snapshot(w, account=name, balance=amount, as_of=as_of, note="舊試算表匯入", source="import")
        report["accounts"].append({"name": name, "status": status, "balance": amount, "reserve_group": reserve,
                                   "floor": it["floor"], "target": it["target"], "diff": snap["diff"]})
    return report


# ── plan ───────────────────────────────────────────────────────────────────────

def import_plan(w, fmt, wb) -> dict[str, Any]:
    from .. import debts, periods, plans, recurring
    spec = fmt.raw.get("plan") or {}
    ws = _sheet(fmt, wb, "detail")
    salary, month = None, None
    for r in range(1, 8):
        for c in range(1, 10):
            v = _text(ws.cell(r, c).value)
            if v == spec.get("salary_label", "表定薪資"):
                salary = _num(ws.cell(r + 1, c).value) or None
            if v == spec.get("month_label", "目前月份"):
                month = xlsxlite.as_date(ws.cell(r + 1, c).value)
    head = _find_head(ws, spec.get("head", "支出類別"), spec.get("amount", "預計金額"), 2, 1, 40)
    if head is None:
        raise InvalidInput(f"「{ws.title}」找不到支出計畫（「{spec.get('head', '支出類別')}」「{spec.get('amount', '預計金額')}」那一列）")
    r0, c0 = head.row, head.column
    items, group = [], None
    for r in range(r0 + 1, r0 + 40):
        label = _text(ws.cell(r, c0).value)
        if label.startswith(spec.get("end", "預計支出總計")):
            break
        group = label or group
        name = _text(ws.cell(r, c0 + 1).value)
        if name:
            items.append({"group": group, "name": name, "amount": _num(ws.cell(r, c0 + 2).value)})
    known = set(plans.bucket_ids(w.conn))
    buckets: dict[str, int] = {}
    for it in items:
        b = (spec.get("buckets") or {}).get(it["group"] or "")
        if b and b != "living" and b in known:
            buckets[b] = buckets.get(b, 0) + it["amount"]
    if "debt" in known:
        buckets["debt"] = sum(d["per_period"] for d in debts.all_debts(w.conn))
    latest = w.conn.execute("SELECT p.period FROM period_plans p JOIN periods q ON q.key = p.period "
                            "ORDER BY q.start_date DESC LIMIT 1").fetchone()
    target = latest[0] if latest else periods.period_for(w.conn, month or clock.today()).key
    plans.set_plan(w, target, income_expected=salary, buckets=buckets, source="import")
    report: dict[str, Any] = {"sheet": ws.title, "plan_period": target, "income_expected": salary, "buckets": buckets,
                              "recurring": [], "notes": [f"各格分配寫在 {target} 期的計畫（之後的期沿用）"]}
    existing = {r["name"] for r in recurring.all_items(w.conn, include_inactive=True)}
    account, day = spec.get("account"), int(spec.get("day", 5))

    def add(name, **kw):
        if name in existing:
            report["recurring"].append({"name": name, "status": "skipped"})
            return
        recurring.add(w, name=name, note="舊試算表匯入", account=account, day_of_month=day, **kw)
        existing.add(name)
        report["recurring"].append({"name": name, "status": "created", "amount": kw.get("amount")})

    deductions = {cat: it["amount"] for it in items for key, cat in (spec.get("deductions") or {}).items()
                  if key in it["name"] and it["amount"]}
    if salary:
        add(spec.get("salary_name", "薪水"), kind="income", amount=salary, category=spec.get("salary_category", "薪資"),
            deductions=deductions or None)
    rent = spec.get("rent") or {}
    for it in items:
        if not it["amount"]:
            continue
        if rent.get("word") and rent["word"] in it["name"]:
            amount = it["amount"]
            cut = int(rent.get("utilities") or 0)
            if rent.get("utilities_word") and rent["utilities_word"] in it["name"] and amount > cut > 0:
                amount -= cut
                report["notes"].append(f"「{it['name']}」{it['amount']:,} 拆成房租 {amount:,}；水電瓦斯等帳單進來再記")
            add(rent.get("name", rent["word"]), kind="expense", amount=amount, category=rent.get("category", rent["word"]))
            continue
        for key, pair in (spec.get("fixed") or {}).items():
            if key in it["name"]:
                add(pair[0], kind="expense", amount=it["amount"], category=pair[1])
    return report


# ── invest ─────────────────────────────────────────────────────────────────────

def _label_value(ws, label: str, rows: range, cols: range) -> Any:
    for r in rows:
        for c in cols:
            if _text(ws.cell(r, c).value) == label:
                return ws.cell(r, c + 1).value
    return None


def import_invest(w, fmt, wb) -> dict[str, Any]:
    from .. import invest, refdata
    spec = fmt.raw.get("invest") or {}
    dt, ws = _sheet(fmt, wb, "detail"), _sheet(fmt, wb, "invest")
    rows, cols = range(1, dt.max_row + 1), range(1, 12)
    capital = _num(_label_value(dt, spec.get("capital_label", "原始入金額度"), rows, cols)) or None
    start = xlsxlite.as_date(_label_value(dt, spec.get("start_label", "進場日期"), rows, cols))
    rate = _label_value(dt, spec.get("rate_label", "年化增長率(%)"), rows, cols)
    as_of = xlsxlite.as_date(_label_value(dt, spec.get("date_label", "最後統計日期"), range(spec.get("date_from_row", 1),
                                                                                         dt.max_row + 1), cols))
    account = next((a["name"] for a in refdata.accounts(w.conn) if a["kind"] == "securities" and not a.get("reserve_group")),
                   None)
    report: dict[str, Any] = {"months": [], "holdings": 0, "notes": []}
    if account is None:
        account = spec.get("account", "證券戶")
        refdata.add_account(w, name=account, kind="securities", purpose="投資部位")
        report["notes"].append(f"沒有證券帳戶，建了「{account}」")
    invest.set_config(w, capital=capital, start=start.isoformat() if start else None,
                      target_year=float(rate) if isinstance(rate, (int, float)) and not isinstance(rate, bool) else None)
    report["config"] = invest.config(w.conn)
    head = next((c for c in ws.cells(1, 10) if _text(c.value) == spec.get("month_head", "進場月份")), None)
    if head is None:
        raise InvalidInput(f"「{ws.title}」找不到「{spec.get('month_head', '進場月份')}」那一列")
    names = {_text(ws.cell(head.row, c).value): c for c in range(1, ws.max_column + 1) if _text(ws.cell(head.row, c).value)}
    gain_col = names.get(spec.get("gain", "收穫"))
    year, prev = (start.year if start else clock.today().year), None
    for r in range(head.row + 1, head.row + 40):
        m = ws.cell(r, head.column).value
        if not isinstance(m, (int, float)) or isinstance(m, bool) or not 1 <= int(m) <= 12:
            break
        m = int(m)
        if prev is not None and m < prev:
            year += 1
        prev = m
        gain = ws.cell(r, gain_col).value if gain_col else None
        if not isinstance(gain, (int, float)) or isinstance(gain, bool):
            continue
        if start and (year, m) < (start.year, start.month):
            report["notes"].append(f"{year}-{m:02d} 在進場日 {start.isoformat()} 之前（{_num(gain):,}），舊表也不算進累計，沒有匯入")
            continue
        note = ""
        for c in range(gain_col + 1, ws.max_column + 2):
            v = ws.cell(r, c).value
            if isinstance(v, str) and v.strip() and not v.startswith(("#", "多", "=")) and "%" not in v:
                note = v.strip()
        res = invest.add_month(w, month=f"{year}-{m:02d}", pnl=_num(gain), account=account, note=note, source="import")
        report["months"].append({"month": f"{year}-{m:02d}", "pnl": _num(gain), "note": note, "status": res["status"]})
    head2 = _find_head(dt, spec.get("holdings_head", "資產類別"), spec.get("holdings_amount", "目前金額"), 3,
                       spec.get("holdings_from_row", 1), None)
    if head2 is not None:
        items, bucket = [], None
        ends = spec.get("holdings_end") or ["目前累計", "總目標額"]
        for r in range(head2.row + 1, head2.row + 25):
            label = _text(dt.cell(r, head2.column).value)
            if any(label.startswith(e) for e in ends):
                break
            bucket = label or bucket
            name = _text(dt.cell(r, head2.column + 1).value) or bucket
            value = _num(dt.cell(r, head2.column + 3).value)
            if value:
                items.append({"bucket": bucket or "未分類", "name": name, "market_value": value})
        if items:
            day = (as_of or clock.today()).isoformat()
            invest.set_holdings(w, items=items, as_of=day, account=account, source="import")
            report.update(holdings=len(items), holdings_total=sum(i["market_value"] for i in items), holdings_as_of=day)
    report["account"] = account
    return report




def run(conn, fmt, data: dict[str, Any], *, part: Any = None, dry_run: bool = False, actor: str = "import") -> dict[str, Any]:
    wanted = [p.strip() for p in str(part or "").replace("，", ",").split(",") if p.strip()]
    unknown = [p for p in wanted if p not in PARTS]
    if unknown:
        raise InvalidInput(f"不認得的 part：{'、'.join(unknown)}", hint="可以是：" + "、".join(PARTS))
    parts = wanted or [p for p in PARTS if fmt.raw.get(p) is not None]       # 描述檔有寫的那幾段
    wb = data["book"]
    out: dict[str, Any] = {"kind": KIND, "format": fmt.id, "file": data["file"], "dry_run": dry_run, "parts": {}}
    with db.write(conn, actor=actor, source="import", command="import_statement workbook", dry_run=dry_run) as w:
        if "ledger" in parts:
            out["parts"]["ledger"] = import_ledger(w, fmt, wb)
        if "debts" in parts:
            out["parts"]["debts"] = import_debts(w, fmt, wb)
        if "assets" in parts:
            out["parts"]["assets"] = import_assets(w, fmt, wb)
        if "plan" in parts:
            out["parts"]["plan"] = import_plan(w, fmt, wb)
        if "invest" in parts:
            out["parts"]["invest"] = import_invest(w, fmt, wb)
        out["batch_id"] = None if dry_run or w.changes == 0 else w.batch_id
    return out
