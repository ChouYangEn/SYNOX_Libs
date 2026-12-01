"""v0 的排程：固定階梯（PLAN 第 12.2 節；Q4）。v1 換 FSRS-6（資料遷移 2→3）。

- 間隔階梯（天）：1, 3, 7, 16, 35, 80, 180。卡片的 step＝這次排的是第幾階（從 0 算）。
- again：回第 0 階（明天）、lapses+1（已經在複習的卡才算）；hard：停在同一階、間隔×1.2；good：上一階；easy：上兩階。
- 到期＝那個學習日的開始；最快也是下一個學習日（同一個學習日不會到期兩次）。"""
from __future__ import annotations

from datetime import timedelta
from typing import Optional

from . import clock

LADDER = (1, 3, 7, 16, 35, 80, 180)
AGAIN, HARD, GOOD, EASY = 1, 2, 3, 4
RATINGS = {"again": AGAIN, "hard": HARD, "good": GOOD, "easy": EASY}


def review(card: Optional[dict], rating: int, t: int, day_starts_at: int = 4) -> dict:
    card = dict(card or {"sched": "ladder", "step": -1, "ivl": 0, "reps": 0, "lapses": 0, "state": "new"})
    step = int(card.get("step", -1))
    top = len(LADDER) - 1
    was_review = card.get("state") in ("review", "relearning")
    if rating == AGAIN:
        step, ivl = 0, LADDER[0]
        if was_review:
            card["lapses"] = int(card.get("lapses") or 0) + 1
        card["state"] = "relearning" if was_review else "learning"
    elif rating == HARD:
        step = max(step, 0)
        base = card.get("ivl") or LADDER[step]
        ivl = max(1, int(round(float(base) * 1.2)))
        card["state"] = "review" if was_review else "learning"
    elif rating == GOOD:
        step = min(step + 1, top)
        ivl = LADDER[step]
        card["state"] = "review"
    elif rating == EASY:
        step = min(step + 2, top)
        ivl = LADDER[step]
        card["state"] = "review"
    else:
        raise ValueError(f"rating {rating!r}")
    day = clock.learning_day(t, day_starts_at) + timedelta(days=int(ivl))
    card.update({"sched": "ladder", "step": step, "ivl": int(ivl), "due": clock.day_start(day, day_starts_at),
                 "reps": int(card.get("reps") or 0) + 1, "last": int(t)})
    return card


def rating_of(ok: bool, tries: int, assist: str = "none") -> int:
    """作答 → 等級（PLAN 第 12.1 節的 v0 子集）：錯＝again；第一次就對＝good；錯過再對、或有協助＝hard。v0 不自動給 easy。"""
    if not ok:
        return AGAIN
    if tries > 1 or assist != "none":
        return HARD
    return GOOD
