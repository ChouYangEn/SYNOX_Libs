"""A0.3：階梯排程：給定作答序列，下次到期日完全等於期望（「現在」是傳進去的）；跨學習日分界；同一學習日不會到期兩次。"""
from datetime import date, datetime, timedelta

import pytest

from .ct import engine

ladder = engine("ladder")
clock = engine("clock")


def t_of(y, m, d, hh=10, mm=0):
    return int(datetime(y, m, d, hh, mm).timestamp())


def due_day(card, start=4):
    return clock.learning_day(card["due"], start)


def test_learning_day_boundary():
    assert clock.learning_day(t_of(2030, 3, 5, 3, 59)) == date(2030, 3, 4)       # 凌晨 4 點前算前一天
    assert clock.learning_day(t_of(2030, 3, 5, 4, 0)) == date(2030, 3, 5)
    assert clock.learning_day(t_of(2030, 3, 5, 0, 30), 0) == date(2030, 3, 5)
    assert clock.day_start(date(2030, 3, 5)) == t_of(2030, 3, 5, 4, 0)
    assert clock.next_day_start(t_of(2030, 3, 5, 23)) == t_of(2030, 3, 6, 4)
    assert clock.next_day_start(t_of(2030, 3, 6, 2)) == t_of(2030, 3, 6, 4)       # 半夜兩點還是「昨天」


def test_good_climbs_the_ladder():
    t = t_of(2030, 3, 5)
    card = None
    expected = [1, 3, 7, 16, 35, 80, 180, 180]
    for ivl in expected:
        card = ladder.review(card, ladder.GOOD, t)
        assert card["ivl"] == ivl and due_day(card) == clock.learning_day(t) + timedelta(days=ivl)
        assert card["due"] == clock.day_start(clock.learning_day(t) + timedelta(days=ivl))
        t = card["due"] + 3600                     # 到期那天早上五點做
    assert card["reps"] == len(expected) and card["state"] == "review"


def test_again_resets_and_counts_lapses_only_for_review_cards():
    t = t_of(2030, 3, 5)
    card = ladder.review(None, ladder.AGAIN, t)
    assert card["step"] == 0 and card["ivl"] == 1 and card["lapses"] == 0 and card["state"] == "learning"
    card = ladder.review(card, ladder.GOOD, card["due"])         # 第 0 階之後答對＝上一階（3 天）
    assert card["step"] == 1 and card["ivl"] == 3 and card["state"] == "review"
    card = ladder.review(card, ladder.AGAIN, card["due"])
    assert card["step"] == 0 and card["lapses"] == 1 and card["state"] == "relearning"


def test_hard_stays_and_multiplies():
    t = t_of(2030, 3, 5)
    card = ladder.review(None, ladder.GOOD, t)            # 1 天
    card = ladder.review(card, ladder.GOOD, card["due"])   # 3 天
    card = ladder.review(card, ladder.HARD, card["due"])   # 同一階、3×1.2＝3.6→4
    assert card["step"] == 1 and card["ivl"] == 4
    card = ladder.review(card, ladder.HARD, card["due"])   # 4×1.2＝4.8→5
    assert card["ivl"] == 5


def test_easy_jumps_two():
    card = ladder.review(None, ladder.EASY, t_of(2030, 3, 5))
    assert card["step"] == 1 and card["ivl"] == 3


def test_same_learning_day_never_due_twice():
    late = t_of(2030, 3, 6, 2, 0)                           # 3 月 6 日凌晨兩點＝3 月 5 日這個學習日
    card = ladder.review(None, ladder.AGAIN, late)
    assert card["due"] == t_of(2030, 3, 6, 4, 0) and card["due"] > late


def test_custom_day_start():
    card = ladder.review(None, ladder.GOOD, t_of(2030, 3, 5, 10), day_starts_at=6)
    assert card["due"] == t_of(2030, 3, 6, 6, 0)


@pytest.mark.parametrize("ok,tries,expected", [(False, 1, 1), (True, 1, 3), (True, 2, 2)])
def test_rating_of(ok, tries, expected):
    assert ladder.rating_of(ok, tries) == expected


def test_unknown_rating_is_an_error():
    with pytest.raises(ValueError):
        ladder.review(None, 9, t_of(2030, 3, 5))
