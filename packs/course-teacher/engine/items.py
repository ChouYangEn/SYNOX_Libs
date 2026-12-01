"""題庫：加題、改題、作保、刪題、列草稿（store:items）。

一題交進來就跑 lint：沒有 block＝直接進這個人自己的題庫（status active；AI 出的標 origin ai）；有 block＝草稿區（draft），
附原因。本人 approve 只能蓋過 lint.HUMAN_OVERRIDABLE 那幾項（ADR-0017 #5）。"""
from __future__ import annotations

import re
from typing import Dict, List, Optional

from . import courses, grade, lint, model
from .errors import Locked, Refused
from .store import Docs, next_id

EDITABLE = ("concepts", "kind", "stem", "choices", "answer", "accept", "tol", "explain", "bloom", "level", "check")


def split_list(text) -> List[str]:
    """選項、接受清單：一行一個，或用 | 分開。"""
    s = str(text or "")
    parts = s.split("\n") if "\n" in s else s.split("|")
    return [" ".join(p.split()) for p in parts if p.strip()]


def parse_tol(text) -> Dict[str, Optional[float]]:
    """「2%」＝相對誤差 0.02；「0.5」＝絕對誤差 0.5；沒寫＝相對 1%。"""
    s = grade.nfkc(text).strip()
    if not s:
        return {"tol_rel": None, "tol_abs": None}
    rel = s.endswith("%")
    value = grade.parse_number(s.rstrip("%"))
    if value is None or value < 0:
        raise Refused("tol 要是數字（2% 是相對誤差、0.5 是絕對誤差）。", "bad_input")
    return {"tol_rel": value / 100.0, "tol_abs": None} if rel else {"tol_rel": None, "tol_abs": value}


def build(values: dict, base: Optional[dict] = None) -> dict:
    """指令的欄位 → 題目（answer 是結構化的規格）。base＝改題時的舊題目。格式看不懂的答案留給 lint 擋（no_answer）。"""
    item = dict(base or {})
    for key in ("kind", "stem", "explain", "check"):
        if key in values:
            item[key] = str(values[key]).strip()
    kind = str(item.get("kind") or "").strip().lower()
    if kind not in model.KINDS:
        raise Refused("題型 kind 只能是 " + "／".join(model.KINDS) + "。", "bad_input")
    item["kind"] = kind
    if not str(item.get("stem") or "").strip():
        raise Refused("要給題幹（stem）。", "bad_input")
    if "choices" in values:
        item["choices"] = split_list(values["choices"])
    if kind not in ("choice", "multi"):
        item["choices"] = None
    if "bloom" in values:
        b = str(values["bloom"]).strip().lower()
        if b and b not in model.BLOOM:
            raise Refused("bloom 只能是 " + "／".join(model.BLOOM) + "。", "bad_input")
        item["bloom"] = b or None
    if "level" in values:
        lv = str(values["level"]).strip()
        if lv and not (lv.isdigit() and 1 <= int(lv) <= 5):
            raise Refused("level 是 1～5 的難度。", "bad_input")
        item["level"] = int(lv) if lv else None
    raw = values.get("answer", None)
    if raw is None and base is not None and not ({"kind", "choices", "accept", "tol"} & set(values)):
        return item                                             # 沒動到答案
    if raw is None:
        raw = (base or {}).get("answer_raw", "")
    item["answer_raw"] = str(raw)
    item["answer"] = parse_answer(kind, str(raw), item.get("choices") or [],
                                  values.get("accept", (base or {}).get("accept_raw", "")),
                                  values.get("tol", (base or {}).get("tol_raw", "")))
    item["accept_raw"] = str(values.get("accept", (base or {}).get("accept_raw", "")) or "")
    item["tol_raw"] = str(values.get("tol", (base or {}).get("tol_raw", "")) or "")
    return item


def parse_answer(kind: str, raw: str, choices: List[str], accept, tol) -> Optional[dict]:
    raw = raw.strip()
    if kind == "choice":
        i = grade.parse_choice(raw, choices) if raw else None
        return {"type": "choice", "index": i, "bad": bool(raw) and i is None} if raw else None
    if kind == "multi":
        picked = grade.parse_multi(raw, choices) if raw else None
        return {"type": "multi", "indexes": picked or [], "bad": bool(raw) and picked is None} if raw else None
    if kind == "tf":
        b = grade.parse_tf(raw)
        return {"type": "tf", "value": b} if b is not None else None
    if kind == "num":
        x = grade.parse_number(raw)
        if x is None:
            return None
        unit = re.sub(r"^[\s\d.,+\-−eE×x*·^/⁰¹²³⁴⁵⁶⁷⁸⁹]+", "", grade.nfkc(raw)).strip()
        return {"type": "num", "value": x, "unit": unit[:20] or None, **parse_tol(tol)}
    if kind == "text":
        acc = ([raw] if raw else []) + split_list(accept)
        seen, out = set(), []
        for a in acc:
            if grade.norm_text(a) and grade.norm_text(a) not in seen:
                seen.add(grade.norm_text(a))
                out.append(a)
        return {"type": "text", "accept": out[:20], "near": 1} if out else None
    if kind == "self":
        return {"type": "self", "back": raw} if raw else None
    return None


