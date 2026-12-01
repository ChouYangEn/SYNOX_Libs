"""一場練習（store 主檔的 session；一個人同時只有一場）。

開一場：plan.build_queue 排好的題；一題一題出（bridge 送帶按鈕的訊息）。每一題作答結束（closed）：
排程（階梯）、寫紀錄、答錯的放到本場最後再出一次（重出不影響排程、不算統計）。
按鈕的 callback_data 帶場次 id 與 nonce（每出一題換一個），舊訊息上的按鈕對不上＝「這張卡已經過了」。"""
from __future__ import annotations

from typing import Optional

from . import attempt, clock, courses, ladder, model, plan, policy
from .errors import Locked, Refused
from .store import Docs, base36, next_id


def current(docs: Docs) -> Optional[dict]:
    return docs.store.get("session") or None


def current_item(docs: Docs):
    """(session, attempt, item)；沒有進行中的題＝(session 或 None, None, None)。"""
    session = current(docs)
    att = (session or {}).get("cur")
    if not session or not att:
        return session, None, None
    item = docs.items.get(att.get("item"))
    return session, (att if item else None), item


def strictness_for(docs: Docs, item: dict) -> str:
    unit = docs.courses["units"].get(item.get("unit") or "")
    course = docs.courses["courses"].get(item.get("course") or "")
    return policy.strictness(docs.settings, course, unit)


def start(docs: Docs, t: int, mode: str = "mixed", n: Optional[int] = None, course_ref=None, unit_ref=None,
          locks=()) -> dict:
    course_id = unit_id = None
    if unit_ref:
        unit = courses.find_unit(docs, unit_ref, course_ref)
        unit_id, course_id = unit["id"], unit["course"]
        hit = courses.unit_lock(docs, unit_id, locks)
        if hit:
            raise Locked(hit)
    elif course_ref:
        course = courses.find_course(docs, course_ref)
        course_id = course["id"]
        hit = policy.locked(locks, course)
        if hit:
            raise Locked(hit)
    if mode not in ("mixed", "review", "new"):
        raise Refused("mode 只能是 mixed／review／new。", "bad_input")
    queue = plan.build_queue(docs, t, mode, n, course_id, unit_id, locks)
    docs.touch("store")
    old = current(docs)
    if not queue:
        docs.store["session"] = None
        return {"session": None, "old": bool(old)}
    sid = next_id(docs.store, "session", "x")
    docs.store["session"] = {"id": sid, "mode": mode, "course": course_id, "unit": unit_id, "queue": queue,
                             "main": len(queue), "pos": 0, "retry": [], "step": 0, "cur": None, "started": int(t),
                             "results": []}
    show(docs, t)
    return {"session": docs.store["session"], "old": bool(old)}


def show(docs: Docs, t: int) -> Optional[dict]:
    """把 pos 那一題設成目前的題（新的 nonce）。沒有題了＝None（這一場結束）。"""
    session = current(docs)
    if not session:
        return None
    docs.touch("store")
    while session["pos"] < len(session["queue"]):
        q = session["queue"][session["pos"]]
        item = docs.items.get(q)
        if item and item.get("status") == "active":
            session["step"] = int(session.get("step") or 0) + 1
            session["cur"] = attempt.new(q, item, t, base36(session["step"]), f"{session['id']}:{q}",
                                         retry=session["pos"] >= session["main"])
            return session["cur"]
        session["pos"] += 1                                     # 題目在這一場中途被刪了、或回到草稿：跳過
    if session.get("retry"):
        session["queue"] = session["queue"] + session["retry"]
        session["retry"] = []
        session["main"] = min(session["main"], len(session["queue"]))
        session["retry_done"] = True
        return show(docs, t)
    session["cur"] = None
    return None


def check_button(docs: Docs, sid: str, nonce: str) -> bool:
    session, att, _item = current_item(docs)
    return bool(session and att and session.get("id") == sid and att.get("nonce") == nonce
                and att.get("state") != attempt.CLOSED)


def answer(docs: Docs, given: str, t: int) -> dict:
    """本人交答案（bridge 只從 human-only 的 /…_ans 與按鈕叫）。"""
    session, att, item = current_item(docs)
    if not att:
        raise Refused("現在沒有在作答的題（/mentor_quiz 開始一場）。", "no_session")
    docs.touch("store")
    level = strictness_for(docs, item)
    out = attempt.submit(att, item, given, level, t)
    out.update({"item": item, "item_id": att["item"], "level": level})
    if out["final"]:
        out["record"] = close(docs, session, att, item, t)
    return out


