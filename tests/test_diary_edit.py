# -*- coding: utf-8 -*-
"""Phase 3A：積木編輯指令（CONTRACT 5–7）。

compose（照規則分段、不叫模型）、answer_set、rewrite（AI 整理一塊、留 original）、text_replace（超過 5 處不做）、
undo（連按）、block_add／rm／move／repeat、color/emoji/theme/layout_set、show_source、編號定址、補寫別天／凌晨換日。
走的是 bridge.Diary（engine＋bridge 的純邏輯），全部假資料。危險程度的註冊另由 test_diary.py 的 synox_bot 版守。"""

import importlib
import json
import os
from datetime import date, datetime

import pytest

from conftest import PACKS, load_module

M = load_module("diary")
PKG = M.__name__
CLOCK = importlib.import_module(PKG + ".engine.clock")
SEG = importlib.import_module(PKG + ".engine.segment")
Diary = importlib.import_module(PKG + ".bridge.diary").Diary
to_plain = importlib.import_module(PKG + ".engine.richtext").to_plain
CONTENT = M.Content(os.path.join(PACKS, "diary", "content"))
DAY = "2030-01-15"
D = date(2030, 1, 15)


class MemStore:
    def __init__(self):
        self.data = {}

    def load(self, default=None, key=None):
        raw = self.data.get(key)
        return default if raw is None else json.loads(raw)

    def save(self, data, key=None):
        self.data[key] = json.dumps(data, ensure_ascii=False)


@pytest.fixture(autouse=True)
def _clock():
    CLOCK.now = lambda: datetime(2030, 1, 15, 21, 0)
    yield
    CLOCK.now = datetime.now


def make():
    book = M.Book(MemStore(), CONTENT, seed=True)
    return Diary(book), book


RAW = "今天去了海邊，傘開花了\n\n＋感恩 謝謝阿哲借我傘\n＃雨天\n\n＋代禱 外婆下週的檢查"


# ── 切段（CONTRACT 5；純函式）──────────────────────────────────────────
def _steps():
    return M.vocab_mod.merge(M.vocab_mod.load_vocab(CONTENT.json("vocab.json", {})), {}).get("steps")


def test_segment_prefixes_tags_quotes_fullwidth_and_halfwidth():
    rules = CONTENT.json("suggest.json", {})
    out = SEG.segment_text(RAW, rules, _steps())
    steps = [s["step"] for s in out["segments"]]
    assert steps == ["events", "gratitude", "prayer"]
    assert out["segments"][0]["explicit"] is False and out["segments"][1]["explicit"] is True
    assert out["tags"] == ["雨天"] and out["segments"][1].get("tags") == ["雨天"]
    # 半形符號一樣收
    half = SEG.segment_text("+感恩 謝謝\n\n>一句經文", rules, _steps())
    assert half["segments"][0]["step"] == "gratitude"
    assert half["segments"][1].get("quotes") == ["一句經文"]


def test_segment_backslash_escape_and_idempotent():
    rules = CONTENT.json("suggest.json", {})
    out = SEG.segment_text("\\+1 分鐘熱身", rules, _steps())
    assert out["segments"][0]["text"] == "+1 分鐘熱身" and not out["tags"]
    # 分三則打 vs 一次打完（用空行接起來）結果一樣；切兩次結果一樣
    joined = "a\n\n＋感恩 b\n\nc"
    once = SEG.segment_text(joined, rules, _steps())
    twice = SEG.segment_text(joined, rules, _steps())
    assert once == twice and [s["text"] for s in once["segments"]] == ["a", "b", "c"]


# ── compose（分段、擺放、不叫模型）────────────────────────────────────
def test_compose_places_segments_into_one_day_entry():
    d, book = make()
    data, text = d.compose(date_=DAY, text=RAW, template="free-bullets")
    assert len(book.list_days()) == 1                      # 一天一篇
    row = book.day_row(D)
    placed = {i["block"]: i["answers"] for i in row["instances"]}
    assert "notes-list" in placed and "thanks-list" in placed and "prayer-list" in placed
    assert placed["thanks-list"]["gratitude"] == ["謝謝阿哲借我傘"]
    assert placed["prayer-list"]["prayer"] == ["外婆下週的檢查"]
    assert row["tags"] == ["雨天"]
    # 回覆重新列編號
    assert data["blocks"][0]["no"] == 1 and len(data["blocks"]) == 3


