"""一場練習（store 主檔的 session；一個人同時只有一場）。

開一場：plan.build_queue 排好的題；一題一題出（bridge 送帶按鈕的訊息）。每一題作答結束（closed）：
排程（階梯）、寫紀錄、答錯的放到本場最後再出一次（重出不影響排程、不算統計）。
按鈕的 callback_data 帶場次 id 與 nonce（每出一題換一個），舊訊息上的按鈕對不上＝「這張卡已經過了」。"""
from __future__ import annotations

from typing import Optional

from . import attempt, clock, courses, ladder, model, plan, policy
from .errors import Locked, Refused
from .store import Docs, base36, next_id

DUP_SECONDS = 3            # 上一題剛結束幾秒內、又交一模一樣的字＝重送的（打兩次、網路重送），不算這一題的答案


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


def in_play(docs: Docs) -> set:
    """這一場還會出（或正在作答）的題：目前這一題（還沒結束）、還沒出的、本場最後要重出的。"""
    session = current(docs)
    if not session:
        return set()
    out = set((session.get("queue") or [])[int(session.get("pos") or 0):]) | set(session.get("retry") or [])
    if (session.get("cur") or {}).get("item"):
        out.add(session["cur"]["item"])
    return out


def item_lock(docs: Docs, item: Optional[dict], locks) -> list:
    return courses.unit_lock(docs, (item or {}).get("unit"), locks) if locks else []


def playable(docs: Docs, q: str, locks=()) -> Optional[dict]:
    item = docs.items.get(q)
    if item and item.get("status") == "active" and not item_lock(docs, item, locks):
        return item
    return None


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
    show(docs, t, locks)
    return {"session": docs.store["session"], "old": bool(old)}


def show(docs: Docs, t: int, locks=()) -> Optional[dict]:
    """把 pos 那一題設成目前的題（新的 nonce）。沒有題了＝None（這一場結束）。
    被刪掉、回到草稿、或這一場中途才被類別鎖鎖住的題跳過（審查 A4）。"""
    session = current(docs)
    if not session:
        return None
    docs.touch("store")
    while session["pos"] < len(session["queue"]):
        q = session["queue"][session["pos"]]
        item = playable(docs, q, locks)
        if item:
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
        return show(docs, t, locks)
    session["cur"] = None
    return None


def resume(docs: Docs, t: int, locks=()) -> Optional[dict]:
    """〔繼續〕：目前這一題還能出就回它；被刪、回到草稿、被鎖了就換下一題。None＝這一場沒有題了（呼叫的人收掉這一場）。"""
    session, att, item = current_item(docs)
    if not session:
        return None
    if att and playable(docs, att["item"], locks):
        return att
    if session.get("cur"):
        docs.touch("store")
        session["cur"] = None
    return show(docs, t, locks)


def drop(docs: Docs, ids) -> None:
    """題被刪掉或回到草稿（items 叫）：本場最後的重出拿掉；目前這一題是它就清掉（〔繼續〕或下一個指令會換下一題）。
    不動 queue：pos 是 queue 的位置，從中間拿掉會錯位、跳過後面的題（審查 B8）；show() 本來就會跳過不能出的題。"""
    session = current(docs)
    ids = set(ids or ())
    if not session or not ids:
        return
    docs.touch("store")
    session["retry"] = [q for q in session.get("retry") or [] if q not in ids]
    if (session.get("cur") or {}).get("item") in ids:
        session["cur"] = None


def _open_att(docs: Docs, locks):
    """目前這一題（要作答、翻面、自評時）：沒有＝Refused；被鎖了＝Locked（這一場中途才鎖的也擋，審查 A4）。"""
    session, att, item = current_item(docs)
    if not att:
        raise Refused("現在沒有在作答的題（/mentor 看今天、/mentor_quiz 開始一場）。", "no_session")
    hit = item_lock(docs, item, locks)
    if hit:
        raise Locked(hit)
    return session, att, item


def check_button(docs: Docs, sid: str, nonce: str) -> bool:
    session, att, _item = current_item(docs)
    return bool(session and att and session.get("id") == sid and att.get("nonce") == nonce
                and att.get("state") != attempt.CLOSED)


