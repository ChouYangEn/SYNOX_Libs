"""跟單機版一樣多（M6）：單機版命令列的每一個能力 → 這個工具的指令（或畫面讀、手冊），逐列檢查存在而且跑得動。

1. CAPS 列出單機版命令列的 141 個能力（群組 動作），每一個都對到：
   - ("cmd", 指令, 用法)：指令要在、用法裡的欄位（key=…）要是那個指令的欄位；
   - ("read", 讀的名字)：畫面讀要在（聊天沒有對應時，資料照樣拿得到）；
   - ("skill", 檔)：給 AI 的手冊（單機版的 guide）；
   - ("na", 為什麼)：刻意不搬的（雲端同步：擁有者決定這次不做）。
2. 每一個 cmd 用法在一本有假資料的帳裡真的跑一次（指令那一層，跟人打字一樣）：不能丟例外、不能回「❌」。
   寫入的用法照順序跑（後面的會用到前面記的東西）。
3. 0.6.0 接出來的每個用法的內容（op=…、quick、lunch、piggy、invest、schema、review_due 順便記撲滿）另外測數字與兩個人互不可見。
資料一律是假的；「今天」是 conftest 的 TODAY（2030-01-15）。
"""

import importlib
import json
import os

import pytest

from .conftest import MONEY, OTHER, OWNER

CARD = "範例卡"
INV = "證券-投資"

