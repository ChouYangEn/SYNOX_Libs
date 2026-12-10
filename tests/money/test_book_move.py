"""整本帳搬家（計畫 G02、G14、G24、B23）：`book_export`（.db 或一個月 CSV，寫到自己檔案資料夾的 exports/）、
`book_import`（先 dry_run、現在這本先封存、只收本人）。

- 匯出 → 開新的 → 匯入：數字一模一樣。
- 路徑跑不出自己的資料夾；別人的檔讀不到；錯誤訊息不帶資料夾位置。
- 畫面的 POST /api/book/import 接上 book_import（以前寫「再用指令匯入」但沒有那個指令）。
資料一律是假的（「範例便當店」「現金」「120」）；今天 2030-01-15。
"""
import importlib
import json
import os
import re

from .conftest import MONEY, OTHER, OWNER, read_manifest


def _numbers(bot, user):
    h = bot.read("home", user)
    p = bot.read("passbook", user)
    return json.dumps({"home": h.get("wallet"), "rows": [(r.get("id"), r.get("amount")) for r in p.get("items", [])]},
                      ensure_ascii=False, sort_keys=True, default=str)


def _seed(bot, user=OWNER):
    bot.command("add", user, "120 午餐 範例便當店")
    bot.command("add", user, "300 晚餐 範例麵店 date=2030-01-14")
    bot.command("in", user, "32000 薪資 date=2030-01-05")


def test_export_new_import_gives_the_same_numbers(make_money):
    bot = make_money()
    _seed(bot)
    before = _numbers(bot, OWNER)
    out = bot.command("book_export", OWNER, "")
    m = re.search(r"(exports/\S+\.db)", out)
    assert m, out
    rel = m.group(1)
    assert os.path.isfile(bot.pack.path_of(OWNER, *rel.split("/")))
    assert bot.pack.path_of(OWNER) not in out                                 # 不給完整資料夾位置
    bot.act("book_new", OWNER, {"confirm": "開新帳本"})
    assert _numbers(bot, OWNER) != before
    dry = bot.act("book_import", OWNER, {"file": rel, "dry_run": "yes"})
    assert dry["incoming"]["transactions"] == 3 and dry["current"]["transactions"] == 0   # 只檢查：什麼都沒動
    assert bot.read("book_info", OWNER)["transactions"] == 0
    done = bot.act("book_import", OWNER, {"file": rel})
    assert done["transactions"] == 3 and done["archived"].startswith("book/archive/")
    assert _numbers(bot, OWNER) == before


def test_import_command_text_and_archive_is_reimportable(make_money):
    bot = make_money()
    _seed(bot)
    rel = re.search(r"(exports/\S+\.db)", bot.command("book_export", OWNER, "file=搬家.db")).group(1)
    assert rel == "exports/搬家.db"
    assert "已經有" in bot.command("book_export", OWNER, "file=搬家.db")      # 不覆蓋舊檔
    bot.command("add", OWNER, "50 飲料 範例茶店")
    text = bot.command("book_import", OWNER, f"{rel} dry_run=yes")
    assert "檢查好了（還沒換）" in text and "3 筆" in text and "4 筆" in text
    text = bot.command("book_import", OWNER, rel)
    archived = re.search(r"封存成 (\S+\.db)", text).group(1)
    assert bot.read("book_info", OWNER)["transactions"] == 3
    bot.command("book_import", OWNER, archived)                               # 反悔：匯入封存的那個檔
    assert bot.read("book_info", OWNER)["transactions"] == 4


def test_month_csv_export_goes_to_exports(make_money):
    bot = make_money()
    _seed(bot)
    out = bot.command("book_export", OWNER, "kind=month")
    m = re.search(r"(exports/\S+\.csv)", out)
    assert m and "3 筆" in out and "給你看" in out
    with open(bot.pack.path_of(OWNER, *m.group(1).split("/")), encoding="utf-8-sig") as f:
        assert "範例便當店" in f.read()


def test_paths_stay_in_own_folder_and_other_users_files_are_unreachable(make_money):
    bot = make_money()
    _seed(bot)
    rel = re.search(r"(exports/\S+\.db)", bot.command("book_export", OWNER, "")).group(1)
    other_home = bot.pack.path_of(OTHER)
    for bad in (f"../{OWNER}/{rel}", "../../" + rel, os.path.join(bot.pack.path_of(OWNER), *rel.split("/"))):
        out = bot.command("book_import", OTHER, f"{bad} dry_run=yes")
        assert out.startswith("❌") and "自己的" in out, bad
        assert bot.pack.path_of(OWNER) not in out and other_home not in out
    out = bot.command("book_export", OWNER, "file=../../跑出去.db")
    assert out.startswith("❌") and "自己的" in out
    out = bot.command("book_import", OTHER, "沒有這個檔.db dry_run=yes")
    assert out.startswith("❌") and other_home not in out


def test_bad_files_are_refused_in_plain_words(make_money):
    bot = make_money()
    path = bot.pack.path_of(OWNER, "壞掉的.db")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(b"not a database at all")
    out = bot.command("book_import", OWNER, "壞掉的.db dry_run=yes")
    assert out.startswith("❌") and "不是記帳工具的帳本" in out
    assert not os.listdir(bot.pack.path_of(OWNER, "book", "tmp")) if os.path.isdir(bot.pack.path_of(OWNER, "book", "tmp")) else True


def test_manifest_and_routes_wire_book_import():
    m = read_manifest()
    app = m.web["app"]
    assert str(app["actions"]["book_import"]).upper() == "DANGER" and len(app["actions"]) == 40
    raw = json.load(open(os.path.join(MONEY, "pack.json"), encoding="utf-8"))
    assert raw["callers"]["book_import"] == ["human"]
    routes = open(os.path.join(MONEY, "app", "js", "routes.js"), encoding="utf-8").read()
    assert re.search(r'path: "/api/book/import", act: "book_import"', routes)
    setup = open(os.path.join(MONEY, "app", "js", "views", "setup.js"), encoding="utf-8").read()
    assert "這一版還不能從畫面匯入整本帳" not in setup and "匯不回來" in setup
    contract = open(os.path.join(MONEY, "CONTRACT.md"), encoding="utf-8").read()
    assert "op=" in contract and "40 個動作（滿了）" in contract


def test_session_opens_and_closes_only_through_the_storage(make_money):
    """M7 的接縫：session 只經 pack.money_storage 開關帳本；寫入 commit 之後叫 after_commit。"""
    bot = make_money()
    base = importlib.import_module(f"{bot.module.__name__}.engine.storage").LocalSqliteStorage
    calls = []

    class Counting(base):
        def open(self, home=None, **kw):
            calls.append("open")
            return super().open(home, **kw)

        def close(self, conn):
            calls.append("close")
            super().close(conn)

        def after_commit(self, conn, batch_id):
            calls.append("after_commit")

    assert isinstance(bot.pack.money_storage, base)
    bot.pack.money_storage = Counting()
    bot.command("add", OWNER, "120 午餐 範例便當")
    assert calls == ["open", "after_commit", "close"]
    calls.clear()
    bot.command("list", OWNER)
    assert calls == ["open", "close"]
