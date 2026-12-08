"""一題的作答狀態機（PLAN 第 10 節的 v0 子集）與 ai_view——給 AI 的東西**唯一**的出口。

狀態：open（出題了，還沒交）→ tried（交錯了、還有機會）→ closed（對了、次數用完、或本人評完自評卡）。
自評卡：open →（本人按〔翻面〕）flipped →（本人評 again／hard／good／easy）closed。
答案、接受清單、詳解只有 closed 之後才會出現在 ai_view 裡（第 10.2 節）。v0 沒有提示與家教模式。"""
from __future__ import annotations

import hashlib
from typing import List, Optional

from . import grade, policy

OPEN, TRIED, FLIPPED, CLOSED = "open", "tried", "flipped", "closed"


def shuffle_order(seed: str, n: int) -> List[int]:
    """選項的顯示順序：用（場次、題號）的雜湊排，確定性（同一場重出一樣的順序）、不用亂數。"""
    return sorted(range(n), key=lambda i: hashlib.sha256(f"{seed}:{i}".encode("utf-8")).hexdigest())


def new(item_id: str, item: dict, t: int, nonce: str, seed: str, retry: bool = False) -> dict:
    att = {"item": item_id, "state": OPEN, "shown_at": int(t), "nonce": nonce, "tries": [], "retry": bool(retry)}
    if item.get("kind") in ("choice", "multi"):
        att["perm"] = shuffle_order(seed, len(item.get("choices") or []))
    return att


def displayed_choices(att: dict, item: dict) -> List[str]:
    choices = item.get("choices") or []
    perm = att.get("perm") or list(range(len(choices)))
    return [choices[i] for i in perm if i < len(choices)]


def shown_answer(att: Optional[dict], item: dict) -> str:
    """正解照本人**看到的**字母寫：選項是打亂過的，grade.canonical_answer 的字母是出題時的順序（2026-12-08 修：
    以前回饋寫「正解：A」，畫面上那個選項其實是 C）。沒有打亂（不是選擇題、沒有 att）＝canonical_answer。"""
    kind, ans = item.get("kind"), item.get("answer") or {}
    perm = (att or {}).get("perm")
    if kind not in ("choice", "multi") or not perm:
        return grade.canonical_answer(item)
    shown = displayed_choices(att, item)
    wanted = [ans.get("index")] if kind == "choice" else list(ans.get("indexes") or [])
    pos = sorted(perm.index(i) for i in wanted if isinstance(i, int) and i in perm)
    return "、".join(f"{grade.LETTERS[p]}. {shown[p]}" for p in pos)


def to_original(att: dict, item: dict, given: str) -> str:
    """本人看到的是打亂過的選項（A＝顯示的第一個）：把 A／1 這種位置換回原本的位置；選項原文照舊。"""
    perm = att.get("perm")
    choices = item.get("choices") or []
    if not perm:
        return given
    shown = displayed_choices(att, item)
    if item.get("kind") == "choice":
        i = grade.parse_choice(given, shown)
        return given if i is None else grade.LETTERS[perm[i]]
    picked = grade.parse_multi(given, shown)
    if picked is None:
        return given
    return ",".join(grade.LETTERS[perm[i]] for i in picked if i < len(choices))


def submit(att: dict, item: dict, given: str, level: str, t: int) -> dict:
    """本人交一次答案（只有 bridge 的 human-only 路徑會叫）→ {state, ok, final, err, result}。att 就地更新。"""
    if att.get("state") == CLOSED:
        return {"state": CLOSED, "ok": bool((att.get("result") or {}).get("ok")), "final": True, "err": "closed"}
    if item.get("kind") == "self":
        att["state"] = FLIPPED
        return {"state": FLIPPED, "ok": False, "final": False, "err": None}
    res = grade.grade(item, to_original(att, item, given))
    if res.err == "format":
        return {"state": att["state"], "ok": False, "final": False, "err": "format", "detail": res.detail}
    att["tries"].append({"t": int(t), "given": str(given)[:500], "ok": bool(res.ok)})
    limit = policy.max_tries(item.get("kind"), level)
    final = res.ok or len(att["tries"]) >= limit
    att["state"] = CLOSED if final else TRIED
    if final:
        att["result"] = {"ok": bool(res.ok), "score": res.score, "err": res.err}
    return {"state": att["state"], "ok": bool(res.ok), "final": final, "err": res.err, "score": res.score,
            "left": max(0, limit - len(att["tries"]))}


def flip(att: dict) -> None:
    if att.get("state") == OPEN:
        att["state"] = FLIPPED


def rate(att: dict, rating: int) -> dict:
    """自評卡（本人）：翻面之後評。again＝不算記得。"""
    att["state"] = CLOSED
    att["result"] = {"ok": rating >= 2, "score": 1.0 if rating >= 3 else (0.5 if rating == 2 else 0.0), "err": None,
                     "rating": int(rating)}
    return att["result"]


def ai_view(att: Optional[dict], item: Optional[dict]) -> dict:
    """給 AI 看的「目前這一題」：closed 之前只有編號、題型、狀態、交了幾次；closed 之後才有答案、詳解（PLAN 第 10.2 節）。
    AI 叫得到的指令只能從這裡拿到跟題目有關的東西（tests/course_teacher/test_leak.py 窮舉每個狀態）。"""
    if not att or not item:
        return {}
    view = {"item": att.get("item"), "kind": item.get("kind"), "state": att.get("state"),
            "tries": len(att.get("tries") or [])}
    if att.get("state") == CLOSED:
        ans = item.get("answer") or {}
        view.update({"ok": bool((att.get("result") or {}).get("ok")), "stem": item.get("stem"),
                     "answer": shown_answer(att, item), "accept": list(ans.get("accept") or []),
                     "explain": item.get("explain") or ""})
    return view