CAPS = {
    "ref": ("read", "ref"),
    "summary": ("cmd", "summary", ""),
    "passbook": ("read", "passbook"),
    "guide": ("skill", "SKILL.md"),
    "txn add": ("cmd", "add", "120 午餐 範例便當"),
    "txn list": ("cmd", "list", ""),
    "txn show": ("cmd", "show", "{txn}"),
    "txn edit": ("cmd", "edit", "{txn} note=範例備註"),
    "txn reclassify": ("cmd", "reclassify", ""),
    "txn delete": ("cmd", "rm", "{txn2}"),
    "ingest": ("cmd", "ingest", "{ingest}"),
    "note": ("cmd", "note", "今天 範例的一天"),
    "batch list": ("read", "batches"),
    "batch show": ("read", "batches"),
    "batch revert": ("cmd", "revert", "{batch}"),
    "batch undo": ("cmd", "undo", ""),
    "schema": ("cmd", "ingest", "schema=expense"),
    "inbox": ("read", "inbox"),
    "dedup list": ("read", "inbox"),
    "dedup scan": ("cmd", "dedup", ""),
    "dedup resolve": ("cmd", "dedup", "id=1 action=keep_both"),
    "card status": ("cmd", "card", ""),
    "card statements": ("cmd", "card_statement", "op=list"),
    "card show": ("cmd", "card", "statement={statement}"),
    "card reconcile": ("cmd", "card_statement", "op=reconcile id={statement}"),
    "card match": ("cmd", "card_match", "line={line} action=不用管"),
    "card fix": ("cmd", "card_match", "line={line2} action=補記"),
    "card pay": ("cmd", "card_pay", "{statement}"),
    "debt list": ("cmd", "debt", "do=list"),
    "debt add": ("cmd", "debt", "do=add name=範例手機分期 kind=卡分期 periods=6 principal=6000 start=2030-01-20 account=範例卡"),
    "debt show": ("cmd", "debt", "do=show id={debt}"),
    "debt pay": ("cmd", "debt", "do=pay id={debt}"),
    "debt edit": ("cmd", "debt", "do=edit id={debt} note=範例"),
    "lend list": ("cmd", "lend", ""),
    "lend add": ("cmd", "iou", "300 desc=範例代墊 counterparty=小明 direction=lend"),
    "balance set": ("cmd", "balance", "銀行帳戶 10000 as_of=2030-01-01"),
    "balance list": ("cmd", "balance", ""),
    "balance history": ("cmd", "balance", "op=history"),
    "balance adjust": ("cmd", "balance", "adjust={snapshot}"),
    "reserve status": ("cmd", "balance", "op=reserves"),
    "recurring list": ("read", "setup"),
    "recurring add": ("cmd", "fixed", "name=範例房租 kind=expense amount=8000 day_of_month=5 category=房租"),
    "recurring edit": ("cmd", "fixed", "id={fixed} amount=8500"),
    "recurring post": ("cmd", "fixed_post", ""),
    "bill list": ("cmd", "bill", "do=list"),
    "bill trend": ("cmd", "bill", "do=trend type=電費"),
    "bill pay": ("cmd", "bill", "do=pay id={bill}"),
    "envelope list": ("cmd", "envelope", ""),
    "envelope skip": ("cmd", "bucket_skip", "id=giving"),
    "envelope do": ("cmd", "envelope_do", "id=saving amount=100"),
    "invest summary": ("cmd", "invest", "op=summary"),
    "invest add": ("cmd", "ingest", "{invest_pnl}"),
    "invest config": ("cmd", "invest", "op=config capital=100000 target_year=10%"),
    "invest holdings": ("cmd", "invest", "op=holdings"),
    "invest trade": ("cmd", "trade_add", "2030-01-10 buy level=invest symbol=TEST1 name=範例公司 shares=10 price=100"),
    "invest trade-delete": ("cmd", "trade_rm", "{trade}"),
    "invest trades": ("cmd", "piggy", "op=trades"),
    "invest positions": ("cmd", "piggy", "op=positions"),
    "piggy show": ("cmd", "piggy", "op=show"),
    "piggy books": ("cmd", "piggy", "op=books"),
    "piggy open": ("cmd", "pbook", "level=invest name=範例長期倉"),
    "piggy edit": ("cmd", "pbook", "id={book} note=範例"),
    "piggy close": ("cmd", "pbook_close", "{book} close"),
    "piggy reopen": ("cmd", "pbook_close", "{book} reopen"),
    "piggy archive": ("cmd", "pbook_close", "{book} archive"),
    "piggy unarchive": ("cmd", "pbook_close", "{book} unarchive"),
    "piggy tithe": ("cmd", "pbook", "id={book} tithe_rate=10%"),
    "piggy move": ("cmd", "pbook", "op=move to={book}"),
    "piggy book": ("read", "piggy_book"),
    "piggy violations": ("cmd", "piggy", "op=violations"),
    "piggy compare": ("read", "piggy_compare"),
    "piggy mark": ("cmd", "piggy_set", "op=mark"),
    "price push": ("cmd", "price_push", "prices=TEST1=101.5"),
    "price need": ("read", "quotes_needed"),
    "price show": ("cmd", "piggy", "op=prices"),
    "report week": ("cmd", "report", "week"),
    "report month": ("cmd", "report", "month"),
    "review due": ("cmd", "review_due", "peek=yes"),
    "review run": ("cmd", "review_run", ""),
    "review save": ("cmd", "review_save", "{review_save}"),
    "review list": ("read", "reviews"),
    "review show": ("read", "review"),
    "review digest": ("read", "review"),
    "review reply": ("cmd", "review_reply", "{review} 範例回覆"),
    "plan show": ("read", "setup"),
    "plan check": ("cmd", "check", ""),
    "plan set": ("cmd", "plan", "income_expected=30000"),
    "plan bucket": ("cmd", "bucket", "id=saving label=範例存錢"),
    "plan move": ("cmd", "move", "from_bucket=saving to_bucket=fixed amount=100"),
    "plan moves": ("read", "moves"),
    "plan apply": ("cmd", "review_apply", "{review} force=yes"),
    "budget show": ("cmd", "summary", ""),
    "budget set": ("cmd", "budget", "20000"),
    "group list": ("read", "setup"),
    "group add": ("cmd", "group", "name=範例大類 bucket=living"),
    "group edit": ("cmd", "group", "id={group} icon=🍱"),
    "account list": ("read", "setup"),
    "account add": ("cmd", "account", "name=範例錢包 kind=cash"),
    "account edit": ("cmd", "account", "id={account} aliases=小錢包"),
    "category list": ("cmd", "cats", ""),
    "category add": ("cmd", "cat_add", "name=範例點心 group=食"),
    "category edit": ("cmd", "cat_add", "id={category} keywords=範例甜點"),
    "setting list": ("cmd", "setting", ""),
    "setting set": ("cmd", "setting", "notify.weekday 4"),
    "import xlsx": ("cmd", "import_statement", "file=沒有這個檔 part=ledger dry_run=yes"),
    "import stocks": ("cmd", "import_statement", "file=沒有這個檔 format=stock_ledger_sample dry_run=yes"),
    "import futures": ("cmd", "import_statement", "file=沒有這個檔.html dry_run=yes"),
    "import trades": ("cmd", "import_statement", "file=沒有這個檔.html dry_run=yes"),
    "import realized": ("cmd", "import_statement", "file=沒有這個檔.html dry_run=yes"),
    "book info": ("read", "book_info"),
    "book export": ("cmd", "book_export", ""),
    "book import": ("cmd", "book_import", "file={export} dry_run=yes"),
    "book new": ("cmd", "book_new", ""),
    "quick cats": ("cmd", "quick", "120"),
    "quick items": ("cmd", "quick", "120 午餐"),
    "quick lunch": ("cmd", "lunch", ""),
    "notify due": ("cmd", "review_due", ""),
    "notify sent": ("cmd", "review_due", ""),
    "notify list": ("cmd", "review_due", "op=list"),
    "setup init": ("cmd", "init", ""),
    "setup features": ("read", "features"),
    "setup enable": ("cmd", "feature_on", "投資"),
    "ledger export": ("cmd", "book_export", "kind=month"),
    "ledger import-csv": ("cmd", "import_csv", "file=沒有這個檔.csv dry_run=yes"),
    "reconcile status": ("read", "reconcile"),
    "reconcile check": ("read", "reconcile"),
    "reconcile count": ("cmd", "count", "證券-投資 TEST1 10"),
}
SYNC = ("status", "auth", "init", "join", "recover", "pending", "approve", "devices", "revoke", "run", "conflicts",
        "resolve", "verify", "unlink")
