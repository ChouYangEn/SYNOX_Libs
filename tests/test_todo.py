# -*- coding: utf-8 -*-
"""✅ todo pack：本機清單（重要度、#標籤、到期、篩選、完成、改期、刪除、清掉已完成）＋改接 Todoist（假的 HTTP）。

本機那段用 make_bot（假 store，最快）；Todoist 那段用 host_bot（真的 SYNOX：pack secret、權限、AI 確認卡），
HTTP 換成 FakeTodoist（一個記憶體裡的小 Todoist；2026-12 從原本 todoist 工具的 tests/test_todoist.py 搬來），不打真的 Todoist、不開埠。
"""

import json
import logging
import os
import sys
from datetime import datetime
from urllib.parse import urlsplit

import pytest
import requests

from isdtelekit.core.registry import AI, DANGER, READ, WRITE
from isdtelekit.testing import OWNER_ID
from isdtelekit.users.roles import BasicRoles

from synox import policy
from synox.packs import scan
from synox.packs import secrets as pack_secrets
from synox.packs.manifest import read

from conftest import PACKS

TOKEN = "0123456789abcdef0123456789abcdef01234567"          # 假的
OTHER_TOKEN = "fedcba9876543210fedcba9876543210fedcba98"    # 假的
TODAY = datetime(2026, 11, 9, 10, 0)            # 星期一
API = "https://api.todoist.com/api/v1/"
MEMBER = 77
MEMBER_B = 78


class Resp:
    def __init__(self, status, data=None, headers=None):
        self.status_code = status
        self.headers = headers or {}
        self.content = b"" if data is None else json.dumps(data).encode("utf-8")
        self.text = self.content.decode("utf-8")

    def json(self):
        return json.loads(self.content.decode("utf-8"))


class FakeTodoist:
    """requests.Session 的替身：request(method, url, params=, json=, headers=, timeout=) → 記憶體裡的 Todoist。"""

    def __init__(self, tokens=(TOKEN,)):
        self.tokens = set(tokens)
        self.calls = []
        self.fail = None                      # 下一次回這個（Resp 或 Exception）
        self.page_size = 200
        self.projects = [{"id": "p_inbox", "name": "Inbox", "inbox_project": True},
                         {"id": "p_home", "name": "家事"}]
        self.labels = [{"id": "l1", "name": "電話"}]
        self.tasks = {}
        self._n = 0

    def seed(self, content, **kw):
        self._n += 1
        tid = f"t{self._n:04d}X"
        self.tasks[tid] = {"id": tid, "content": content, "project_id": kw.pop("project_id", "p_inbox"),
                           "labels": kw.pop("labels", []), "priority": kw.pop("priority", 1),
                           "due": kw.pop("due", None), "checked": False, **kw}
        return tid

    def _page(self, rows, params):
        start = int((params or {}).get("cursor") or 0)
        end = start + min(int((params or {}).get("limit") or 50), self.page_size)
        return Resp(200, {"results": rows[start:end], "next_cursor": str(end) if end < len(rows) else None})

    def request(self, method, url, params=None, json=None, headers=None, timeout=None, allow_redirects=True):
        self.calls.append({"method": method, "url": url, "params": dict(params or {}), "json": json,
                           "auth": (headers or {}).get("Authorization"), "timeout": timeout})
        assert url.startswith(API), url
        assert timeout, "every request must have a timeout"
        if self.fail is not None:
            fail, self.fail = self.fail, None
            if isinstance(fail, Exception):
                raise fail
            return fail
        if (headers or {}).get("Authorization", "").replace("Bearer ", "") not in self.tokens:
            return Resp(401, {"error": "Unauthorized"})
        path = urlsplit(url).path[len("/api/v1/"):]
        parts = path.split("/")
        active = [t for t in self.tasks.values() if not t["checked"]]
        if method == "GET" and path == "projects":
            return self._page(self.projects, params)
        if method == "GET" and path == "labels":
            return self._page(self.labels, params)
        if method == "GET" and path == "tasks":
            rows = active
            if params.get("project_id"):
                rows = [t for t in rows if t["project_id"] == params["project_id"]]
            if params.get("label"):
                rows = [t for t in rows if params["label"] in t["labels"]]
            return self._page(rows, params)
        if method == "GET" and path == "tasks/filter":
            iso = TODAY.date().isoformat()
            day = lambda t: (t.get("due") or {}).get("date", "")[:10]
            if params["query"] == "today":
                rows = [t for t in active if day(t) == iso]
            elif params["query"] == "overdue":
                rows = [t for t in active if day(t) and day(t) < iso]
            else:
                return Resp(400, {"error": "bad filter"})
            return self._page(rows, params)
        if method == "POST" and path == "tasks":
            tid = self.seed(json["content"], project_id=json.get("project_id", "p_inbox"),
                            labels=json.get("labels", []), priority=json.get("priority", 1))
            self.tasks[tid]["due"] = self._due(json)
            return Resp(200, self.tasks[tid])
        if len(parts) >= 2 and parts[0] == "tasks":
            t = self.tasks.get(parts[1])
            if t is None:
                return Resp(404, {"error": "Task not found"})
            if method == "GET" and len(parts) == 2:
                return Resp(200, t)
            if method == "POST" and len(parts) == 2:
                if any(k.startswith("due_") for k in json):
                    t["due"] = self._due(json)
                return Resp(200, t)
            if method == "POST" and parts[2:] == ["close"]:
                if (t.get("due") or {}).get("is_recurring"):
                    t["due"] = {**t["due"], "date": "2026-11-16"}
                else:
                    t["checked"] = True
                return Resp(204)
            if method == "DELETE" and len(parts) == 2:
                del self.tasks[parts[1]]
                return Resp(204)
        return Resp(404, {"error": "no such endpoint"})

    @staticmethod
    def _due(body):
        if body.get("due_datetime"):
            return {"date": body["due_datetime"], "string": body["due_datetime"], "is_recurring": False}
        if body.get("due_date"):
            return {"date": body["due_date"], "string": body["due_date"], "is_recurring": False}
        s = body.get("due_string")
        if s == "no date":
            return None
        if s:
            return {"date": "2026-11-16", "string": s, "is_recurring": s.startswith("every")}
        return None

    def last(self, method=None):
        calls = [c for c in self.calls if method is None or c["method"] == method]
        return calls[-1] if calls else None




