# -*- coding: utf-8 -*-
"""要上班嗎（packs/workday）之二：月班表的文字、照片草稿 → 預覽 → 只有本人能存、誰能叫、AI 只看到被問的、刪除、落地。
真的 SYNOX（host_bot：假 AI 照劇本叫工具；synox_bot：伺服器版）。人與班表都是假的，不連網。"""

import json
import os

import pytest

from isdtelekit.core.registry import AI, TYPED
from isdtelekit.testing import OWNER_ID
from isdtelekit.users.roles import BasicRoles as R

from synox import policy
from synox.guard.testing import as_origin
from synox.packs.manifest import read

from workday_rig import FOLDER, Desk, FakeGov, pure, q

A, B = 77, 78
HUMAN_ONLY = {"roster", "roster_ok", "forget"}
DEC = "1:早 2:早 3-4:休 5:夜 6:夜 7:? 8:休 9-10:早 11-12:休 13-14:夜 15-16:休 17-18:早 19:早 20:休 21-22:夜 23-24:休 25-26:早 27-28:休 29-30:夜 31:休"


@pytest.fixture
def web():
    return FakeGov()


@pytest.fixture
def desk(synox_bot, web):
    return Desk(synox_bot("workday"), web)


@pytest.fixture
def aidesk(host_bot, web):
    d = Desk(host_bot([], raw={"packs": {"enabled": ["workday"]}}), web)
    d.say("/workday_person 伴侶 月班表")
    return d


@pytest.fixture(scope="module")
def m():
    return pure()


# ── 班表的文字 ──────────────────────────────────────────────────────

