"""A0.5（PLAN 第 17.3 節，最重要的一組）：外洩測試。

1. 題目的答案、接受清單、詳解、自評卡背面都用獨特的假字串，題目由本人出（AI 沒看過）。
2. 用真的 SYNOX＋假 AI，在每個作答狀態（沒有場次、open、tried、closed 之後、自評卡翻面後）以 AI 身分叫每一個 AI 叫得到的指令
   （含錯的參數），收集 AI 拿到的全部字（攔下來的純文字、給 AI 的 JSON 那一行、帶按鈕訊息的那一行摘要）。
3. 斷言：沒有任何一個獨特字串出現。（v0 沒有 explain 指令：作答結束之後 AI 一樣拿不到。）
4. 「故意寫錯一定抓得到」：把 ai_view 換成會漏答案的版本，同一個流程一定抓到。"""
import sys

from .hbot import q, rig

SECRETS = ("7319.25", "EXPLAINLEAKNUM", "ANSWERLEAKZETA", "ACCEPTLEAKZETA", "EXPLAINLEAKTEXT", "BACKLEAKZETA",
           "EXPLAINLEAKCHOICE")


def setup(r):
    r.say("/mentor_new 假的外洩測試課")
    r.say("/mentor_unit_add c1 假單元")
    r.say("/mentor_concept_add u1 假概念")
    r.say("/mentor_q_add unit=u1 kind=text stem=假題甲：寫出那個字 answer=ANSWERLEAKZETA accept=ACCEPTLEAKZETA "
          "check=ANSWERLEAKZETA explain=EXPLAINLEAKTEXT bloom=apply level=1")
    r.say("/mentor_q_add unit=u1 kind=num stem=假題乙：那個數是多少？ answer=7319.25 check=7319.25 explain=EXPLAINLEAKNUM "
          "bloom=apply level=1")
    r.say("/mentor_q_add unit=u1 kind=self stem=假題丙：正面 answer=BACKLEAKZETA bloom=apply level=1")
    r.say("/mentor_q_add unit=u1 kind=choice stem=假題丁：選一個 choices=紅|綠|藍 answer=B check=B explain=EXPLAINLEAKCHOICE "
          "bloom=apply level=1")
    items = r.store().load({}, key="items")["items"]
    assert [items[k]["status"] for k in ("q1", "q2", "q3", "q4")] == ["active"] * 4


SWEEP = (
    q("today"), q("outline"), q("outline", course="c1"), q("outline", course="不存在"), q("drafts"), q("drafts", course="c1"),
    q("stats"), q("stats", course="c9"), q("new", title="假的外洩測試課"), q("unit_add", course="c9", title="x"),
    q("unit_add", course="c9", title="x", concepts="y"), q("q_add", unit="u1", kind="bogus", stem="x"),
    q("q_edit", id="q999", stem="x"), q("q_edit", id="q1"),
)


def sweep(r):
    out = []
    for i in range(0, len(SWEEP), 4):                    # 一輪的工具步數有上限：分幾輪
        out += r.ai(*SWEEP[i:i + 4])
    return out


def leaks(texts):
    joined = "\n".join(texts)
    return [s for s in SECRETS if s in joined]


def walk(r):
    """走過每一個狀態，每個狀態都以 AI 身分掃一遍；回 AI 拿到的全部字。"""
    seen = []
    seen += sweep(r)                                     # 沒有場次
    seen += r.ai(q("quiz"))                              # AI 開一場：第一題（text）直接傳給本人
    assert "假題甲" in r.question()[0]
    seen += sweep(r)                                     # open
    out = r.say("/mentor_ans 不對的答案")                  # 本人答錯一次 → tried
    assert "再想一次" in out
    seen += sweep(r)                                     # tried
    out = r.say("/mentor_ans 還是不對")                    # 次數用完 → closed，本人看到正解
    assert "ANSWERLEAKZETA" in out and "EXPLAINLEAKTEXT" in out
    seen += sweep(r)                                     # 第一題 closed、第二題（num）open
    seen += r.ai(q("next"))                              # AI 跳過第二題 → 第三題（自評卡）
    assert "假題丙" in r.question()[0]
    r.press(r.button("f"))                               # 本人翻面 → flipped（本人看到背面）
    assert "BACKLEAKZETA" in r.api.sent[-1].text
    seen += sweep(r)                                     # flipped
    r.press(r.button("r1"))                              # 忘了 → closed，下一題（choice）
    seen += sweep(r)
    r.press(r.choice_button("紅"))                       # 選錯 → closed；選擇題只有一次
    seen += sweep(r)
    seen += r.ai(q("stop"))
    seen += sweep(r)                                     # 這一場結束之後
    seen += r.ai(q("q_rm", ids="q1"))                    # 危險：送確認卡給本人，AI 拿到的也不能有答案
    return seen


