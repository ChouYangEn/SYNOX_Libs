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
    # Phase 3（3A）：編輯分頁把積木編輯那一批掛上（appwire + pack.json）。每個動作＝同名、同程度的指令。
    assert spec.actions == {
        "title": "write", "switch": "write",
        "compose": "write", "answer_set": "write", "text_replace": "write", "undo": "write",
        "block_add": "write", "block_rm": "danger", "block_move": "write", "block_repeat": "write",
        "color_set": "write", "emoji_set": "write", "theme_set": "write", "layout_set": "write",
        # Gate 3（Phase 3）：安全網——刪一天／放回版本／從垃圾桶救回。rm 是 DANGER；restore／undelete 照指令是 WRITE。
        "rm": "danger", "restore": "write", "undelete": "write",
        # Phase 3（3C）：③ 積木與設定
        "vocab_add": "write", "vocab_rm": "write",
        "block_save": "write", "block_delete": "danger", "block_restore": "write",
        "tpl_save": "write", "tpl_rm": "danger", "tpl_restore": "write",
        "settings_set": "write", "backup": "write", "backup_restore": "danger",
    }
    for r in ("meta", "settings", "show_source", "preview", "blocks", "vocab", "setup", "backups",
              "history", "trash", "list"):
        assert r in spec.reads, r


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


def test_meta_surfaces_write_seq_pending_undo(opened):
    bot, client = opened
    status, meta = _unwrap(client.read("meta"))
    assert status == 200
    # Phase 3：meta 多了 pending／undo，write_seq 用指令維護的那一個（CONTRACT 8.1）。
    for k in ("write_seq", "today", "pending", "undo", "day_start_hour"):
        assert k in meta, k
    assert isinstance(meta["write_seq"], int) and meta["pending"] is False and meta["undo"] is False


def test_phase3_edit_reads_and_actions_round_trip(opened):
    """畫面的動作＝同名指令：compose 放進原文、answer_set 改一題，再用 preview／show_source 讀回來。"""
    bot, client = opened

    # compose：把今天的原文照規則分段、順便鋪一個組合（會新開今天這一篇）。假資料。
    status, data = _unwrap(client.do("compose", {"template": "jot", "text": "今天去散步，看到一隻貓"}))
    assert status == 200, "compose 沒走通：%r" % (data,)
    assert data["blocks"], "compose 之後至少要有一塊"

    # show_source：今天的原文讀得回來。
    status, src = _unwrap(client.read("show_source", date="today"))
    assert status == 200 and "散步" in src["source_text"]

    # answer_set：改第一塊的第一題（no=1、field=1 的定位都支援）。
    status, after = _unwrap(client.do("answer_set", {"no": "1", "field": "1", "value": "今天很平靜"}))
    assert status == 200, "answer_set 沒走通：%r" % (after,)
    assert after["diff"], "answer_set 應該回 diff（改之前／改之後）"
    assert after["write_seq"] >= 1 and after["undo"] is True

    # preview：排好的一頁（每一塊帶編號）。
    status, pv = _unwrap(client.read("preview", date="today"))
    assert status == 200 and pv["blocks"] and pv["blocks"][0]["no"] == 1

    # blocks／vocab 讀也通。
    status, blks = _unwrap(client.read("blocks"))
    assert status == 200 and blks["blocks"]
    status, pens = _unwrap(client.read("vocab", kind="pens"))
    assert status == 200 and pens["items"]

    # undo：把最近一次寫入還原（可以連按）。
    status, undone = _unwrap(client.do("undo", {}))
    assert status == 200


