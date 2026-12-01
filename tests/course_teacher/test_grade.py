"""A0.2：每種題型評分的表格測試（對、錯、邊界：全形數字、前後空白、大小寫、3.0 vs 3、相對誤差邊界）。"""
import pytest

from .ct import engine

grade = engine("grade")


def num(value, tol_rel=None, tol_abs=None):
    return {"kind": "num", "answer": {"type": "num", "value": value, "tol_rel": tol_rel, "tol_abs": tol_abs}}


@pytest.mark.parametrize("given,ok", [
    ("25", True), ("25.0", True), (" 25 ", True), ("２５", True), ("25 m", True), ("25m", True),
    ("2.5e1", True), ("2.5×10^1", True), ("2.5·10¹", True), ("2.5 x 10^1", True), ("50/2", True),
    ("24.76", True), ("25.24", True),                    # 預設相對誤差 1%：邊界 24.75～25.25
    ("24.74", False), ("25.26", False), ("-25", False), ("−25", False), ("250", False),
])
def test_num_default_tolerance(given, ok):
    assert grade.grade(num(25), given).ok is ok


@pytest.mark.parametrize("given,ok", [("3", True), ("3.0", True), ("3.00001", False), ("2.9999", False)])
def test_num_exact_when_tol_abs_zero(given, ok):
    assert grade.grade(num(3, tol_abs=0.0, tol_rel=0.0), given).ok is ok


def test_num_relative_and_absolute_boundaries():
    item = num(100, tol_rel=0.02)
    assert grade.grade(item, "102").ok and grade.grade(item, "98").ok and not grade.grade(item, "102.01").ok
    item = num(9.8, tol_abs=0.5)
    assert grade.grade(item, "10.3").ok and not grade.grade(item, "10.31").ok


def test_num_thousands_negative_and_fraction():
    assert grade.parse_number("1,234.5") == 1234.5
    assert grade.parse_number("－3") == -3 and grade.parse_number("−3") == -3
    assert abs(grade.parse_number("1/3") - 1 / 3) < 1e-12
    assert grade.parse_number("1/0") is None and grade.parse_number("abc") is None and grade.parse_number("") is None
    assert grade.parse_number("nan") is None and grade.parse_number("1e999") is None


def test_num_unreadable_is_format_not_wrong():
    r = grade.grade(num(25), "大概二十五吧")
    assert not r.ok and r.err == "format"


def test_num_near_is_flagged_for_gentle_feedback():
    assert grade.grade(num(25), "26").err == "near"
    assert grade.grade(num(25), "250").err is None


CHOICE = {"kind": "choice", "choices": ["4", "6", "7", "9"], "answer": {"type": "choice", "index": 2}}


@pytest.mark.parametrize("given,ok", [("C", True), ("c", True), (" c ", True), ("Ｃ", True), ("7", True),
                                      ("C.", True), ("A", False),
                                      ("4", False)])     # 選項是數字：4＝選項原文「4」（不是第 4 個）
def test_choice(given, ok):
    assert grade.grade(CHOICE, given).ok is ok


def test_choice_number_that_is_no_option_is_format_when_options_are_numbers():
    """選項是數字時，打一個不是選項的數字（3）看不懂、再寫一次（不悄悄當成第 3 個）。"""
    assert grade.grade(CHOICE, "3").err == "format"
    assert grade.parse_choice("2", ["2", "3", "1"]) == 0          # 打「2」選的是「2」那個選項
    assert grade.parse_choice("2", ["甲", "乙", "丙"]) == 1       # 選項都不是數字：數字是第幾個


def test_choice_unknown_is_format():
    assert grade.grade(CHOICE, "Z").err == "format"


MULTI = {"kind": "multi", "choices": ["甲", "乙", "丙", "丁"], "answer": {"type": "multi", "indexes": [0, 2]}}


@pytest.mark.parametrize("given,ok,score", [("A,C", True, 1.0), ("c a", True, 1.0), ("AC", True, 1.0), ("1、3", True, 1.0),
                                            ("A", False, 0.5), ("A,B", False, 0.0), ("A,B,C", False, 0.5),
                                            ("B,D", False, 0.0)])
def test_multi_partial_credit(given, ok, score):
    r = grade.grade(MULTI, given)
    assert r.ok is ok and r.score == score


