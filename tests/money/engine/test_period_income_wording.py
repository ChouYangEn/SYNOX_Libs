"""分配用的「這期收入」與提醒裡的期別日期（單機版 0.19.1 帶過來；計畫 G01、B12）。

C：薪水還沒入帳時，一筆退款回饋不能把預計薪水蓋掉（以前會跳「分配比收入多」）；入帳後用實際薪水，預計與實際不重複算。
   薪水用系統代號 salary 找（不是用名字），改了名字一樣認得。
D：一期是 5 號到隔月 4 號，不是日曆月——講「這期」的提醒寫出日期，最後 3 天加「下一期 M/D 開始」；只改字、不改數字。
今天固定 2037-10-10（conftest）；本期 2037-10＝10/5–11/4。
"""
from datetime import date

import pytest

from money_engine import db, paths
from money_engine.services import allowance, health, home, ingest, notify, periods, plans, refdata, stats

from .conftest import SEED


@pytest.fixture
def conn():
    c = db.connect()
    with db.write(c) as w:
        plans.set_plan(w, "2037-10", income_expected=45000, buckets={"giving": 4500, "saving": 40500})
    return c


def _income(conn, amount, category, day="2037-10-06"):
    ingest.run(conn, {"records": [{"type": "income", "date": day, "amount": amount, "desc": category, "category": category}]})


def _planned(conn):
    return sum(int(v or 0) for v in plans.get(conn, "2037-10")["buckets"].values())


# ── C：分配用的收入 ──────────────────────────────────────────────────────────

def test_plan_income_rule():
    assert stats.plan_income(0, 0, 45000) == (45000, "expected")
    assert stats.plan_income(0, 300, 45000) == (45300, "expected")          # 預計薪水＋其他實際收入
    assert stats.plan_income(46000, 300, 45000) == (46300, "salary")         # 入帳了：實際取代預計，不重複算
    assert stats.plan_income(0, 300, None) == (300, "actual")                # 沒填預計：照舊只有實際
    assert stats.plan_income(0, 0, None) == (0, "actual")
    assert stats.plan_income(20000, 300, 45000) == (45300, "expected")      # 進行中、只進來一部分：預計的不被蓋掉
    assert stats.plan_income(0, 300, 45000, is_open=False) == (300, "actual")       # 期結束了：照真的算
    assert stats.plan_income(44000, 300, 45000, is_open=False) == (44300, "salary")


def test_salary_in_two_parts(conn):
    _income(conn, 20000, "薪資")
    a = stats.period_summary(conn, "2037-10")["allocation"]
    assert (a["income_salary"], a["income_plan"], a["income_basis"]) == (20000, 45000, "expected")
    assert "plan" not in {i["key"] for i in allowance.check(conn, "2037-10")}     # 不是「分配比收入多 25,000」
    _income(conn, 25000, "薪資", day="2037-10-09")
    a = stats.period_summary(conn, "2037-10")["allocation"]
    assert (a["income_salary"], a["income_plan"], a["income_basis"]) == (45000, 45000, "salary")    # 不是 90,000


def test_salary_found_by_system_key_not_name(conn):
    """pack 的薪資靠 system_key='salary'：使用者把「薪資」改名成「月薪」也一樣認得。"""
    cat = refdata.system_category(conn, "salary")
    with db.write(conn) as w:
        refdata.update_category(w, cat["id"], name="月薪")
    _income(conn, 46000, "月薪")
    a = stats.period_summary(conn, "2037-10")["allocation"]
    assert (a["income_salary"], a["income_basis"]) == (46000, "salary")


def test_bonus_before_monthly_salary(conn):
    _income(conn, 5000, "薪資")                                              # 獎金先進來、也記成薪資
    a = stats.period_summary(conn, "2037-10")["allocation"]
    assert (a["income_plan"], a["income_basis"]) == (45000, "expected")
    _income(conn, 45000, "薪資", day="2037-10-09")
    assert stats.period_summary(conn, "2037-10")["allocation"]["income_plan"] == 50000


def test_closed_period_with_expected_but_no_salary(conn):
    with db.write(conn) as w:
        plans.set_plan(w, "2037-09", income_expected=45000, buckets={"giving": 4500, "saving": 40500})
    _income(conn, 300, "退款回饋", day="2037-09-10")
    a = stats.period_summary(conn, "2037-09")["allocation"]
    assert (a["income_plan"], a["income_basis"]) == (300, "actual")          # 結束了，沒進來的薪水不再假設會進來
    assert {i["key"]: i for i in allowance.check(conn, "2037-09")}["plan"]["level"] == "warn"


