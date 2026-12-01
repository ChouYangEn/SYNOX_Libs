"""一場練習（引擎層）：排題、作答、本場最後重出答錯的題、排程與紀錄、統計、精熟、今天的計畫。"""
from datetime import timedelta

from .ct import T0, choice_item, engine, make_course, num_item

items = engine("items")
session = engine("session")
plan = engine("plan")
stats = engine("stats")
clock = engine("clock")
attempt = engine("attempt")
errors = engine("errors")


def bank(docs, n=3):
    c, us, ks = make_course(docs)
    ids = []
    for i in range(n):
        out = items.add(docs, num_item(us[0], stem=f"假題 {i}：{i} 加 1？", answer=str(i + 1), check=str(i + 1),
                                       concepts=ks[0]), "ai", T0 + i)
        ids.append(out["id"])
    return c, us, ks, ids


def answer_current(docs, t, right=True):
    s, att, item = session.current_item(docs)
    value = item["answer"]["value"]
    out = session.answer(docs, str(value if right else value + 100), t)
    if out["final"]:
        session.advance(docs, t)
    return out


def test_full_session_with_retry_at_the_end(docs):
    _c, _us, _ks, ids = bank(docs)
    started = session.start(docs, T0)
    assert started["session"]["queue"] == ids and session.current(docs)["cur"]["item"] == ids[0]
    answer_current(docs, T0 + 10)                                  # 對
    out = answer_current(docs, T0 + 20, right=False)               # 錯一次（normal：還有一次）
    assert out["state"] == "tried" and not out["final"]
    out = answer_current(docs, T0 + 30, right=False)               # 再錯 → 結束、排到最後
    assert out["final"] and not out["ok"]
    answer_current(docs, T0 + 40)
    s = session.current(docs)
    assert s["cur"]["item"] == ids[1] and s["cur"]["retry"]         # 重出
    answer_current(docs, T0 + 50)
    assert session.current(docs)["cur"] is None
    summary = session.summary_of(session.current(docs))
    assert summary == {"answered": 3, "correct": 2, "retried": 1, "total": 3}
    # 排程：對的 1 天後、錯的明天（again），重出不影響排程
    tomorrow = clock.day_start(clock.learning_day(T0) + timedelta(days=1))
    assert all(docs.cards[q]["due"] == tomorrow for q in ids)
    assert docs.cards[ids[1]]["state"] == "learning" and docs.cards[ids[1]]["reps"] == 1
    day = docs.log["daily"][clock.day_key(T0)]
    assert day["n"] == 3 and day["ok"] == 2 and day["new"] == 3
    assert [r["retry"] for r in docs.log["recent"]] == [False, False, False, True]


def test_stale_buttons_are_detected(docs):
    bank(docs)
    session.start(docs, T0)
    s = session.current(docs)
    sid, nonce = s["id"], s["cur"]["nonce"]
    assert session.check_button(docs, sid, nonce)
    answer_current(docs, T0 + 5)
    assert not session.check_button(docs, sid, nonce)
    assert session.check_button(docs, sid, session.current(docs)["cur"]["nonce"])


def test_skip_does_not_count(docs):
    _c, _us, _ks, ids = bank(docs)
    session.start(docs, T0)
    session.skip(docs, T0 + 1)
    assert session.current(docs)["cur"]["item"] == ids[1] and ids[0] not in docs.cards and docs.log["recent"] == []


def test_new_per_day_limit_and_tomorrow(docs):
    docs.settings["new_per_day"] = 2
    _c, _us, _ks, ids = bank(docs, 3)
    assert plan.summary(docs, T0)["new"] == 2
    session.start(docs, T0)
    assert session.current(docs)["queue"] == ids[:2]
    answer_current(docs, T0 + 1)
    answer_current(docs, T0 + 2)
    assert plan.summary(docs, T0 + 3)["new"] == 0                   # 今天的新題用完了
    tomorrow = clock.day_start(clock.learning_day(T0) + timedelta(days=1)) + 60
    s = plan.summary(docs, tomorrow)
    assert s["due"] == 2 and s["new"] == 1


def test_mode_review_only_and_explicit_new(docs):
    _c, _us, _ks, ids = bank(docs, 3)
    assert session.start(docs, T0, mode="review")["session"] is None
    docs.settings["new_per_day"] = 0
    started = session.start(docs, T0, mode="new", n=2)
    assert started["session"]["queue"] == ids[:2]                   # 本人指定了幾題：今天的新題額度用完也照給


def test_time_budget_trims_new_first(docs):
    docs.settings["minutes_per_day"] = 1                             # 1 分鐘、預設 40 秒一題 → 只排得下 1 題
    bank(docs, 3)
    s = plan.summary(docs, T0)
    assert s["new"] == 1 and s["minutes"] == 1


def test_interleave_breaks_long_runs():
    its = {f"q{i}": {"concepts": ["a"] if i < 4 else ["b"]} for i in range(6)}
    out = plan.interleave([f"q{i}" for i in range(6)], its)
    runs, prev, run = [], None, 0
    for q in out:
        key = its[q]["concepts"][0]
        run = run + 1 if key == prev else 1
        prev = key
        runs.append(run)
    assert max(runs) <= 2 and sorted(out) == sorted(its)


def test_mastery_needs_three_items_and_two_days(docs):
    _c, _us, ks, ids = bank(docs, 3)
    session.start(docs, T0)
    for _ in ids:
        answer_current(docs, T0 + 5)
    m = stats.mastery(docs)[ks[0]]
    assert m["rate"] == 1.0 and m["items"] == 3 and m["days"] == 1 and not m["mastered"]
    later = docs.cards[ids[0]]["due"] + 60
    session.start(docs, later)
    while session.current(docs) and session.current(docs)["cur"]:
        answer_current(docs, later + 5)
    assert stats.mastery(docs)[ks[0]]["mastered"]


