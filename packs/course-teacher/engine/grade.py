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
FRACTION_RE = re.compile(r"^\s*([-+]?\d+(?:\.\d+)?)\s*/\s*([-+]?\d+(?:\.\d+)?)(?![\d.])")
POWER_RE = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+))\s*\^\s*\(?\s*([-+]?\d+)\s*\)?")   # 10^-3、2^10
# 數字後面剩下的字如果是這些開頭＝其實是數字的一部分但看不懂（1,5、2x10、1/-2 以外的寫法、5-3、1.2.3）→ 看不懂，不要悄悄只取前半段
BAD_TAIL_RE = re.compile(r"^(?:[\d.,/^]|[x*·]\s*[-+]?\d|e[-+]?\d|[-+]\s*\d)")
VULGAR_RE = re.compile("[¼-¾⅐-⅞]")   # ½ ¼ ⅓…：NFKC 變成 1⁄2（分數斜線），先隔開再換成 /
# 短答比對時要留著的符號：數字前面的負號、數字中間的小數點與分數線（-5≠5、1.5≠15、1/2≠12）
KEEP_RE = re.compile(r"(?<![0-9a-z])-(?=\d)|(?<=\d)[./](?=\d)")
KEEP = {"-": "", ".": "", "/": ""}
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
    s = nfkc(text).casefold().replace("−", "-")
    return PUNCT_RE.sub("", KEEP_RE.sub(lambda m: KEEP[m.group(0)], s))


def norm_space(text) -> str:
    """去重、題幹比對用：NFKC、小寫、空白壓成一個。"""
    return " ".join(nfkc(text).casefold().split())


# ── 數值 ────────────────────────────────────────────────────────────────

def parse_number(text) -> Optional[float]:
    """全形、千分位、科學記號（2.5e3、2.5×10^3、2.5·10³、10^-3、10⁻³）、分數（1/3、1/-2、½）、各種負號；後面的單位字樣忽略。
    看不懂回 None——數字後面剩下的東西看起來還是數字（1,5、2x10、5-3）也算看不懂，不悄悄只取前半段。"""
    raw = VULGAR_RE.sub(lambda m: " " + nfkc(m.group(0)), str(text or ""))
    raw = SUPERSCRIPT_RE.sub(lambda m: "^" + m.group(0).translate(str.maketrans(*SUPERSCRIPT)), raw)
    s = nfkc(raw).strip()
    s = s.replace("−", "-").replace("–", "-").replace("—", "-").replace("×", "x").replace("＊", "*").replace("⁄", "/")
    s = re.sub(r"(?<=\d),(?=\d{3}(?:\D|$))", "", s)
    s = s.lower().strip()
    value = None
    try:
        m = TIMES_TEN_RE.match(s)
        if m:
            value = float(m.group(1)) * (10.0 ** int(m.group(2)))
        if m is None:
            m = POWER_RE.match(s)
            if m:
                exp = int(m.group(2))
                value = None if abs(exp) > 400 else float(m.group(1)) ** exp
        if m is None:
            m = FRACTION_RE.match(s)
            if m:
                den = float(m.group(2))
                value = None if den == 0 else float(m.group(1)) / den
        if m is None:
            m = NUM_RE.match(s)
            if m:
                value = float(m.group(0))
    except (ValueError, OverflowError, ZeroDivisionError):
        return None
    if m is None or value is None or isinstance(value, complex):
        return None
    if BAD_TAIL_RE.match(s[m.end():].strip()):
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
    """A／a／1／選項原文 → 第幾個（從 0 算）。字母一律是位置（按鈕送的也是字母）；
    數字：選項裡有一模一樣的數字就是那個選項，選項有數字但對不上＝看不懂，選項都不是數字才當第幾個。"""
    s = nfkc(text).strip()
    if not s:
        return None
    up = s.upper().rstrip(".)、")
    if len(up) == 1 and up in LETTERS[:len(choices)]:
        return LETTERS.index(up)
    target = norm_text(s)
    if up.isdigit():
        # 選項本身就是數字（例 2、3、1）：打「2」是選「2」那個選項，不是第 2 個；選項都不是數字時才當位置
        hits = [i for i, c in enumerate(choices) if norm_text(c) == target]
        if hits:
            return hits[0]
        if any(norm_text(c).isdigit() for c in choices):
            return None
        if 1 <= int(up) <= len(choices):
            return int(up) - 1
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


def typo_ok(accepted: str) -> bool:
    """筆誤容忍只給拼音文字的字（6 個字母以上、全部是字母、沒有數字與漢字）：
    123457≠123456、交感神經系統≠副交感神經系統這種差一個字就是另一個答案的，一律不容忍。"""
    return len(accepted) >= 6 and all(ch.isalpha() and ord(ch) < 0x2E80 for ch in accepted)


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
        if near and any(typo_ok(a) and edit_distance(g, a, near) <= near for a in accept):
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