def test_review_context_basis_and_base(conn):
    from money_engine.services import report, reviews
    _income(conn, 300, "退款回饋")
    ctx = reviews._context(conn, report.build(conn, "month", "2037-10", include_notes=False))
    assert (ctx["base"], ctx["basis"]) == (45300, "這一期預計收入（薪水還沒全部入帳）＋其他收入")
    _income(conn, 46000, "薪資", day="2037-10-09")
    ctx = reviews._context(conn, report.build(conn, "month", "2037-10", include_notes=False))
    assert (ctx["base"], ctx["basis"]) == (46300, "這一期實際薪水＋其他收入")


def test_salary_not_in_yet_refund_does_not_replace_expected(conn):
    _income(conn, 300, "退款回饋")
    a = stats.period_summary(conn, "2037-10")["allocation"]
    assert (a["income"], a["income_salary"], a["income_other"]) == (300, 0, 300)
    assert (a["income_plan"], a["income_basis"]) == (45000 + 300, "expected")
    items = {i["key"]: i for i in allowance.check(conn, "2037-10")}
    assert "plan" not in items                                              # 以前：「分配比收入多 44,700」
    line = next(i for i in health.checks(conn, "2037-10") if i["key"] == "plan")
    assert line["level"] == "good" and "300" in line["text"]                # 退款是多出來的緩衝
    h = home.home(conn, "2037-10")["plan"]
    assert (h["income"], h["income_basis"], h["unassigned"]) == (45300, "expected", 45300 - _planned(conn))


def test_salary_in_plus_refund_uses_actual_salary(conn):
    _income(conn, 46000, "薪資")
    _income(conn, 300, "退款回饋", day="2037-10-08")
    a = stats.period_summary(conn, "2037-10")["allocation"]
    assert (a["income_salary"], a["income_other"], a["income_plan"], a["income_basis"]) == (46000, 300, 46300, "salary")
    assert "plan" not in {i["key"] for i in allowance.check(conn, "2037-10")}
    assert home.home(conn, "2037-10")["plan"]["income"] == 46300           # 不是 45,000＋46,300


def test_no_income_yet_uses_expected(conn):
    a = stats.period_summary(conn, "2037-10")["allocation"]
    assert (a["income"], a["income_plan"], a["income_basis"]) == (0, 45000, "expected")
    line = next(i for i in health.checks(conn, "2037-10") if i["key"] == "plan")
    assert line["level"] == "good"


def test_over_allocation_still_warns(conn):
    """真的分超過還是要講（只是基準對了）。"""
    with db.write(conn) as w:
        plans.set_plan(w, "2037-10", buckets={"giving": 4500, "saving": 45000})
    _income(conn, 300, "退款回饋")
    over = _planned(conn) - 45300
    item = {i["key"]: i for i in allowance.check(conn, "2037-10")}["plan"]
    assert item["text"] == f"分配比收入多 {over:,}"


# ── D：期別日期 ──────────────────────────────────────────────────────────────

def test_period_words():
    p = periods.Period("2037-11", date(2037, 11, 5), date(2037, 12, 4))
    assert periods.span(p) == "11/5–12/4"
    assert periods.which(p, date(2037, 12, 1)) == "11/5–12/4 這期"
    assert periods.which(p, date(2037, 12, 5)) == "11/5–12/4 那期"
    assert periods.left_text(p, date(2037, 12, 1)) == "這期還剩 4 天"
    assert periods.left_text(p, date(2037, 12, 4)) == "今天是這期最後一天"
    assert periods.closing_hint(p, date(2037, 12, 1)) == ""           # 還剩 4 天：不講
    assert periods.closing_hint(p, date(2037, 12, 2)) == "下一期 12/5 開始"
    assert periods.closing_hint(p, date(2037, 12, 4)) == "下一期 12/5 開始"
    assert periods.closing_hint(p, date(2037, 12, 5)) == ""


def _overspend(conn, day="2037-10-06"):
    with db.write(conn) as w:
        plans.set_plan(w, periods.period_for(conn, date.fromisoformat(day)).key, group_budgets={"三餐": 3000})
    ingest.run(conn, {"records": [{"type": "expense", "date": day, "amount": 5000, "desc": "大餐", "category": "晚餐"}]})