def test_nothing_leaks_to_the_ai_in_any_state(host_bot):
    r = rig(host_bot)
    setup(r)
    seen = walk(r)
    assert len(seen) > 100
    assert leaks(seen) == []
    # AI 確實拿到了東西（不是因為什麼都沒給才「沒漏」）：摘要那一行、帶按鈕訊息的摘要
    joined = "\n".join(seen)
    assert "〔給 AI 的摘要〕" in joined and "〔已直接傳給使用者一則帶按鈕的訊息〕" in joined and '"state":"tried"' in joined


def test_a_leaky_ai_view_is_caught(host_bot, monkeypatch):
    """故意把 ai_view 改成會漏的：同一個流程一定抓到（這組測試不會因為檢查壞掉而悄悄全過）。"""
    r = rig(host_bot)
    setup(r)
    attempt = sys.modules["synox_pack_course_teacher.engine.attempt"]
    honest = attempt.ai_view

    def leaky(att, item):
        view = honest(att, item)
        if att and item:
            from synox_pack_course_teacher.engine import grade
            view["answer"] = grade.canonical_answer(item)
            view["explain"] = item.get("explain")
        return view

    monkeypatch.setattr(attempt, "ai_view", leaky)
    seen = r.ai(q("quiz")) + r.ai(q("today"))
    assert "ANSWERLEAKZETA" in leaks(seen)


def test_ai_cannot_edit_a_question_into_a_readable_draft(host_bot):
    """審查 A1／A5：AI 不能用 q_edit 把練習中（或本人出的、進過題庫的）題改成草稿再從草稿區讀答案，也不能中途換答案；
    草稿區給 AI 看時，本人出的題不放答案；AI 照抄題目換著猜答案，「重複」的判斷也不會因為答案對不對而不一樣。"""
    r = rig(host_bot)
    setup(r)
    seen = r.ai(q("quiz"))                                           # q1 出給本人
    seen += r.ai(q("q_edit", id="q1", check="zzz"), q("q_edit", id="q1", answer="別的答案"),
                 q("q_edit", id="q2", check="zzz"), q("q_edit", id="q4", choices="紅|綠|藍|黃"))
    assert sum('"error":"not_yours"' in x for x in seen[1:]) == 4
    items = r.store().load({}, key="items")["items"]
    assert all(items[k]["status"] == "active" for k in ("q1", "q2", "q4")) and items["q1"]["rev"] == 1
    r.say("/mentor_stop")
    r.say("/mentor_q_edit q2 check=zzz")                             # 本人把 q2 改成草稿
    assert r.store().load({}, key="items")["items"]["q2"]["status"] == "draft"
    seen += r.ai(q("drafts"), q("drafts", course="c1"))
    assert "7319.25" in r.say("/mentor_drafts")                      # 本人看得到
    guesses = [r.ai(q("q_add", unit="u1", kind="choice", stem="假題丁：選一個", choices="紅|綠|藍", answer=a, check=a,
                      bloom="apply", level="1"))[0] for a in "ABC"]
    assert all('"blocked":["dup_item"]' in g for g in guesses)       # 不管猜哪一個都一樣：試不出答案
    seen += guesses
    assert leaks(seen) == []


def test_ai_can_still_fix_its_own_drafts(host_bot):
    r = rig(host_bot)
    setup(r)
    out = r.ai(q("q_add", unit="u1", kind="num", stem="AI 的假題：3 乘 4？", answer="12", check="13", bloom="apply",
                 level="1"), q("drafts"), q("q_edit", id="q5", check="12"))
    assert "答案：12" in out[1] and '"in_bank":true' in out[2]
    assert '"error":"not_yours"' in r.ai(q("q_edit", id="q5", stem="AI 的假題：3 乘 4 是多少？"))[0]   # 進過題庫：不能再改
