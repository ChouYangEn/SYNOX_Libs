"""課程、單元、概念（v0 的概念只是單元底下的標籤，還沒有前置關係）。全部在 store:courses。"""
from __future__ import annotations

from typing import List, Optional

from . import model, policy
from .errors import Locked, Refused
from .store import Docs, next_id

TITLE_MAX = 120


def _clean(text, what: str, limit: int = TITLE_MAX, required: bool = True) -> str:
    text = " ".join(str(text or "").split())
    if required and not text:
        raise Refused(f"要給{what}。", "bad_input")
    if len(text) > limit:
        raise Refused(f"{what}最多 {limit} 個字。", "bad_input")
    return text


def _cats(text) -> List[str]:
    try:
        return policy.parse_cats(text)
    except ValueError as e:
        raise Refused(str(e), "bad_input")


def find_course(docs: Docs, ref) -> dict:
    """c1 或課名（完全相同，不分大小寫）→ {"id": …, **course}。沒給而且只有一門課＝那一門。"""
    courses = docs.courses["courses"]
    ref = str(ref or "").strip()
    if not ref:
        active = [cid for cid, c in courses.items() if c.get("status") != "archived"]
        if len(active) == 1:
            return {"id": active[0], **courses[active[0]]}
        raise Refused("有好幾門課（或還沒有課）：請指定 course=（/mentor_courses 看編號）。", "need_course")
    if ref in courses:
        return {"id": ref, **courses[ref]}
    for cid, c in courses.items():
        if c.get("title", "").casefold() == ref.casefold():
            return {"id": cid, **c}
    raise Refused("找不到這門課（/mentor_courses 看編號）。", "not_found")


def find_unit(docs: Docs, ref, course_ref=None) -> dict:
    units = docs.courses["units"]
    ref = str(ref or "").strip()
    if ref in units:
        return {"id": ref, **units[ref]}
    if ref:
        course_id = find_course(docs, course_ref)["id"] if course_ref else None
        hits = [uid for uid, u in units.items() if u.get("title", "").casefold() == ref.casefold()
                and (course_id is None or u.get("course") == course_id)]
        if len(hits) == 1:
            return {"id": hits[0], **units[hits[0]]}
    raise Refused("找不到這個單元（/mentor_outline 看編號）。", "not_found")


def add_course(docs: Docs, values: dict, t: int, locks=()) -> dict:
    title = _clean(values.get("title"), "課名")
    level = str(values.get("level") or "beginner").strip().lower()
    if level not in model.LEVELS:
        raise Refused("程度只能是 beginner／intermediate／advanced。", "bad_input")
    cats = _cats(values.get("cat"))
    hit = policy.locked(locks, {"cat": cats})
    if hit:
        raise Locked(hit)
    minutes = values.get("minutes")
    course = {"title": title, "goal": _clean(values.get("goal"), "目標", 300, required=False), "level": level,
              "lang": _clean(values.get("lang") or "zh-TW", "語言", 16), "created": int(t), "status": "active",
              "units": [], "deadline": values.get("deadline") or None, "cat": cats, "strict": None,
              "minutes": int(minutes) if str(minutes or "").isdigit() else None}
    for c in docs.courses["courses"].values():
        if c.get("title", "").casefold() == title.casefold() and c.get("status") != "archived":
            raise Refused("已經有同名的課了。", "duplicate")
    docs.touch("store", "courses")
    cid = next_id(docs.store, "course", "c")
    docs.courses["courses"][cid] = course
    return {"id": cid, **course}


def add_unit(docs: Docs, values: dict, locks=()) -> dict:
    course = find_course(docs, values.get("course"))
    title = _clean(values.get("title"), "單元名稱")
    cats = _cats(values.get("cat"))
    hit = policy.locked(locks, course, {"cat": cats})
    if hit:
        raise Locked(hit)
    objectives = [o.strip() for o in str(values.get("objectives") or "").replace("\n", ";").split(";") if o.strip()]
    order = values.get("order")
    units = docs.courses["units"]
    existing = [units[u] for u in docs.courses["courses"][course["id"]]["units"] if u in units]
    unit = {"course": course["id"], "title": title, "objectives": objectives[:20],
            "order": int(order) if str(order or "").isdigit() else len(existing) + 1,
            "concepts": [], "cat": cats, "strict": None}
    docs.touch("store", "courses")
    uid = next_id(docs.store, "unit", "u")
    units[uid] = unit
    docs.courses["courses"][course["id"]]["units"].append(uid)
    return {"id": uid, **unit}


