"""A0.1：情境 1～3（PLAN 第 3.1 節）用真的 SYNOX 從頭走一遍：建課 → 加單元 → 假 AI 出題（固定輸入）→ 全過的直接進題庫、
沒過的留草稿 → 本人作保 → 開場 → 全部作答（按鈕與 /…_ans）→ 統計數字對。
也測：A0.13（AI 出的題標 origin: ai）、A0.11／A0.12 的指令那一半（嚴格度分層、類別鎖、AI 改不了設定）、面板。"""
import json

from isdtelekit.testing import OWNER_ID

from .hbot import NAME, q, rig


def setup_course(r):
    assert "還沒有課" in r.say("/mentor")
    assert "c1" in r.say("/mentor_new 假的力學入門 minutes=20")
    assert "u1" in r.say("/mentor_unit_add c1 運動學 objectives=看懂 v-t 圖;用等加速度公式")
    assert "k1" in r.say("/mentor_concept_add u1 等加速度")


AI_ITEMS = [
    q("q_add", unit="u1", concepts="k1", kind="num", stem="假題：靜止起步、加速度 2 m/s²、5 秒後的位移？", answer="25 m",
      check="25", explain="假的詳解：x = ½at²", bloom="apply", level="2"),
    q("q_add", unit="u1", kind="choice", stem="假題：哪一個是質數？", choices="4|6|7|9", answer="C", check="C",
      bloom="remember", level="1"),
    q("q_add", unit="u1", kind="tf", stem="假題：等速度運動的加速度是零。", answer="對", check="對", bloom="understand", level="1"),
    q("q_add", unit="u1", kind="text", stem="假題：植物用光把二氧化碳和水變成養分的作用叫什麼？", answer="光合作用",
      accept="photosynthesis", check="光合作用", bloom="remember", level="1"),
    q("q_add", unit="u1", kind="multi", stem="假題：哪些是偶數？", choices="2|3|4|5", answer="A,C", check="A,C",
      bloom="remember", level="1"),
    q("q_add", unit="u1", kind="num", stem="假題：3 乘 4？", answer="12", check="13", bloom="apply", level="1"),  # 雙解不一致
]


def test_scenarios_1_to_3_end_to_end(host_bot):
    r = rig(host_bot)
    setup_course(r)
    results = r.ai(*AI_ITEMS[:3], user_text="幫第一單元出題")          # 一輪的工具步數有上限：分兩輪
    results += r.ai(*AI_ITEMS[3:], user_text="再出三題")
    assert len(results) == 6
    assert sum("通過檢查，進了題庫" in x for x in results) == 5 and "沒通過檢查" in results[5]
    assert '"in_bank":true' in results[0] and '"blocked":["check_mismatch"]' in results[5]
    items = r.store().load({}, key="items")["items"]
    assert {it["origin"] for it in items.values()} == {"ai"} and items["q6"]["status"] == "draft"
    # 草稿區：AI 看得到草稿（備課），本人作保之後進題庫
    assert "q6" in r.say("/mentor_drafts")
    assert "本人作保" in r.say("/mentor_approve q6")
    assert r.store().load({}, key="items")["items"]["q6"]["status"] == "active"
    # 今天：6 題新的
    assert "新的 6 題" in r.say("/mentor")
    # 開場、全部作答
    out = r.press("mt:go")
    assert "第 1／6 題" in out
    answered = 0
    while True:
        text, _data = r.question()
        if "第 " not in text and "再試一次" not in text:
            break
        if "位移" in text:
            out = r.say("/mentor_ans 25m")
        elif "質數" in text:
            out = r.press(r.choice_button("7"))
        elif "加速度是零" in text:
            out = r.press(r.button("t1"))
        elif "光" in text:
            out = r.say("/mentor_ans 光和作用")           # 錯一次（normal：還能再答一次）
            assert "不對，再想一次" in out and "光合作用" not in out
            out = r.say("/mentor_ans Photosynthesis")
        elif "偶數" in text and "再試一次" in text:
            out = r.say("/mentor_ans " + r.letters("2", "4"))   # 本場最後重出：這次答對（選項是打亂的，照畫面上的字母）
            assert "✅ 對了" in out
        elif "偶數" in text:
            out = r.say("/mentor_ans " + r.letters("2"))   # 只對一半 → 錯（複選只有一次）
            assert "正解" in out and "最後再出一次" in out
        elif "3 乘 4" in text:
            out = r.say("/mentor_ans 12")
        else:
            raise AssertionError(text)
        answered += 1
        if "這一場結束" in out:
            break
        assert answered < 12
    assert "第一次就答對 5 題" in out and "重做了 1 題" in out
    stats = r.say("/mentor_stats")
    assert "答了 6 題、正確率 83%" in stats and "學過 6／6 題" in stats
    assert "明天到期 6" in stats