CAPS.update({f"sync {a}": ("na", "雲端同步：擁有者決定這次不做（帳本不連網、access 維持 member）；儲存層的接縫留著") for a in SYNC})

# 跑起來會回「❌」才對的（檔案不在、AI 沒接上、沒有東西要對）：只要回的是白話的錯、不是例外
EXPECTED_REFUSAL = {"import xlsx", "import stocks", "import futures", "import trades", "import realized", "ledger import-csv", "review run",
                    "book new", "dedup resolve",
                    "envelope do"}                     # 那一格還沒選過轉到哪個帳戶：跟單機版一樣請人先在畫面選一次


def svc(bot, name):
    return importlib.import_module(f"{bot.module.__name__}.engine.services.{name}")


def eng(bot, name):
    return importlib.import_module(f"{bot.module.__name__}.engine.{name}")


def prepare(bot, fn, user=OWNER):
    with bot.module.session.open_book(bot.pack, user) as book:
        with eng(bot, "db").write(book.conn, actor="test", source="test") as w:
            return fn(w)


def one(bot, sql, user=OWNER):
    with bot.module.session.open_book(bot.pack, user) as book:
        row = book.conn.execute(sql).fetchone()
        return row[0] if row else None


def commands(bot):
    return {c.name: c for c in bot.module.table.collect(bot.module.DOMAINS).commands}


def seed(bot, user=OWNER):
    """一張卡、一個投資用的證券帳戶、幾筆帳、一張帳單（假資料）。"""
    refdata, plans = svc(bot, "refdata"), svc(bot, "plans")

    def go(w):
        refdata.add_account(w, name=CARD, kind="credit_card", card_closing_day=10, card_due_day=25, card_limit=50000,
                            pay_from_account_id=refdata.resolve_account(w.conn, "銀行帳戶")["id"])
        refdata.add_account(w, name=INV, kind="securities", asset_class="invest")
        plans.set_bucket(w, "giving", active=True)
    prepare(bot, go, user)
    rows = [{"type": "expense", "amount": 120, "date": "2030-01-05", "desc": "排骨便當", "account": CARD,
             "category": "午餐"},
            {"type": "expense", "amount": 80, "date": "2030-01-06", "desc": "範例飲料", "account": "現金"},
            {"type": "bill", "bill": "電費", "amount": 900, "period_start": "2029-11-01", "period_end": "2029-12-31",
             "usage": 300, "due_date": "2030-01-25"},
            {"type": "balance", "account": "銀行帳戶", "balance": 5000, "as_of": "2029-12-01"}]
    bot.command("ingest", user, json.dumps({"records": rows}, ensure_ascii=False))
    bot.command("plan", user, "income_expected=30000 buckets=saving:3000")
    bot.command("card_statement", user, f"card={CARD} closing_date=2030-01-10 due_date=2030-01-25 total=360 "
                                        "lines=01/05 範例便當店 120; 01/08 範例計程車 180; 01/09 範例書店 60")