# ── 本機清單（預設） ───────────────────────────────────────────────────

def items(bot):
    return bot.packs["todo"].store.load({})["items"]


def test_add_parses_priority_tags_due(make_bot, owner):
    bot = make_bot("todo")
    bot.say(owner, "/todo !! 繳電費 明天 #家事 #帳單")
    it = items(bot)[0]
    assert (it["text"], it["priority"], it["tags"], it["due"]) == ("繳電費", 2, ["家事", "帳單"], "2026-11-10")
    assert "‼️" in bot.last(owner) and "還沒做完的共 1 項" in bot.last(owner)
    bot.say(owner, "/todo 回信給房東 !")
    assert items(bot)[1]["priority"] == 1 and items(bot)[1]["due"] == ""
    bot.say(owner, "/todo 下午3點 打電話")
    assert items(bot)[2]["due"] == "2026-11-09" and items(bot)[2]["time"] == "15:00"   # 只有時間＝今天
    bot.say(owner, "/todo 報名 due=2026-11-30 priority=1")
    assert items(bot)[3]["due"] == "2026-11-30" and items(bot)[3]["priority"] == 1
    bot.say(owner, "/todo #家事")
    assert "要寫做什麼" in bot.last(owner)
    bot.say(owner, "/todo x due=亂寫")
    assert "看不懂到期" in bot.last(owner)
    bot.say(owner, "/todo 打給房東 @電話")                         # @標籤 在本機也是標籤（跟 Todoist 同一套寫法）
    assert items(bot)[-1]["text"] == "打給房東" and items(bot)[-1]["tags"] == ["電話"]


