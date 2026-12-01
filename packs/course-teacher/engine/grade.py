"""規則評分（PLAN 第 11 節的 v0 題型）：grade(item, given) → Result。純函式，同一個輸入永遠同一個結果。

題型：choice 單選、multi 複選、tf 是非、num 數值（相對／絕對誤差；v0 不檢查單位，數字後面的單位字樣忽略）、
text 短答（接受清單＋正規化＋短距離筆誤）、self 自評卡（不評分，由本人按）。不收正規表示式、不用 eval。"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import List, Optional

TRUE_WORDS = ("對", "是", "正確", "o", "○", "true", "t", "yes", "y", "1", "√", "✓", "✔")
FALSE_WORDS = ("錯", "否", "不對", "錯誤", "x", "×", "✗", "✘", "false", "f", "no", "n", "0")
LETTERS = "ABCDEFGHIJ"
DEFAULT_TOL_REL = 0.01
NUM_RE = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?")
TIMES_TEN_RE = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+))\s*[x*·]\s*10\s*\^?\s*\(?\s*([-+]?\d+)\s*\)?")
FRACTION_RE = re.compile(r"^\s*([-+]?\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)(?![\d.])")
PUNCT_RE = re.compile(r"[\s\.,，。、;；:：!！?？'\"“”‘’`()（）\[\]［］{}「」『』<>《》\-_—–~～/\\|]+")
SUPERSCRIPT = ("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")         # 上標數字 → 一般數字（str.maketrans 的兩個參數）
SUPERSCRIPT_RE = re.compile(r"[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+")   # 10³ 要先變成 10^3（NFKC 會把它變成 103）


@dataclass
class Result:
    ok: bool
    score: float
    err: Optional[str] = None       # typo（短答筆誤，算對）、near（數值接近）、partial（複選部分對）、format（看不懂）
    detail: str = ""


def nfkc(text) -> str:
    return unicodedata.normalize("NFKC", str(text or ""))


def norm_text(text) -> str:
    """短答與比對用的正規化：NFKC（全形→半形）、小寫、拿掉空白與標點。"""
    return PUNCT_RE.sub("", nfkc(text).casefold())


def norm_space(text) -> str:
    """去重、題幹比對用：NFKC、小寫、空白壓成一個。"""
    return " ".join(nfkc(text).casefold().split())


# ── 數值 ────────────────────────────────────────────────────────────────

def parse_number(text) -> Optional[float]:
    """全形、千分位、科學記號（2.5e3、2.5×10^3、2.5·10³）、分數（1/3）、各種負號；後面的單位字樣忽略。看不懂回 None。"""
    raw = SUPERSCRIPT_RE.sub(lambda m: "^" + m.group(0).translate(str.maketrans(*SUPERSCRIPT)), str(text or ""))
    s = nfkc(raw).strip()
    s = s.replace("−", "-").replace("–", "-").replace("—", "-").replace("×", "x").replace("＊", "*")
    s = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", s)
    s = s.lower()
    m = TIMES_TEN_RE.match(s)
    if m:
        try:
            return float(m.group(1)) * (10.0 ** int(m.group(2)))
        except (ValueError, OverflowError):
            return None
    m = FRACTION_RE.match(s)
    if m:
        den = float(m.group(2))
        return None if den == 0 else float(m.group(1)) / den
    m = NUM_RE.match(s.strip())
    if not m:
        return None
    try:
        value = float(m.group(0))
    except (ValueError, OverflowError):
        return None
    return value if value == value and abs(value) != float("inf") else None


def num_close(x: float, answer: dict) -> bool:
    v = float(answer["value"])
    tol_rel, tol_abs = answer.get("tol_rel"), answer.get("tol_abs")
    if tol_rel is None and tol_abs is None:
        tol_rel = DEFAULT_TOL_REL
    allowed = max(float(tol_abs or 0.0), float(tol_rel or 0.0) * abs(v))
    return abs(x - v) <= allowed + 1e-12


def num_near(x: float, answer: dict) -> bool:
    """差得不多（容許誤差的 5 倍內，或相對誤差 10% 內）：gentle 嚴格度給「接近了」的回饋用。"""
    v = float(answer["value"])
    tol_rel, tol_abs = answer.get("tol_rel"), answer.get("tol_abs")
    if tol_rel is None and tol_abs is None:
        tol_rel = DEFAULT_TOL_REL
    allowed = max(float(tol_abs or 0.0), float(tol_rel or 0.0) * abs(v))
    return abs(x - v) <= max(5 * allowed, 0.1 * abs(v))


# ── 選擇、是非 ───────────────────────────────────────────────────────────

def parse_choice(text, choices: List[str]) -> Optional[int]:
    """A／a／1／選項原文 → 第幾個（從 0 算）。"""
    s = nfkc(text).strip()
    if not s:
        return None
    up = s.upper().rstrip(".)、")
    if len(up) == 1 and up in LETTERS[:len(choices)]:
        return LETTERS.index(up)
    if up.isdigit() and 1 <= int(up) <= len(choices):
        return int(up) - 1
    target = norm_text(s)
    for i, c in enumerate(choices):
        if target and norm_text(c) == target:
            return i
    return None


def parse_multi(text, choices: List[str]) -> Optional[List[int]]:
    s = nfkc(text).strip()
    parts = [p for p in re.split(r"[\s,，、;；/]+", s) if p]
    if len(parts) == 1 and len(parts[0]) > 1 and all(ch.upper() in LETTERS[:len(choices)] for ch in parts[0]):
        parts = list(parts[0])                                           # "AC" → A、C
    out = []
    for p in parts:
        i = parse_choice(p, choices)
        if i is None:
            return None
        if i not in out:
            out.append(i)
    return sorted(out) if out else None


def parse_tf(text) -> Optional[bool]:
    s = nfkc(text).strip().casefold().rstrip("。.!！")
    if s in TRUE_WORDS:
        return True
    if s in FALSE_WORDS:
        return False
    return None


# ── 短答 ────────────────────────────────────────────────────────────────

def edit_distance(a: str, b: str, limit: int = 2) -> int:
    """Levenshtein（超過 limit 就提早停，回 limit+1）。"""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
        if min(cur) > limit:
            return limit + 1
        prev = cur
    return prev[-1]


# ── 主函式 ──────────────────────────────────────────────────────────────

def grade(item: dict, given) -> Result:
    kind, ans = item.get("kind"), item.get("answer") or {}
    if kind == "choice":
        i = parse_choice(given, item.get("choices") or [])
        if i is None:
            return Result(False, 0.0, "format", "看不懂選哪一個")
        return Result(i == ans.get("index"), 1.0 if i == ans.get("index") else 0.0)
    if kind == "multi":
        picked = parse_multi(given, item.get("choices") or [])
        if picked is None:
            return Result(False, 0.0, "format", "看不懂選了哪些")
        right = set(ans.get("indexes") or [])
        n = max(1, len(right))
        hit, wrong = len(set(picked) & right), len(set(picked) - right)
        score = max(0.0, hit / n - wrong / n)
        ok = set(picked) == right
        return Result(ok, 1.0 if ok else round(score, 4), None if ok else ("partial" if score > 0 else None))
    if kind == "tf":
        b = parse_tf(given)
        if b is None:
            return Result(False, 0.0, "format", "請答「對」或「錯」")
        return Result(b == ans.get("value"), 1.0 if b == ans.get("value") else 0.0)
    if kind == "num":
        x = parse_number(given)
        if x is None:
            return Result(False, 0.0, "format", "看不懂這個數字")
        if num_close(x, ans):
            return Result(True, 1.0)
        return Result(False, 0.0, "near" if num_near(x, ans) else None)
    if kind == "text":
        g = norm_text(given)
        if not g:
            return Result(False, 0.0, "format", "沒有寫答案")
        accept = [norm_text(a) for a in ans.get("accept") or [] if norm_text(a)]
        if g in accept:
            return Result(True, 1.0)
        near = int(ans.get("near", 1) or 0)
        if near and any(len(a) >= 6 and edit_distance(g, a, near) <= near for a in accept):
            return Result(True, 1.0, "typo", "有一點筆誤")
        return Result(False, 0.0)
    if kind == "self":
        return Result(False, 0.0, "self", "自評卡由本人評")
    return Result(False, 0.0, "format", "不認得的題型")


def canonical_answer(item: dict) -> str:
    """答案的標準寫法（去重雜湊、給人看的正解）。"""
    kind, ans = item.get("kind"), item.get("answer") or {}
    choices = item.get("choices") or []
    if kind == "choice" and isinstance(ans.get("index"), int) and ans["index"] < len(choices):
        return f"{LETTERS[ans['index']]}. {choices[ans['index']]}"
    if kind == "multi":
        return "、".join(f"{LETTERS[i]}. {choices[i]}" for i in ans.get("indexes") or [] if i < len(choices))
    if kind == "tf":
        return "對" if ans.get("value") else "錯"
    if kind == "num":
        v = ans.get("value")
        text = f"{v:g}" if isinstance(v, (int, float)) else str(v)
        return text + (f" {ans['unit']}" if ans.get("unit") else "")
    if kind == "text":
        return str((ans.get("accept") or [""])[0])
    if kind == "self":
        return str(ans.get("back") or "")
    return ""
