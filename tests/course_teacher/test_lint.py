"""A0.7、A0.13：品質檢查擋得到（每個 v0 代碼至少一個「抓得到」與一個「不誤擋」）；全過＝直接進題庫、沒過＝留草稿附原因；
本人作保只能蓋過要人判斷的幾項。"""
import pytest

from .ct import T0, choice_item, engine, make_course, num_item

items = engine("items")
lint = engine("lint")
errors = engine("errors")


def codes(docs, values, origin="ai"):
    out = items.add(docs, values, origin, T0)
    return out, [c for c, _ in out["codes"]]


@pytest.fixture
def unit(docs):
    _c, us, _k = make_course(docs)
    return us[0]


def test_clean_ai_item_goes_straight_into_the_bank(docs, unit):
    out, found = codes(docs, num_item(unit))
    assert out["status"] == "active" and found == []
    assert docs.items[out["id"]]["origin"] == "ai"


def test_clean_human_item_also_goes_in_and_is_marked_human(docs, unit):
    out, _ = codes(docs, num_item(unit), origin="human")
    assert out["status"] == "active" and docs.items[out["id"]]["origin"] == "human"


@pytest.mark.parametrize("values,code", [
    (dict(answer=""), "no_answer"),
    (dict(answer="大約"), "no_answer"),
])
def test_num_no_answer(docs, unit, values, code):
    out, found = codes(docs, num_item(unit, **values))
    assert code in found and out["status"] == "draft"


def test_choice_problems_are_caught(docs, unit):
    assert "answer_not_in_choices" in codes(docs, choice_item(unit, answer="Z", check="Z"))[1]
    assert "dup_choices" in codes(docs, choice_item(unit, stem="假題二", choices="7|7|9"))[1]
    assert "few_choices" in codes(docs, choice_item(unit, stem="假題三", choices="7|9", answer="A", check="A"))[1]
    assert "many_choices" in codes(docs, choice_item(unit, stem="假題四", choices="1|2|3|4|5|6|7", answer="G",
                                                     check="G"))[1]
    assert "all_of_above" in codes(docs, choice_item(unit, stem="假題五", choices="4|6|7|以上皆是"))[1]


def test_stem_has_answer(docs, unit):
    out, found = codes(docs, {"unit": unit, "kind": "text", "stem": "光合作用是植物的哪一種作用？光合作用", "answer": "光合作用",
                              "check": "光合作用", "bloom": "remember", "level": "1"})
    assert "stem_has_answer" in found and out["status"] == "draft"


def test_short_answers_do_not_trip_stem_has_answer(docs, unit):
    _out, found = codes(docs, {"unit": unit, "kind": "text", "stem": "水的化學式是 H 開頭的什麼？", "answer": "H2O", "check": "h2o",
                               "bloom": "remember", "level": "1"})
    assert "stem_has_answer" not in found


def test_check_mismatch_and_no_check(docs, unit):
    out, found = codes(docs, num_item(unit, check="6"))
    assert "check_mismatch" in found and out["status"] == "draft"
    out, found = codes(docs, num_item(unit, stem="另一題假題：3 加 3？", answer="6", check=""))
    assert "no_check" in found and out["status"] == "draft"                  # AI 的題：擋
    out, found = codes(docs, num_item(unit, stem="又一題假題：4 加 4？", answer="8", check=""), origin="human")
    assert "no_check" in found and out["status"] == "active"                 # 人出的題：只提醒


def test_duplicate_item(docs, unit):
    codes(docs, num_item(unit))
    out, found = codes(docs, num_item(unit, stem=" 假題：2 加 3 等於多少？ "))
    assert "dup_item" in found and out["status"] == "draft"


def test_warnings_do_not_block(docs, unit):
    out, found = codes(docs, choice_item(unit, stem="下面哪一個不是假的偶數？", choices="2|4|一個很長很長很長的正確選項文字|8",
                                         answer="C", check="C"))
    assert {"negative_stem", "longest_is_correct"} <= set(found) and out["status"] == "active"
    out, found = codes(docs, {**num_item(unit, stem="假題：5 加 5？", answer="10", check="10"), "bloom": "", "level": ""})
    assert {"bloom_missing", "level_missing"} <= set(found) and out["status"] == "active"


def test_too_long(docs, unit):
    assert "too_long" in codes(docs, num_item(unit, stem="長" * 1201))[1]


def test_text_and_self_without_answer(docs, unit):
    assert "no_answer" in codes(docs, {"unit": unit, "kind": "text", "stem": "假題 x", "answer": ""})[1]
    assert "no_answer" in codes(docs, {"unit": unit, "kind": "self", "stem": "假的正面", "answer": ""})[1]


def test_self_card_needs_no_check(docs, unit):
    out, found = codes(docs, {"unit": unit, "kind": "self", "stem": "假的正面：牛頓第二定律", "answer": "F = ma",
                              "bloom": "remember", "level": "1"})
    assert out["status"] == "active" and "no_check" not in found


def test_approve_vouches_only_for_human_judgement_codes(docs, unit):
    mismatch, _ = codes(docs, num_item(unit, check="6"))
    broken, _ = codes(docs, choice_item(unit, answer="Z", check="Z"))
    result = {r["id"]: r for r in items.approve(docs, f"{mismatch['id']},{broken['id']},q999", T0)}
    assert result[mismatch["id"]]["ok"] and docs.items[mismatch["id"]]["status"] == "active"
    assert not result[broken["id"]]["ok"] and docs.items[broken["id"]]["status"] == "draft"
    assert not result["q999"]["ok"]


def test_edit_reruns_lint_and_moves_a_fixed_draft_into_the_bank(docs, unit):
    draft, _ = codes(docs, num_item(unit, check="6"))
    out = items.edit(docs, draft["id"], {"check": "5"}, "ai")
    assert out["status"] == "active" and out["codes"] == []


def test_editing_a_vouched_item_needs_checks_again(docs, unit):
    draft, _ = codes(docs, num_item(unit, check="6"))
    items.approve(docs, draft["id"], T0)
    out = items.edit(docs, draft["id"], {"stem": "假題：2 加 3 等於多少呢？"}, "human")
    assert out["status"] == "draft" and "check_mismatch" in [c for c, _ in out["codes"]]


def test_edit_answer_resets_the_card(docs, unit):
    out, _ = codes(docs, num_item(unit))
    docs.cards[out["id"]] = {"sched": "ladder", "step": 2, "due": T0, "state": "review"}
    res = items.edit(docs, out["id"], {"answer": "6", "check": "6", "stem": "假題：3 加 3？"}, "human")
    assert res["reset"] and out["id"] not in docs.cards
    res = items.edit(docs, out["id"], {"explain": "新的假詳解"}, "human")
    assert not res["reset"]


def test_reasons_are_human_words():
    for code in lint.REASONS:
        assert lint.reason(code) and "_" not in lint.reason(code)