def test_list_filters_order_and_ids_first(make_bot, owner):
    bot = make_bot("todo")
    bot.say(owner, "/todo 買牛奶")
    bot.say(owner, "/todo !! 繳稅 今天")
    bot.say(owner, "/todo 換燈泡 #家事")
    bot.set_now(datetime(2026, 11, 11, 9, 0))
    bot.say(owner, "/todo 寄包裹 今天")
    bot.say(owner, "/todo_list")
    lines = bot.last(owner).splitlines()
    assert "還沒做完（4 項）" in lines[0]
    assert lines[1].startswith("[2] ☐ ‼️ 繳稅") and "逾期" in lines[1]     # 編號在最前面；有期限的在前，逾期標出來
    assert lines[2].startswith("[4] ☐ 寄包裹")
    bot.say(owner, "/todo_list overdue")
    assert "繳稅" in bot.last(owner) and "寄包裹" not in bot.last(owner)
    bot.say(owner, "/todo_list today")
    assert "寄包裹" in bot.last(owner) and "繳稅" not in bot.last(owner)
    bot.say(owner, "/todo_list #家事")
    assert "換燈泡" in bot.last(owner) and "買牛奶" not in bot.last(owner)
    bot.say(owner, "/todo_list @家事")
    assert "換燈泡" in bot.last(owner)
    bot.say(owner, "/todo_list 亂寫")
    assert "❌" in bot.last(owner)


def test_done_due_rm_clear_tags(make_bot, owner):
    bot = make_bot("todo")
    for t in ("a #x", "b #x", "c #y"):
        bot.say(owner, f"/todo {t}")
    bot.say(owner, "/todo_tags")
    assert "#x（2 項）" in bot.last(owner) and "#y（1 項）" in bot.last(owner)
    bot.say(owner, "/todo_done 2")
    assert "完成：b" in bot.last(owner) and "還剩 2 項" in bot.last(owner)
    bot.say(owner, "/todo_done [2]")
    assert "早就完成" in bot.last(owner)
    bot.say(owner, "/todo_done 9")
    assert "沒有 [9]" in bot.last(owner)
    bot.say(owner, "/todo_done abc")
    assert "編號" in bot.last(owner)
    bot.say(owner, "/todo_list")
    assert " b" not in bot.last(owner)
    bot.say(owner, "/todo_list all")
    assert "[2] ☑ b" in bot.last(owner)
    bot.say(owner, "/todo_due 3 下週一 10:00")
    assert bot.last(owner).startswith("📅 改期了：[3] ☐ c · 11/16（一） 10:00")
    assert items(bot)[2]["due"] == "2026-11-16" and items(bot)[2]["time"] == "10:00"
    bot.say(owner, "/todo_due 3 無")
    assert "拿掉到期" in bot.last(owner) and items(bot)[2]["due"] == "" and items(bot)[2]["time"] == ""
    bot.say(owner, "/todo_due 3 亂寫")
    assert "看不懂到期" in bot.last(owner)
    bot.say(owner, "/todo_rm 1")
    assert "刪掉了：a" in bot.last(owner)
    bot.say(owner, "/todo_clear_done")
    assert "清掉 1 項" in bot.last(owner)
    assert [it["text"] for it in items(bot)] == ["c"]
    bot.say(owner, "/todo_clear_done")
    assert "沒有已完成" in bot.last(owner)


def test_effects(make_bot):
    """刪除、清掉已完成：救不回來＝DANGER（AI 叫一律先送確認卡）；改存在哪：只給人打。"""
    reg = make_bot("todo").app.registry
    assert reg.node("todo.clear_done").effect == DANGER and reg.node("todo.rm").effect == DANGER
    assert reg.node("todo.done").effect == WRITE and reg.node("todo.due").effect == WRITE
    assert reg.node("todo.list").effect == READ and reg.node("todo.tags").effect == READ
    assert reg.node("todo.set").ai is False
    assert reg.node("todo.clear_done").command == "/todo_clear_done"


def test_panel_route(make_bot, owner):
    bot = make_bot("todo")
    bot.say(owner, "/todo 繳稅 2026-11-01")         # 寫了年份的過去日期 → 逾期
    bot.say(owner, "/todo 今天的事 今天")
    bot.say(owner, "/todo 以後的事")
    data = bot.route("todo", "today")
    assert [x["text"] for x in data["overdue"]] == ["繳稅"]
    assert [x["text"] for x in data["due_today"]] == ["今天的事"]
    assert [x["text"] for x in data["later"]] == ["以後的事"] and data["open"] == 3
    assert data["source"] == "local" and data["error"] == ""


def test_local_never_touches_the_network(make_bot, owner, monkeypatch):
    bot = make_bot("todo")
    monkeypatch.setattr(bot.modules["todo"], "new_session", lambda: pytest.fail("本機清單不准連網"))
    for text in ("/todo a 明天", "/todo_list", "/todo_done 1", "/todo_due 1 明天", "/todo_tags", "/todo_set"):
        bot.say(owner, text)
    bot.route("todo", "today")


