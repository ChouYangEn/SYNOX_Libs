"""統計與精熟（PLAN 第 12.5 節的 v0：滾動正確率）。只算第一次作答（本場最後的重出不算）。

精熟（v0）：一個概念最近 8 次**無協助**的作答，越新權重越高的正確率 ≥ 0.8，而且至少 3 題不同的題、跨 2 個學習日。
自評卡不算精熟證據（PLAN 第 11.7 節）。"""
from __future__ import annotations

from datetime import timedelta
from typing import Dict, List, Optional

from . import clock, courses
from .store import Docs

WINDOW = 8
THRESHOLD = 0.8


def counted(rows: List[dict]) -> List[dict]:
    return [r for r in rows if not r.get("retry")]


def mastery(docs: Docs) -> Dict[str, dict]:
    """每個概念：{"rate", "n", "items", "days", "mastered"}。"""
    per: Dict[str, List[dict]] = {}
    for r in counted(docs.log["recent"]):
        if r.get("assist", "none") != "none" or r.get("grader") == "self":
            continue
        for k in r.get("k") or []:
            per.setdefault(k, []).append(r)
    out = {}
    for k, rows in per.items():
        last = rows[-WINDOW:]
        weights = list(range(1, len(last) + 1))
        rate = sum(w * (1 if r.get("ok") else 0) for w, r in zip(weights, last)) / float(sum(weights))
        items = {r.get("q") for r in last}
        days = {r.get("day") for r in last}
        out[k] = {"rate": round(rate, 3), "n": len(last), "items": len(items), "days": len(days),
                  "mastered": rate >= THRESHOLD and len(items) >= 3 and len(days) >= 2}
    return out


def course_progress(docs: Docs, course_id: str, ms: Optional[Dict[str, dict]] = None) -> dict:
    ms = mastery(docs) if ms is None else ms
    concepts = [k for k, c in docs.courses["concepts"].items() if c.get("course") == course_id]
    return {"mastered": sum(1 for k in concepts if (ms.get(k) or {}).get("mastered")), "total": len(concepts)}


def by_unit(docs: Docs, course_id: str, t: int) -> List[dict]:
    s = docs.settings
    today = clock.learning_day(t, s["day_starts_at"])
    ends = {"tomorrow": clock.day_start(today + timedelta(days=2), s["day_starts_at"]),
            "after": clock.day_start(today + timedelta(days=3), s["day_starts_at"])}
    start_tomorrow = clock.day_start(today + timedelta(days=1), s["day_starts_at"])
    rows = counted(docs.log["recent"])
    out = []
    for unit in courses.units_of(docs, course_id):
        mine = [r for r in rows if r.get("u") == unit["id"]]
        items = [q for q, it in docs.items.items() if it.get("unit") == unit["id"] and it.get("status") == "active"]
        learned = [q for q in items if q in docs.cards]
        due = [int(docs.cards[q].get("due") or 0) for q in learned]
        out.append({"id": unit["id"], "title": unit.get("title", ""), "answered": len(mine),
                    "correct": sum(1 for r in mine if r.get("ok")),
                    "rate": round(sum(1 for r in mine if r.get("ok")) / len(mine), 3) if mine else None,
                    "items": len(items), "learned": len(learned),
                    "due_tomorrow": sum(1 for d in due if start_tomorrow <= d < ends["tomorrow"]),
                    "due_after": sum(1 for d in due if ends["tomorrow"] <= d < ends["after"])})
    return out