def test_compose_is_idempotent_does_not_place_twice():
    d, book = make()
    d.compose(date_=DAY, text=RAW, template="free-bullets")
    d.compose(date_=DAY)                                   # 再叫一次：不重複擺放
    row = book.day_row(D)
    thanks = [i for i in row["instances"] if i["block"] == "thanks-list"]
    assert len(thanks) == 1 and thanks[0]["answers"]["gratitude"] == ["謝謝阿哲借我傘"]


def test_recompose_keeps_manually_added_blocks_visible():
    d, book = make()
    _compose_free(d)
    d.block_add(block="quote", date_=DAY, title="引用")
    assert len(book.visible_instances(book.day_row(D))) == 4
    d.compose(date_=DAY, text="＋感恩 再一句")          # 再 compose 同一組合：不要把手動加的那塊藏掉
    vis = book.visible_instances(book.day_row(D))
    assert any(i["block"] == "quote" for i in vis)


def test_compose_people_alias_corrected_source_untouched():
    d, book = make()
    book.add_vocab("people", "阿哲", "阿折")
    data, text = d.compose(date_=DAY, text="＋感恩 謝謝阿折借我傘", template="free-bullets")
    row = book.day_row(D)
    thanks = next(i for i in row["instances"] if i["block"] == "thanks-list")
    assert thanks["answers"]["gratitude"] == ["謝謝阿哲借我傘"]      # 放進積木的換了
    assert "阿折" in row["source_text"]                             # 原文不換
    assert any("阿哲" in w for w in data["warnings"])


def test_compose_pending_marks_the_day():
    d, book = make()
    d.compose(date_=DAY, text=RAW, template="free-bullets", pending=True)
    assert book.day_row(D)["pending"] is True


# ── 編號定址、answer_set ────────────────────────────────────────────
def _compose_free(d):
    d.compose(date_=DAY, text=RAW, template="free-bullets")


def test_answer_set_reference_edits_only_that_block():
    d, book = make()
    _compose_free(d)
    before1 = book.day_row(D)["instances"][0]["answers"].get("notes")
    data, text = d.answer_set(no="②", field="gratitude", value="多一碗熱湯", date_=DAY, mode="append")
    row = book.day_row(D)
    assert row["instances"][0]["answers"].get("notes") == before1       # ① 沒動
    assert row["instances"][1]["answers"]["gratitude"][-1] == "多一碗熱湯"
    assert data["diff"][0]["no"] == 2 and "多一碗熱湯" in data["diff"][0]["after"]


def test_answer_set_by_identity_and_circled_and_row_delete():
    d, book = make()
    _compose_free(d)
    d.answer_set(no="thanks-list#1", field="gratitude", value="第二件", date_=DAY, mode="append")
    row = book.day_row(D)
    assert row["instances"][1]["answers"]["gratitude"] == ["謝謝阿哲借我傘", "第二件"]
    d.answer_set(no="②", field="gratitude", value="-", date_=DAY, row="1")   # 刪第一行
    assert book.day_row(D)["instances"][1]["answers"]["gratitude"] == ["第二件"]


def test_answer_set_closing():
    d, book = make()
    _compose_free(d)
    d.answer_set(no="closing", field="text", value="主啊謝謝祢", date_=DAY)
    assert "主啊謝謝祢" in to_plain(book.day_row(D)["closing"])


def test_bad_number_lists_current_numbers():
    d, book = make()
    _compose_free(d)
    with pytest.raises(M.DiaryError) as e:
        d.answer_set(no="9", field="1", value="x", date_=DAY)
    assert "只有 3 塊" in str(e.value)


# ── rewrite（AI 整理一塊、留 original、原文不動）────────────────────────
def test_rewrite_marks_ai_keeps_original_and_clears_pending():
    d, book = make()
    d.compose(date_=DAY, text=RAW, template="free-bullets", pending=True)
    d.rewrite(no="②", answers_raw=json.dumps({"gratitude": ["謝謝阿哲今天借我一把傘"]}), date_=DAY)
    row = book.day_row(D)
    inst = row["instances"][1]
    assert inst["author"] == "ai-edited"
    assert inst["marks"]["gratitude"]["author"] == "ai"
    assert inst["original"]["answers"]["gratitude"] == ["謝謝阿哲借我傘"]     # 作者原本的留著
    assert row["pending"] is False
    # show_source 看得到作者原本的
    _data, txt = d.show_source(date_=DAY, no="②")
    assert "謝謝阿哲借我傘" in txt