# ── 改接 Todoist ──────────────────────────────────────────────────────

@pytest.fixture
def todoist(host_bot):
    """(bot, fake, mod, pack)：真的 SYNOX 裝好 packs/todo、HTTP 換成 FakeTodoist、今天固定 2026-11-09（一）。
    connect=True：照網頁「🔌 連接」存 token、再 /todo_set backend=todoist。"""
    def factory(script=None, *, connect=True, raw=None):
        bot = host_bot(script, raw=raw)
        mod = sys.modules["synox_pack_todo"]
        fake = FakeTodoist()
        mod.new_session = lambda: fake
        mod.now = lambda: TODAY
        pack = next(p for p in bot.app.extras["synox_packs"] if p.name == "todo")
        if connect:
            set_token(bot, pack, TOKEN)
            bot.say(OWNER_ID, "/todo_set backend=todoist")
            assert "接上 Todoist 了" in bot.last(OWNER_ID)
            fake.calls.clear()
        return bot, fake, mod, pack
    return factory


def set_token(bot, pack, token, user=OWNER_ID):
    """跟網頁工具頁「🔌 連接」同一條路：存進保管箱的 pack_secrets。"""
    pack_secrets.of(bot.app).update("todo", pack.secret_fields, {"todoist_token": token}, user=user)


def test_manifest_scan_and_connect_field():
    m = read(os.path.join(PACKS, "todo"), strict=True)
    assert m.capabilities == ["network"] and m.access == "member" and m.storage == "vault"
    assert m.category == "時間與待辦"
    report = scan.scan(m)
    assert report.problems(m) == [] and report.required_capabilities == ["network"]
    assert pack_secrets.managed(m)                                   # 原始碼有 pack.secret → SYNOX 收 token（網頁「連接」）
    fields = pack_secrets.managed_fields(m)
    assert [(f["name"], f["secret"], f["required"]) for f in fields] == [("todoist_token", True, False)]


def test_switching_needs_a_connected_token(todoist, owner):
    bot, fake, _, pack = todoist(connect=False)
    bot.say(owner, "/todo_set")
    assert "這台電腦" in bot.last(owner) and "還沒連接" in bot.last(owner)
    bot.say(owner, "/todo_set backend=todoist")
    assert "還沒接上 Todoist，沒有改" in bot.last(owner) and "連接" in bot.last(owner)
    assert fake.calls == []
    set_token(bot, pack, OTHER_TOKEN)                                # 假 Todoist 不認它 → 不改
    bot.say(owner, "/todo_set backend=todoist")
    assert "沒有改" in bot.last(owner) and "不收這個 token" in bot.last(owner)
    bot.say(owner, "/todo 本機的一項")
    set_token(bot, pack, TOKEN)
    bot.say(owner, "/todo_set backend=todoist")
    assert "接上 Todoist 了（看得到 2 個專案）" in bot.last(owner) and "原本的 1 項還在" in bot.last(owner)
    assert fake.last()["auth"] == f"Bearer {TOKEN}"
    bot.say(owner, "/todo_set backend=todoist")
    assert "本來就是" in bot.last(owner)
    bot.say(owner, "/todo_set backend=亂寫")
    assert "只能是 local" in bot.last(owner)
    bot.say(owner, "/todo_set backend=local")
    assert "改回存在這台電腦" in bot.last(owner)
    bot.say(owner, "/todo_list")
    assert "本機的一項" in bot.last(owner)


def test_token_is_never_shown_logged_or_plain(todoist, owner, caplog):
    with caplog.at_level(logging.INFO):
        bot, fake, _, _ = todoist()
        bot.say(owner, "/todo_set")
        status = bot.last(owner)
        bot.say(owner, "/todo_list")
    assert "Todoist（你的 Todoist 帳號）" in status and "已連接" in status and TOKEN not in status
    assert fake.last()["auth"] == f"Bearer {TOKEN}"                  # 只放在 header
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert TOKEN not in logged
    vault = bot.app.extras["vault"]
    raw = open(vault.path("pack_secrets"), "rb").read()
    assert TOKEN.encode() not in raw                                 # 密文


