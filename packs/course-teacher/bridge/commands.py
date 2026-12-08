"""指令表與指令的實作：values → engine → Reply（給人看的字＋按鈕＋給 AI 的精簡 JSON）。

- table()：每個指令的名字、說明、效果、欄位、是不是「只給本人」（human；pack.json 的 callers 是真正的邊界，
  這裡另外設 ai=False 讓 AI 的工具清單也沒有它，並在執行時再檢查一次）。
- 只給本人的指令（ans、rate、approve、settings、course_rm）才可能回正解與詳解（作答結束之後）。
- AI 叫得到的指令：回的字裡沒有題庫的答案、接受清單、詳解（草稿區例外：只有 AI 自己寫、從來沒進過題庫的草稿
  才給答案）；跟目前這一題有關的只來自 attempt.ai_view（tests/course_teacher/test_leak.py）。
- AI 的 q_edit 只能修自己出、沒進過題庫、不在練習裡的草稿（items.ai_may_edit）。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from typing import Callable, List, Optional, Tuple

from ..engine import attempt, clock, courses, items, model, plan, policy, session, stats
from ..engine.errors import Refused
from ..engine.store import Docs
from . import demo as demo_course, views

READ, WRITE, DANGER = "READ", "WRITE", "DANGER"


@dataclass
class Ctx:
    docs: Docs
    t: int
    locks: List[str]
    origin: str          # "ai"＝AI 叫的（出的題標 origin: ai）；其他＝人
    g: str               # 指令群組（pack.json 的 group）


@dataclass
class Reply:
    text: str = ""
    markup: Optional[dict] = None
    ai: Optional[dict] = None                      # 經 AI 呼叫時多送一行精簡 JSON（只有 AI 看得到）
    more: List[Tuple[str, Optional[dict]]] = field(default_factory=list)


@dataclass
class Cmd:
    name: str
    summary: str
    run: Callable
    effect: str = READ
    fields: tuple = ()
    positional: int = 0
    default: bool = False
    human: bool = False                            # 只給本人（callers 只收 human／remote）
    ai: bool = True                                # False＝人打得到、AI 的工具清單沒有（小模型每輪最多 12 個工具）


# ── 共用 ─────────────────────────────────────────────────────────────────

def _int(values, key, lo, hi, what) -> Optional[int]:
    raw = str(values.get(key) or "").strip()
    if not raw:
        return None
    if not raw.isdigit() or not lo <= int(raw) <= hi:
        raise Refused(f"{what}要是 {lo}～{hi} 的整數。", "bad_input")
    return int(raw)


def current_view(docs: Docs) -> dict:
    _s, att, item = session.current_item(docs)
    return attempt.ai_view(att, item)


def titles(docs: Docs, item: dict) -> Tuple[str, str]:
    c = docs.courses["courses"].get(item.get("course") or "", {})
    u = docs.courses["units"].get(item.get("unit") or "", {})
    return c.get("title", ""), u.get("title", "")


def question_reply(ctx: Ctx) -> Optional[Tuple[str, dict]]:
    s, att, item = session.current_item(ctx.docs)
    if not att:
        return None
    course_title, unit_title = titles(ctx.docs, item)
    return views.question(ctx.g, s, att, item, course_title, unit_title)


def tomorrow_count(docs: Docs, t: int) -> int:
    """明天這個學習日會到期的卡片數。"""
    start = docs.settings["day_starts_at"]
    end = clock.day_start(clock.learning_day(t, start) + timedelta(days=2), start)
    return sum(1 for c in docs.cards.values() if int(c.get("due") or 0) < end and c.get("state") != "suspended"
               and int(c.get("due") or 0) > t)


def end_session(ctx: Ctx) -> List[Tuple[str, Optional[dict]]]:
    s = session.current(ctx.docs)
    summary = session.summary_of(s or {})
    ctx.docs.touch("store")
    ctx.docs.store["session"] = None
    return [(views.session_done(ctx.g, summary, tomorrow_count(ctx.docs, ctx.t)), None)]


def after_close(ctx: Ctx) -> List[Tuple[str, Optional[dict]]]:
    """一題結束 → 下一題（帶按鈕）或這一場的總結。"""
    nxt = session.advance(ctx.docs, ctx.t, ctx.locks)
    if nxt is not None:
        return [question_reply(ctx)]
    return end_session(ctx)


def resync(ctx: Ctx) -> List[Tuple[str, Optional[dict]]]:
    """題庫改過之後（刪題、題改回草稿）：目前這一題不能再出了就換下一題、沒題了就收掉這一場；沒影響＝[]。"""
    s, att, _item = session.current_item(ctx.docs)
    if not s or (att and session.playable(ctx.docs, att["item"], ctx.locks)):
        return []
    if session.resume(ctx.docs, ctx.t, ctx.locks) is not None:
        return [question_reply(ctx)]
    return end_session(ctx)


# ── 今天、課程 ───────────────────────────────────────────────────────────

def today(ctx: Ctx, values) -> Reply:
    s = plan.summary(ctx.docs, ctx.t, ctx.locks)
    sess = session.current(ctx.docs)
    cur = current_view(ctx.docs)
    n = len(ctx.docs.courses["courses"])
    learn = learn_today(ctx.docs, s["new_ids"])
    empty = empty_units(ctx.docs, ctx.locks)
    bare = [cid for cid, c in ctx.docs.courses["courses"].items() if not c.get("units")]
    text = views.today(ctx.g, s, sess, cur, n, learn, empty, bare)
    markup = None
    if sess:
        markup = views.keyboard([("▶ 繼續", views.PREFIX + "go")])
    elif s["due"] or s["new"]:
        markup = views.keyboard([("▶ 開始", views.PREFIX + "go")])
    ai = {"day": s["day"], "due": s["due"], "new": s["new"], "minutes": s["minutes"], "done_today": s["done_today"],
          "courses": n, "current": cur, "learn": [{"unit": u["id"], "title": u["title"], "n": u["n"]} for u in learn]}
    if bare:
        ai["no_units"] = bare[:5]
    if empty:
        ai["no_items"] = [u["id"] for u in empty][:5]
    if not s["due"] and not s["new"] and (empty or bare):
        ai["next"] = f"沒有題目可以練：先讀 skill authoring，問使用者要不要替這些單元出題（{ctx.g}__q_add，一次一題）。"
    if not n:
        ai["next"] = f"還沒有課：問使用者想學什麼（{ctx.g}__new），或請他打 /{ctx.g}_demo 先試示範課。"
    return Reply(text, markup, ai)


def learn_today(docs: Docs, new_ids) -> List[dict]:
    """今天的新題來自哪些單元（照出題順序）：[{id, title, course, concepts:[名稱], n}]。"""
    units, concepts = docs.courses["units"], docs.courses["concepts"]
    out: dict = {}
    for q in new_ids:
        uid = (docs.items.get(q) or {}).get("unit")
        if uid in units:
            row = out.setdefault(uid, {"id": uid, "title": units[uid].get("title", ""), "n": 0,
                                       "concepts": [concepts[k]["name"] for k in units[uid].get("concepts") or []
                                                    if k in concepts][:4]})
            row["n"] += 1
    return list(out.values())


def empty_units(docs: Docs, locks) -> List[dict]:
    """還沒有任何一題進題庫、也沒被鎖的單元（照課、單元順序）：提醒使用者請 AI 出題。"""
    have = {it.get("unit") for it in docs.items.values() if it.get("status") == "active"}
    out = []
    for cid in docs.courses["courses"]:
        for u in courses.units_of(docs, cid):
            if u["id"] not in have and not courses.unit_lock(docs, u["id"], locks):
                out.append(u)
    return out


def new(ctx: Ctx, values) -> Reply:
    c = courses.add_course(ctx.docs, values, ctx.t, ctx.locks)
    text = (f"🎓 開了一門課：{c['id']} {c['title']}\n下一步：加單元 /{ctx.g}_unit_add course={c['id']} title=…，"
            f"或請 AI 幫你排大綱。")
    return Reply(text, ai={"course": c["id"], "title": c["title"], "cat": c["cat"]})


def demo(ctx: Ctx, values) -> Reply:
    """一鍵加示範課（bridge/demo.py）：內容是這個工具怎麼用，走跟本人加題一樣的路（照樣過檢查、照樣排程）。"""
    docs = ctx.docs
    for cid, c in docs.courses["courses"].items():
        if c.get("title") == demo_course.TITLE and c.get("status") != "archived":
            raise Refused(f"示範課已經在了（{cid}）。開始練：/{ctx.g}_quiz course={cid}", "duplicate")
    c = courses.add_course(docs, {"title": demo_course.TITLE, "goal": "十分鐘學會用自學家教：開課、出題、作答、看進度",
                                  "minutes": "10"}, ctx.t, ctx.locks)
    n = bad = 0
    for title, names, rows in demo_course.content(ctx.g):
        u = courses.add_unit(docs, {"course": c["id"], "title": title}, ctx.locks)
        for name in names:
            courses.add_concept(docs, {"unit": u["id"], "name": name}, ctx.locks)
        for row in rows:
            out = items.add(docs, {"unit": u["id"], **row}, "human", ctx.t, ctx.locks)
            n += 1
            bad += out["status"] != "active"
    text = (f"🎓 加了示範課：{c['id']} {c['title']}（{n} 題，內容就是這個工具怎麼用）。\n"
            f"開始練：/{ctx.g}_quiz course={c['id']}，或打 /{ctx.g} 按〔▶ 開始〕。\n"
            f"練完不要了：/{ctx.g}_course_rm {c['id']}")
    if bad:
        text += f"\n（有 {bad} 題沒通過檢查，在 /{ctx.g}_drafts）"
    return Reply(text, ai={"course": c["id"], "items": n, "draft": bad})


def courses_(ctx: Ctx, values) -> Reply:
    ms = stats.mastery(ctx.docs)
    rows = []
    for cid, c in ctx.docs.courses["courses"].items():
        prog = stats.course_progress(ctx.docs, cid, ms)
        rows.append({"id": cid, **c, **prog, "items": sum(1 for it in ctx.docs.items.values()
                                                          if it.get("course") == cid and it.get("status") == "active")})
    ai = {"courses": [{"id": r["id"], "title": r["title"], "level": r.get("level"), "cat": r.get("cat") or [],
                       "locked": bool(set(r.get("cat") or []) & set(ctx.locks)), "items": r["items"],
                       "mastered": r["mastered"], "concepts": r["total"]} for r in rows]}
    return Reply(views.courses_list(ctx.g, rows, ctx.locks), ai=ai)


def _many_courses(ctx: Ctx, values) -> bool:
    """沒指定課、而且不是剛好一門課（AI 不知道有哪幾門）：改回課程清單，不要報錯。"""
    if str(values.get("course") or "").strip():
        return False
    return sum(1 for c in ctx.docs.courses["courses"].values() if c.get("status") != "archived") != 1


def outline(ctx: Ctx, values) -> Reply:
    if _many_courses(ctx, values):
        return courses_(ctx, values)
    c = courses.find_course(ctx.docs, values.get("course"))
    units = courses.units_of(ctx.docs, c["id"])
    counts = {}
    for it in ctx.docs.items.values():
        if it.get("course") == c["id"]:
            row = counts.setdefault(it.get("unit"), {"active": 0, "draft": 0})
            row["active" if it.get("status") == "active" else "draft"] += 1
    concepts = ctx.docs.courses["concepts"]
    locked = policy.locked(ctx.locks, c)
    ai = {"course": c["id"], "title": c["title"], "goal": c.get("goal"), "locked": locked,
          "units": [{"id": u["id"], "title": u["title"], "objectives": u.get("objectives") or [],
                     "locked": courses.unit_lock(ctx.docs, u["id"], ctx.locks),
                     "concepts": [f"{k} {concepts[k]['name']}" for k in u.get("concepts") or [] if k in concepts],
                     **counts.get(u["id"], {"active": 0, "draft": 0})} for u in units]}
    if locked:
        ai["instruction"] = "這門課的內容類別被管理者鎖住了：不要替它出題，也不要教這個主題。"
    return Reply(views.outline(ctx.g, c, units, concepts, counts, ctx.locks), ai=ai)


def unit_add(ctx: Ctx, values) -> Reply:
    u = courses.add_unit(ctx.docs, values, ctx.locks)
    names = [p.strip() for p in str(values.get("concepts") or "").replace("，", ",").replace("、", ",").split(",")
             if p.strip()][:20]
    made = []
    for name in names:
        try:
            made.append(courses.add_concept(ctx.docs, {"unit": u["id"], "name": name}, ctx.locks))
        except Refused:
            continue                                   # 同名的、太長的概念跳過，單元照樣加好
    text = f"📗 加了單元：{u['id']} {u['title']}（{u['course']}）"
    text += ("\n概念：" + "、".join(f"{k['id']} {k['name']}" for k in made)) if made else \
        f"\n加概念：/{ctx.g}_concept_add {u['id']} 概念名稱"
    return Reply(text, ai={"unit": u["id"], "course": u["course"], "title": u["title"],
                           "concepts": [k["id"] for k in made]})


def concept_add(ctx: Ctx, values) -> Reply:
    k = courses.add_concept(ctx.docs, values, ctx.locks)
    return Reply(f"🏷 加了概念：{k['id']} {k['name']}（單元 {k['unit']}）", ai={"concept": k["id"], "unit": k["unit"]})


# ── 題庫 ─────────────────────────────────────────────────────────────────

def _lint_ai(out: dict) -> dict:
    return {"id": out["id"], "status": out["status"], "in_bank": out["status"] == "active",
            "blocked": [c for c, s in out["codes"] if s == "block"], "warnings": [c for c, s in out["codes"] if s == "warn"],
            "reset": bool(out.get("reset"))}


def q_add(ctx: Ctx, values) -> Reply:
    out = items.add(ctx.docs, values, ctx.origin, ctx.t, ctx.locks)
    return Reply(views.lint_result(ctx.g, out), ai=_lint_ai(out))


def q_edit(ctx: Ctx, values) -> Reply:
    out = items.edit(ctx.docs, values.get("id"), {k: v for k, v in values.items() if k != "id"}, ctx.origin, ctx.locks)
    return Reply(views.lint_result(ctx.g, out), ai=_lint_ai(out), more=resync(ctx))


def drafts(ctx: Ctx, values) -> Reply:
    course_id = courses.find_course(ctx.docs, values["course"])["id"] if values.get("course") else None
    rows = items.drafts(ctx.docs, course_id)
    ai = {"drafts": [{"id": r["id"], "blocked": r.get("blocked") or [], "ai_may_edit": items.ai_may_edit(ctx.docs, r["id"], r)}
                     for r in rows]}
    reveal = items.answer_visible_to_ai if ctx.origin == "ai" else None
    return Reply(views.drafts(ctx.g, rows, reveal), ai=ai)


def approve(ctx: Ctx, values) -> Reply:
    out = items.approve(ctx.docs, values.get("ids"), ctx.t)
    lines = ["🙋 作保結果："] + [f"• {r['id']}：{'✅' if r['ok'] else '✗'} {r['why']}" for r in out]
    return Reply("\n".join(lines))


def q_rm(ctx: Ctx, values) -> Reply:
    gone = items.remove(ctx.docs, values.get("ids"))
    if not gone:
        raise Refused("沒有刪到任何一題（編號對嗎？）。", "not_found")
    return Reply(f"🗑 刪了 {len(gone)} 題：{', '.join(gone)}", ai={"removed": gone}, more=resync(ctx))


# ── 練習 ─────────────────────────────────────────────────────────────────

def quiz(ctx: Ctx, values) -> Reply:
    n = _int(values, "n", 1, 200, "題數 n ")
    out = session.start(ctx.docs, ctx.t, str(values.get("mode") or "mixed").strip().lower(), n,
                        values.get("course"), values.get("unit"), ctx.locks)
    s = out["session"]
    if s is None:
        return Reply(f"🎉 現在沒有要做的題（到期的複習與今天的新題都做完了）。想多練：/{ctx.g}_quiz mode=new n=5",
                     ai={"started": False, "current": {}})
    q = question_reply(ctx)
    head = f"▶ 開始一場：{s['main']} 題。" + ("（上一場沒做完的收掉了，沒作答的不算錯）" if out["old"] else "")
    ai = {"started": True, "session": s["id"], "total": s["main"], "current": current_view(ctx.docs),
          "note": "題目已經直接傳給使用者（帶按鈕）；作答只能由使用者本人交，不要替他答、不要說出答案。"}
    return Reply(head, ai=ai, more=[q])


def ans(ctx: Ctx, values) -> Reply:
    out = session.answer(ctx.docs, str(values.get("text") or ""), ctx.t, ctx.locks, typed=True)
    return _after_answer(ctx, out)


def _after_answer(ctx: Ctx, out: dict) -> Reply:
    if out["state"] == attempt.FLIPPED:
        s, att, item = session.current_item(ctx.docs)
        text, markup = views.back_side(s, att, item)
        return Reply(text, markup)
    _s, att, _item = session.current_item(ctx.docs)
    out["shown"] = attempt.shown_answer(att, out["item"])
    s = session.current(ctx.docs) or {}
    out["retry_done"] = bool(out.get("record", {}).get("retry")) or bool(s.get("retry_done"))
    text = views.feedback(out, out["level"])
    more = after_close(ctx) if out["final"] else []
    return Reply(text, more=more)


def giveup(ctx: Ctx, values) -> Reply:
    out = session.giveup(ctx.docs, ctx.t, ctx.locks)
    return _after_answer(ctx, out)


def rate(ctx: Ctx, values) -> Reply:
    session.rate(ctx.docs, values.get("grade"), ctx.t, ctx.locks)
    return Reply("✅ 記下了。", more=after_close(ctx))


def next_(ctx: Ctx, values) -> Reply:
    nxt = session.skip(ctx.docs, ctx.t, ctx.locks)
    if nxt is None:
        done = end_session(ctx)[0][0]
        return Reply("⏭ 跳過了（這題不算）。\n" + done, ai={"current": {}, "done": True})
    return Reply("⏭ 跳過了（這題不算）。", ai={"current": current_view(ctx.docs)}, more=[question_reply(ctx)])


def stop(ctx: Ctx, values) -> Reply:
    summary = session.stop(ctx.docs)
    return Reply(views.session_done(ctx.g, summary, tomorrow_count(ctx.docs, ctx.t)), ai={"stopped": True, **summary})


def stats_(ctx: Ctx, values) -> Reply:
    if _many_courses(ctx, values):
        ms = stats.mastery(ctx.docs)
        rows = []
        for cid, c in ctx.docs.courses["courses"].items():
            units = stats.by_unit(ctx.docs, cid, ctx.t)
            rows.append({"id": cid, "title": c.get("title", ""), **stats.course_progress(ctx.docs, cid, ms),
                         "answered": sum(u["answered"] for u in units), "correct": sum(u["correct"] for u in units),
                         "due_tomorrow": sum(u["due_tomorrow"] for u in units)})
        return Reply(views.stats_all(ctx.g, rows), ai={"courses": rows})
    c = courses.find_course(ctx.docs, values.get("course"))
    rows = stats.by_unit(ctx.docs, c["id"], ctx.t)
    prog = stats.course_progress(ctx.docs, c["id"])
    keep = ("id", "answered", "correct", "items", "learned", "due_tomorrow")     # 標題、後天到期在給人的字裡已經有
    return Reply(views.stats(ctx.g, c, rows, prog),
                 ai={"course": c["id"], **prog, "units": [{k: r[k] for k in keep} for r in rows]})


# ── 設定、刪課（只給本人） ─────────────────────────────────────────────────

def settings(ctx: Ctx, values) -> Reply:
    docs = ctx.docs
    level = str(values.get("strictness") or "").strip().lower()
    if values.get("course") or values.get("unit"):
        if not level:
            raise Refused("要改哪一層的嚴格度：strictness=strict／normal／gentle（inherit＝跟上一層）。", "bad_input")
        if level not in model.STRICTNESS + policy.INHERIT:
            raise Refused("strictness 只能是 strict／normal／gentle／inherit。", "bad_input")
        value = None if level in policy.INHERIT else level
        docs.touch("courses")
        if values.get("unit"):
            u = courses.find_unit(docs, values["unit"], values.get("course"))
            docs.courses["units"][u["id"]]["strict"] = value
            where = f"單元 {u['id']} {u['title']}"
        else:
            c = courses.find_course(docs, values["course"])
            docs.courses["courses"][c["id"]]["strict"] = value
            where = f"課 {c['id']} {c['title']}"
        return Reply(f"⚙️ {where} 的嚴格度：{views.LEVEL_NAMES.get(value, '跟上一層') if value else '跟上一層'}")
    s = docs.settings
    changes = {}
    for key, store_key, lo, hi, what in (("day_starts_at", "day_starts_at", 0, 12, "學習日從幾點開始 "),
                                         ("new_per_day", "new_per_day", 0, 200, "每天新題 "),
                                         ("max_reviews", "max_reviews_per_day", 0, 2000, "每天複習上限 "),
                                         ("minutes", "minutes_per_day", 1, 600, "每天幾分鐘 ")):
        v = _int(values, key, lo, hi, what)
        if v is not None:
            changes[store_key] = v
    if level:
        if level not in model.STRICTNESS:
            raise Refused("strictness 只能是 strict／normal／gentle。", "bad_input")
        changes["strictness"] = level
    if values.get("keep_answers"):
        changes["keep_answers"] = str(values["keep_answers"]).strip().lower() in ("yes", "true", "1", "on", "是", "要")
    if changes:
        docs.touch("store")
        s.update(changes)
    lines = ["⚙️ 設定" + ("（改好了）" if changes else "") + "：",
             f"學習日從 {s['day_starts_at']} 點開始；每天新題 {s['new_per_day']}、複習上限 {s['max_reviews_per_day']}、"
             f"約 {s['minutes_per_day']} 分鐘",
             f"嚴格度（工具預設）：{views.LEVEL_NAMES[s['strictness']]}；課、單元另外設：/{ctx.g}_settings course=c1 strictness=…",
             f"存答案原文：{'是' if s['keep_answers'] else '否'}"]
    return Reply("\n".join(lines))


def course_rm(ctx: Ctx, values) -> Reply:
    c = courses.find_course(ctx.docs, values.get("course"))
    with_log = str(values.get("with_log") or "").strip().lower() in ("yes", "true", "1", "是")
    out = courses.remove_course(ctx.docs, c["id"], with_log)
    return Reply(f"🗑 刪了「{out['title']}」：{out['units']} 個單元、{out['items']} 題" +
                 (f"、{out['log']} 筆作答紀錄（每天做了幾題的總數不變）。" if with_log
                  else "（作答紀錄留著，不會再算進任何一門課的統計）。"))


# ── 指令表 ───────────────────────────────────────────────────────────────

def table(Field, check) -> Tuple[Cmd, ...]:
    """指令表。Field 是 isdtelekit 的 Field、check 是 kit.checks（從 pack.py 交進來，engine／bridge 不 import SYNOX）。"""
    one_line = check.one_line
    course = Field("course", "哪一門課（編號例 c1，或課名；只有一門課可以不寫）")
    unit = Field("unit", "哪一個單元（編號例 u1）")
    edit_fields = (
        Field("concepts", "概念（逗號分開）"),
        Field("kind", "題型"),
        Field("stem", "題幹"),
        Field("choices", "選項（| 分開）"),
        Field("answer", "答案"),
        Field("accept", "其他算對的寫法（| 分開）"),
        Field("tol", "數值題容許誤差"),
        Field("explain", "詳解"),
        Field("bloom", "Bloom 層級"),
        Field("level", "難度 1～5"),
        Field("check", "從題幹重新解的答案"),
    )
    answer_fields = (
        Field("concepts", "這題考的概念（概念編號或名稱，逗號分開）"),
        Field("kind", "題型 choice／multi／tf／num／text／self"),
        Field("stem", "題幹（題目本身）"),
        Field("choices", "選擇題的選項（一行一個，或用 | 分開；3～6 個）"),
        Field("answer", "答案：choice 寫 A／B…、multi 寫 A,C、tf 寫 對／錯、num 寫數字（可帶單位）、text 寫標準答案、self 寫背面"),
        Field("accept", "短答也算對的其他寫法（用 | 分開）"),
        Field("tol", "數值題的容許誤差：2% 是相對、0.5 是絕對（不寫＝1%）"),
        Field("explain", "詳解：為什麼是這個答案（作答結束才給人看）"),
        Field("bloom", "Bloom 層級 remember／understand／apply／analyze／evaluate／create"),
        Field("level", "難度 1～5"),
        Field("check", "出完題後假裝沒看過答案、從題幹重新解一次的答案（要跟 answer 一致）"),
    )
    return (
        Cmd("today", "今天要學什麼、複習幾題（〔開始〕按鈕）", today, default=True),
        Cmd("new", "開一門新的課", new, WRITE, (
            Field("title", "課名", required=True, check=one_line),
            Field("goal", "學完想做到什麼"),
            Field("level", "程度 beginner／intermediate／advanced", choices=model.LEVELS),
            Field("minutes", "每天大約幾分鐘", check=check.positive_int),
            Field("deadline", "期限 YYYY-MM-DD（考試日之類，可以不寫）", check=check.iso_date),
            Field("lang", "題目的語言（例 zh-TW、en）"),
            Field("cat", "內容類別（例 adult＝18 歲以上；沒有就不寫），被管理者鎖住的類別不能開課"),
        ), positional=1),
        Cmd("courses", "列出我的課", courses_, ai=False),
        Cmd("demo", "加一門示範課：10 題，教你怎麼用這個工具（不用 AI）", demo, WRITE, ai=False),
        Cmd("outline", "我的課與大綱（單元、概念、各有幾題；沒指定課＝列出全部的課）", outline, fields=(course,), positional=1),
        Cmd("unit_add", "幫一門課加單元", unit_add, WRITE, (
            Field("course", "哪一門課（編號例 c1）", required=True),
            Field("title", "單元名稱", required=True),
            Field("objectives", "學習目標（用 ; 分開）"),
            Field("concepts", "這個單元的概念（逗號分開，可以不寫）"),
            Field("order", "第幾個單元", check=check.positive_int),
            Field("cat", "內容類別（例 adult；沒有就不寫）"),
        ), positional=2),
        Cmd("concept_add", "幫單元加概念（題目的標籤）", concept_add, WRITE, (
            Field("unit", "哪一個單元（編號例 u1）", required=True),
            Field("name", "概念名稱", required=True),
            Field("desc", "一句說明"),
        ), positional=2, ai=False),
        Cmd("q_add", "加一題（過了檢查直接進你的題庫，沒過留在草稿區）", q_add, WRITE,
            (Field("unit", "哪一個單元（編號例 u1）", required=True),) + answer_fields),
        Cmd("drafts", "草稿區：沒通過檢查的題與原因", drafts, fields=(course,), positional=1),
        Cmd("approve", "本人替草稿作保（只能蓋過要人判斷的檢查）", approve, WRITE, (
            Field("ids", "題號（逗號分開，例 q3,q5）", required=True),
        ), positional=1, human=True),
        Cmd("q_edit", "改一題（改完再檢查一次；改了答案就當新題）", q_edit, WRITE,
            (Field("id", "題號（例 q3）", required=True),) + edit_fields, positional=1),
        Cmd("q_rm", "刪題", q_rm, DANGER, (Field("ids", "題號（逗號分開）", required=True),), positional=1),
        Cmd("quiz", "考我：開始一場練習（到期的複習＋新題）", quiz, WRITE, (
            course, unit,
            Field("n", "這一場幾題（不寫＝照每天的時間）", check=check.positive_int),
            Field("mode", "mixed（預設）／review（只複習）／new（只新題）", choices=("mixed", "review", "new")),
        )),
        Cmd("ans", "交這一題的答案", ans, WRITE, (Field("text", "你的答案", required=True),), positional=1, human=True),
        Cmd("rate", "自評卡：評自己記得多少", rate, WRITE, (
            Field("grade", "again 忘了／hard 困難／good 記得／easy 太簡單", required=True,
                  choices=("again", "hard", "good", "easy")),
        ), positional=1, human=True),
        Cmd("giveup", "不會：看這一題的解答（算答錯，明天再考）", giveup, WRITE, human=True),
        Cmd("next", "跳過這一題、下一題（不算）", next_, WRITE),
        Cmd("stop", "先停：結束這一場練習", stop, WRITE),
        Cmd("stats", "我學得怎樣：進度、正確率、明天要複習幾題", stats_, fields=(course,), positional=1),
        Cmd("settings", "設定（每天幾題、幾分鐘、嚴格度…；課與單元可以另外設嚴格度）", settings, WRITE, (
            Field("strictness", "嚴格度 strict／normal／gentle（課、單元另外設時可以寫 inherit）"),
            course, unit,
            Field("new_per_day", "每天最多幾題新的（0～200）"),
            Field("max_reviews", "每天最多複習幾題（0～2000）"),
            Field("minutes", "每天大約幾分鐘（1～600）"),
            Field("day_starts_at", "學習日從幾點開始（0～12，預設 4）"),
            Field("keep_answers", "要不要存你的答案原文 yes／no"),
        ), human=True),
        Cmd("course_rm", "刪掉一整門課（題目、複習紀錄一起刪）", course_rm, DANGER, (
            Field("course", "哪一門課（編號例 c1）", required=True),
            Field("with_log", "作答紀錄也一起刪 yes／no（預設 no）"),
        ), positional=1, human=True),
    )
