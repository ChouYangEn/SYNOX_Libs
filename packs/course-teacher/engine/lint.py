"""題目品質檢查（PLAN 第 13.3 節的 v0 子集），確定性。

lint(item, bank, origin) → [(代碼, 嚴重度)]；嚴重度 block＝擋（留在草稿區）、warn＝提醒（照樣進題庫）。
全部沒有 block＝直接進這個人自己的題庫（Q2，ADR-0017 #5）。HUMAN_OVERRIDABLE 是本人 approve 可以蓋過的幾項
（要人判斷的）；結構上的錯一律不能蓋過。"""
from __future__ import annotations

import hashlib
import re
from typing import Dict, List, Tuple

from . import grade

BLOCK, WARN = "block", "warn"
HUMAN_OVERRIDABLE = ("check_mismatch", "no_check", "stem_has_answer")
STEM_MAX, CHOICE_MAX = 1200, 200
ALL_OF_ABOVE_RE = re.compile(r"以上皆(是|非|對|錯)|以上都(是|不是|對|錯)|all\s+of\s+the\s+above|none\s+of\s+the\s+above",
                             re.IGNORECASE)
NEGATIVE_RE = re.compile(r"不是|錯誤的是|不正確|不屬於|\bnot\b|\bexcept\b|\bfalse\b", re.IGNORECASE)
EMPHASIS_RE = re.compile(r"\*\*|「不|【|〔|［|NOT|EXCEPT")
# 每個代碼給人看的一句話（AI 修題時看）
REASONS = {
    "no_answer": "沒有答案，或答案的格式看不懂",
    "answer_not_in_choices": "選擇題的答案不在選項裡",
    "dup_choices": "有重複的選項",
    "few_choices": "選項少於 3 個",
    "many_choices": "選項多於 6 個",
    "stem_has_answer": "題幹裡就看得到答案",
    "all_of_above": "不要用「以上皆是／皆非」",
    "longest_is_correct": "正解明顯比其他選項長（容易被猜到）",
    "negative_stem": "題幹用了否定（「不是」「錯誤的是」），請加粗或強調",
    "check_mismatch": "第二次獨立解出的答案（check）跟答案不一致",
    "no_check": "沒填 check（自己從題幹再解一次的答案）",
    "dup_item": "題庫裡已經有一模一樣的題（題幹與選項相同）",
    "bloom_missing": "沒標 Bloom 層級（bloom）",
    "level_missing": "沒標難度（level 1～5）",
    "too_long": "題幹超過 1200 字或選項超過 200 字",
    "few_accept": "短答沒有任何接受的答案",
    "no_back": "自評卡沒有背面",
}


def item_hash(item: dict) -> str:
    """題型＋題幹＋選項正規化後的 SHA-256 前 16 字（去重用）。**不含答案**：含答案的話，AI 可以照抄別人的題、
    換著猜答案，看會不會被擋成「重複」來試出答案（審查 A1）。題幹與選項一樣、答案不一樣＝其中一題是錯的，一樣擋。"""
    text = "\x1f".join([str(item.get("kind") or ""), grade.norm_space(item.get("stem"))] +
                       [grade.norm_space(c) for c in item.get("choices") or []])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def lint(item: dict, bank: Dict[str, dict], origin: str, item_id: str = "") -> List[Tuple[str, str]]:
    out: List[Tuple[str, str]] = []
    kind = item.get("kind")
    stem = str(item.get("stem") or "")
    choices = item.get("choices") or []
    ans = item.get("answer")

    def add(code, severity):
        if code not in [c for c, _ in out]:
            out.append((code, severity))

    if not ans or (kind == "choice" and not isinstance(ans.get("index"), int)) or \
            (kind == "multi" and not ans.get("indexes")) or (kind == "tf" and not isinstance(ans.get("value"), bool)) or \
            (kind == "num" and not isinstance(ans.get("value"), (int, float))):
        add("no_answer", BLOCK)
    if kind == "text" and not [a for a in (ans or {}).get("accept") or [] if grade.norm_text(a)]:
        add("no_answer", BLOCK)
    if kind == "self" and not str((ans or {}).get("back") or "").strip():
        add("no_answer", BLOCK)
    if kind in ("choice", "multi"):
        if ans and ans.get("bad"):
            add("answer_not_in_choices", BLOCK)
        normed = [grade.norm_text(c) for c in choices]
        if len(set(normed)) != len(normed):
            add("dup_choices", BLOCK)
        if len(choices) < 3:
            add("few_choices", BLOCK)
        if len(choices) > 6:
            add("many_choices", BLOCK)
        if any(ALL_OF_ABOVE_RE.search(c) for c in choices):
            add("all_of_above", BLOCK)
        if kind == "choice" and ans and isinstance(ans.get("index"), int) and len(choices) >= 3 \
                and ans["index"] < len(choices):
            right = len(choices[ans["index"]])
            others = [len(c) for i, c in enumerate(choices) if i != ans["index"]]
            if others and right > 1.5 * max(others):
                add("longest_is_correct", WARN)
    if len(stem) > STEM_MAX or any(len(c) > CHOICE_MAX for c in choices):
        add("too_long", BLOCK)
    if NEGATIVE_RE.search(stem) and not EMPHASIS_RE.search(stem):
        add("negative_stem", WARN)
    # 題幹含答案：短答的接受清單、選擇題的正解文字（短於 2 字的不算）
    stem_n = grade.norm_text(stem)
    needles = []
    if kind == "text":
        needles = list((ans or {}).get("accept") or [])
    elif kind == "choice" and ans and isinstance(ans.get("index"), int) and ans["index"] < len(choices):
        needles = [choices[ans["index"]]]
    if any(len(grade.norm_text(n)) >= 2 and grade.norm_text(n) in stem_n for n in needles):
        add("stem_has_answer", BLOCK)
    # 雙解比對：check 用同一個評分函式評
    check = item.get("check")
    if kind != "self" and "no_answer" not in [c for c, _ in out]:
        if check in (None, ""):
            add("no_check", BLOCK if origin == "ai" else WARN)
        elif not grade.grade(item, check).ok:
            add("check_mismatch", BLOCK)
    if not item.get("bloom"):
        add("bloom_missing", WARN)
    if not item.get("level"):
        add("level_missing", WARN)
    h = item_hash(item)
    if any(other.get("hash") == h for oid, other in bank.items() if oid != item_id):
        add("dup_item", BLOCK)
    return out


def blocking(codes) -> List[str]:
    return [c for c, s in codes if s == BLOCK]


def warnings(codes) -> List[str]:
    return [c for c, s in codes if s == WARN]


def reason(code: str) -> str:
    return REASONS.get(code, code)