def test_set_is_not_an_ai_tool_and_rm_needs_card(todoist, owner):
    bot, fake, _, _ = todoist([{"tool": "todo__rm", "args": {"n": "1"}}])
    tid = fake.seed("不要的")
    bot.say(owner, "/todo_list")
    fake.calls.clear()
    bot.talk(owner, "把待辦第一個刪掉")
    _messages, tools = bot.app.extras["synox_agent"].adapter.calls[0]
    names = {t.name for t in tools}
    assert {"todo__add", "todo__list", "todo__done", "todo__due", "todo__rm", "todo__tags"} <= names
    assert "todo__set" not in names
    assert "AI 想執行：/todo_rm" in bot.last(owner)
    assert fake.last("DELETE") is None and tid in fake.tasks       # 還沒按，什麼都沒刪
    go = [b for b in bot.buttons(owner) if b.startswith("agent_ok:go:")][0]
    bot.press(owner, go)
    assert "從 Todoist 刪掉了：不要的" in bot.last(owner)
    assert tid not in fake.tasks


def test_lost_token_says_how(todoist, owner):
    bot, fake, _, pack = todoist()
    pack_secrets.of(bot.app).update("todo", pack.secret_fields, {}, user=owner, clear=["todoist_token"])   # 網頁「連接」清掉
    bot.say(owner, "/todo_list")
    assert "還沒接上" in bot.last(owner) and "/todo_set backend=local" in bot.last(owner)
    assert fake.calls == []


def test_add_same_syntax(todoist, owner):
    bot, fake, _, _ = todoist()
    bot.say(owner, "/todo !! 繳電費 明天 #家事 @電話")
    body = fake.last("POST")["json"]
    assert body == {"content": "繳電費", "due_date": "2026-11-10", "priority": 4, "project_id": "p_home",
                    "labels": ["電話"]}
    reply = bot.last(owner)
    assert reply.startswith("✅ 加到 Todoist 了：[1] ☐ ‼️ 繳電費 · 明天 11/10（二）")
    assert "#家事" in reply and "@電話" in reply


def test_add_unknown_hash_becomes_label_and_time(todoist, owner):
    bot, fake, _, _ = todoist()
    bot.say(owner, "/todo ! 打給房東 下午3點 #租屋")
    body = fake.last("POST")["json"]
    assert body["labels"] == ["租屋"] and "project_id" not in body
    assert body["due_datetime"] == "2026-11-09T15:00:00" and body["priority"] == 3
    assert "今天 11/09（一） 15:00" in bot.last(owner)


def test_add_fields_like_ai_and_due_string_passthrough(todoist, owner):
    bot, fake, _, _ = todoist()
    bot.say(owner, "/todo 倒垃圾 due=every monday priority=1")
    assert fake.last("POST")["json"] == {"content": "倒垃圾", "due_string": "every monday", "priority": 3}
    assert "🔁" in bot.last(owner)
    bot.say(owner, "/todo 沒有期限的事")
    assert fake.last("POST")["json"] == {"content": "沒有期限的事"}
    bot.say(owner, "/todo 2026-02-30 交稿")
    assert "不是真的日期" in bot.last(owner)


def test_add_via_ai(todoist, owner):
    bot, fake, _, _ = todoist([{"tool": "todo__add", "args": {"text": "買燈泡 #家事", "due": "週五"}}, "加好了"])
    bot.talk(owner, "提醒我週五買燈泡，放家事")
    assert bot.last(owner) == "加好了"
    assert fake.last("POST")["json"] == {"content": "買燈泡", "due_date": "2026-11-13", "project_id": "p_home"}