# ── text_replace（超過 5 處不做；整篇換名字）────────────────────────────
def test_text_replace_entry_renames_everywhere():
    d, book = make()
    _compose_free(d)
    d.answer_set(no="①", field="notes", value="阿哲也在海邊", date_=DAY, mode="append")
    data, text = d.text_replace(find="阿哲", replace="小明", scope="entry", date_=DAY)
    row = book.day_row(D)
    blob = json.dumps(row["instances"], ensure_ascii=False)
    assert "阿哲" not in blob and "小明" in blob


def test_text_replace_refuses_over_five():
    d, book = make()
    d.compose(date_=DAY, text="＋感恩\nX X X X X X", template="free-bullets")
    with pytest.raises(M.DiaryError) as e:
        d.text_replace(find="X", replace="Y", scope="entry", date_=DAY)
    assert "超過 5 處" in str(e.value)


def test_text_replace_dry_run_does_not_write():
    d, book = make()
    _compose_free(d)
    data, text = d.text_replace(find="海邊", replace="山上", no="①", scope="block", date_=DAY, dry=True)
    assert data["diff"] and "海邊" in json.dumps(book.day_row(D)["instances"], ensure_ascii=False)


# ── undo（連按）─────────────────────────────────────────────────────
def test_undo_reverts_last_write_and_chains():
    d, book = make()
    _compose_free(d)
    d.answer_set(no="②", field="gratitude", value="加一句", date_=DAY, mode="append")
    d.block_add(block="gratitude", date_=DAY)
    assert len(book.visible_instances(book.day_row(D))) == 4
    d.undo()                                               # 收掉剛加的那一塊
    assert len(book.visible_instances(book.day_row(D))) == 3
    d.undo()                                               # 收掉剛才 append 的那一句
    assert book.day_row(D)["instances"][1]["answers"]["gratitude"] == ["謝謝阿哲借我傘"]


def test_undo_removes_freshly_created_entry():
    d, book = make()
    d.compose(date_="2030-02-02", text="＋感恩 新的一天", template="free-bullets")
    assert book.day_row(date(2030, 2, 2)) is not None
    d.undo()
    assert book.day_row(date(2030, 2, 2)) is None


# ── block_add / rm / move / repeat（rm 是 DANGER、救得回來）──────────────
def test_block_add_rm_move_repeat():
    d, book = make()
    _compose_free(d)
    d.block_add(block="quote", date_=DAY, at="1", title="引用")        # 放到第 1
    row = book.day_row(D)
    assert book.visible_instances(row)[0]["block"] == "quote"
    d.block_repeat(no="quote#1", date_=DAY, count=2)
    assert len([i for i in book.day_row(D)["instances"] if i["block"] == "quote"]) == 3
    # rm 後 undo 救回
    n_before = len(book.visible_instances(book.day_row(D)))
    d.block_rm(no="①", date_=DAY)
    assert len(book.visible_instances(book.day_row(D))) == n_before - 1
    d.undo()
    assert len(book.visible_instances(book.day_row(D))) == n_before
    # move
    d.block_move(no="①", to="3", date_=DAY)
    assert book.visible_instances(book.day_row(D))[2]["block"] == "quote"


# ── color / emoji / theme / layout ─────────────────────────────────
def test_color_emoji_theme_layout():
    d, book = make()
    _compose_free(d)
    d.color_set(no="②", color="硃紅", date_=DAY)             # 墨水色的名字
    assert book.day_row(D)["instances"][1]["look"]["color"] == "#c8322c"
    d.color_set(no="②", color="#123456", field="gratitude", date_=DAY)
    assert book.day_row(D)["instances"][1]["colors"]["gratitude"] == "#123456"
    d.emoji_set(no="②", emoji="🌟", date_=DAY)
    assert book.day_row(D)["instances"][1]["look"]["icon"] == "🌟"
    d.theme_set(theme="linen", date_=DAY)
    assert book.day_row(D)["theme"] == "linen"
    d.layout_set(layout="postcard", date_=DAY)
    assert book.day_row(D)["layout"] == "postcard"