def test_strictness_layers_and_ai_cannot_change_them(host_bot):
    r = rig(host_bot)
    setup_course(r)
    r.say("/mentor_q_add unit=u1 kind=num stem=假題：1 加 1？ answer=2 check=2 bloom=apply level=1")
    assert "嚴格度（工具預設）：一般" in r.say("/mentor_settings")
    r.say("/mentor_settings strictness=strict")
    r.say("/mentor_settings course=c1 strictness=gentle")
    assert "跟上一層" not in r.say("/mentor_settings unit=u1 strictness=normal")
    r.press("mt:go")
    assert "不對，再想一次" in r.say("/mentor_ans 3")                    # 單元 normal 蓋過課 gentle、工具 strict
    assert "正解" in r.say("/mentor_ans 3")                              # normal：兩次就結束
    r.say("/mentor_settings unit=u1 strictness=inherit")                 # 拿掉 → 課的 gentle
    courses = r.store().load({}, key="courses")
    assert courses["units"]["u1"]["strict"] is None and courses["courses"]["c1"]["strict"] == "gentle"
    # AI 叫 settings：SYNOX 擋（callers），工具清單也沒有
    r.ai(q("courses"))
    names = r.tool_names()
    assert "mentor__courses" in names and "mentor__quiz" in names
    assert not names & {"mentor__settings", "mentor__ans", "mentor__rate", "mentor__approve", "mentor__course_rm"}


def test_category_lock_from_owner_prefs(host_bot):
    from synox import runtime
    r = rig(host_bot)
    setup_course(r)
    r.say("/mentor_new 假的另一門課 cat=adult")
    r.say("/mentor_unit_add c2 假單元")
    r.say("/mentor_q_add unit=u2 kind=tf stem=假題 answer=對 check=對 bloom=remember level=1")
    runtime.of(r.bot.app).soul.set_habit('- 自學家教鎖住成人內容〔courseteacher.lock=["adult"]〕')
    out = r.say("/mentor_q_add unit=u2 kind=tf stem=另一題假題 answer=錯 check=錯")
    assert "🔒" in out and "鎖住" in out
    assert "鎖住" in r.say("/mentor_new 假的第三門課 cat=adult")
    assert "鎖住" in r.say("/mentor_quiz course=c2")
    assert "🔒" in r.say("/mentor_courses")
    assert "沒有要做的題" in r.say("/mentor_quiz")                       # 只有鎖住的課有題：不出
    results = r.ai(q("q_add", unit="u2", kind="tf", stem="AI 想出的假題", answer="對", check="對"))
    assert '"error":"locked"' in results[0] and "不要教" in results[0]
    results = r.ai(q("outline", course="c2"))
    assert "不要替它出題" in results[0]
    panel = r.bot.app.extras["synox_packs"]
    route = next(p for p in panel if p.name == NAME).web_routes["today"](r.bot.app.users.get_or_create(OWNER_ID))
    assert [c["locked"] for c in route["courses"]] == [False, True]


def test_no_lock_by_default(host_bot):
    r = rig(host_bot)
    setup_course(r)
    assert "c2" in r.say("/mentor_new 假的另一門課 cat=adult")


