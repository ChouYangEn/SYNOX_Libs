"""每日計畫（PLAN 第 12.4 節的 v0 子集）：到期的複習（最早到期的先）＋新題（新題每日上限），穿插（同一概念不連續超過 2 題），
用這個人每題的平均秒數估時間。被類別鎖鎖住的課與單元一律不算、不出。"""
from __future__ import annotations

from typing import Dict, List, Optional

from . import clock, courses
from .store import Docs

BLOOM_ORDER = {"remember": 0, "understand": 1, "apply": 2, "analyze": 3, "evaluate": 4, "create": 5}
DEFAULT_SECONDS = 40


def _open_units(docs: Docs, locks) -> set:
    return {uid for uid in docs.courses["units"] if not courses.unit_lock(docs, uid, locks)}


def _in_scope(item: dict, course_id: Optional[str], unit_id: Optional[str]) -> bool:
    return (course_id is None or item.get("course") == course_id) and (unit_id is None or item.get("unit") == unit_id)


def today_counts(docs: Docs, t: int) -> Dict[str, int]:
    day = clock.day_key(t, docs.settings["day_starts_at"])
    daily = docs.log["daily"].get(day) or {}
    return {"done": int(daily.get("n") or 0), "new_done": int(daily.get("new") or 0),
            "reviews_done": int(daily.get("n") or 0) - int(daily.get("new") or 0)}


def due_ids(docs: Docs, t: int, locks=(), course_id=None, unit_id=None) -> List[str]:
    open_units = _open_units(docs, locks)
    rows = []
    for q, card in docs.cards.items():
        item = docs.items.get(q)
        if not item or item.get("status") != "active" or item.get("unit") not in open_units:
            continue
        if card.get("state") == "suspended" or not _in_scope(item, course_id, unit_id):
            continue
        if int(card.get("due") or 0) <= t:
            rows.append((int(card.get("due") or 0), q))
    return [q for _, q in sorted(rows)]


def new_ids(docs: Docs, locks=(), course_id=None, unit_id=None) -> List[str]:
    open_units = _open_units(docs, locks)
    course_rows = docs.courses["courses"]
    unit_rows = docs.courses["units"]
    rows = []
    for q, item in docs.items.items():
        if item.get("status") != "active" or q in docs.cards or item.get("unit") not in open_units:
            continue
        if not _in_scope(item, course_id, unit_id):
            continue
        course = course_rows.get(item.get("course"), {})
        unit = unit_rows.get(item.get("unit"), {})
        rows.append(((course.get("created") or 0, item.get("course") or "", unit.get("order") or 0,
                      BLOOM_ORDER.get(item.get("bloom"), 2), item.get("created") or 0, q), q))
    return [q for _, q in sorted(rows)]


def seconds_per_item(docs: Docs) -> float:
    recent = [r for r in docs.log["recent"][-50:] if r.get("ms")]
    if not recent:
        return float(DEFAULT_SECONDS)
    ms = sorted(int(r["ms"]) for r in recent)
    middle = ms[len(ms) // 2]
    return max(5.0, min(300.0, middle / 1000.0))


def interleave(ids: List[str], items: Dict[str, dict], max_run: int = 2) -> List[str]:
    """同一個概念（沒有概念＝同一個單元）盡量不連續超過 max_run 題；做不到就照原順序。"""
    def key(q):
        it = items.get(q) or {}
        return tuple(it.get("concepts") or []) or (it.get("unit"),)

    pending = list(ids)
    out: List[str] = []
    while pending:
        run_key = key(out[-1]) if out else None
        run = 0
        for q in reversed(out):
            if key(q) == run_key:
                run += 1
            else:
                break
        pick = next((q for q in pending if run < max_run or key(q) != run_key), pending[0])
        pending.remove(pick)
        out.append(pick)
    return out


def summary(docs: Docs, t: int, locks=()) -> dict:
    s = docs.settings
    done = today_counts(docs, t)
    due = due_ids(docs, t, locks)
    fresh = new_ids(docs, locks)
    reviews = due[:max(0, int(s["max_reviews_per_day"]) - done["reviews_done"])]
    new_left = max(0, int(s["new_per_day"]) - done["new_done"])
    new = fresh[:new_left]
    secs = seconds_per_item(docs)
    budget = int(s["minutes_per_day"]) * 60
    # 時間預算：超過先砍新題，再把複習延到明天（保留最早到期的）
    while new and (len(reviews) + len(new)) * secs > budget:
        new.pop()
    while reviews and len(reviews) * secs > budget:
        reviews.pop()
    minutes = int(round((len(reviews) + len(new)) * secs / 60.0)) if (reviews or new) else 0
    return {"day": clock.day_key(t, s["day_starts_at"]), "due": len(reviews), "due_all": len(due), "new": len(new),
            "new_available": len(fresh), "minutes": max(minutes, 1) if (reviews or new) else 0,
            "done_today": done["done"], "review_ids": reviews, "new_ids": new}


def build_queue(docs: Docs, t: int, mode: str = "mixed", n: Optional[int] = None, course_id=None, unit_id=None,
                locks=()) -> List[str]:
    s = docs.settings
    done = today_counts(docs, t)
    reviews = due_ids(docs, t, locks, course_id, unit_id)[:max(0, int(s["max_reviews_per_day"]) - done["reviews_done"])]
    fresh = new_ids(docs, locks, course_id, unit_id)
    new = fresh[:max(0, int(s["new_per_day"]) - done["new_done"])]
    if mode == "review":
        new = []
    elif mode == "new":
        reviews = []
        if not new and fresh and n:
            new = fresh[:n]              # 本人主動要新題：今天的新題用完了也照給（指定了幾題）
    picked = reviews + new
    if n is None:
        secs = seconds_per_item(docs)
        cap = max(1, int(int(s["minutes_per_day"]) * 60 // secs))
        picked = picked[:cap]
    else:
        picked = picked[:max(0, int(n))]
    return interleave(picked, docs.items)