# ── 補寫別天 / 凌晨換日（CONTRACT 6、7.1）────────────────────────────────
def test_backfill_explicit_date():
    d, book = make()
    d.compose(date_="2030-01-10", text="＋感恩 補寫前幾天", template="free-bullets")
    assert book.day_row(date(2030, 1, 10)) is not None
    assert book.day_row(D) is None


def test_before_day_start_hour_counts_as_yesterday():
    d, book = make()
    book.save_prefs({**book.prefs(), "day_start_hour": 4})
    CLOCK.now = lambda: datetime(2030, 1, 16, 2, 0)        # 凌晨 2 點
    data, text = d.compose(date_="today", text="＋感恩 深夜", template="free-bullets")
    assert book.day_row(date(2030, 1, 15)) is not None     # 算前一天
    assert "凌晨 4 點前算前一天" in data["entry"]["day_note"]


# ── 長日記分次寫進同一篇（一塊一次；CONTRACT 7.1、12）──────────────────
def test_long_entry_written_in_chunks_stays_one_day():
    d, book = make()
    for i in range(3):
        d.compose(date_=DAY, text=f"第 {i} 批：" + "字" * 900, template="free-bullets")
    assert len(book.list_days()) == 1                      # 分三次送，還是同一天那一篇
    row = book.day_row(D)
    notes = next(i for i in row["instances"] if i["block"] == "notes-list")
    assert len(notes["answers"]["notes"]) == 3             # 三批各一行，累積在隨手記同一塊
    assert len(row["source_text"]) > 2000                  # 原文超過 2000 字也收在同一天


# ── 完整情境：原文 → compose → 填 → 改② → 換紙 → 匯出；全程 AI ≤ 1 次 ───────
def test_full_scenario_assembles_one_day_and_calls_ai_once():
    d, book = make()
    # 1) 原文 → compose（規則，不叫模型）
    d.compose(date_=DAY, text=RAW, template="free-bullets", pending=True)
    # 2) 填（作者自己補一題；不是 AI）
    d.answer_set(no="③", field="prayer", value="還有爸爸的工作", date_=DAY, mode="append")
    # 3) 改 ②（只改第二塊；作者的字）
    d.answer_set(no="②", field="gratitude", value="也謝謝晚餐的熱湯", date_=DAY, mode="append")
    # 4) AI 整理一塊（唯一一次 AI 動作）
    d.rewrite(no="①", answers_raw=json.dumps({"notes": "海邊散步，傘開了花"}), date_=DAY)
    # 5) 換紙
    d.theme_set(theme="linen", date_=DAY)
    # 6) 匯出
    res, text, files = d.export(date_=DAY)
    assert any(n.endswith(".html") for n, _ in files)
    row = book.day_row(D)
    # 一天就這一篇，三塊都在、答案對
    assert len(book.list_days()) == 1 and len(book.visible_instances(row)) == 3
    # 全程只有一塊帶 AI 標記（compose/answer_set(author=me) 都不算 AI）
    ai_marked = [i["block"] for i in row["instances"] if book.inst_is_ai(i)]
    assert ai_marked == ["notes-list"]
    assert row["pending"] is False and row["theme"] == "linen"


# ── 危險程度：新指令註冊的 effect（contract 閘門的一部分）────────────────
def test_new_command_effects(synox_bot):
    from isdtelekit.core.registry import DANGER, READ, WRITE
    bot = synox_bot("diary")
    reg = bot.app.registry
    want = {"compose": WRITE, "answer_set": WRITE, "rewrite": WRITE, "text_replace": WRITE, "undo": WRITE,
            "block_add": WRITE, "block_rm": DANGER, "block_move": WRITE, "block_repeat": WRITE,
            "color_set": WRITE, "emoji_set": WRITE, "theme_set": WRITE, "layout_set": WRITE,
            "show_source": READ, "preview": READ}
    assert {n: reg.node(f"diary.{n}").effect for n in want} == want
    assert reg.node("diary.preview").ai is False           # 畫面專用，不開給 AI