def answer(docs: Docs, given: str, t: int, locks=(), typed: bool = False) -> dict:
    """本人交答案（bridge 只從 human-only 的 /…_ans 與按鈕叫）。typed＝打字交的（沒有按鈕的 nonce 可以對）。"""
    session, att, item = _open_att(docs, locks)
    last = session.get("last") or {}
    if typed and att.get("state") == attempt.OPEN and not att.get("tries") and last.get("given") is not None \
            and str(given).strip() == last["given"] and 0 <= int(t) - int(last.get("t") or 0) <= DUP_SECONDS:
        # 上一題剛結束、又來一則一模一樣的答案：多半是重送的，不要拿去評下一題（審查 B6）
        raise Refused("這個答案剛剛交給上一題了；這一題還沒作答。真的要交同樣的答案，等幾秒再送一次。", "duplicate")
    docs.touch("store")
    level = strictness_for(docs, item)
    out = attempt.submit(att, item, given, level, t)
    out.update({"item": item, "item_id": att["item"], "level": level})
    if out["final"]:
        out["record"] = close(docs, session, att, item, t)
    return out


def flip(docs: Docs, locks=()) -> dict:
    session, att, item = _open_att(docs, locks)
    if item.get("kind") != "self":
        raise Refused("現在沒有要翻面的自評卡。", "no_session")
    docs.touch("store")
    attempt.flip(att)
    return {"item": item, "item_id": att["item"]}


def rate(docs: Docs, grade_name: str, t: int, locks=()) -> dict:
    rating = ladder.RATINGS.get(str(grade_name or "").strip().lower())
    if rating is None:
        raise Refused("grade 只能是 again／hard／good／easy。", "bad_input")
    session, att, item = _open_att(docs, locks)
    if item.get("kind") != "self":
        raise Refused("現在沒有要自評的卡（自評只給自評卡）。", "no_session")
    if att.get("state") != attempt.FLIPPED:
        raise Refused("先翻面看答案，再評自己記得多少。", "not_flipped")
    docs.touch("store")
    attempt.rate(att, rating)
    return {"item": item, "item_id": att["item"], "rating": rating, "record": close(docs, session, att, item, t)}


def giveup(docs: Docs, t: int, locks=()) -> dict:
    """本人說「不會，看解答」（bridge 只從 human-only 的 /…_giveup 與按鈕叫；ADR-0017 #2）：這一題結束、算錯
    （again，明天再出、本場最後也再出一次）、紀錄標「看過答案」（不算精熟證據）。自評卡請翻面，不用放棄。"""
    session, att, item = _open_att(docs, locks)
    if item.get("kind") == "self":
        raise Refused("自評卡直接翻面看背面就好。", "bad_input")
    docs.touch("store")
    att["state"] = attempt.CLOSED
    att["result"] = {"ok": False, "score": 0.0, "err": "giveup"}
    return {"item": item, "item_id": att["item"], "ok": False, "final": True, "err": "giveup",
            "state": attempt.CLOSED, "level": strictness_for(docs, item), "record": close(docs, session, att, item, t)}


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
             "ms": max(0, (int(t) - int(att.get("shown_at") or t)) * 1000),
             "assist": "peeked" if result.get("err") == "giveup" else "none",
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
    session["last"] = {"given": str(last_try.get("given") or "").strip() or None, "t": int(t)}
    return entry


def advance(docs: Docs, t: int, locks=()) -> Optional[dict]:
    """目前這一題結束（或跳過）→ 下一題。回下一題的 attempt；None＝這一場做完了。"""
    session = current(docs)
    if not session:
        return None
    docs.touch("store")
    if session.get("cur"):
        session["pos"] += 1                                     # 目前這一題用掉了這一格；被 drop 清掉的不再多跳一格
    session["cur"] = None
    return show(docs, t, locks)


def skip(docs: Docs, t: int, locks=()) -> Optional[dict]:
    session, att, _item = current_item(docs)
    if not session:
        raise Refused("現在沒有進行中的練習。", "no_session")
    return advance(docs, t, locks)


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
