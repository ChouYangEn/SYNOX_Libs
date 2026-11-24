"""日記畫面的外殼（web.app shell，Phase 1B）。

真的 SYNOX 載入 packs/diary，用 SYNOX 的 AppClient（直接呼叫，不開埠）確認：
- 這個 app 是乾淨的（apps.problems() 沒有它）；畫面進得去；
- 外殼宣告的讀讀得通、至少一個回得出資料（settings、meta）；
- 宣告的動作（title、switch）都有同名、同危險程度的指令。

這一版只驗外殼：真正的分頁內容（填積木、預覽、詞彙…）是 Phase 2／3。資料一律是假的。
"""
import pytest

from isdtelekit.testing import OWNER_ID


def _unwrap(resp):
    """工具服務回 {"ok": true, "data": …}；錯誤回 {"ok": false, …}（原樣給）。"""
    status, body = resp
    if isinstance(body, dict) and body.get("ok") is True and "data" in body:
        return status, body["data"]
    return status, body


@pytest.fixture
def opened(synox_bot):
    from synox.web import apps
    from synox.web.apps.testing import AppClient, FakeListen

    bot = synox_bot("diary")
    manager = apps.of(bot.app)
    manager.listen = FakeListen()
    manager.start("diary", by=OWNER_ID, via="web")
    client = AppClient(manager, "diary")
    client.enter(client.open_from_console(OWNER_ID))
    return bot, client


def test_diary_app_has_no_problems(synox_bot):
    from synox.web import apps

    bot = synox_bot("diary")
    manager = apps.of(bot.app)
    assert "diary" not in manager.problems(), manager.problems()
    spec = manager.specs().get("diary")
    assert spec is not None, "diary 沒有被認成一個 app"
    assert spec.actions == {"title": "write", "switch": "write"}
    assert "settings" in spec.reads and "meta" in spec.reads


def test_declared_reads_return_data(opened):
    bot, client = opened

    status, settings = _unwrap(client.read("settings"))
    assert status == 200 and isinstance(settings, dict) and settings, "settings 讀沒有回資料"

    status, meta = _unwrap(client.read("meta"))
    assert status == 200 and "today" in meta and "write_seq" in meta


def test_a_write_action_goes_through(opened):
    bot, client = opened
    # 先存一天的日記（走指令那一路），再用畫面的動作改它的標題。
    bot.say(OWNER_ID, "/diary 今天天氣很好", chat_id=OWNER_ID)    # 假資料
    status, listing = _unwrap(client.read("list"))
    assert status == 200 and listing["entries"], "list 讀不到剛寫的那一篇"
    entry_id = listing["entries"][0]["id"]

    status, data = _unwrap(client.do("title", {"id": str(entry_id), "title": "好天氣"}))
    assert status == 200, "title 動作沒走通：%r" % (data,)

    status, shown = _unwrap(client.read("show", id=str(entry_id)))
    assert status == 200 and shown["entries"][0]["title"] == "好天氣"
