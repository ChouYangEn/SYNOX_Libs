# -*- coding: utf-8 -*-
"""Phase 2A（live）：積木庫的四個指令——blocks（讀）、block_save、block_delete（DANGER）、block_restore。

這些只碰 setup['blocks']／['hidden_blocks']，不碰日記的主檔，所以不動一天一篇的模型、也不改任何既有測試的期望。
命令層用 diary/owner harness；儲存語義用 Book(MemStore) 直接驗。全部假資料。"""

import json
import os
from datetime import datetime

import pytest

from conftest import PACKS, load_module

M = load_module("diary")
CONTENT = M.Content(os.path.join(PACKS, "diary", "content"))
NOV2 = datetime(2026, 11, 2, 21, 0)


@pytest.fixture
def diary(make_bot):
    return make_bot("diary", now=NOV2)


class MemStore:
    def __init__(self):
        self.data = {}

    def load(self, default=None, key=None):
        raw = self.data.get(key)
        return default if raw is None else json.loads(raw)

    def save(self, data, key=None):
        self.data[key] = json.dumps(data, ensure_ascii=False)


def api(seed=False):
    return M.Diary(M.Book(MemStore(), CONTENT, seed=seed))


A_BLOCK = {"id": "my-walk", "title": "散步", "icon": "☀", "color": "#2f7d86", "step": "events",
           "reflection": "none", "fields": [
               {"id": "went", "label": "今天有出門走走嗎", "kind": "choice", "options": {"set": "yes_no"}},
               {"id": "saw", "label": "路上看到的一件小事", "kind": "short_text"}]}


# ── 命令層（harness）──────────────────────────────────────────────────

def test_blocks_lists_builtin_and_shows_one_block(diary, owner):
    diary.say(owner, "/diary_blocks")
    reply = diary.last(owner)
    assert "感恩事項" in reply and "thanks-list" in reply
    diary.say(owner, "/diary_blocks block=thanks-list")
    detail = diary.last(owner)
    assert "thanks-list" in detail and "題" in detail


def test_blocks_filter_by_step_and_own(diary, owner):
    diary.say(owner, "/diary_blocks step=prayer")
    reply = diary.last(owner)
    assert "prayer-list" in reply and "thanks-list" not in reply
    diary.say(owner, "/diary_blocks own=yes")
    assert "沒有符合的積木" in diary.last(owner)          # 還沒自己做任何積木


def test_block_save_new_then_delete_then_restore_builtin(diary, owner):
    diary.say(owner, "/diary_block_save json=" + json.dumps(A_BLOCK, ensure_ascii=False))
    assert "新增了積木「散步」" in diary.last(owner)
    diary.say(owner, "/diary_blocks own=yes")
    assert "my-walk" in diary.last(owner)
    # 刪一塊內建的 → 藏起來、從清單消失、再放回來
    diary.say(owner, "/diary_block_delete thanks-list")
    assert "刪掉了積木 thanks-list" in diary.last(owner)
    diary.say(owner, "/diary_blocks")
    assert "thanks-list" not in diary.last(owner)
    diary.say(owner, "/diary_block_restore thanks-list")
    assert "放回了內建積木" in diary.last(owner)
    diary.say(owner, "/diary_blocks")
    assert "thanks-list" in diary.last(owner)


def test_block_save_from_copies_a_builtin(diary, owner):
    diary.say(owner, "/diary_block_save from=thanks-list id=my-thanks title=我的感恩")
    assert "新增了積木「我的感恩」" in diary.last(owner)
    diary.say(owner, "/diary_blocks block=my-thanks")
    assert "my-thanks" in diary.last(owner)


# ── 儲存語義（Book 直接驗）────────────────────────────────────────────

def test_save_block_validates_step_and_option_set():
    d = api()
    with pytest.raises(M.DiaryError):
        d.block_save(json_raw=json.dumps({**A_BLOCK, "step": "nonsense"}, ensure_ascii=False))
    with pytest.raises(M.DiaryError):
        d.block_save(json_raw=json.dumps(
            {**A_BLOCK, "fields": [{"id": "x", "label": "x", "kind": "choice", "options": {"set": "ghost"}}]},
            ensure_ascii=False))
    # 合法的存得進去、option {"set"} 解得開
    res, _ = d.block_save(json_raw=json.dumps(A_BLOCK, ensure_ascii=False))
    assert res["created"] and res["block"]["id"] == "my-walk"
    assert "my-walk" in d.book.block_sections()           # load_blocks 解過 {"set": yes_no}


def test_delete_own_drops_delete_builtin_hides_restore_unhides():
    d = api()
    d.block_save(json_raw=json.dumps(A_BLOCK, ensure_ascii=False))
    plan, _ = d.block_delete("my-walk")
    assert plan["action"] == "drop" and "my-walk" not in d.book.all_blocks_raw()
    plan, _ = d.block_delete("thanks-list")
    assert plan["action"] == "hide" and "thanks-list" not in d.book.all_blocks_raw()
    assert "thanks-list" in d.book.setup["hidden_blocks"]
    assert d.book.restore_block("thanks-list") and "thanks-list" in d.book.all_blocks_raw()


def test_restore_non_builtin_fails():
    d = api()
    with pytest.raises(M.DiaryError):
        d.block_restore("not-a-real-block")


def test_block_in_use_by_compose_needs_force():
    d = api()
    d.book.setup["templates"]["mine"] = {"id": "mine", "name": "我的", "blocks": [{"use": "thanks-list"}]}
    assert d.book.block_usage("thanks-list")["composes"] == 1
    with pytest.raises(M.DiaryError):
        d.block_delete("thanks-list")                     # 沒給 force
    plan, _ = d.block_delete("thanks-list", force=True)
    assert plan["action"] == "hide"


def test_block_in_use_by_entry_instances_needs_force():
    d = api()
    d.book.db["entries"].append({"id": 1, "entry_date": "2030-01-01",
                                 "instances": [{"block": "thanks-list", "n": 1, "answers": {}}]})
    assert d.book.block_usage("thanks-list")["entries"] == 1
    with pytest.raises(M.DiaryError):
        d.block_delete("thanks-list")