def test_overspend_note_has_period_dates(conn):
    _overspend(conn)
    before = stats.period_summary(conn, "2037-10")["living"]
    note = allowance.note_for(conn, {"kind": "expense", "date": "2037-10-06"})
    assert note == "10/5–11/4 這期生活費超支 2,000（預算 3,000；這期還剩 26 天）"
    over = {i["key"]: i for i in allowance.check(conn, "2037-10")}["living:over"]
    assert over["text"] == "10/5–11/4 這期生活費超支 2,000" and "不是日曆月" in over["tip"]
    living = next(i for i in health.checks(conn, "2037-10") if i["key"] == "living")
    assert living["text"] == over["text"]                                   # 同一句：週報才去得掉重複
    assert stats.period_summary(conn, "2037-10")["living"] == before        # 只改字，數字不變


def test_last_days_say_when_next_period_starts(conn, home):
    with paths.use_home(home, today=date(2037, 11, 2)):                     # 10/5–11/4 的倒數第 3 天
        _overspend(conn, day="2037-11-02")
        note = allowance.note_for(conn, {"kind": "expense", "date": "2037-11-02"})
        assert note == "10/5–11/4 這期生活費超支 2,000（預算 3,000；這期還剩 3 天；下一期 11/5 開始）"
        assert {i["key"]: i for i in allowance.check(conn)}["living:over"]["text"] == "10/5–11/4 這期生活費超支 2,000（下一期 11/5 開始）"
        _, text = notify.week_text(conn, date(2037, 11, 2))
    assert "這期（10/5–11/4）生活費已經超過 2,000；下一期 11/5 開始" in text and "這個月" not in text


def test_bucket_note_names_the_period(conn):
    ingest.run(conn, {"records": [{"type": "expense", "date": "2037-10-06", "amount": 4500, "desc": "捐款", "category": "定期捐款"}]})
    note = allowance.note_for(conn, {"kind": "expense", "date": "2037-10-06", "bucket": "giving"})
    assert note and " 10/5–11/4 這期做到了 ✓（4,500 / 4,500）" in note, note


def test_cross_year_period_words():
    p = periods.Period("2037-12", date(2037, 12, 5), date(2038, 1, 4))
    assert periods.span(p) == "12/5–1/4"
    assert periods.which(p, date(2038, 1, 1)) == "12/5–1/4 這期"
    assert periods.left_text(p, date(2038, 1, 1)) == "這期還剩 4 天"
    assert periods.closing_hint(p, date(2038, 1, 2)) == "下一期 1/5 開始"   # 跨年也接得上


def test_prepaid_to_future_period_says_that_period(conn):
    ingest.run(conn, {"records": [{"type": "expense", "date": "2037-10-06", "amount": 4500, "desc": "捐款", "category": "定期捐款",
                                   "for_period": "2037-11"}]})
    note = allowance.note_for(conn, {"kind": "expense", "date": "2037-10-06", "bucket": "giving", "for_period": "2037-11"})
    assert note and " 11/5–12/4 那期做到了 ✓" in note, note                 # 還沒到的期：「那期」，不是「這期」


def test_other_start_day_and_short_month(tmp_path):
    """起算日 31：小月夾到月底；提醒裡的「每月 N 號換期」照設定，日期照真的期。"""
    import shutil
    from money_engine.services import settings
    other = tmp_path / "other"
    other.mkdir()
    shutil.copyfile(SEED, other / "categories.json")
    with paths.use_home(other, today=date(2037, 10, 10)):
        c = db.connect()
        with db.write(c) as w:
            settings.put(w, "period_start_day", 31)
        feb = periods.period_for(c, date(2038, 2, 15))
        assert (feb.start, feb.end) == (date(2038, 1, 31), date(2038, 2, 27))
        assert periods.span(feb) == "1/31–2/27"
        assert periods.closing_hint(feb, date(2038, 2, 25)) == "下一期 2/28 開始"
        p = periods.current(c)                                              # 今天 2037-10-10 → 9/30–10/30
        with db.write(c) as w:
            plans.set_plan(w, p.key, group_budgets={"三餐": 3000})
        ingest.run(c, {"records": [{"type": "expense", "date": "2037-10-06", "amount": 5000, "desc": "大餐", "category": "晚餐"}]})
        over = {i["key"]: i for i in allowance.check(c)}["living:over"]
        assert over["text"] == f"{periods.span(p)} 這期生活費超支 2,000" and "每月 31 號換期" in over["tip"]
        c.close()
