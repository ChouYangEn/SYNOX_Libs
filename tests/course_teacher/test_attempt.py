"""作答狀態機（窮舉 v0 的狀態 × 動作）與 ai_view：closed 之前沒有答案、接受清單、詳解、題幹。"""
import pytest

from .ct import engine

attempt = engine("attempt")
policy = engine("policy")

NUM = {"kind": "num", "stem": "假題 STEM_ZETA", "answer": {"type": "num", "value": 42, "tol_rel": None, "tol_abs": None},
       "explain": "EXPLAIN_ZETA"}
TEXT = {"kind": "text", "stem": "假題 STEM_TEXT", "answer": {"type": "text", "accept": ["ANSWERZETA", "OTHERZETA"], "near": 1},
        "explain": "EXPLAIN_TEXT"}
CHOICE = {"kind": "choice", "stem": "假題 STEM_CH", "choices": ["CHA", "CHB", "CHC", "CHD"],
          "answer": {"type": "choice", "index": 1}, "explain": "EXPLAIN_CH"}
SELF = {"kind": "self", "stem": "正面", "answer": {"type": "self", "back": "BACK_ZETA"}}
SECRETS = ("42", "STEM_ZETA", "EXPLAIN_ZETA", "ANSWERZETA", "OTHERZETA", "EXPLAIN_TEXT", "STEM_TEXT", "CHB", "EXPLAIN_CH",
           "BACK_ZETA")


def fresh(item, seed="x1:q1"):
    return attempt.new("q1", item, 100, "n1", seed)


def leaks(view):
    text = repr(view)
    return [s for s in SECRETS if s in text]


@pytest.mark.parametrize("level,limit", [("strict", 3), ("normal", 2), ("gentle", 2)])
def test_tries_limit_by_strictness(level, limit):
    att = fresh(NUM)
    for i in range(limit - 1):
        out = attempt.submit(att, NUM, "1", level, 100 + i)
        assert out["state"] == attempt.TRIED and not out["final"] and leaks(attempt.ai_view(att, NUM)) == []
    out = attempt.submit(att, NUM, "1", level, 200)
    assert out["final"] and att["state"] == attempt.CLOSED and not att["result"]["ok"]


def test_choice_tf_multi_get_one_try_whatever_the_strictness():
    for level in ("strict", "normal", "gentle"):
        assert policy.max_tries("choice", level) == 1 and policy.max_tries("tf", level) == 1


def test_correct_closes_and_view_then_has_answer():
    att = fresh(NUM)
    assert attempt.ai_view(att, NUM)["state"] == "open" and leaks(attempt.ai_view(att, NUM)) == []
    out = attempt.submit(att, NUM, "42", "normal", 101)
    assert out["ok"] and out["final"]
    view = attempt.ai_view(att, NUM)
    assert view["state"] == "closed" and view["answer"] == "42" and view["explain"] == "EXPLAIN_ZETA"


def test_unreadable_answer_does_not_use_a_try():
    att = fresh(NUM)
    out = attempt.submit(att, NUM, "不知道", "normal", 101)
    assert out["err"] == "format" and att["tries"] == [] and att["state"] == "open"


def test_closed_cannot_be_answered_again():
    att = fresh(NUM)
    attempt.submit(att, NUM, "42", "normal", 101)
    out = attempt.submit(att, NUM, "1", "normal", 102)
    assert out["err"] == "closed" and len(att["tries"]) == 1


def test_text_states_never_leak_before_closed():
    att = fresh(TEXT)
    assert leaks(attempt.ai_view(att, TEXT)) == []
    attempt.submit(att, TEXT, "錯的", "normal", 101)
    assert att["state"] == "tried" and leaks(attempt.ai_view(att, TEXT)) == []
    attempt.submit(att, TEXT, "又錯", "normal", 102)
    view = attempt.ai_view(att, TEXT)
    assert view["state"] == "closed" and view["accept"] == ["ANSWERZETA", "OTHERZETA"]


def test_choice_is_shuffled_and_buttons_map_back():
    att = fresh(CHOICE)
    shown = attempt.displayed_choices(att, CHOICE)
    assert sorted(shown) == sorted(CHOICE["choices"])
    letter = "ABCD"[shown.index("CHB")]
    assert attempt.submit(att, CHOICE, letter, "normal", 101)["ok"]
    att = fresh(CHOICE)
    assert attempt.submit(att, CHOICE, "CHB", "normal", 101)["ok"]          # 打選項原文也可以


def test_shuffle_is_deterministic_and_differs_by_seed():
    a = attempt.shuffle_order("x1:q1", 6)
    assert a == attempt.shuffle_order("x1:q1", 6) and sorted(a) == list(range(6))
    assert any(attempt.shuffle_order(f"x{i}:q1", 6) != a for i in range(2, 8))


def test_self_card_flip_then_rate():
    att = fresh(SELF)
    out = attempt.submit(att, SELF, "我想好了", "normal", 101)
    assert out["state"] == attempt.FLIPPED and not out["final"]
    assert leaks(attempt.ai_view(att, SELF)) == []
    attempt.rate(att, 3)
    assert att["state"] == attempt.CLOSED and att["result"]["ok"]


def test_ai_view_empty_without_attempt():
    assert attempt.ai_view(None, NUM) == {} and attempt.ai_view(fresh(NUM), None) == {}
