"""A0.11（引擎那一半）：嚴格度 單元 ＞ 課 ＞ 工具預設；預設 normal；壞掉的值往上一層找。指令那一半在 test_flow_v0.py。"""
import pytest

from .ct import engine

policy = engine("policy")


@pytest.mark.parametrize("tool,course,unit,expected", [
    (None, None, None, "normal"),
    ("strict", None, None, "strict"),
    ("strict", "gentle", None, "gentle"),
    ("strict", "gentle", "normal", "normal"),
    ("gentle", None, "strict", "strict"),
    ("gentle", "bogus", None, "gentle"),
    ("bogus", None, None, "normal"),
])
def test_resolution_order(tool, course, unit, expected):
    settings = {"strictness": tool} if tool else {}
    assert policy.strictness(settings, {"strict": course}, {"strict": unit}) == expected


def test_tries_by_level():
    assert [policy.max_tries("num", lv) for lv in ("strict", "normal", "gentle")] == [3, 2, 2]
    assert [policy.max_tries("text", lv) for lv in ("strict", "normal", "gentle")] == [3, 2, 2]
