"""期別的 bug（計畫第 4 節）：B01 起算日 16 以後找不到還沒產生的期、B02 年份寫 0 讓程式當掉。"""
from datetime import date, timedelta

import pytest

from money_engine import db
from money_engine.errors import InvalidInput, NotFound
from money_engine.services import periods, settings


def _fresh(conn, start_day):
    with db.write(conn) as w:
        settings.put(w, "period_start_day", start_day)
    conn.execute("DELETE FROM periods")


@pytest.mark.parametrize("start_day", [1, 5, 15, 16, 17, 20, 28, 31])
def test_b01_every_month_name_is_found_whatever_the_start_day(conn, start_day):
    """B01：起算日 16 時，期名取期中月份，「該月 15 號」屬於上一期——以前 12 個月有 11 個回「沒有這一期」。
    現在：還沒產生過的期名，只要那個名字真的存在（逐日產生一次就會有它），一定找得到；
    真的沒有的（起算日 16 時二月短，沒有哪一期的期中落在二月）回 NotFound 並建議最近的期名。"""
    _fresh(conn, start_day)
    asked = {}
    for m in range(1, 13):
        key = f"2039-{m:02d}"
        try:
            asked[key] = periods.get(conn, key)
        except NotFound as e:
            asked[key] = None
            assert e.suggestions, key
    day = date(2038, 12, 1)
    while day <= date(2040, 1, 31):                       # 照時間逐日產生，看真正有哪些期名
        periods.period_for(conn, day)
        day += timedelta(days=1)
    real = {r[0] for r in conn.execute("SELECT key FROM periods")}
    for key, found in asked.items():
        if key in real:
            assert found is not None and found.key == key, f"起算日 {start_day}：{key} 存在卻找不到"
            mid = found.start + (found.end - found.start) / 2
            assert (mid.year, mid.month) == (int(key[:4]), int(key[5:]))
        else:
            assert found is None
    assert sum(1 for v in asked.values() if v) >= 11


def test_b01_found_period_is_contiguous_with_existing(conn):
    _fresh(conn, 16)
    periods.current(conn)
    a = periods.get(conn, "2038-03")
    b = periods.shift(conn, a, 1)
    assert b.start.toordinal() == a.end.toordinal() + 1 and periods.get(conn, b.key) == b


@pytest.mark.parametrize("key", ["0000-01", "0001-12", "1800-05", "9999-12"])
def test_b02_silly_years_are_plain_invalid_input(conn, key):
    """B02：期名 0000-01 通過格式檢查，接著 date(0, …) 丟沒接住的 ValueError；太遠的年份也不該一路產生上千期。"""
    with pytest.raises(InvalidInput) as e:
        periods.get(conn, key)
    assert "年份" in e.value.message
    assert conn.execute("SELECT COUNT(*) FROM periods").fetchone()[0] < 30