def _apply_lint(docs: Docs, item: dict, item_id: str, origin: str) -> List:
    codes = lint.lint(item, docs.items, origin, item_id)
    item["hash"] = lint.item_hash(item)
    item["lint"] = [c for c, _ in codes]
    block = [c for c in lint.blocking(codes) if c not in (item.get("vouched") or [])]
    item["status"] = "draft" if block else "active"
    item["blocked"] = block
    return codes


def add(docs: Docs, values: dict, origin: str, t: int, locks=()) -> dict:
    unit = courses.find_unit(docs, values.get("unit"))
    hit = courses.unit_lock(docs, unit["id"], locks)
    if hit:
        raise Locked(hit)
    if len(docs.items) >= model.ITEMS_MAX:
        raise Refused(f"題庫已經有 {model.ITEMS_MAX} 題（上限）；先刪掉一些不用的題。", "full")
    item = build(values)
    item.update({"course": unit["course"], "unit": unit["id"],
                 "concepts": courses.resolve_concepts(docs, unit["id"], values.get("concepts")),
                 "origin": "ai" if origin == "ai" else "human", "created": int(t), "rev": 1, "vouched": []})
    docs.touch("store", "items")
    qid = next_id(docs.store, "item", "q")
    codes = _apply_lint(docs, item, qid, item["origin"])
    docs.items[qid] = item
    return {"id": qid, "status": item["status"], "codes": codes}


def edit(docs: Docs, qid: str, values: dict, origin: str, locks=()) -> dict:
    old = docs.items.get(str(qid or "").strip())
    if old is None:
        raise Refused("找不到這一題（/mentor_drafts 或 /mentor_outline 看編號）。", "not_found")
    qid = str(qid).strip()
    hit = courses.unit_lock(docs, old.get("unit"), locks)
    if hit:
        raise Locked(hit)
    changes = {k: v for k, v in values.items() if k in EDITABLE and v is not None}
    if not changes:
        raise Refused("要給至少一個要改的欄位（例：stem=…、answer=…）。", "bad_input")
    before = grade.canonical_answer(old)
    item = build(changes, base=old)
    if "concepts" in changes:
        item["concepts"] = courses.resolve_concepts(docs, item["unit"], changes["concepts"])
    if origin == "ai":
        item["origin"] = "ai"                                   # AI 改過的題就是 AI 出的
    item["rev"] = int(old.get("rev") or 1) + 1
    item["vouched"] = []                                        # 改過就要重新檢查（本人作保失效）
    docs.touch("items")
    codes = _apply_lint(docs, item, qid, item.get("origin", "human"))
    docs.items[qid] = item
    reset = grade.canonical_answer(item) != before
    if reset and qid in docs.cards:
        docs.touch("cards")
        docs.cards.pop(qid, None)                               # 答案改了：卡片重設（當新題）
    return {"id": qid, "status": item["status"], "codes": codes, "reset": reset}


def approve(docs: Docs, ids, t: int) -> List[dict]:
    """本人替草稿作保（只給 human）：蓋過要人判斷的 lint；結構上的錯不行。"""
    out = []
    docs.touch("items")
    for qid in [i.strip() for i in str(ids or "").replace("，", ",").split(",") if i.strip()]:
        item = docs.items.get(qid)
        if item is None:
            out.append({"id": qid, "ok": False, "why": "找不到"})
            continue
        if item.get("status") != "draft":
            out.append({"id": qid, "ok": True, "why": "已經在題庫裡"})
            continue
        hard = [c for c in item.get("blocked") or [] if c not in lint.HUMAN_OVERRIDABLE]
        if hard:
            out.append({"id": qid, "ok": False, "why": "、".join(lint.reason(c) for c in hard)})
            continue
        item["vouched"] = list(item.get("blocked") or [])
        item["blocked"] = []
        item["status"] = "active"
        item["vouched_at"] = int(t)
        out.append({"id": qid, "ok": True, "why": "本人作保，進題庫"})
    return out


def remove(docs: Docs, ids) -> List[str]:
    gone = []
    docs.touch("items", "cards", "store")
    for qid in [i.strip() for i in str(ids or "").replace("，", ",").split(",") if i.strip()]:
        if docs.items.pop(qid, None) is not None:
            docs.cards.pop(qid, None)
            gone.append(qid)
    session = docs.store.get("session")
    if session and set(gone) & (set(session.get("queue") or []) | {(session.get("cur") or {}).get("item")}):
        session["queue"] = [q for q in session.get("queue") or [] if q not in gone]
        session["retry"] = [q for q in session.get("retry") or [] if q not in gone]
        if (session.get("cur") or {}).get("item") in gone:
            session["cur"] = None
    return gone


def drafts(docs: Docs, course_id: Optional[str] = None) -> List[dict]:
    rows = [{"id": q, **it} for q, it in docs.items.items()
            if it.get("status") == "draft" and (course_id is None or it.get("course") == course_id)]
    return sorted(rows, key=lambda r: (r.get("created") or 0, r["id"]))


def active(docs: Docs) -> Dict[str, dict]:
    return {q: it for q, it in docs.items.items() if it.get("status") == "active"}
