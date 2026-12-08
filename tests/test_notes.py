# -*- coding: utf-8 -*-
"""📓 子彈筆記（notes 0.2：隨手記＋舊的 /bj 子彈筆記合成一個）。

- 隨手記的習慣照舊：/note <字> 沒寫符號＝– 筆記、找、刪、全部刪（DANGER）；舊的 /note_list 照樣能打。
- 子彈筆記：• 任務 ○ 事件、今天、月誌、遷移按鈕、打勾、主題清單。
- 資料升級：0.1.x 的 {"items": […]} 經 migrations.py（SYNOX ADR 0044）變成 entries；真的 SYNOX 載入前就升好。
- 從舊的 bullet 搬過來：bullet 0.1.4 的 /bj_export → /note_import（貼兩次不重複、遷移的來源接得上）。
全部假資料。"""

import importlib.util
import json
import os
from datetime import datetime

from isdtelekit.core.registry import DANGER, READ, WRITE

from conftest import PACKS


def entries(bot):
    return bot.packs["notes"].store.load({})["entries"]


def load_migrations():
    spec = importlib.util.spec_from_file_location("notes_migrations", os.path.join(PACKS, "notes", "migrations.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_quick_note_is_the_default(make_bot, owner):
    bot = make_bot("notes")
    bot.say(owner, "/note 買牛奶要低脂的")
    assert "記到今天：[1] – 買牛奶要低脂的" in bot.last(owner)
    bot.say(owner, "/note 記得繳電費")                       # 隨手記不猜：沒寫符號就是筆記
    assert "[2] – 記得繳電費" in bot.last(owner)
    bot.say(owner, "/note • 繳電費")
    assert "[3] • 繳電費" in bot.last(owner)
    bot.say(owner, "/note ○ 14:00 開會")
    assert "[4] ○ 14:00 開會" in bot.last(owner)
    bot.say(owner, "/note 下午三點面試 kind=event")
    assert "[5] ○ 下午三點面試" in bot.last(owner)
    bot.say(owner, "/note x kind=亂寫")
    assert "❌" in bot.last(owner)


def test_find_list_alias_rm_and_clear(make_bot, owner):
    bot = make_bot("notes")
    bot.say(owner, "/note 買牛奶")
    bot.say(owner, "/note 繳電費")
    bot.say(owner, "/note 原子習慣 col=書單")
    bot.say(owner, "/note_find 牛奶")
    assert "買牛奶" in bot.last(owner) and "繳電費" not in bot.last(owner)
    bot.say(owner, "/note_list 書單")                         # 0.1.x 的舊名字照樣能打；清單名也找得到
    assert "〔書單〕原子習慣" in bot.last(owner)
    bot.say(owner, "/note_find")
    assert "最近 3 筆" in bot.last(owner)
    bot.say(owner, "/note_find 沒有這個字")
    assert "沒有含「沒有這個字」" in bot.last(owner)
    bot.say(owner, "/note_rm 5")
    assert "沒有 [5]" in bot.last(owner)
    bot.say(owner, "/note_rm 1")
    assert "刪掉了" in bot.last(owner) and "買牛奶" in bot.last(owner)
    bot.say(owner, "/note_clear")
    assert "全部刪掉了（2 筆）" in bot.last(owner) and entries(bot) == []
    bot.say(owner, "/note 新的一筆")
    assert "[4] – 新的一筆" in bot.last(owner)                 # 編號不重複


def test_today_done_and_month(make_bot, owner):
    bot = make_bot("notes")
    bot.say(owner, "/note • 買牛奶")
    bot.say(owner, "/note ○ 10:00 面試")
    bot.say(owner, "/note 今天很累")
    bot.say(owner, "/note • 回顧 date=2026-11-02")
    bot.say(owner, "/note_done 1")
    assert "完成：買牛奶" in bot.last(owner)
    bot.say(owner, "/note_done 2")
    assert "只有任務能打勾" in bot.last(owner)
    bot.say(owner, "/note_today")
    text = bot.last(owner)
    assert "[1] × 買牛奶" in text and "[2] ○ 10:00 面試" in text and "[3] – 今天很累" in text
    assert "以前還有 1 件任務沒處理" in text
    bot.say(owner, "/note_month")
    text = bot.last(owner)
    assert "2026-11 月誌" in text and "▸09 一 ○ 10:00 面試 •0/1 –1" in text and " 02 一" in text
    assert "還沒做完的任務（1）" in text and "11/02 • 回顧" in text
    bot.say(owner, "/note_month 2026-10")
    assert "還沒記東西" in bot.last(owner)


def test_migration_with_buttons(make_bot, owner):
    bot = make_bot("notes")
    bot.say(owner, "/note • 繳電費")          # 1
    bot.say(owner, "/note • 回信")            # 2
    bot.say(owner, "/note 一則筆記")          # 3（筆記不遷移）
    bot.say(owner, "/note_migrate")
    assert "沒有要遷移" in bot.last(owner)
    bot.set_now(datetime(2026, 11, 11, 8, 0))
    bot.say(owner, "/note_migrate")
    assert "還有 2 件" in bot.last(owner) and "繳電費" in bot.last(owner)
    assert bot.buttons(owner) == ["notem:m:1", "notem:d:1", "notem:x:1", "notem:s:1"]
    card_id = bot.api.sent[-1].message_id
    bot.press(owner, "notem:m:1")
    assert bot.answers()[-1].startswith("搬到今天了")
    assert "回信" in bot.api.text_of(card_id)
    bot.press(owner, "notem:x:2")
    assert "這一輪遷移完成" in bot.api.text_of(card_id)
    by_id = {e["id"]: e for e in entries(bot)}
    assert by_id[1]["state"] == "migrated" and by_id[2]["state"] == "cancelled"
    assert (by_id[4]["text"], by_id[4]["day"], by_id[4]["from"]) == ("繳電費", "2026-11-11", 1)
    bot.press(owner, "notem:m:1", message_id=card_id)
    assert bot.answers()[-1] == "這件已經處理過了"


def test_migration_card_expires_and_strangers_cannot_press(make_bot, owner):
    bot = make_bot("notes")
    bot.say(owner, "/note • 舊任務")
    bot.set_now(datetime(2026, 11, 12, 8, 0))
    bot.say(owner, "/note_migrate")
    bot.press(owner, "notem:m:1", ago=25 * 3600)
    assert "超過 24 小時" in bot.answers()[-1]
    bot.press(555, "notem:d:1")
    assert entries(bot)[0]["state"] == "open"


def test_collections(make_bot, owner):
    bot = make_bot("notes")
    bot.say(owner, "/note 原子習慣 col=書單")
    bot.say(owner, "/note 被討厭的勇氣 col=書單")
    bot.say(owner, "/note 九份 col=想去的地方")
    bot.say(owner, "/note_today")
    assert "原子習慣" not in bot.last(owner)
    bot.say(owner, "/note_col")
    assert "書單（2）" in bot.last(owner) and "想去的地方（1）" in bot.last(owner)
    bot.say(owner, "/note_col 書單")
    assert "原子習慣" in bot.last(owner) and "九份" not in bot.last(owner)
    bot.say(owner, "/note_col 沒有這本")
    assert "是空的" in bot.last(owner)


def test_effects_ai_and_panel(make_bot, owner):
    bot = make_bot("notes")
    reg = bot.app.registry
    assert reg.node("note.add").command == "/note" and reg.node("note.add").effect == WRITE
    assert reg.node("note.today").effect == READ and reg.node("note.find").effect == READ
    assert reg.node("note.clear").effect == DANGER and reg.node("note.rm").effect == WRITE
    assert reg.node("note.import").ai is False and reg.node("note.add").ai is True
    assert "/note_list" in reg.node("note.find").legacy
    bot.say(owner, "/note • 今天的事")
    data = bot.route("notes", "today")
    assert data["entries"][0]["mark"] == "•" and data["to_migrate"] == 0


# ── 資料升級：0.1.x 的隨手記 ─────────────────────────────────────────────────

OLD = {"items": [{"text": "買牛奶", "at": int(datetime(2026, 11, 2, 9, 0).timestamp())},
                 {"text": "  ", "at": 0},
                 {"text": "繳電費", "at": int(datetime(2026, 11, 8, 21, 0).timestamp())}]}


def test_migration_step_upgrades_old_notes_and_is_idempotent(make_bot):
    mig = load_migrations()
    new = mig.migrate_0_to_1(json.loads(json.dumps(OLD)))
    assert "items" not in new and new["next_id"] == 3
    assert [(e["id"], e["kind"], e["text"], e["day"]) for e in new["entries"]] == [
        (1, "note", "買牛奶", "2026-11-02"), (2, "note", "繳電費", "2026-11-08")]
    assert mig.migrate_0_to_1(json.loads(json.dumps(new))) == new           # 冪等
    assert mig.migrate_0_to_1(None) == {"entries": [], "next_id": 1}
    same = json.loads(json.dumps(OLD))                                     # pack.py 的保險跟 migrations.py 同一個規則
    make_bot("notes").modules["notes"].upgrade(same)
    assert same == new


def test_old_data_is_upgraded_in_place_even_without_synox_migration(make_bot, owner):
    bot = make_bot("notes")
    bot.packs["notes"].store.save(json.loads(json.dumps(OLD)))
    bot.say(owner, "/note_find")
    assert "[1] 11/02 – 買牛奶" in bot.last(owner) and "[2] 11/08 – 繳電費" in bot.last(owner)
    assert "items" not in bot.packs["notes"].store.load({})
    bot.say(owner, "/note 新的")
    assert "[3] – 新的" in bot.last(owner)


def test_real_synox_upgrades_old_notes_before_loading(synox_bot, owner, tmp_path):
    from synox.vault import Vault
    Vault(b"k" * 32, str(tmp_path / "data")).save_json("notes", json.loads(json.dumps(OLD)))
    bot = synox_bot("notes")
    bot.say(owner, "/note_find 繳電費")
    assert "[2] 11/08 – 繳電費" in bot.last(owner)
    raw = open(bot.app.extras["vault"].path("notes"), "rb").read()
    assert "繳電費".encode() not in raw                                    # 落地是密文


def test_real_synox_commands_and_ciphertext(synox_bot, owner):
    bot = synox_bot("notes")
    bot.say(owner, "/note 買牛奶")
    bot.say(owner, "/note • 繳電費")
    bot.say(owner, "/note_list 牛奶")
    assert "買牛奶" in bot.last(owner) and "繳電費" not in bot.last(owner)
    bot.say(owner, "/note_today")
    assert "[2] • 繳電費" in bot.last(owner)
    raw = open(bot.app.extras["vault"].path("notes"), "rb").read()
    assert "繳電費".encode() not in raw


# ── 從舊的 bullet 搬過來：/bj_export → /note_import ─────────────────────────

def test_import_from_bullet_export(make_bot, owner):
    bot = make_bot("bullet", "notes")
    bot.say(owner, "/bj • 繳電費")                 # bj 1
    bot.say(owner, "/bj ○ 14:00 開會")             # bj 2
    bot.say(owner, "/bj 一個想法 | 有直線 data=1 kind=note")   # bj 3：| 與 data= 都要搬得過去
    bot.say(owner, "/bj 原子習慣 col=書單")         # bj 4
    bot.set_now(datetime(2026, 11, 11, 8, 0))
    bot.say(owner, "/bj_migrate")
    bot.press(owner, "bjm:m:1")                    # bj 5：從 1 搬來
    bot.say(owner, "/bj_today")
    assert "合併到 /note" in bot.last(owner)        # 舊的 /bj 照樣能用，多一行提示
    bot.say(owner, "/note 我原本就有的")            # notes 1

    bot.say(owner, "/bj_export")
    chunks = [t for t in bot.texts(owner) if t.startswith("/note_import bj1 ")]
    assert len(chunks) == 1
    bot.say(owner, chunks[0])
    assert "搬進 5 筆" in bot.last(owner)
    bot.say(owner, chunks[0])                       # 貼兩次不重複
    assert "搬進 0 筆" in bot.last(owner) and "5 筆之前搬過了" in bot.last(owner)

    got = {e.get("src"): e for e in entries(bot)}
    assert len(entries(bot)) == 6
    assert (got["bj:1"]["state"], got["bj:1"]["day"]) == ("migrated", "2026-11-09")
    assert got["bj:2"]["kind"] == "event" and got["bj:4"]["col"] == "書單"
    assert got["bj:3"]["text"] == "一個想法 | 有直線 data＝1"
    assert got["bj:5"]["from"] == got["bj:1"]["id"] and got["bj:5"]["day"] == "2026-11-11"
    bot.say(owner, "/note_today")
    assert "• 繳電費" in bot.last(owner)


def test_export_splits_long_data_and_import_rejects_garbage(make_bot, owner):
    bot = make_bot("bullet", "notes")
    for i in range(40):
        bot.say(owner, f"/bj – 第 {i} 則很長的筆記" + "字" * 80)
    bot.say(owner, "/bj_export")
    chunks = [t for t in bot.texts(owner) if t.startswith("/note_import bj1 ")]
    assert len(chunks) > 1 and all(len(c) <= 1800 for c in chunks)
    for c in chunks:
        bot.say(owner, c)
    assert len(entries(bot)) == 40
    bot.say(owner, "/note_import 隨便亂貼")
    assert "不是 /bj_export 給的內容" in bot.last(owner)
    bot.say(owner, "/note_import bj1 x|y|z ¶ 99|20261301|t|o||| 壞日期")
    assert "2 段看不懂" in bot.last(owner) and len(entries(bot)) == 40


def test_server_mode_keeps_people_apart(make_bot):
    bot = make_bot("notes", per_user=True)
    store = bot.packs["notes"].store
    bot.say(100, "/note 我的")
    assert store.of(100).load({})["entries"][0]["text"] == "我的"
    assert store.of(555).load(None) is None


def test_ai_registration():
    m = json.load(open(os.path.join(PACKS, "notes", "pack.json"), encoding="utf-8"))
    assert m["title"] == "📓 子彈筆記" and m["group"] == "note" and m["category"] == "記錄與日記"
    assert {"筆記", "記一下", "待做", "子彈筆記"} <= set(m["agent"]["triggers"])
    skill = open(os.path.join(PACKS, "notes", "SKILL.md"), encoding="utf-8").read()
    assert skill.startswith("---\nname: notes\n") and "note__clear" in skill