def fill(bot, text, user=OWNER):
    """用法裡的 {名字} 換成這本帳裡真的有的編號。"""
    q = lambda sql: one(bot, sql, user)  # noqa: E731
    marks = {
        "{txn}": lambda: q("SELECT id FROM transactions WHERE status = 'active' ORDER BY rowid LIMIT 1"),
        "{txn2}": lambda: q("SELECT id FROM transactions WHERE status = 'active' ORDER BY rowid DESC LIMIT 1"),
        "{batch}": lambda: q("SELECT id FROM batches WHERE reverted_by IS NULL AND reverts IS NULL ORDER BY rowid DESC LIMIT 1"),
        "{statement}": lambda: q("SELECT MAX(id) FROM card_statements"),
        "{line}": lambda: q("SELECT MAX(id) FROM statement_lines"),
        "{line2}": lambda: q("SELECT id FROM statement_lines ORDER BY id DESC LIMIT 1 OFFSET 1"),
        "{debt}": lambda: q("SELECT MAX(id) FROM debts"),
        "{snapshot}": lambda: q("SELECT MAX(id) FROM balance_snapshots"),
        "{fixed}": lambda: q("SELECT MAX(id) FROM recurring"),
        "{bill}": lambda: q("SELECT MAX(id) FROM bills"),
        "{trade}": lambda: q("SELECT MAX(id) FROM trades"),
        "{book}": lambda: q("SELECT MAX(id) FROM books"),
        "{review}": lambda: q("SELECT MAX(id) FROM reviews"),
        "{group}": lambda: q("SELECT MAX(id) FROM category_groups"),
        "{account}": lambda: q("SELECT MAX(id) FROM accounts"),
        "{category}": lambda: q("SELECT MAX(id) FROM categories"),
        "{export}": lambda: "exports/" + sorted(os.listdir(bot.pack.path_of(user, "exports")))[0],
        "{ingest}": lambda: json.dumps({"records": [{"type": "expense", "amount": 55, "date": "2030-01-07",
                                                     "desc": "範例點心"}]}, ensure_ascii=False),
        "{invest_pnl}": lambda: json.dumps({"records": [{"type": "invest_pnl", "month": "2029-12", "pnl": 1200,
                                                         "account": INV}]}, ensure_ascii=False),
        "{review_save}": lambda: "month key=2030-01 grade=B title=範例標題 summary=範例 good=範例一 watch=範例二 strategy=範例三 "
                          'suggestion={"buckets":{"saving":3000},"reason":"範例"}',

    }
    for mark, get in marks.items():
        if mark in text:
            text = text.replace(mark, str(get()))
    return text


# ── 1. 表本身 ───────────────────────────────────────────────────────────────────

def test_every_capability_has_a_row():
    assert len(CAPS) == 141
    kinds = {v[0] for v in CAPS.values()}
    assert kinds <= {"cmd", "read", "skill", "na"}                            # M8 之後沒有「還沒搬」的
    assert all(k.startswith("sync ") for k, v in CAPS.items() if v[0] == "na")


def test_every_target_exists(make_money):
    bot = make_money()
    cmds = commands(bot)
    for cap, row in CAPS.items():
        if row[0] == "cmd":
            cmd = cmds.get(row[1])
            assert cmd is not None, cap
            fields = {f.name for f in cmd.fields}
            for word in row[2].split():
                if "=" in word and not word.startswith("{"):
                    assert word.split("=", 1)[0] in fields, (cap, word)
        elif row[0] == "read":
            assert row[1] in bot.pack.app_reads, cap
        elif row[0] == "skill":
            assert os.path.isfile(os.path.join(MONEY, row[1])), cap


