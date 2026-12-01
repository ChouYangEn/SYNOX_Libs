"""兩條「誰說了算」的規則（ADR-0017 #13、#14）：

- 嚴格度：單元 ＞ 課 ＞ 工具預設（沒設＝往上一層找；預設 normal）。只有本人能改（bridge 的 settings 只給 human）。
- 類別鎖：課、單元標的內容類別（cat）只要有一個在鎖住的清單裡，這門課／這個單元就不能出題、不能練習。
  鎖住的清單由 bridge 從 pack.prefs 讀進來（擁有者設的），這裡只做比對。簡單的標籤規則，不是內容分類器。"""
from __future__ import annotations

import re
from typing import Iterable, List, Optional

from . import model

CAT_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,23}$")
INHERIT = ("inherit", "default", "none", "-", "")


def strictness(settings: dict, course: Optional[dict] = None, unit: Optional[dict] = None) -> str:
    for layer in (unit, course):
        value = (layer or {}).get("strict")
        if value in model.STRICTNESS:
            return value
    value = (settings or {}).get("strictness")
    return value if value in model.STRICTNESS else "normal"


def max_tries(kind: str, level: str) -> int:
    """一題最多交幾次（PLAN 第 8.3、10.1 節）：選擇、複選、是非 1 次（再選就是猜）；其他 strict 3 次、normal／gentle 2 次。"""
    if kind in ("choice", "multi", "tf", "self"):
        return 1
    return 3 if level == "strict" else 2


def parse_cats(text) -> List[str]:
    """「adult, Gambling」→ ["adult", "gambling"]；格式不對的丟 ValueError（訊息給人看）。"""
    if text is None:
        return []
    if isinstance(text, (list, tuple)):
        parts = [str(p) for p in text]
    else:
        parts = re.split(r"[\s,，、;；]+", str(text))
    out = []
    for p in parts:
        p = p.strip().lower()
        if not p:
            continue
        if not CAT_RE.match(p):
            raise ValueError("內容類別只能用小寫英數字與 -（例 adult），24 字內")
        if p not in out:
            out.append(p)
    return out


def locks_from(value) -> List[str]:
    """pack.prefs 的 courseteacher.lock（清單或逗號字串）→ 正規化的類別清單；壞掉的項目略過（不因為設定寫錯就整個不擋）。"""
    if isinstance(value, str):
        value = re.split(r"[\s,，、;；]+", value)
    out = []
    for p in value or []:
        p = str(p).strip().lower()
        if p and CAT_RE.match(p) and p not in out:
            out.append(p)
    return out


def locked(locks: Iterable[str], *layers: Optional[dict]) -> List[str]:
    """這些層（課、單元）標的類別裡，有哪些被鎖住了（空＝沒鎖）。"""
    locks = set(locks or ())
    hit = []
    for layer in layers:
        for cat in (layer or {}).get("cat") or []:
            if cat in locks and cat not in hit:
                hit.append(cat)
    return hit