@pytest.mark.parametrize("given,ok", [("對", True), ("O", True), ("true", True), ("是", True), ("錯", False), ("x", False)])
def test_tf(given, ok):
    assert grade.grade({"kind": "tf", "answer": {"type": "tf", "value": True}}, given).ok is ok


def test_tf_unreadable():
    assert grade.grade({"kind": "tf", "answer": {"type": "tf", "value": True}}, "也許").err == "format"


TEXT = {"kind": "text", "answer": {"type": "text", "accept": ["光合作用", "Photosynthesis"], "near": 1}}


@pytest.mark.parametrize("given,ok,err", [
    ("光合作用", True, None), (" 光合作用。", True, None), ("photosynthesis", True, None), ("PHOTOSYNTHESIS", True, None),
    ("photosynthesys", True, "typo"),            # 編輯距離 1、答案 ≥ 6 字：算對、提醒筆誤
    ("光合做用", False, None),                    # 4 個字太短，不給筆誤
    ("呼吸作用", False, None), ("", False, "format"),
])
def test_text(given, ok, err):
    r = grade.grade(TEXT, given)
    assert r.ok is ok and r.err == err


def test_self_is_never_auto_graded():
    assert grade.grade({"kind": "self", "answer": {"type": "self", "back": "背面"}}, "背面").err == "self"


def test_edit_distance():
    assert grade.edit_distance("kitten", "sitting", 5) == 3
    assert grade.edit_distance("abc", "abc") == 0
    assert grade.edit_distance("a", "abcdef", 1) == 2           # 早停：超過上限回 limit+1


def test_canonical_answer():
    assert grade.canonical_answer(CHOICE) == "C. 7"
    assert grade.canonical_answer(MULTI) == "A. 甲、C. 丙"
    assert grade.canonical_answer({"kind": "num", "answer": {"value": 25.0, "unit": "m"}}) == "25 m"


# ── 審查修正（B1–B4）：看不懂的不悄悄只讀前半段；短答不把 -5／1.5／1/2 當成 5／15／12 ──────────────

@pytest.mark.parametrize("text,value", [
    ("10⁻³", 0.001), ("10^-3", 0.001), ("10^(-3)", 0.001), ("10³", 1000.0), ("2^10", 1024.0), ("1/-2", -0.5),
    ("½", 0.5), ("¾ kg", 0.75), ("6.02×10²³", 6.02e23), ("9.8 m/s²", 9.8), ("5 m/s", 5.0), ("50%", 50.0),
    ("1,000 m", 1000.0), ("3/4 kg", 0.75),
])
def test_parse_number_reads_powers_and_fractions(text, value):
    assert abs(grade.parse_number(text) - value) <= 1e-9 * max(1.0, abs(value))


@pytest.mark.parametrize("text", ["1,5", "2x10", "5-3", "1.2.3", "1 1/2", "2½", "10^999", "3 4"])
def test_parse_number_refuses_half_read_numbers(text):
    assert grade.parse_number(text) is None


def test_half_read_number_is_format_not_wrong():
    assert grade.grade(num(1.5), "1,5").err == "format"


@pytest.mark.parametrize("answer,given", [("-5", "5"), ("1.5", "15"), ("1/2", "12"), ("−5", "5")])
def test_text_keeps_sign_point_and_slash(answer, given):
    item = {"kind": "text", "answer": {"type": "text", "accept": [answer], "near": 1}}
    assert not grade.grade(item, given).ok
    assert grade.grade(item, answer).ok


def test_text_still_ignores_ordinary_punctuation():
    item = {"kind": "text", "answer": {"type": "text", "accept": ["self-study"], "near": 1}}
    assert grade.grade(item, "Self Study").ok and grade.grade(item, "selfstudy").ok


@pytest.mark.parametrize("answer,given,ok", [
    ("photosynthesis", "photosynthesys", True),              # 拼音文字的筆誤照樣容忍
    ("123456", "123457", False),                             # 有數字：不容忍
    ("交感神經系統", "副交感神經系統", False),                  # 漢字：差一個字就是另一個詞
    ("H2SO4ab", "H2SO4ac", False),
])
def test_typo_tolerance_only_for_alphabetic_words(answer, given, ok):
    item = {"kind": "text", "answer": {"type": "text", "accept": [answer], "near": 1}}
    assert grade.grade(item, given).ok is ok