# ── 2. 每一個用法真的跑一次 ─────────────────────────────────────────────────────────

def test_every_command_row_runs(make_money):
    bot = make_money()
    seed(bot)
    for cap, row in CAPS.items():
        if row[0] != "cmd":
            if row[0] == "read":
                params = {"level": "invest"} if row[1] in ("piggy_compare", "quotes_needed") else {}
                if row[1] == "piggy_book":
                    params = {"id": str(one(bot, "SELECT MAX(id) FROM books"))}
                if row[1] == "review":
                    rid = one(bot, "SELECT MAX(id) FROM reviews")
                    if rid is None:
                        continue                                      # 還沒寫檢討：review save 跑過之後才有
                    params = {"id": str(rid)}
                assert isinstance(bot.read(row[1], OWNER, params), dict), cap
            continue
        reply = bot.command(row[1], OWNER, fill(bot, row[2]))
        assert reply, cap
        if cap in EXPECTED_REFUSAL:
            assert reply.startswith("❌"), (cap, reply)
        else:
            assert not reply.startswith("❌"), (cap, reply)


# ── 3. 0.6.0 接出來的用法：內容 ───────────────────────────────────────────────────────

@pytest.fixture
def bot(make_money):
    b = make_money()
    seed(b)
    return b


def test_balance_history_and_reserves(bot):
    bot.command("balance", OWNER, "銀行帳戶 10000 as_of=2030-01-01")
    bot.command("balance", OWNER, "銀行帳戶 9000 as_of=2030-01-10 note=範例")
    hist = bot.command("balance", OWNER, "op=history")
    lines = hist.splitlines()
    assert "2030-01-10" in lines[0] and "9,000" in lines[0] and "範例" in lines[0] and "10,000" in lines[1]
    assert "2030-01-10" in bot.command("balance", OWNER, "op=歷史 account=銀行帳戶")
    assert "還沒有設備用金" in bot.command("balance", OWNER, "op=reserves")
    bot.command("account", OWNER, "id=" + str(one(bot, "SELECT id FROM accounts WHERE name = '銀行帳戶'"))
                + " floor_amount=50000")
    res = bot.command("balance", OWNER, "op=reserves")
    assert res.startswith("銀行帳戶：") and "低於底線" in res and "底線 50,000" in res
    assert "看不懂" in bot.command("balance", OWNER, "op=亂寫") or "不對" in bot.command("balance", OWNER, "op=亂寫")
    assert "還沒有核對過餘額" in bot.command("balance", OTHER, "op=history")      # 別人的帳看不到


def test_card_statement_list_and_reconcile(bot):
    listing = bot.command("card_statement", OWNER, "op=list")
    assert CARD in listing and "2030-01-10" in listing and "還沒繳清" in listing
    sid = one(bot, "SELECT MAX(id) FROM card_statements")
    again = bot.command("card_statement", OWNER, f"op=reconcile id={sid}")
    assert again.startswith("重新對過了")
    assert "要給 id" in bot.command("card_statement", OWNER, "op=reconcile")
    assert "還沒有信用卡帳單" in bot.command("card_statement", OTHER, "op=list")


def test_setting_lists_everything_and_shows_one(bot):
    listing = bot.command("setting", OWNER)
    assert "每期從幾號開始" in listing and "每週報告在星期幾（notify.weekday）：週五" in listing
    assert "/money_setting" in listing
    one_row = bot.command("setting", OWNER, "週報")
    assert one_row.startswith("每週報告在星期幾") and len(one_row.splitlines()) == 1
    before = one(bot, "SELECT COUNT(*) FROM batches")
    bot.command("setting", OWNER)
    assert one(bot, "SELECT COUNT(*) FROM batches") == before                        # 列出不寫資料庫
    assert "週一" in bot.command("setting", OWNER, "notify.weekday 0")
    assert "週一" in bot.command("setting", OWNER, "週報")