def flip(docs: Docs) -> dict:
    session, att, item = current_item(docs)
    if not att or item.get("kind") != "self":
        raise Refused("現在沒有要翻面的自評卡。", "no_session")
    docs.touch("store")
    attempt.flip(att)
    return {"item": item, "item_id": att["item"]}


def rate(docs: Docs, grade_name: str, t: int) -> dict:
    session, att, item = current_item(docs)
    rating = ladder.RATINGS.get(str(grade_name or "").strip().lower())
    if rating is None:
        raise Refused("grade 只能是 again／hard／good／easy。", "bad_input")
    if not att or item.get("kind") != "self":
        raise Refused("現在沒有要自評的卡（自評只給自評卡）。", "no_session")
    if att.get("state") != attempt.FLIPPED:
        raise Refused("先翻面看答案，再評自己記得多少。", "not_flipped")
    docs.touch("store")
    attempt.rate(att, rating)
    return {"item": item, "item_id": att["item"], "rating": rating, "record": close(docs, session, att, item, t)}


def close(docs: Docs, session: dict, att: dict, item: dict, t: int) -> dict:
    """一題作答結束：排程（重出的不排）、寫紀錄、答錯的排到本場最後。"""
    result = att.get("result") or {}
    q = att["item"]
    retry = bool(att.get("retry"))
    s = docs.settings
    rating = int(result.get("rating") or ladder.rating_of(bool(result.get("ok")), len(att.get("tries") or [])))
    was_new = q not in docs.cards
    if not retry:
        docs.touch("cards")
        docs.cards[q] = ladder.review(docs.cards.get(q), rating, t, s["day_starts_at"])
        if not result.get("ok") and q not in session["retry"] and not session.get("retry_done"):
            session["retry"].append(q)
    docs.touch("log")
    day = clock.day_key(t, s["day_starts_at"])
    last_try = (att.get("tries") or [{}])[-1]
    entry = {"t": int(t), "q": q, "c": item.get("course"), "u": item.get("unit"), "k": list(item.get("concepts") or []),
             "mode": session.get("mode", "mixed"), "ok": 1 if result.get("ok") else 0,
             "score": float(result.get("score") or 0.0), "rating": rating, "tries": len(att.get("tries") or []),
             "ms": max(0, (int(t) - int(att.get("shown_at") or t)) * 1000), "assist": "none",
             "grader": "self" if item.get("kind") == "self" else "auto", "err": result.get("err"),
             "session": session["id"], "day": day, "retry": retry}
    if s.get("keep_answers", True) and last_try.get("given"):
        entry["given"] = str(last_try["given"])[:model.GIVEN_MAX]
    log = docs.log
    log["recent"].append(entry)
    if len(log["recent"]) > model.RECENT_MAX:
        del log["recent"][:len(log["recent"]) - model.RECENT_MAX]
    if not retry:
        daily = log["daily"].setdefault(day, {"n": 0, "ok": 0, "ms": 0, "new": 0})
        daily["n"] += 1
        daily["ok"] += entry["ok"]
        daily["ms"] += entry["ms"]
        daily["new"] += 1 if was_new else 0
    session["results"].append({"q": q, "ok": bool(result.get("ok")), "retry": retry})
    return entry


def advance(docs: Docs, t: int) -> Optional[dict]:
    """目前這一題結束（或跳過）→ 下一題。回下一題的 attempt；None＝這一場做完了。"""
    session = current(docs)
    if not session:
        return None
    docs.touch("store")
    session["pos"] += 1
    session["cur"] = None
    return show(docs, t)


def skip(docs: Docs, t: int) -> Optional[dict]:
    session, att, _item = current_item(docs)
    if not session:
        raise Refused("現在沒有進行中的練習。", "no_session")
    return advance(docs, t)


def stop(docs: Docs) -> dict:
    session = current(docs)
    if not session:
        raise Refused("現在沒有進行中的練習。", "no_session")
    docs.touch("store")
    docs.store["session"] = None
    return summary_of(session)


def summary_of(session: dict) -> dict:
    first = [r for r in session.get("results") or [] if not r.get("retry")]
    return {"answered": len(first), "correct": sum(1 for r in first if r["ok"]),
            "retried": sum(1 for r in session.get("results") or [] if r.get("retry")),
            "total": int(session.get("main") or 0)}