def test_list_filters_and_stable_numbers(todoist, owner):
    bot, fake, _, _ = todoist()
    fake.seed("逾期的帳單", due={"date": "2026-11-01"})
    fake.seed("今天開會", due={"date": "2026-11-09T14:00:00"}, priority=4)
    fake.seed("家裡的事", project_id="p_home", labels=["電話"])
    bot.say(owner, "/todo_list")
    text = bot.last(owner)
    assert text.splitlines()[0] == "✅ 還沒做完・Todoist（3 項）"
    lines = text.splitlines()[1:]
    assert lines[0].startswith("[1] ☐ 逾期的帳單 · ⚠️逾期")
    assert lines[1] == "[2] ☐ ‼️ 今天開會 · 今天 11/09（一） 14:00"
    assert lines[2] == "[3] ☐ 家裡的事 #家事 @電話"
    fake.seed("新的", due={"date": "2026-11-09"})
    bot.say(owner, "/todo_list today")
    assert fake.last("GET")["params"]["query"] == "today"
    today = bot.last(owner)
    assert "[2] ☐ ‼️ 今天開會" in today and "[4] ☐ 新的" in today and "逾期的帳單" not in today   # 編號不變
    bot.say(owner, "/todo_list overdue")
    assert "[1] ☐ 逾期的帳單" in bot.last(owner) and "今天開會" not in bot.last(owner)
    bot.say(owner, "/todo_list #家事")
    assert fake.last("GET")["params"]["project_id"] == "p_home" and "[3] ☐ 家裡的事" in bot.last(owner)
    bot.say(owner, "/todo_list @電話")
    assert fake.last("GET")["params"]["label"] == "電話" and "[3] ☐ 家裡的事" in bot.last(owner)
    bot.say(owner, "/todo_list @沒有這個")
    assert "沒有。🎉" in bot.last(owner)


def test_list_follows_pagination(todoist, owner):
    bot, fake, _, _ = todoist()
    fake.page_size = 2
    for i in range(5):
        fake.seed(f"事{i}")
    bot.say(owner, "/todo_list")
    assert bot.last(owner).splitlines()[0] == "✅ 還沒做完・Todoist（5 項）"
    cursors = [c["params"].get("cursor") for c in fake.calls if c["url"].endswith("/tasks")]
    assert cursors == [None, "2", "4"]


def test_tags_shows_projects_and_labels(todoist, owner):
    bot, _, _, _ = todoist()
    bot.say(owner, "/todo_tags")
    assert "Inbox（收件匣）" in bot.last(owner) and "• 家事" in bot.last(owner) and "@電話" in bot.last(owner)


def test_done_by_number(todoist, owner):
    bot, fake, _, _ = todoist()
    tid = fake.seed("繳電費")
    bot.say(owner, "/todo_list")
    bot.say(owner, "/todo_done 1")
    assert bot.last(owner) == "☑ 完成：繳電費"
    assert fake.last("POST")["url"].endswith(f"/tasks/{tid}/close")
    assert fake.tasks[tid]["checked"]
    bot.say(owner, "/todo_done 1")                                  # 完成了就收回編號
    assert "沒有 [1] 這一項" in bot.last(owner)
    bot.say(owner, f"/todo_done {tid}")                             # 也收 Todoist 原本的 id
    assert "早就完成了" in bot.last(owner)


def test_done_recurring_moves_to_next(todoist, owner):
    bot, fake, _, _ = todoist()
    fake.seed("倒垃圾", due={"date": "2026-11-09", "is_recurring": True})
    bot.say(owner, "/todo_list")
    bot.say(owner, "/todo_done 1")
    assert "完成這一次" in bot.last(owner) and "11/16" in bot.last(owner)
    bot.say(owner, "/todo_list")
    assert "[1] ☐ 倒垃圾" in bot.last(owner)                         # 重複的：編號留著


def test_reschedule(todoist, owner):
    bot, fake, _, _ = todoist()
    tid = fake.seed("報告", due={"date": "2026-11-10"})
    bot.say(owner, "/todo_list")
    bot.say(owner, "/todo_due 1 下週一 10:00")
    assert fake.last("POST")["json"] == {"due_datetime": "2026-11-16T10:00:00"}
    assert bot.last(owner).startswith("📅 改期了：[1] ☐ 報告 · 11/16（一） 10:00")
    bot.say(owner, "/todo_due 1 無")
    assert fake.last("POST")["json"] == {"due_string": "no date"}
    assert fake.tasks[tid]["due"] is None and "拿掉到期" in bot.last(owner)
    bot.say(owner, "/todo_due 1")
    assert "用法" in bot.last(owner)


def test_clear_done_is_a_no_op_on_todoist(todoist, owner):
    bot, fake, _, _ = todoist()
    bot.say(owner, "/todo_clear_done")
    assert "自己收起來" in bot.last(owner) and fake.calls == []


def test_ids_cannot_escape_the_api_path(todoist, owner):
    bot, fake, _, _ = todoist()
    for bad in ("../../projects", "a/b", "x?y=1"):
        bot.say(owner, f"/todo_done {bad}")
        assert "編號" in bot.last(owner)
    assert fake.calls == []