def test_review_due_list_and_it_marks_the_cash_layer(bot):
    assert "還沒有通知紀錄" in bot.command("review_due", OWNER, "op=list")
    assert one(bot, "SELECT COUNT(*) FROM cash_leftover") == 0
    bot.command("review_due", OWNER, "peek=yes")
    assert one(bot, "SELECT COUNT(*) FROM cash_leftover") == 0                      # 只看：不記
    bot.command("review_due", OWNER)
    assert one(bot, "SELECT COUNT(*) FROM cash_leftover") == 1
    batches = one(bot, "SELECT COUNT(*) FROM batches")
    bot.command("review_due", OWNER)
    assert one(bot, "SELECT COUNT(*) FROM batches") == batches                      # 數字沒變：不多一批
    assert one(bot, "SELECT COUNT(*) FROM cash_leftover", OTHER) is None or \
        one(bot, "SELECT COUNT(*) FROM cash_leftover", OTHER) == 0
    assert "只能是 list" in bot.command("review_due", OWNER, "op=亂寫")


def test_review_due_list_shows_what_was_sent(make_money):
    from datetime import datetime
    b = make_money(now=datetime(2030, 2, 1, 20, 0))                  # 週五：有週報要送
    seed(b)
    b.command("review_due", OWNER)
    listing = b.command("review_due", OWNER, "op=list")
    assert "週報" in listing and "送了" in listing


def test_quick_menu_and_items(bot):
    menu = bot.command("quick", OWNER, "120")
    assert menu.startswith("記 120，選一個類別")
    assert "/money_add 120 午餐" in menu
    items = bot.command("quick", OWNER, "120 午餐")
    assert "/money_add 120 午餐 排骨便當" in items and "← 別的" in items
    no_amount = bot.command("quick", OWNER, "category=午餐")
    assert "/money_add 120 午餐 排骨便當" in no_amount                              # 沒給金額：用平常的金額
    first = bot.command("quick", OWNER)
    assert "/money_quick category=" in first
    assert "找不到類別" in bot.command("quick", OWNER, "120 沒有這個類別")


def test_lunch_asks_on_weekdays_only(make_money):
    from datetime import datetime
    b = make_money(now=datetime(2030, 1, 15, 12, 0))                 # 週二
    seed(b)
    b.command("add", OWNER, "95 午餐 範例麵店 date=2030-01-14")
    ask = b.command("lunch", OWNER)
    assert ask.startswith("午餐吃了嗎") and "範例麵店" in ask and "← 平常吃的" in ask
    b.command("add", OWNER, "100 午餐 範例麵店")
    assert b.command("lunch", OWNER) == "今天記過午餐了"
    weekend = make_money(now=datetime(2030, 1, 19, 12, 0))           # 週六
    assert weekend.command("lunch", OWNER).startswith("今天不用問")


def test_ingest_schema_is_read_only(bot):
    before = one(bot, "SELECT COUNT(*) FROM batches")
    one_kind = bot.command("ingest", OWNER, "schema=trade")
    data = json.loads(one_kind)
    assert "instrument" in json.dumps(data, ensure_ascii=False) and "multiplier" in json.dumps(data, ensure_ascii=False)
    whole = json.loads(bot.command("ingest", OWNER, "schema=all"))
    assert "records" in whole["properties"]
    assert one(bot, "SELECT COUNT(*) FROM batches") == before
    assert "沒有「亂寫」這種紀錄" in bot.command("ingest", OWNER, "schema=亂寫")
    assert "要給 records" in bot.command("ingest", OWNER, "source_ref=範例")


def test_piggy_chat_views(bot):
    bot.command("trade_add", OWNER, "2030-01-10 buy level=invest symbol=TEST1 name=範例公司 shares=10 price=100")
    bot.command("price_push", OWNER, "TEST1=101.5")
    show = bot.command("piggy", OWNER)
    assert "現金" in show and "投資" in show
    assert "剩下" in bot.command("piggy", OWNER, "op=show level=cash")
    assert "#" in bot.command("piggy", OWNER, "op=books")
    pos = bot.command("piggy", OWNER, "op=positions level=invest")
    assert "TEST1 範例公司：10 股" in pos
    trades = bot.command("piggy", OWNER, "op=trades level=invest")
    assert "TEST1" in trades and "10×100" in trades
    assert "TEST1 101.5" in bot.command("piggy", OWNER, "op=prices")
    assert "沒有違規" in bot.command("piggy", OWNER, "op=violations")
    assert "看不懂" in bot.command("piggy", OWNER, "op=亂寫")
    assert "還沒有交易明細" in bot.command("piggy", OTHER, "op=trades")