def test_phase3_settings_actions_round_trip(opened):
    """③ 積木與設定：加詞彙、複製積木成自己的、改設定，再用讀看到。假資料。"""
    bot, client = opened

    status, data = _unwrap(client.do("vocab_add", {"kind": "tags", "value": "測試標籤"}))
    assert status == 200, "vocab_add 沒走通：%r" % (data,)
    status, tags = _unwrap(client.read("vocab", kind="tags"))
    assert status == 200 and "測試標籤" in tags["items"]
    status, gone = _unwrap(client.do("vocab_rm", {"kind": "tags", "value": "測試標籤"}))
    assert status == 200, gone

    status, blks = _unwrap(client.read("blocks"))
    src = blks["blocks"][0]
    assert {"step", "reflection", "minutes"} <= set(src)
    status, saved = _unwrap(client.do("block_save", {"from": src["id"], "id": "my-copy", "title": "我的複製"}))
    assert status == 200, "block_save 沒走通：%r" % (saved,)
    status, own = _unwrap(client.read("blocks", own="yes"))
    assert [b["id"] for b in own["blocks"]] == ["my-copy"]
    status, deleted = _unwrap(client.do("block_delete", {"block": "my-copy", "force": "yes"}))
    assert status in (200, 409), deleted        # DANGER：直接呼叫會先要確認（kit 會問）

    status, st = _unwrap(client.do("settings_set", {"key": "day_start_hour", "value": "4"}))
    assert status == 200, "settings_set 沒走通：%r" % (st,)
    status, meta = _unwrap(client.read("meta"))
    assert meta["day_start_hour"] == 4

    bot.say(OWNER_ID, "/diary 今天天氣很好", chat_id=OWNER_ID)    # 有日記才有東西可以備份
    status, bk = _unwrap(client.do("backup", {}))
    assert status == 200, "backup 沒走通：%r" % (bk,)
    status, bks = _unwrap(client.read("backups"))
    assert status == 200 and "backups" in bks


def test_gate3_safety_net_actions_wired(opened):
    """Gate 3（安全網）：undo／rm／text_replace／restore／undelete 都是畫面動作（同名、同程度的指令）。
    各走一次、看得到效果；rm→trash→undelete 一趟來回救得回來。假資料。"""
    bot, client = opened

    # 先鋪一天、改一題，製造一個可以 undo、也有歷史版本的狀態。
    status, _ = _unwrap(client.do("compose", {"template": "day-review", "text": "原本的一段話"}))
    assert status == 200
    status, _ = _unwrap(client.do("answer_set", {"no": "1", "field": "1", "value": "改一句"}))
    assert status == 200
    status, meta = _unwrap(client.read("meta"))
    assert meta["undo"] is True, "改過之後應該可以 undo"

    # undo：把最近一次寫入收回來。
    status, undone = _unwrap(client.do("undo", {}))
    assert status == 200, "undo 沒走通：%r" % (undone,)

    # text_replace（dry）：試算只看不改，回 diff、write_seq 不變。
    status, before_meta = _unwrap(client.read("meta"))
    status, dry = _unwrap(client.do("text_replace", {"find": "原本", "replace": "全新", "scope": "entry", "dry": "yes"}))
    assert status == 200, "text_replace(dry) 沒走通：%r" % (dry,)
    assert dry["diff"], "試算要回 before／after"
    status, after_meta = _unwrap(client.read("meta"))
    assert after_meta["write_seq"] == before_meta["write_seq"], "試算不可以真的改到東西"
    # text_replace（真的換）：entry 範圍換的是各塊答案（不是原文），所以看 show 排出來的內文。
    status, done = _unwrap(client.do("text_replace", {"find": "原本", "replace": "全新", "scope": "entry"}))
    assert status == 200, "text_replace 沒走通：%r" % (done,)
    status, shown = _unwrap(client.read("show", date="today"))
    entry_id = shown["entries"][0]["id"]
    assert "全新" in shown["entries"][0]["text"], "換字後內文要出現新的字"
    status, hist = _unwrap(client.read("history", id=str(entry_id)))
    assert status == 200 and hist["revisions"], "改過的日記應該有歷史版本"
    rev_id = hist["revisions"][0]["id"]
    status, restored = _unwrap(client.do("restore", {"revision": str(rev_id)}))
    assert status == 200, "restore 沒走通：%r" % (restored,)

    # rm → trash 看得到 → undelete 救回來（一趟來回）。rm 是 DANGER：先直接呼叫會要確認（409），帶 confirmed 再送一次。
    status, removed = _unwrap(client.do("rm", {"id": str(entry_id)}))
    assert status in (200, 409), removed
    if status != 200:
        status, removed = _unwrap(client.do_confirmed("rm", {"id": str(entry_id)}))
    assert status == 200, "rm 沒走通：%r" % (removed,)
    status, trash = _unwrap(client.read("trash"))
    assert status == 200 and any(str(i["entry_id"]) == str(entry_id) for i in trash["trash"]), "刪掉的那天要在垃圾桶裡"
    status, back = _unwrap(client.do("undelete", {"id": str(entry_id)}))
    assert status == 200, "undelete 沒走通：%r" % (back,)
    status, trash2 = _unwrap(client.read("trash"))
    assert not any(str(i["entry_id"]) == str(entry_id) for i in trash2["trash"]), "救回來之後垃圾桶裡不該還有它"