def add_concept(docs: Docs, values: dict, locks=()) -> dict:
    unit = find_unit(docs, values.get("unit"))
    hit = unit_lock(docs, unit["id"], locks)
    if hit:
        raise Locked(hit)
    name = _clean(values.get("name"), "概念名稱", 80)
    concepts = docs.courses["concepts"]
    for kid in unit.get("concepts") or []:
        if concepts.get(kid, {}).get("name", "").casefold() == name.casefold():
            raise Refused("這個單元已經有同名的概念了。", "duplicate")
    concept = {"course": unit["course"], "unit": unit["id"], "name": name,
               "desc": _clean(values.get("desc"), "說明", 300, required=False), "prereq": []}
    docs.touch("store", "courses")
    kid = next_id(docs.store, "concept", "k")
    concepts[kid] = concept
    docs.courses["units"][unit["id"]]["concepts"].append(kid)
    return {"id": kid, **concept}


def resolve_concepts(docs: Docs, unit_id: str, text) -> List[str]:
    """「k1, 等加速度」→ 這個單元的概念 id；不認得的丟 Refused。"""
    concepts = docs.courses["concepts"]
    mine = docs.courses["units"].get(unit_id, {}).get("concepts") or []
    out = []
    for part in [p.strip() for p in str(text or "").replace("，", ",").replace("、", ",").split(",") if p.strip()]:
        hit = part if part in mine else next((k for k in mine if concepts.get(k, {}).get("name", "").casefold()
                                              == part.casefold()), None)
        if hit is None:
            raise Refused(f"這個單元沒有「{part[:20]}」這個概念（先 /mentor_concept_add）。", "not_found")
        if hit not in out:
            out.append(hit)
    return out


def units_of(docs: Docs, course_id: str) -> List[dict]:
    units = docs.courses["units"]
    ids = docs.courses["courses"].get(course_id, {}).get("units") or []
    rows = [{"id": u, **units[u]} for u in ids if u in units]
    return sorted(rows, key=lambda u: (u.get("order") or 0, u["id"]))


def unit_lock(docs: Docs, unit_id: Optional[str], locks) -> List[str]:
    unit = docs.courses["units"].get(unit_id or "", {})
    course = docs.courses["courses"].get(unit.get("course") or "", {})
    return policy.locked(locks, course, unit)


def remove_course(docs: Docs, course_id: str, with_log: bool) -> dict:
    """刪整門課（DANGER，只給本人）：它的單元、概念、題、卡片；紀錄照 with_log 決定要不要一起刪。"""
    course = docs.courses["courses"].get(course_id)
    if course is None:
        raise Refused("找不到這門課。", "not_found")
    docs.touch("courses", "items", "cards", "store")
    unit_ids = set(course.get("units") or [])
    for uid in unit_ids:
        for kid in docs.courses["units"].get(uid, {}).get("concepts") or []:
            docs.courses["concepts"].pop(kid, None)
        docs.courses["units"].pop(uid, None)
    gone = [q for q, it in docs.items.items() if it.get("course") == course_id]
    for q in gone:
        docs.items.pop(q, None)
        docs.cards.pop(q, None)
    docs.courses["courses"].pop(course_id, None)
    session = docs.store.get("session")
    if session and (session.get("course") == course_id or set(session.get("queue") or []) & set(gone)):
        docs.store["session"] = None
    removed_log = 0
    if with_log:
        docs.touch("log")
        before = len(docs.log["recent"])
        docs.log["recent"] = [r for r in docs.log["recent"] if r.get("c") != course_id]
        removed_log = before - len(docs.log["recent"])
    return {"title": course.get("title", ""), "units": len(unit_ids), "items": len(gone), "log": removed_log}
