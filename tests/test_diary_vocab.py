# -*- coding: utf-8 -*-
"""📔 日記的詞彙表（packs/diary 的 content/vocab.json、engine/vocab.py、bridge 的 vocab 指令）。

檢查：內建詞彙表照 CONTRACT 第 2.4／3.6 節挑出心情、標籤、選項組、墨水色、圖示；`{"set": id}` 的檢查機制；
使用者自己加／拿掉一個詞會存進自己的保管箱、馬上生效。內容全是編出來的範例，不是誰真的資料。"""

import os
import sys

import pytest

from conftest import PACKS, load_module

M = load_module("diary")
VOCAB = sys.modules[M.__name__ + ".engine.vocab"]
CONTENT = M.Content(os.path.join(PACKS, "diary", "content"))


class MemStore:
    def __init__(self):
        self.data = {}

    def load(self, default=None, key=None):
        import json
        raw = self.data.get(key)
        return default if raw is None else json.loads(raw)

    def save(self, data, key=None):
        import json
        self.data[key] = json.dumps(data, ensure_ascii=False)


def fresh_book():
    return M.Book(MemStore(), CONTENT)


# ── 內建 vocab.json：挑出來的字對不對（照 CONTRACT 第 2.4／3.6 節） ──
def test_builtin_vocab_counts_match_contract():
    v = VOCAB.load_vocab(CONTENT.json("vocab.json", {}))
    assert len(v["steps"]) == 17 and len(v["reflection"]) == 4
    assert len(v["moods"]) == 51 and len(v["tags"]) == 62
    assert len(v["pens"]) == 6 and len(v["option_sets"]) == 8
    # 步驟照 FLOW_TOKENS，每個都有預設積木
    assert {s["id"] for s in v["steps"]} == set(VOCAB.FLOW_TOKENS)
    assert all(s["block"] for s in v["steps"])
    # 反思層級照高低排（REFLECTIONS 的順序）
    assert [r["id"] for r in v["reflection"]] == list(VOCAB.REFLECTIONS)


def test_option_sets_have_the_eight_stable_ids():
    v = VOCAB.load_vocab(CONTENT.json("vocab.json", {}))
    ids = {s["id"] for s in v["option_sets"]}
    assert ids == {"yes_no", "score_1_5", "energy", "received", "enough", "confidence", "sermon_response", "rest"}
    by_id = VOCAB.option_sets_by_id(v)
    # yes_no 一定在（CONTRACT 第 3.6 節，15 題在用）
    assert [o["label"] for o in by_id["yes_no"]["options"]] == ["有", "沒有"]
    assert [o["id"] for o in by_id["score_1_5"]["options"]] == ["r1", "r2", "r3", "r4", "r5"]
    assert len(by_id["sermon_response"]["options"]) == 6


def test_moods_and_tags_cover_what_templates_use():
    import json
    v = VOCAB.load_vocab(CONTENT.json("vocab.json", {}))
    moods, tags = set(v["moods"]), set(v["tags"])
    tdir = os.path.join(PACKS, "diary", "content", "templates")
    for name in os.listdir(tdir):
        if not name.endswith(".json"):
            continue
        raw = json.load(open(os.path.join(tdir, name), encoding="utf-8-sig"))
        assert set(raw.get("moods", [])) <= moods, name
        assert set(raw.get("tags", [])) <= tags, name


def test_load_vocab_rejects_wrong_steps():
    bad = CONTENT.json("vocab.json", {})
    bad = {**bad, "steps": bad["steps"][:-1]}          # 少一個步驟
    with pytest.raises(ValueError):
        VOCAB.load_vocab(bad)


# ── {"set": id} 的檢查機制（給 2A 的積木用） ──
def test_check_set_and_resolve_options():
    v = VOCAB.load_vocab(CONTENT.json("vocab.json", {}))
    assert VOCAB.check_set("yes_no", v) is None
    assert VOCAB.check_set("no_such_set", v) is not None    # 回一句人話
    opts = VOCAB.resolve_options({"set": "yes_no"}, v)
    assert [o.label for o in opts] == ["有", "沒有"]
    # 直接寫的選項也能解析
    inline = VOCAB.resolve_options([{"id": "a", "label": "甲"}], v)
    assert inline[0].id == "a"
    with pytest.raises(ValueError):
        VOCAB.resolve_options({"set": "no_such_set"}, v)


# ── 加一個詞：存進自己的保管箱、馬上生效 ──
def test_add_mood_then_available():
    b = fresh_book()
    before = len(b.vocab()["moods"])
    b.add_vocab("moods", "測試心情XYZ")
    assert "測試心情XYZ" in b.vocab()["moods"]
    assert len(b.vocab()["moods"]) == before + 1
    # 存進 setup['vocab']['added']，之後重新開同一個保管箱還在
    b.commit()
    again = M.Book(_same_store(b), CONTENT)
    assert "測試心情XYZ" in again.vocab()["moods"]