def test_jot_onto_templated_day_appends_without_reshaping(opened):
    """Gate 3 修正（① 隨手寫）：以前 jot.js 一律用 template:"jot" 送 compose。把一句話隨手補到一個
    已經在別的組合（day-review）底下的日子時，bridge 的 compose 會因為 template 不一樣而 switch_entry，
    把那一天重新鋪版——打亂積木順序、改掉 template_id（連帶 closing_label）。修好的 ① 只在「還沒有任何積木的
    全新一天」才帶 template，否則不帶、只接在後面。這裡用畫面的動作鎖住它依賴的 bridge 行為。假資料。"""
    bot, client = opened

    # 先把今天鋪成 day-review（三段回看）。
    status, _ = _unwrap(client.do("compose", {"template": "day-review", "text": "第一段原文"}))
    assert status == 200
    status, shown = _unwrap(client.read("show", date="today"))
    e0 = shown["entries"][0]
    tpl0 = e0["template"]
    order0 = [(i["block"], i.get("n")) for i in e0["instances"] if not i.get("hidden")]
    assert tpl0 == "day-review" and order0, "day-review 應該鋪出積木"

    # 修好的 ① 做法：今天已經有積木，所以 compose 不帶 template（只追加）。
    status, _ = _unwrap(client.do("compose", {"text": "隨手補一句"}))
    assert status == 200
    status, shown2 = _unwrap(client.read("show", date="today"))
    e1 = shown2["entries"][0]
    assert e1["template"] == tpl0, "不帶 template 的 compose 不可以換組合（closing_label 跟著 template，一起保住）"
    order1 = [(i["block"], i.get("n")) for i in e1["instances"] if not i.get("hidden")]
    assert order1 == order0, "積木順序不可以被打亂"
    status, src = _unwrap(client.read("show_source", date="today"))
    assert "隨手補一句" in src["source_text"] and "第一段原文" in src["source_text"], "新的一句要接在原文後面"

    # 對照（記錄 bug 的成因）：真的帶 template:"jot" 到已鋪版的一天，compose 會 switch_entry 重鋪、把組合換成 jot。
    # 這正是修好的 ① 不再做的事。
    status, _ = _unwrap(client.do("compose", {"template": "jot", "text": "x"}))
    assert status == 200
    status, shown3 = _unwrap(client.read("show", date="today"))
    assert shown3["entries"][0]["template"] == "jot", "帶異動的 template 才會重鋪（這就是以前的 bug）"


def test_jot_tab_store_raw_then_compose_marks_pending_then_show_source(opened):
    """① 隨手寫：存原文（compose，不標 pending）→ 讀得回來；再「交給 AI 整理」（compose pending）→ meta.pending 變真。假資料。"""
    bot, client = opened

    status, data = _unwrap(client.do("compose", {"template": "jot", "text": "＋感恩 同事借我傘\n\n＞凡事謝恩\n＃雨天", "pending": "no"}))
    assert status == 200, "compose 沒走通：%r" % (data,)
    status, meta = _unwrap(client.read("meta"))
    assert status == 200 and meta["pending"] is False

    status, src = _unwrap(client.read("show_source", date="today"))
    assert status == 200 and "同事借我傘" in src["source_text"] and src["segments"]

    # 第二次存：接在後面（不是換掉）；這次帶 pending
    status, data = _unwrap(client.do("compose", {"template": "jot", "text": "晚上散步看到月亮", "pending": "yes"}))
    assert status == 200, "compose 沒走通：%r" % (data,)
    status, meta = _unwrap(client.read("meta"))
    assert status == 200 and meta["pending"] is True
    status, src = _unwrap(client.read("show_source", date="today"))
    assert "同事借我傘" in src["source_text"] and "月亮" in src["source_text"]
