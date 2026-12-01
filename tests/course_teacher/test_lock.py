"""A0.12（引擎那一半）：類別鎖。鎖住的類別建課、加單元、出題、改題、開練習都拒（Locked，訊息講明不要教）；
沒鎖時照常；預設什麼都沒鎖；之後才鎖的課也擋得到。指令與 AI 那一半在 test_flow_v0.py。"""
import pytest

from .ct import T0, engine, make_course, num_item

policy = engine("policy")
courses = engine("courses")
items = engine("items")
session = engine("session")
plan = engine("plan")
errors = engine("errors")


def test_parse_and_locks_from():
    assert policy.parse_cats("Adult, gambling  adult") == ["adult", "gambling"]
    with pytest.raises(ValueError):
        policy.parse_cats("十八禁")
    assert policy.locks_from("adult, 壞掉的,gambling") == ["adult", "gambling"]
    assert policy.locks_from(["ADULT"]) == ["adult"] and policy.locks_from(None) == []


def test_default_nothing_locked(docs):
    _c, us, _k = make_course(docs, cat="adult")
    assert items.add(docs, num_item(us[0]), "ai", T0)["status"] == "active"


def test_locked_course_cannot_be_created(docs):
    with pytest.raises(errors.Locked) as e:
        courses.add_course(docs, {"title": "假的課", "cat": "adult"}, T0, locks=["adult"])
    assert "不要教" in e.value.text and e.value.code == "locked"
    assert docs.courses["courses"] == {}


def test_locked_unit_cannot_be_added(docs):
    c, _us, _k = make_course(docs)
    with pytest.raises(errors.Locked):
        courses.add_unit(docs, {"course": c, "title": "假的單元", "cat": "gambling"}, locks=["gambling"])
    courses.add_unit(docs, {"course": c, "title": "沒標的單元"}, locks=["gambling"])


def test_lock_added_later_blocks_questions_and_practice(docs):
    c, us, _k = make_course(docs, cat="adult")
    q = items.add(docs, num_item(us[0]), "ai", T0)
    with pytest.raises(errors.Locked):
        items.add(docs, num_item(us[0], stem="另一題假題"), "ai", T0, locks=["adult"])
    with pytest.raises(errors.Locked):
        items.edit(docs, q["id"], {"explain": "x"}, "ai", locks=["adult"])
    with pytest.raises(errors.Locked):
        session.start(docs, T0, course_ref=c, locks=["adult"])
    with pytest.raises(errors.Locked):
        session.start(docs, T0, unit_ref=us[0], locks=["adult"])
    assert plan.summary(docs, T0, locks=["adult"])["new"] == 0          # 今天的計畫不算它
    assert session.start(docs, T0, locks=["adult"])["session"] is None   # 沒指定課：跳過鎖住的
    assert plan.summary(docs, T0)["new"] == 1                            # 沒鎖：照常


def test_unit_tag_locks_only_that_unit(docs):
    c, us, _k = make_course(docs, units=("一般", "限制"))
    docs.courses["units"][us[1]]["cat"] = ["adult"]
    items.add(docs, num_item(us[0]), "ai", T0)
    with pytest.raises(errors.Locked):
        items.add(docs, num_item(us[1], stem="另一題假題"), "ai", T0, locks=["adult"])
    assert plan.summary(docs, T0, locks=["adult"])["new"] == 1