@pytest.mark.parametrize("fail,needle", [
    (Resp(429, {"error": "Too many"}, {"Retry-After": "30"}), "30 秒後再試"),
    (Resp(500, {"error": "boom"}), "Todoist 那邊出錯了（500）"),
    (Resp(401, {"error": "Unauthorized"}), "🔌 連接"),
    (Resp(400, {"error": "Invalid argument value"}), "Invalid argument value"),
    (requests.Timeout(), "逾時"),
    (requests.ConnectionError(), "連不上 Todoist"),
])
def test_errors_become_one_sentence(todoist, owner, fail, needle):
    bot, fake, _, _ = todoist()
    fake.fail = fail
    bot.say(owner, "/todo_tags")
    assert needle in bot.last(owner)


def test_missing_task(todoist, owner):
    bot, _, _, _ = todoist()
    bot.say(owner, "/todo_done nosuchid123")
    assert "找不到這一項" in bot.last(owner)


def test_panel_route_reads_todoist(todoist, owner):
    bot, fake, _, pack = todoist()
    fake.seed("逾期的帳單", due={"date": "2026-11-01"})
    fake.seed("今天開會", due={"date": "2026-11-09T14:00:00"}, priority=4)
    fake.seed("以後")
    data = pack.web_routes["today"](bot.app.users.get(owner))
    assert data["source"] == "todoist" and data["error"] == "" and data["open"] == 3
    assert [x["text"] for x in data["overdue"]] == ["逾期的帳單"]
    assert data["due_today"][0]["text"] == "今天開會" and data["due_today"][0]["priority"] == 2
    assert [x["text"] for x in data["later"]] == ["以後"]
    fake.fail = Resp(500, {"error": "boom"})
    data = pack.web_routes["today"](bot.app.users.get(owner))
    assert "出錯了" in data["error"] and data["open"] == 0


# ── 伺服器版：成員也能用；每個人自己的清單、自己的 Todoist ───────────────────

def test_server_mode_each_member_has_own_backend_and_token(todoist):
    bot, fake, _, pack = todoist(connect=False, raw={"mode": "server"})
    fake.tokens.add(OTHER_TOKEN)
    bot.make(MEMBER, BasicRoles.MEMBER, "a")
    bot.make(MEMBER_B, BasicRoles.MEMBER, "b")
    reg = bot.app.registry
    member = bot.app.users.get(MEMBER)
    assert reg.visible(member, reg.node("todo.add"))
    assert policy.decide(bot.app, member, reg.node("todo.add"), via=AI).allowed      # 成員的 AI 也拿得到
    set_token(bot, pack, OTHER_TOKEN, user=MEMBER)                    # 成員 A 在網頁「連接」填自己的
    bot.say(MEMBER, "/todo_set backend=todoist", chat_id=MEMBER)
    assert "接上 Todoist 了" in bot.last(chat_id=MEMBER)
    assert fake.last()["auth"] == f"Bearer {OTHER_TOKEN}"
    bot.say(MEMBER, "/todo A 的事", chat_id=MEMBER)
    assert "加到 Todoist" in bot.last(chat_id=MEMBER)
    fake.calls.clear()
    # 成員 B：沒有 token；A 的拿不到，也不會被用到
    bot.say(MEMBER_B, "/todo_set backend=todoist", chat_id=MEMBER_B)
    assert "還沒接上 Todoist，沒有改" in bot.last(chat_id=MEMBER_B)
    bot.say(MEMBER_B, "/todo B 的事", chat_id=MEMBER_B)
    assert "加好了" in bot.last(chat_id=MEMBER_B) and fake.calls == []
    assert pack.secret("todoist_token", MEMBER) == OTHER_TOKEN
    assert pack.secret("todoist_token", MEMBER_B) is None
    assert pack.secret("todoist_token", OWNER_ID) is None             # 擁有者的指令也用不到 A 的
    bot.say(OWNER_ID, "/todo_list")
    assert "沒有待辦" in bot.last(OWNER_ID) and fake.calls == []
    assert [it["text"] for it in pack.store.of(MEMBER_B).load({})["items"]] == ["B 的事"]
    assert pack.store.of(MEMBER).load(None) is None                   # A 的待辦在 Todoist，不在這台電腦
