"""0.1.0-alpha.3：讓一般使用者真的用得起來、小模型（約 9k context、每輪 12 個工具）也叫得對。

- 示範課 /mentor_demo（2026-12-08 使用者決定：內建一門 10 題的小課，內容是這個工具怎麼用）：全部通過檢查、練得完。
- 不會的題：〔🤷 不會，看解答〕／/mentor_giveup（只給本人）給解答與詳解、算答錯、紀錄標「看過答案」、AI 叫不到。
- 正解照本人看到的字母寫（選項打亂過）。
- /mentor 說今天新學哪個單元、哪些單元還沒有題目；好幾門課時 outline／stats 列出全部、不報錯；unit_add 一次帶概念。
- 小模型：AI 看得到的指令 ≤ 12（SYNOX 每輪上限 12，觸發字命中時一個都不會被擠掉）；常見說法命中觸發字；
  AI 拿到的每個結果都短（< 600 字）。全部假資料、假 AI。"""
import json
import re

from synox.agent import toolpick

from .hbot import q, rig

SMALL = {"kind": "fake", "max_tools": 12, "context_size": 9000, "prompt_tail": "on"}
AI_TOOLS = {"today", "new", "outline", "unit_add", "q_add", "q_edit", "q_rm", "drafts", "quiz", "next", "stop", "stats"}


def play_demo(r, act="g"):
    """示範課從頭做到尾：每一題按 act（g＝看解答；自評卡翻面再評「記得」）。回最後一則與看過的解答。"""
    out = r.press("mt:go")
    seen = []
    for _ in range(30):
        text, data = r.question()
        if not data or "這一場結束" in out:
            break
        if any(d.endswith(":f") for d in data):
            r.press(next(d for d in data if d.endswith(":f")))
            out = r.press(next(d for d in r.buttons() if d.endswith(":r3")))
        else:
            out = r.press(next(d for d in data if d.endswith(":" + act)))
            seen.append((text, out))
        if "這一場結束" in out:
            break
    return out, seen


def test_demo_course_is_all_valid_and_playable(host_bot):
    r = rig(host_bot)
    assert "/mentor_demo" in r.say("/mentor")                              # 沒有課：先推示範課
    out = r.say("/mentor_demo")
    assert "c1" in out and "10 題" in out and "沒通過檢查" not in out
    assert "已經在了" in r.say("/mentor_demo")                               # 不重複加
    items = r.store().load({}, key="items")["items"]
    assert len(items) == 10 and {it["status"] for it in items.values()} == {"active"}
    assert {it["kind"] for it in items.values()} == {"choice", "multi", "tf", "num", "text", "self"}
    assert "/mentor_quiz" in json.dumps(items, ensure_ascii=False)           # 內容是這個工具怎麼用
    today = r.say("/mentor")
    assert "新的 10 題" in today and "📖 今天新學：u1 開課與出題" in today
    last, seen = play_demo(r)
    assert "這一場結束" in last and len(seen) >= 9


def test_giveup_shows_answer_counts_wrong_and_is_human_only(host_bot):
    r = rig(host_bot)
    r.say("/mentor_new 假的課")
    r.say("/mentor_unit_add c1 假單元")
    r.say("/mentor_q_add unit=u1 kind=num stem=假題：6 乘 7？ answer=42 check=42 explain=假的詳解六七 bloom=apply level=1")
    r.press("mt:go")
    assert "🤷 不會，看解答" in json.dumps(r.question()[1] and r.buttons(), ensure_ascii=False) or r.button("g")
    # AI 叫不到：工具清單沒有、硬叫也不會交掉
    res = r.ai(q("giveup"))
    assert "mentor__giveup" not in r.tool_names()
    assert all("42" not in x for x in res)
    assert r.store().load({})["session"]["cur"]["state"] == "open"
    out = r.say("/mentor_giveup")
    assert "🤷 解答：42" in out and "假的詳解六七" in out and "算答錯" in out
    entry = r.store().load({}, key="log")["recent"][-1]
    assert entry["ok"] == 0 and entry["assist"] == "peeked" and entry["rating"] == 1
    card = r.store().load({}, key="cards")["cards"]["q1"]
    assert card["step"] == 0                                                 # again：明天再考


def test_feedback_letter_matches_the_shuffled_choices(host_bot):
    r = rig(host_bot)
    r.say("/mentor_demo")
    _last, seen = play_demo(r)
    checked = 0
    for text, out in seen:
        shown = {m.group(2): m.group(1) for m in re.finditer(r"^([A-J])\. (.+)$", text, re.M)}
        m = re.search(r"解答：([A-J])\. ([^、\n]+)", out)
        if m and shown:
            assert shown[m.group(2)] == m.group(1), (text, out)
            checked += 1
    assert checked >= 4


def test_today_points_at_units_without_questions_and_ai_gets_next_step(host_bot):
    r = rig(host_bot)
    r.say("/mentor_new 假的課甲")
    out = r.say("/mentor")
    assert "c1 還沒有單元" in out
    assert "k1 概念甲、k2 概念乙" in r.say("/mentor_unit_add c1 假單元一 concepts=概念甲,概念乙")
    assert "k1 概念甲" in r.say("/mentor_outline") and "k2 概念乙" in r.say("/mentor_outline")
    out = r.say("/mentor")
    assert "✏️ 還沒有題目：u1 假單元一" in out and "幫 u1 出 5 題" in out
    res = r.ai(q("today"))[0]
    assert '"no_items":["u1"]' in res and "authoring" in res


def test_several_courses_outline_and_stats_list_them(host_bot):
    r = rig(host_bot)
    r.say("/mentor_new 假的課甲")
    r.say("/mentor_new 假的課乙")
    res = r.ai(q("outline"), q("stats"))
    assert all("❌" not in x for x in res)
    assert "假的課甲" in res[0] and "假的課乙" in res[0]
    assert "📈 你的課" in res[1] and "c2 假的課乙" in res[1]
    assert "📈 你的課" in r.say("/mentor_stats")


def _offered(r, text):
    r.ai(user_text=text)
    return {n.split("__", 1)[1] for n in r.tool_names() if n.startswith("mentor__")}


def test_small_model_gets_every_mentor_tool_and_triggers_hit(host_bot):
    r = rig(host_bot)
    r.bot = host_bot([], llm=SMALL)
    r.__init__(r.bot)
    for text in ("考我", "我想學日文", "該複習了嗎", "我學得怎樣", "背單字", "出題", "來個小考", "幫我出練習題"):
        assert _offered(r, text) == AI_TOOLS, text                           # 觸發字命中：12 個全給，一個都沒被擠掉
    assert len(AI_TOOLS) <= toolpick.DEFAULT_LOCAL_LIMIT


def test_ai_results_stay_short_for_small_models(host_bot):
    r = rig(host_bot)
    r.say("/mentor_demo")
    res = r.ai(q("today"), q("outline"), q("stats"), q("quiz"), user_text="考我")
    res += r.ai(q("next"), q("stop"), q("drafts"), user_text="先停")
    assert len(res) == 7
    for x in res:
        assert len(x) < 600, x