def test_stats_by_unit(docs):
    c, us, _ks, ids = bank(docs, 2)
    session.start(docs, T0)
    answer_current(docs, T0 + 1)
    answer_current(docs, T0 + 2, right=False)
    answer_current(docs, T0 + 3, right=False)
    row = stats.by_unit(docs, c, T0 + 4)[0]
    assert row["answered"] == 2 and row["correct"] == 1 and row["rate"] == 0.5
    assert row["items"] == 2 and row["learned"] == 2 and row["due_tomorrow"] == 2 and row["due_after"] == 0


def test_self_card_flow(docs):
    _c, us, _ks = make_course(docs)
    q = items.add(docs, {"unit": us[0], "kind": "self", "stem": "假的正面", "answer": "假的背面", "bloom": "remember",
                         "level": "1"}, "human", T0)["id"]
    session.start(docs, T0)
    out = session.answer(docs, "想好了", T0 + 1)
    assert out["state"] == "flipped"
    rated = session.rate(docs, "easy", T0 + 2)
    assert rated["rating"] == 4 and docs.cards[q]["step"] == 1
    assert docs.log["recent"][-1]["grader"] == "self"
    assert stats.mastery(docs) == {}                                  # 自評卡不算精熟證據


def test_removed_item_mid_session_is_skipped(docs):
    _c, _us, _ks, ids = bank(docs, 3)
    session.start(docs, T0)
    items.remove(docs, ids[0])
    assert session.current(docs)["cur"] is None
    session.show(docs, T0)
    assert session.current(docs)["cur"]["item"] == ids[1]


def test_choice_session_uses_display_letters(docs):
    _c, us, _ks = make_course(docs)
    items.add(docs, choice_item(us[0]), "ai", T0)
    session.start(docs, T0)
    s, att, item = session.current_item(docs)
    shown = attempt.displayed_choices(att, item)
    out = session.answer(docs, "ABCD"[shown.index("7")], T0 + 3)
    assert out["ok"] and out["final"]


def test_removing_an_earlier_queued_item_does_not_skip_later_ones(docs):
    """審查 B8：從 queue 中間拿掉題會讓 pos 錯位；現在不動 queue，刪掉的題輪到時跳過。"""
    _c, _us, _ks, ids = bank(docs, 4)
    session.start(docs, T0)
    answer_current(docs, T0 + 1)                                   # ids[0] 答完，現在是 ids[1]
    items.remove(docs, ids[0])
    assert session.current(docs)["cur"]["item"] == ids[1]
    seen = []
    for i in range(3):
        seen.append(session.current(docs)["cur"]["item"])
        answer_current(docs, T0 + 10 + i)
    assert seen == ids[1:]


def test_drop_current_then_resume_shows_next(docs):
    _c, _us, _ks, ids = bank(docs, 3)
    session.start(docs, T0)
    items.remove(docs, ids[0])
    assert session.resume(docs, T0 + 1)["item"] == ids[1]


def test_duplicate_typed_answer_right_after_close_is_not_graded(docs):
    """審查 B6：上一題剛結束、又來一則一樣的字（重送）→ 不拿去評下一題；等幾秒或不同的字照常。"""
    _c, _us, _ks, ids = bank(docs, 2)
    session.start(docs, T0)
    out = session.answer(docs, "1", T0 + 5, typed=True)
    assert out["ok"] and out["final"]
    session.advance(docs, T0 + 5)
    try:
        session.answer(docs, "1", T0 + 6, typed=True)
        raise AssertionError("重送的答案被拿去評下一題了")
    except errors.Refused as e:
        assert e.code == "duplicate"
    assert session.current(docs)["cur"]["tries"] == []
    assert session.answer(docs, "2", T0 + 6, typed=True)["ok"]


def test_lock_added_mid_session(docs):
    """審查 A4：開始之後才鎖：作答拒、下一題跳過鎖住的。"""
    c, us, _ks = make_course(docs, cat="adult")
    for i in range(2):
        items.add(docs, num_item(us[0], stem=f"假題 {i}", answer=str(i), check=str(i)), "ai", T0)
    session.start(docs, T0)
    try:
        session.answer(docs, "0", T0 + 1, locks=["adult"])
        raise AssertionError("鎖住的題還能作答")
    except errors.Locked:
        pass
    assert session.resume(docs, T0 + 1, locks=["adult"]) is None   # 全部鎖住：這一場沒有題了


def test_ai_edit_rules_and_in_play(docs):
    _c, us, _ks = make_course(docs)
    human = items.add(docs, num_item(us[0], stem="本人的假題"), "human", T0)["id"]
    ai_draft = items.add(docs, num_item(us[0], stem="AI 的假題", check="9"), "ai", T0)["id"]
    ai_live = items.add(docs, num_item(us[0], stem="AI 的另一題"), "ai", T0)["id"]
    assert items.ai_may_edit(docs, ai_draft, docs.items[ai_draft])
    assert not items.ai_may_edit(docs, human, docs.items[human])
    assert not items.ai_may_edit(docs, ai_live, docs.items[ai_live])     # 進過題庫
    session.start(docs, T0)
    assert {human, ai_live} <= session.in_play(docs)


def test_concept_add_respects_the_lock(docs):
    _c, us, _ks = make_course(docs, cat="adult")
    try:
        engine("courses").add_concept(docs, {"unit": us[0], "name": "新概念"}, locks=["adult"])
        raise AssertionError("鎖住的單元還能加概念")
    except errors.Locked:
        pass