def test_panel_has_numbers_and_titles_but_no_questions(host_bot):
    r = rig(host_bot)
    setup_course(r)
    r.say("/mentor_q_add unit=u1 kind=text stem=假題_PANEL_STEM answer=PANELANSWER check=PANELANSWER bloom=remember level=1")
    pack = next(p for p in r.bot.app.extras["synox_packs"] if p.name == NAME)
    route = pack.web_routes["today"](r.bot.app.users.get_or_create(OWNER_ID))
    text = json.dumps(route, ensure_ascii=False)
    assert route["new"] == 1 and route["courses"][0]["title"] == "假的力學入門"
    assert "PANEL" not in text


def test_self_card_buttons(host_bot):
    r = rig(host_bot)
    setup_course(r)
    r.say("/mentor_q_add unit=u1 kind=self stem=假的正面 answer=假的背面 bloom=remember level=1")
    r.press("mt:go")
    out = r.press(r.button("f"))
    assert "假的背面" in out
    out = r.press(r.button("r3"))
    assert "記下了" in out and "這一場結束" in out


def test_stale_and_skip_buttons(host_bot):
    r = rig(host_bot)
    setup_course(r)
    for i in range(2):
        r.say(f"/mentor_q_add unit=u1 kind=tf stem=假題{i} answer=對 check=對 bloom=remember level=1")
    r.press("mt:go")
    first = r.button("t1")
    r.press(r.button("s"))                                              # 跳過第一題
    r.press(first)                                                      # 舊訊息上的按鈕
    assert "這張卡已經過了" in (r.bot.answers()[-1] or "")
    out = r.press(r.button("x"))
    assert "這一場結束" in out


def test_course_rm_and_q_rm(host_bot):
    r = rig(host_bot)
    setup_course(r)
    r.say("/mentor_q_add unit=u1 kind=tf stem=假題 answer=對 check=對 bloom=remember level=1")
    assert "刪了 1 題" in r.say("/mentor_q_rm q1")
    assert "刪了「假的力學入門」" in r.say("/mentor_course_rm c1")
    assert "還沒有課" in r.say("/mentor")


def test_lock_added_mid_session_stops_answers_and_buttons(host_bot):
    """審查 A4：這一場開始之後才鎖的課，按鈕、/…_ans 都不再作答，〔繼續〕跳過它。"""
    from synox import runtime
    r = rig(host_bot)
    setup_course(r)
    r.say("/mentor_new 假的另一門課 cat=adult")
    r.say("/mentor_unit_add c2 假單元")
    for i in range(2):
        r.say(f"/mentor_q_add unit=u2 kind=tf stem=假題{i} answer=對 check=對 bloom=remember level=1")
    r.press("mt:go")
    button = r.button("t1")
    runtime.of(r.bot.app).soul.set_habit('- 自學家教鎖住成人內容〔courseteacher.lock=["adult"]〕')
    r.press(button)
    assert "鎖住" in (r.bot.answers()[-1] or "")
    assert "鎖住" in r.say("/mentor_ans 對")
    out = r.press("mt:go")
    assert "這一場結束" in out and "假題1" not in out
    assert not r.store().load({}, key="cards").get("cards")             # 鎖住之後沒有任何一題被評分、排程


def test_deleting_the_current_question_moves_on(host_bot):
    """審查 B8：刪掉正在作答的題 → 直接送下一題（不是卡在「繼續」卻沒有題）。"""
    r = rig(host_bot)
    setup_course(r)
    for i in range(3):
        r.say(f"/mentor_q_add unit=u1 kind=tf stem=假題{i} answer=對 check=對 bloom=remember level=1")
    r.press("mt:go")
    assert "假題0" in r.question()[0]
    out = r.say("/mentor_q_rm q1")
    assert "刪了 1 題" in out and "假題1" in r.question()[0]
    r.press(r.button("t1"))
    assert "假題2" in r.question()[0]


def test_course_rm_says_what_happens_to_the_log(host_bot):
    r = rig(host_bot)
    setup_course(r)
    r.say("/mentor_q_add unit=u1 kind=tf stem=假題 answer=對 check=對 bloom=remember level=1")
    r.press("mt:go")
    r.press(r.button("t1"))
    out = r.say("/mentor_course_rm c1 with_log=yes")
    assert "1 筆作答紀錄" in out and "總數不變" in out