@pytest.mark.parametrize("ym,n", [((2026, 2), 28), ((2028, 2), 29), ((2026, 11), 30), ((2026, 12), 31)])
def test_in_order_needs_exactly_one_cell_per_day(m, ym, n):
    assert m.parse_days(" ".join(["早"] * n), *ym) == ["早"] * n
    assert m.parse_days("、".join(["早", "休"] * (n // 2) + ["早"] * (n % 2)) + "\n", *ym)[:3] == ["早", "休", "早"]
    for k in (n - 1, n + 1):
        with pytest.raises(m.Oops, match=f"{ym[1]} 月有 {n} 天，.*{k} 格"):
            m.parse_days(" ".join(["早"] * k), *ym)


def test_dated_form(m):
    cells = m.parse_days("1:早 2：早，3=N；4-6:休 12/8:夜 12/9-12/10:OFF 11 : 空 12:？", 2026, 12)
    assert cells[:12] == ["早", "早", "N", "休", "休", "休", "", "夜", "OFF", "OFF", "空", "?"] and set(cells[12:]) == {""}


@pytest.mark.parametrize("text,why", [
    ("", "沒有給"), ("早 2:早", "不能混用"), ("1:早 早", "不能混用"), ("32:早", "沒有 32 號"), ("0:早", "沒有 0 號"), ("11/5:早", "月份"),
    ("1:早 1:休", "寫了兩次"), ("1-3:早 2:休", "寫了兩次"), ("5-3:早", "倒過來"), ("1:七個字的代號呀", "6 個字"), ("x:早", "看不懂")])
def test_bad_text_is_refused_with_a_reason(m, text, why):
    with pytest.raises(m.Oops, match=why):
        m.parse_days(text, 2026, 12)


def test_legend(m):
    out = m.parse_legend("A=07:00-15:00 早班; N＝22:00-06:00 大夜；例=休\n空 = 休 空白;W=上班")
    assert out["A"] == {"name": "早班", "work": True, "start": "07:00", "minutes": 480, "eve": False}
    assert out["N"]["name"] == "大夜" and out["例"]["work"] is False and out["空"]["name"] == "空白" and out["W"]["work"]
    for bad in ("A", "A=", "A=亂寫", "七個字的代號呀=休", "A=25:00-26:00"):
        with pytest.raises(m.Oops):
            m.parse_legend(bad)


# ── 本人直接存（A16、A17）────────────────────────────────────────────

def test_a16_human_saves_both_forms(desk, web):
    desk.say("/workday_person 伴侶")
    text = desk.say("/workday_roster 伴侶 2026-12 1:早 2:早 3-4:休 5:X legend=X=07:00-15:00 早班")
    assert "存好了：伴侶 · 2026 年 12 月（31 格，打字的）" in text and "沒給 26" in text
    assert "要上班（早班 07:00–15:00）" in desk.say("/workday 伴侶 12/5")
    text = desk.say("/workday_roster 伴侶 2026-12 " + " ".join(["早"] * 31))
    assert "會蓋掉現有的 12 月班表（有 29 天不同）" in text and desk.person("伴侶")["rosters"]["2026-12"]["cells"] == ["早"] * 31
    before = desk.main()
    assert "12 月有 31 天，只給了 30 格" in desk.say("/workday_roster 伴侶 2026-12 " + " ".join(["休"] * 30))
    for bad, why in (("2026/13 1:早", "YYYY-MM"), ("2029-12 1:早", "13 個月"), ("2024-12 1:早", "13 個月"), ("2026-12 清掉呀呀呀呀", "31 天")):
        assert why in desk.say("/workday_roster 伴侶 " + bad), bad
    assert desk.main() == before
    assert "刪掉了" in desk.say("/workday_roster 伴侶 2026-12 清掉") and desk.person("伴侶")["rosters"] == {}
    assert web.calls == []


def test_a17_layers(desk):
    desk.say("/workday_person 伴侶")
    desk.say("/workday_pattern 伴侶 夜 2026-12-01")
    desk.say("/workday_roster 伴侶 2026-12 2:休 4:?")
    desk.say("/workday_swap 伴侶 2026-12-02 早")
    text = desk.say("/workday 伴侶")
    assert "伴侶：要上班（早）" in text and "單日調整（加班）" in text
    desk.say("/workday_swap 伴侶 2026-12-02 還原")
    assert "不用上班（休）\n照月班表" in desk.say("/workday 伴侶")                                  # 月班表蓋過循環
    assert "要上班（夜）\n輪班循環" in desk.say("/workday 伴侶 12/3")  # 空格往下看
    text = desk.say("/workday 伴侶 12/4")                                                     # ? 不往下看
    assert "不確定" in text and "沒寫清楚" in text and "要上班" not in text
    assert "這個月有" not in desk.say("/workday_roster 伴侶 2026-12 2:休")
    desk.say("/workday_swap 伴侶 2026-12-02 早")
    assert "有 1 筆單日調整會留著" in desk.say("/workday_roster 伴侶 2026-12 2:夜") and "（早）" in desk.say("/workday 伴侶")


# ── 照片草稿：AI 交 → 本人看 → 本人存（A19、A21、A22、A23）──────────────────────

def draft(desk, **kw):
    args = dict({"who": "伴侶", "month": "2026-12", "days": DEC, "unsure": "19", "legend": "夜=22:00-06:00 大夜"}, **kw)
    return desk.ai(q("roster_draft", **{k: v for k, v in args.items() if v}))[0]


def test_a19_a23_ai_draft_is_only_a_draft(aidesk):
    d = aidesk
    d.say("/workday_roster 伴侶 2026-12 1:休 2:早")
    d.say("/workday_swap 伴侶 12/24 早")
    before, n = d.person("伴侶"), len(d.api.sent)
    got = draft(d, days=DEC.replace("8:休", "8:Z"))
    assert d.person("伴侶") == before and len(d.main()["drafts"]) == 1                       # 班表、班別都沒變
    assert "要上班（早）" in d.say("/workday 伴侶 2026-12-02")                           # 回答還是舊的
    assert "還沒存進班表" in got and "你不能替他存" in got and "看不清楚 19" in got and "對象：伴侶；月份：2026-12；31 格" in got
    card = next(x for x in d.api.sent[n:] if x.reply_markup)
    assert card.chat_id == OWNER_ID and card.text.startswith("📋 班表草稿 d1 · 伴侶 · 2026 年 12 月")
    for want in ("還沒存", "看不清楚：7、19", "不認得的代號：Z", "會蓋掉現有的 12 月班表", "有 1 筆單日調整會留著", "圖例", "夜＝大夜 22:00–隔天 06:00",
                 " 7?", "19?", "看不清楚 2"):
        assert want in card.text, want
    labels = [b["text"] for row in card.reply_markup["inline_keyboard"] for b in row]
    assert labels == ["✅ 存起來", "🗑 不要"]


def test_a21_only_the_owner_pressing_save_saves(aidesk):
    d = aidesk
    d.say("/workday_shift 伴侶 夜 23:00-07:00 我定的")
    draft(d, legend="夜=22:00-06:00 大夜; N=休")
    ok = d.button("ok")
    card = next(x.message_id for x in reversed(d.api.sent) if x.reply_markup)
    assert "存好了：伴侶 · 2026 年 12 月的班表（31 格）" in d.press(ok)
    p = d.person("伴侶")
    assert p["rosters"]["2026-12"]["src"] == "photo" and p["rosters"]["2026-12"]["cells"][18] == "?"
    assert p["shifts"]["夜"]["name"] == "我定的" and p["shifts"]["N"]["work"] is False                # 併進去，不蓋掉本人定義的
    assert d.main()["drafts"] == [] and (OWNER_ID, card) in d.api.removed
    assert "照月班表（從照片讀的）" in d.say("/workday 伴侶 2026-12-01")
    d.say("/workday_roster 伴侶 2026-12 清掉")
    d.press(ok, message_id=card)                                                             # 已經存過的舊按鈕
    assert "不在了" in d.api.answers[-1]
    assert d.person("伴侶")["rosters"] == {}


def test_a21_drop_wrong_nonce_and_expired(aidesk):
    d = aidesk
    draft(d)
    ok = d.button("ok")
    _wd, did, nonce, _act = ok.split(":")
    for bad in (f"wd:{did}:000000:ok", f"wd:d99:{nonce}:ok", f"wd:{did}:{nonce}:who:p99", f"wd:{did}:{nonce}:x", "wd:x", "wd:::"):
        d.press(bad, message_id=1)
        assert d.person("伴侶")["rosters"] == {} and len(d.main()["drafts"]) == 1, bad
    assert "丟掉了" in d.press(d.button("drop")) and d.main()["drafts"] == []
    d.press(ok, message_id=1)
    draft(d)
    ok = d.button("ok")
    d.later(hours=49)
    d.press(ok)
    assert d.person("伴侶")["rosters"] == {} and d.main()["drafts"] == []
    assert "找不到草稿" in d.say("/workday_roster_ok d2")


def test_at_most_three_drafts(aidesk):
    d = aidesk
    draft(d)
    first = d.button("ok")
    for _ in range(3):
        draft(d)
    assert [x["id"] for x in d.main()["drafts"]] == ["d2", "d3", "d4"]
    d.press(first)
    assert d.person("伴侶")["rosters"] == {}
    assert "丟掉" in d.ai(q("roster_drop", id="d2"))[0] and "存好了" in d.say("/workday_roster_ok d3")


@pytest.mark.parametrize("who", ["", "不認識的人"])
def test_a22_choose_the_person_first(aidesk, who):
    d = aidesk
    got = draft(d, who=who)
    assert "還沒指定" in got
    acts = [b.split(":", 3)[3] for b in d.buttons()]
    assert "ok" not in acts and "who:me" in acts and "drop" in acts
    _wd, did, nonce, _a = d.buttons()[0].split(":", 3)
    d.press(f"wd:{did}:{nonce}:ok", message_id=1)                                              # 還沒選就硬按
    assert d.main()["drafts"] and not d.person("我")["rosters"]
    card = next(x for x in reversed(d.api.sent) if x.reply_markup)
    d.press(next(b for b in d.buttons() if b.endswith("who:" + d.person("伴侶")["id"])))
    assert "· 伴侶 ·" in card.current and [b.split(":")[3] for b in d.buttons()] == ["ok", "drop"]     # 同一則換成完整預覽
    assert d.person("伴侶")["rosters"] == {}
    d.press(d.button("ok"))
    assert "2026-12" in d.person("伴侶")["rosters"]


def test_bad_drafts_tell_the_ai_why(aidesk):
    for kw, why in ((dict(days="早 早"), "只給了 2 格"), (dict(month="十二月"), "YYYY-MM"), (dict(unsure="32"), "1～31"),
                    (dict(legend="A"), "圖例")):
        assert why in draft(aidesk, **kw)
    assert aidesk.main()["drafts"] == []


# ── 預覽要跟存進去的一樣（兩裁決者審查補的）──────────────────────────────

def card_of(d):
    return next(x for x in reversed(d.api.sent) if x.reply_markup)


def test_meaning_changed_between_preview_and_save_is_shown_again(aidesk):
    d = aidesk
    draft(d, days="1-31:A", unsure="", legend="A=休")
    old = d.button("ok")
    d.ai(q("shift", who="伴侶", code="A", time="上班"))
    d.press(old)
    assert "還沒存" in d.api.answers[-1] and d.person("伴侶")["rosters"] == {}
    card = card_of(d)
    assert "還沒存" in card.current and "A＝A（上班）" in card.current and "照已經定義的算" in card.current
    d.press(old, message_id=1)                                                   # 舊按鈕的 nonce 已經失效
    assert d.person("伴侶")["rosters"] == {}
    d.press(d.button("ok"))
    assert "2026-12" in d.person("伴侶")["rosters"] and "伴侶：要上班" in d.say("/workday 伴侶")


def test_typed_ok_also_previews_again_when_person_or_meaning_changed(aidesk):
    d = aidesk
    d.say("/workday_roster 我 2026-12 1:早")
    draft(d, days="1-31:A", unsure="", legend="A=休")
    text = d.say("/workday_roster_ok d1 我")                                         # 換了人：先看會蓋掉什麼
    assert "還沒存" in text and "會蓋掉現有的 12 月班表" in text and d.person("我")["rosters"]["2026-12"]["cells"][1] == ""
    d.say("/workday_roster 我 2026-12 1:晚")                                         # 天數一樣、內容不一樣也算改過
    assert "還沒存" in d.say("/workday_roster_ok d1")
    assert "存好了：我" in d.say("/workday_roster_ok d1")


def test_preview_always_says_work_or_off_and_refuses_contradictions(aidesk, m):
    d = aidesk
    draft(d, days="1-31:例", unsure="", legend="例=上班 早班")
    text = card_of(d).text
    assert "例＝早班（上班）" in text and "圖例把內建的「例」從休改成早班（上班）" in text
    draft(d, days="1-10:早 11-31:公休", unsure="", legend="")
    assert "早＝早（上班）；公休＝休" in card_of(d).text
    for bad in ("例=上班 休假", "例=07:00-15:00 補休", "例=上班 OFF", "A=休 早班", "A=休 上班", "A=休 夜"):
        with pytest.raises(m.Oops, match="矛盾"):
            m.parse_legend(bad)
    assert m.parse_legend("A=ON；B=休　空白")["A"]["work"]


def test_legend_conflicts_and_folded_codes(aidesk, m):
    d = aidesk
    for bad in ("A=休; A=上班", "n=休; N=上班", "Ａ=休; a=休"):
        with pytest.raises(m.Oops, match="兩次"):
            m.parse_legend(bad)
    d.say("/workday_shift 伴侶 N 22:00-06:00 大夜")
    d.say("/workday_pattern 伴侶 N 甲")
    got = draft(d, days="1-31:n", unsure="", legend="n=休; 甲=休")
    text = card_of(d).text
    assert "圖例寫「n＝休」，但 伴侶 的「N」已經定義成「大夜 22:00–隔天 06:00（上班）」" in text and "n＝大夜" in text
    assert "圖例的「甲」也用在：輪班循環" in text and "圖例跟現有的定義有出入" in got
    d.press(d.button("ok"))
    assert set(d.person("伴侶")["shifts"]) == {"N", "甲"}
    text = d.say("/workday_shift 伴侶 n 休")
    assert "N　大夜 22:00–隔天 06:00（上班） → 休" in text and "輪班循環" in text and "2026-12 月班表" in text
    assert set(d.person("伴侶")["shifts"]) == {"N", "甲"}


def test_legend_that_does_not_fit_is_in_the_preview(aidesk):
    d = aidesk
    for i in range(24):
        d.say(f"/workday_shift 伴侶 c{i} 休")
    draft(d, days="1-31:ZZ", unsure="", legend="ZZ=上班")
    assert "圖例的 ZZ 放不下" in card_of(d).text and "ZZ＝不認得" in card_of(d).text


def test_numeric_codes_are_readable_in_the_grid(m):
    assert "11:2" in str(m.grid(2026, 12, ["2"] * 31)) and " 1早" in str(m.grid(2026, 12, ["早"] * 31))


def test_ai_cannot_enter_a_whole_month_as_a_cycle(aidesk):
    d = aidesk
    month = " ".join((["早", "早", "休"] * 11)[:31])
    assert "roster_draft" in d.ai(q("pattern", who="伴侶", cycle=month, start="2026-12-01"))[0]
    assert d.person("伴侶")["pattern"] is None
    d.ai(q("pattern", who="伴侶", cycle=" ".join(["早"] * 14 + ["休"] * 14), start="2026-12-01"))       # 28 天一輪：正常的循環
    assert len(d.person("伴侶")["pattern"]["cycle"]) == 28
    d.say(f"/workday_pattern 伴侶 {month} 2026-12-01")                                    # 本人自己打的不擋
    assert len(d.person("伴侶")["pattern"]["cycle"]) == 31


def test_who_button_for_a_deleted_person_keeps_the_draft_usable(aidesk):
    d = aidesk
    d.say("/workday_person 家人B")
    draft(d, who="")
    gone = next(b for b in d.buttons() if b.endswith("who:" + d.person("家人B")["id"]))
    assert "沒指定是誰的草稿：d1" in d.say("/workday_person_rm 家人B")
    d.press(gone)
    assert "選別人" in d.api.answers[-1] and len(d.main()["drafts"]) == 1
    assert gone not in d.buttons() and any(b.endswith("who:me") for b in d.buttons())


# ── 誰能叫（A20）─────────────────────────────────────────────────────

def test_a20_callers(aidesk):
    callers = read(FOLDER, strict=True).raw["callers"]
    assert callers == {"roster": ["human", "remote"], "roster_ok": ["human", "remote"], "forget": ["human"]}
    d = aidesk
    app, owner = d.bot.app, d.bot.app.users.get_or_create(OWNER_ID)
    for node in (n for n in app.registry.node("workday").walk() if not n.is_group):
        assert policy.decide(app, owner, node, via=AI).allowed == (node.name not in HUMAN_ONLY), node.name
        with as_origin("telegram", OWNER_ID):
            assert policy.decide(app, owner, node, via=TYPED, chat_id=OWNER_ID).allowed, node.name
    draft(d)
    before = d.main()
    d.ai(q("roster", who="伴侶", month="2026-12", days="1:早"), q("roster_ok", id="d1"), q("forget"))
    assert d.main() == before and d.gov() is not None
    names = d.tool_names()
    assert not names & {f"workday__{n}" for n in HUMAN_ONLY} and "workday__roster_draft" in names


def test_tool_itself_refuses_ai_for_human_only_commands(desk):
    class ViaAI:
        via_ai = True

        def __init__(self):
            self.sent = []

        def send_message(self, chat_id, text, reply_markup=None, **kw):
            self.sent.append(text)

    owner = desk.bot.app.users.get_or_create(OWNER_ID)
    for name, args in (("roster", ["我", "2026-12", "1:早"]), ("roster_ok", ["d1"]), ("forget", [])):
        api = ViaAI()
        desk.bot.app.registry.node("workday." + name).fn(api, OWNER_ID, owner, args)
        assert "本人" in api.sent[-1]
    assert desk.main() == {}


def test_person_rm_from_ai_shows_a_card_first(aidesk):
    aidesk.ai(q("person_rm", name="伴侶"))
    assert aidesk.person("伴侶") and aidesk.buttons()


# ── AI 的改動直接生效，回覆排給人看（8.4、擁有者決定 2）─────────────────────────

def test_ai_edits_apply_and_show_the_next_14_days(aidesk):
    d = aidesk
    out = d.ai(q("person", name="家人A", base="循環"), q("pattern", who="家人A", cycle="做二休二", start="12/1"),
               q("weekly", who="伴侶", week="早 早 早 早 早 休 休"), q("shift", who="家人A", code="夜", time="22:00-06:00", name="大夜"),
               q("swap", who="家人A", date="12/24", to="休"))
    assert len(out) == 5
    for text in out:
        days = [w for w in text.split() if w[:3] in ("12/",) and len(w) == 5]
        assert "接下來 14 天" in text and [x for x in days if x >= "12/02"][-14:] == [f"12/{i:02d}" for i in range(2, 16)], text
    assert "做二休二" not in d.person("家人A")["pattern"]["cycle"] and d.person("家人A")["pattern"]["anchor"] == "2026-12-01"
    assert "→" in out[2] and "→" in out[4]


# ── AI 只看到被問的（A25）──────────────────────────────────────────────

def test_a25_ai_sees_only_the_person_it_asked_about(aidesk):
    d = aidesk
    d.say("/workday_person 家人甲 月班表")
    d.say("/workday_person 家人甲 alias=密名")
    d.say("/workday_roster 伴侶 2026-12 1-31:甲班 legend=甲班=休")
    d.say("/workday_roster 家人甲 2026-12 1-31:乙班 legend=乙班=08:00-16:00 秘班")
    d.say("/workday_swap 家人甲 12/24 丙班")
    out = d.ai(q("day", who="伴侶", date="明天"), q("week", who="伴侶"), q("month", who="伴侶", month="2026-12"), q("people", name="伴侶"))
    assert len(out) == 4 and "甲班" in out[0]
    for text in out:
        assert not [w for w in ("家人甲", "密名", "乙班", "秘班", "丙班") if w in text], text
    listing, one = d.ai(q("people"), q("people", name="家人甲"))
    assert "家人甲" in listing and not [w for w in ("密名", "甲班", "乙班", "丙班") if w in listing]
    assert "2026-12" in one and "單日調整：1 筆" in one and "丙班" not in one and "2026-12-24" not in one


def test_errors_do_not_list_everyone_to_the_ai(aidesk):
    d = aidesk
    d.say("/workday_person 家人甲 月班表")
    d.say("/workday_person 家人甲 alias=密名")
    out = d.ai(q("day", who="不認識"), q("month", who="不認識"), q("swap", who="不認識", date="明天", to="休"),
               q("person", name="伴侶", alias="密名"), q("person", name="伴侶", rename="密名"))
    assert len(out) == 5 and all("❌" in x and "家人甲" not in x for x in out), out
    assert "家人甲" in d.say("/workday 不認識") and "已經是 家人甲" in d.say("/workday_person 伴侶 alias=密名")


# ── 刪除、落地、伺服器版（A26、A27）───────────────────────────────────────

def test_a26_person_rm_and_forget(aidesk):
    d = aidesk
    pid = d.person("伴侶")["id"]
    d.say("/workday_shift 伴侶 密碼班 07:00-15:00 獨特名")
    d.say("/workday_roster 伴侶 2026-12 1:密碼班")
    d.say("/workday_swap 伴侶 12/24 密碼班")
    draft(d)
    d.say("/workday")
    assert "不能刪" in d.say("/workday_person_rm 我")
    assert "刪掉了：伴侶" in d.say("/workday_person_rm 伴侶")
    left = json.dumps(d.main(), ensure_ascii=False)
    assert not [w for w in (f'"{pid}"', "伴侶", "密碼班", "獨特名", "d1") if w in left], left
    assert d.gov() and "清掉了" in d.say("/workday_forget")
    assert d.main() == {} and d.gov() == {} and "我　照政府日曆" in d.say("/workday_people")


def test_a27_server_mode_owner_only_encrypted_and_per_person(synox_bot, web):
    bot = synox_bot("workday", mode="server")
    d = Desk(bot, web)
    bot.make(A, R.MEMBER, "a")
    bot.make(B, R.MEMBER, "b")
    reg, member = bot.app.registry, bot.app.users.get(A)
    for node in (n for n in reg.node("workday").walk() if not n.is_group):
        assert not reg.visible(member, node) and not policy.decide(bot.app, member, node, via=AI).allowed
    bot.say(A, "/workday", chat_id=A)
    assert "未知指令" in bot.last(chat_id=A) and web.calls == []
    nick = {OWNER_ID: "甲某某", A: "乙某某", B: "丙某某"}
    for who, name in nick.items():                              # 成員本來就用不到；這裡直接叫，驗的是資料層每人一份
        reg.node("workday.person").fn(bot.api, who, bot.app.users.get(who), [name])
        reg.node("workday.day").fn(bot.api, who, bot.app.users.get(who), [])
    data = bot.app.config.data_dir
    for who, name in nick.items():
        reg.node("workday.people").fn(bot.api, who, bot.app.users.get(who), [])
        seen = bot.last(chat_id=who)
        assert name in seen and not [x for x in nick.values() if x != name and x in seen]
        for file, word in (("workday.json.enc", name), ("workday.govcal.json.enc", "中秋節")):
            with open(os.path.join(data, "users", str(who), file), "rb") as f:
                assert word.encode("utf-8") not in f.read()
    assert d.web.count() == (3, 3)
    assert not [x for x in os.listdir(data) if x.startswith("workday")] and not os.path.exists(os.path.join(data, "packs", "workday"))


def test_readme_says_what_it_must():
    """A30 的機器看得到的部分（人還要讀一次）。"""
    with open(os.path.join(FOLDER, "README.md"), encoding="utf-8") as f:
        text = f.read()
    for want in ("資料來源：行政院人事行政總處／政府資料開放平臺（政府資料開放授權條款）", "以官方公告為準", "不是政府機關的官方工具", "/wx_typhoon",
                 "雲端模型時圖片會離開這台電腦", "只有暱稱", "/workday_forget", "再傳照片"):
        assert want in text, want