def test_pbook_move_and_undo(bot):
    bot.command("trade_add", OWNER, "2030-01-03 buy level=invest symbol=TEST1 name=範例公司 shares=10 price=100")
    bot.command("trade_add", OWNER, "2030-01-10 buy level=invest symbol=TEST2 name=範例二號 shares=5 price=50")
    first = one(bot, "SELECT book_id FROM trades ORDER BY id LIMIT 1")
    made = bot.act("pbook", OWNER, {"level": "invest", "name": "範例長期倉"})
    target = made["book"]["id"]
    moved = bot.act("pbook", OWNER, {"op": "move", "id": str(target), "since": "2030-01-05"})
    assert moved["moved"] == 1 and moved["to"] == "範例長期倉" and moved["batch_id"]
    assert one(bot, "SELECT book_id FROM trades WHERE symbol = 'TEST2'") == target
    assert one(bot, "SELECT book_id FROM trades WHERE symbol = 'TEST1'") == first   # since 之前的不動
    bot.act("undo", OWNER)
    assert one(bot, "SELECT book_id FROM trades WHERE symbol = 'TEST2'") == first   # 整批復原
    text = bot.command("pbook", OWNER, f"op=move to={target}")
    assert "搬了 2 筆" in text
    assert "沒有要搬的交易" in bot.command("pbook", OWNER, f"op=move to={target}")
    assert "要給 to" in bot.command("pbook", OWNER, "op=move")
    assert "只能是 move" in bot.command("pbook", OWNER, "op=亂寫")


def test_piggy_set_mark(bot):
    first = bot.act("piggy_set", OWNER, {"op": "mark"})
    assert first["mark"]["status"] == "created" and first["batch_id"]
    same = bot.command("piggy_set", OWNER, "op=mark")
    assert "現金層剩下" in same and "（沒變）" in same
    assert "只能是 mark" in bot.command("piggy_set", OWNER, "op=亂寫")


def test_invest_summary_config_holdings(bot):
    assert "還沒有每月損益" in bot.command("invest", OWNER)
    rows = [{"type": "invest_pnl", "month": "2029-11", "pnl": 1000, "account": INV},
            {"type": "invest_pnl", "month": "2029-12", "pnl": -400, "account": INV},
            {"type": "holdings", "as_of": "2029-12-31", "account": INV,
             "items": [{"name": "範例基金", "market_value": 50000, "bucket": "長期"}]}]
    out = bot.command("ingest", OWNER, json.dumps({"records": rows}, ensure_ascii=False))
    assert not out.startswith("❌"), out
    cfg = bot.command("invest", OWNER, "op=config capital=100000 start=2029-11-01 target_year=10%")
    assert cfg.startswith("存好了：本金 100,000") and "10.0%" in cfg
    assert not bot.command("invest", OWNER, "op=config").startswith("存好了")       # 沒給值：只看
    s = bot.command("invest", OWNER)
    assert "2029-11：+1,000" in s and "2 個月合計 +600" in s and "報酬 0.6%" in s
    h = bot.command("invest", OWNER, "op=holdings")
    assert "範例基金" in h and "50,000" in h and "2029-12-31" in h
    assert "年化目標寫成" in bot.command("invest", OWNER, "op=config target_year=很多")
    assert "還沒有每月損益" in bot.command("invest", OTHER)


def test_new_commands_are_human_only(bot):
    """0.6.0 接出來的指令都不給 AI（給 AI 的指令不變；CONTRACT §11）。"""
    cmds = commands(bot)
    for name in ("quick", "lunch", "invest", "piggy"):
        assert not cmds[name].ai, name