def _same_store(book):
    return book.store


def test_add_person_with_aliases():
    b = fresh_book()
    b.add_vocab("people", "假名人物", "聽錯一, 聽錯二")
    people = b.vocab()["people"]
    person = next(p for p in people if p["name"] == "假名人物")
    assert person["aliases"] == ["聽錯一", "聽錯二"]


def test_add_option_set_via_json():
    import json
    b = fresh_book()
    spec = {"id": "fake_set", "label": "測試組", "options": [{"id": "a", "label": "甲"}, {"id": "b", "label": "乙"}]}
    b.add_vocab("option_sets", json.dumps(spec, ensure_ascii=False))
    assert VOCAB.check_set("fake_set", b.vocab()) is None


def test_add_pen_parses_hex_and_name():
    b = fresh_book()
    b.add_vocab("pens", "#123456 測試色")
    pen = next(p for p in b.vocab()["pens"] if p["hex"] == "#123456")
    assert pen["name"] == "測試色"


def test_cannot_add_fixed_kinds():
    b = fresh_book()
    with pytest.raises(M.DiaryError):
        b.add_vocab("steps", "whatever")
    with pytest.raises(M.DiaryError):
        b.add_vocab("reflection", "whatever")


# ── 拿掉一個詞：內建的藏起來、自己加的刪掉 ──
def test_remove_builtin_mood_hides_it():
    b = fresh_book()
    assert "平靜" in b.vocab()["moods"]
    plan = b.remove_vocab("moods", "平靜")
    assert plan["action"] == "hide"
    assert "平靜" not in b.vocab()["moods"]


def test_remove_own_mood_drops_it():
    b = fresh_book()
    b.add_vocab("moods", "測試心情XYZ")
    plan = b.remove_vocab("moods", "測試心情XYZ")
    assert plan["action"] == "drop"
    assert "測試心情XYZ" not in b.vocab()["moods"]


def test_readd_hidden_builtin_unhides():
    b = fresh_book()
    b.remove_vocab("moods", "平靜")
    assert "平靜" not in b.vocab()["moods"]
    b.add_vocab("moods", "平靜")
    assert "平靜" in b.vocab()["moods"]


def test_remove_missing_errors():
    b = fresh_book()
    with pytest.raises(M.DiaryError):
        b.remove_vocab("moods", "根本沒有這個心情")


def test_option_set_in_use_cannot_be_removed():
    # 給 2A 的機制：有積木在用的選項組不能拿掉（這裡直接餵 in_use）
    builtin = VOCAB.load_vocab(CONTENT.json("vocab.json", {}))
    with pytest.raises(ValueError):
        VOCAB.plan_remove("option_sets", "yes_no", builtin, {}, {"yes_no"})
    # 沒人用就可以（內建的 → 藏起來）
    plan = VOCAB.plan_remove("option_sets", "yes_no", builtin, {}, set())
    assert plan["action"] == "hide"


def test_referenced_set_ids_finds_set_refs():
    # 用 {"set": …} 的欄位會被抓到（2A 的積木接上之後，刪選項組就會被擋）
    fake = [{"sections": [{"fields": [{"id": "q", "options": {"set": "yes_no"}},
                                      {"id": "r", "options": [{"id": "a", "label": "甲"}]}]}]}]
    assert VOCAB.referenced_set_ids(fake) == {"yes_no"}


# ══════════════════════════════════════════════════════════════════════════
# 走指令（跟聊天／畫面一樣的路徑）
# ══════════════════════════════════════════════════════════════════════════
from datetime import datetime

NOV2 = datetime(2026, 11, 2, 21, 0)


@pytest.fixture
def diary(make_bot):
    bot = make_bot("diary", now=NOV2)
    return bot


def test_vocab_summary_and_listing(diary, owner):
    diary.say(owner, "/diary_vocab")
    reply = diary.last(owner)
    assert "moods（51）" in reply and "option_sets（8）" in reply
    diary.say(owner, "/diary_vocab option_sets")
    assert "yes_no" in diary.last(owner)
    diary.say(owner, "/diary_vocab moods")
    assert "平靜" in diary.last(owner)


def test_vocab_add_mood_command_makes_it_available(diary, owner):
    diary.say(owner, "/diary_vocab_add moods 測試心情XYZ")
    assert "加好了" in diary.last(owner)
    diary.say(owner, "/diary_vocab moods")
    assert "測試心情XYZ" in diary.last(owner)


def test_vocab_rm_builtin_hides(diary, owner):
    diary.say(owner, "/diary_vocab_rm moods 平靜")
    assert "藏起來了" in diary.last(owner)
    diary.say(owner, "/diary_vocab moods")
    assert "平靜" not in diary.last(owner)


def test_vocab_add_rejects_fixed_kind(diary, owner):
    diary.say(owner, "/diary_vocab_add steps 亂加")
    assert diary.last(owner).startswith("❌")
