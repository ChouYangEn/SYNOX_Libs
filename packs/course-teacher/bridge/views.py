"""訊息排版（純文字，Telegram／網頁都看得懂）。群組名一律從 g 傳進來（pack.json 的 group），不寫死。

這裡分兩種：
- 給 AI 也可能看到的（today、courses、outline、stats、quiz 的開場…）：**不放任何題庫裡的答案、接受清單、詳解**；
  跟目前這一題有關的只用 attempt.ai_view 的結果。
- 只在本人路徑用的（feedback：/…_ans、按鈕之後）：作答結束才放正解與詳解。
出題的那一則一定帶按鈕（直接給本人；經 AI 呼叫時 AI 只拿到前 300 字，SYNOX 的 CaptureApi）。"""
from __future__ import annotations

from typing import List, Optional, Tuple

from ..engine import attempt, grade, lint

PREFIX = "mt:"
LEVEL_NAMES = {"strict": "嚴格", "normal": "一般", "gentle": "溫和"}
STATE_NAMES = {"open": "還沒作答", "tried": "答錯過、還能再答", "flipped": "翻面了、還沒自評", "closed": "答完了"}
RATE_BUTTONS = (("😵 忘了", "r1"), ("😓 困難", "r2"), ("🙂 記得", "r3"), ("😎 太簡單", "r4"))


def cb(session_id: str, nonce: str, act: str) -> str:
    return f"{PREFIX}{session_id}:{nonce}:{act}"


def keyboard(*rows) -> dict:
    return {"inline_keyboard": [[{"text": text, "callback_data": data} for text, data in row] for row in rows if row]}


def question(g: str, session: dict, att: dict, item: dict, course_title: str, unit_title: str) -> Tuple[str, dict]:
    """出題的那一則（帶按鈕）。"""
    sid, nonce = session["id"], att["nonce"]
    pos = min(session["pos"] + 1, session["main"]) if not att.get("retry") else session["main"]
    head = f"🔁 再試一次（這一場答錯的題）" if att.get("retry") else f"📝 第 {pos}／{session['main']} 題"
    lines = [f"{head}（{course_title} · {unit_title}）", "", str(item.get("stem") or "")]
    kind = item.get("kind")
    rows = []
    if kind in ("choice", "multi"):
        shown = attempt.displayed_choices(att, item)
        lines.append("")
        lines += [f"{grade.LETTERS[i]}. {c}" for i, c in enumerate(shown)]
        if kind == "choice":
            rows.append([(grade.LETTERS[i], cb(sid, nonce, f"a{i}")) for i in range(len(shown))])
            lines += ["", "按按鈕作答。"]
        else:
            lines += ["", f"可以選好幾個：/{g}_ans A,C"]
    elif kind == "tf":
        rows.append([("⭕ 對", cb(sid, nonce, "t1")), ("❌ 錯", cb(sid, nonce, "t0"))])
        lines += ["", "按按鈕作答。"]
    elif kind == "self":
        rows.append([("🔄 翻面", cb(sid, nonce, "f"))])
        lines += ["", "先在心裡想好答案，再翻面。"]
    else:
        hint = "數字（可以帶單位）" if kind == "num" else "答案"
        lines += ["", f"作答：/{g}_ans <{hint}>"]
    if kind == "self":
        rows.append([("⏭ 跳過", cb(sid, nonce, "s")), ("⏹ 結束", cb(sid, nonce, "x"))])
    else:
        rows.append([("🤷 不會，看解答", cb(sid, nonce, "g")), ("⏭ 跳過", cb(sid, nonce, "s")),
                     ("⏹ 結束", cb(sid, nonce, "x"))])
    return "\n".join(lines), keyboard(*rows)


def back_side(session: dict, att: dict, item: dict) -> Tuple[str, dict]:
    sid, nonce = session["id"], att["nonce"]
    text = f"{item.get('stem')}\n\n🔄 背面：{grade.canonical_answer(item)}\n\n你記得多少？"
    return text, keyboard([(label, cb(sid, nonce, act)) for label, act in RATE_BUTTONS])


def feedback(out: dict, level: str) -> str:
    """本人交答案之後的回饋（只在本人路徑用）。作答結束（final）才給正解與詳解。"""
    item = out["item"]
    if out.get("err") == "giveup":
        lines = [f"🤷 解答：{out.get('shown') or attempt.shown_answer(None, item)}"]
        if item.get("explain"):
            lines.append(f"💡 {item['explain']}")
        lines.append("這題算答錯：明天會再考一次" + ("。" if out.get("retry_done") else "，這一場最後也會再出一次。"))
        return "\n".join(lines)
    if out.get("err") == "format":
        return f"🤔 {out.get('detail') or '看不懂這個答案'}，再寫一次（這次不算）。"
    if out["ok"]:
        lines = ["✅ 對了！"]
        if out.get("err") == "typo":
            lines.append(f"（有一點筆誤：標準寫法是 {grade.canonical_answer(item)}）")
    elif not out["final"]:
        left = out.get("left", 0)
        if level == "strict":
            return f"❌ 不對。還可以再答 {left} 次。"
        if level == "gentle" and out.get("err") == "near":
            return f"❌ 不對，不過很接近了——檢查一下計算的細節。還可以再答 {left} 次。"
        if level == "gentle" and item.get("kind") == "num":
            return f"❌ 不對，差得有點多——回頭看看用的公式或單位。還可以再答 {left} 次。"
        return f"❌ 不對，再想一次。還可以再答 {left} 次。"
    else:
        lines = [f"❌ 不對。正解：{out.get('shown') or attempt.shown_answer(None, item)}"]
        if out.get("err") == "partial":
            lines.append("（選對了一部分）")
    if item.get("explain"):
        lines.append(f"💡 {item['explain']}")
    if item.get("origin") == "ai":
        lines.append("（這題是 AI 出的；覺得題目有錯可以改題或刪掉）")
    if out["final"] and not out["ok"] and not out.get("retry_done"):
        lines.append("這題會在這一場最後再出一次。")
    return "\n".join(lines)


def session_done(g: str, summary: dict, tomorrow: int) -> str:
    lines = [f"🏁 這一場結束：答了 {summary['answered']} 題，第一次就答對 {summary['correct']} 題。"]
    if summary.get("retried"):
        lines.append(f"本場最後重做了 {summary['retried']} 題（重做的不算進排程）。")
    lines.append(f"明天預計要複習 {tomorrow} 題。看進度：/{g}_stats")
    return "\n".join(lines)


def today(g: str, s: dict, session: Optional[dict], ai_cur: dict, n_courses: int, learn=(), empty=(), bare=()) -> str:
    if not n_courses:
        return (f"🎓 還沒有課。先試試示範課（10 題，教你怎麼用）：/{g}_demo\n"
                f"自己開一門：/{g}_new 課名 minutes=20\n"
                "或直接跟 AI 說你想學什麼、每天有多少時間，它會幫你排大綱、出題。")
    lines = [f"📅 今天（{s['day']}）：複習 {s['due']} 題、新的 {s['new']} 題，約 {s['minutes']} 分鐘。"]
    if s["due_all"] > s["due"]:
        lines.append(f"（到期的一共 {s['due_all']} 題，超過今天的上限或時間的明天再排）")
    for u in learn:
        names = "、".join(u["concepts"])
        lines.append(f"📖 今天新學：{u['id']} {u['title']}" + (f"（{names}）" if names else "") + f" {u['n']} 題")
    if s["done_today"]:
        lines.append(f"今天已經做了 {s['done_today']} 題。")
    for cid in list(bare)[:2]:
        lines.append(f"🧩 {cid} 還沒有單元：跟 AI 說「幫我排 {cid} 的大綱」，或 /{g}_unit_add {cid} 單元名稱")
    if empty:
        shown = "、".join(f"{u['id']} {u['title']}" for u in list(empty)[:3])
        lines.append(f"✏️ 還沒有題目：{shown}。跟 AI 說「幫 {empty[0]['id']} 出 5 題」")
    if session and session.get("cur"):
        lines.append(f"▶ 有一場還沒做完（第 {min(session['pos'] + 1, session['main'])}／{session['main']} 題，"
                     f"{STATE_NAMES.get(ai_cur.get('state'), '進行中')}）。按〔繼續〕把這一題再送一次。")
    if not s["due"] and not s["new"] and not (session and session.get("cur")):
        lines.append("今天沒有要做的了 🎉 想多練：/" + g + "_quiz mode=new n=5")
    lines.append(f"要每天提醒的話：/remind_add 20:00 自學家教的練習（/{g}） repeat=daily")
    lines.append("建議在新的對話裡練習（出題的對話裡 AI 看過答案）。")
    return "\n".join(lines)


def stats_all(g: str, rows: List[dict]) -> str:
    if not rows:
        return f"🎓 還沒有課。/{g}_new 開一門，或 /{g}_demo 先試示範課。"
    lines = ["📈 你的課："]
    for r in rows:
        rate = f"、第一次答對 {round(r['correct'] * 100 / r['answered'])}%" if r["answered"] else ""
        lines.append(f"• {r['id']} {r['title']}：精熟 {r['mastered']}／{r['total']} 個概念；答了 {r['answered']} 題{rate}；"
                     f"明天到期 {r['due_tomorrow']}")
    lines.append(f"看一門課的細節：/{g}_stats c1")
    return "\n".join(lines)


def courses_list(g: str, rows: List[dict], locks) -> str:
    if not rows:
        return f"🎓 還沒有課。/{g}_new 開一門，或 /{g}_demo 先試示範課。"
    out = ["🎓 你的課："]
    for c in rows:
        tag = " 🔒 鎖住了" if set(c.get("cat") or []) & set(locks) else ""
        cat = f" ［{','.join(c['cat'])}］" if c.get("cat") else ""
        strict = f" · 嚴格度 {LEVEL_NAMES.get(c['strict'], c['strict'])}" if c.get("strict") else ""
        out.append(f"• {c['id']} {c['title']}（{c.get('level')}）{cat}{strict} — 精熟 {c['mastered']}／{c['total']} 個概念、"
                   f"題庫 {c['items']} 題{tag}")
    out.append(f"看大綱：/{g}_outline c1")
    return "\n".join(out)


def outline(g: str, course: dict, units: List[dict], concepts: dict, counts: dict, locks) -> str:
    lock = " 🔒 鎖住了：不能出題、不能練習" if set(course.get("cat") or []) & set(locks) else ""
    lines = [f"📚 {course['id']} {course['title']}{lock}"]
    if course.get("goal"):
        lines.append(f"目標：{course['goal']}")
    if not units:
        lines.append(f"還沒有單元：/{g}_unit_add course={course['id']} title=…")
    for u in units:
        ulock = " 🔒" if set(u.get("cat") or []) & set(locks) else ""
        strict = f" · 嚴格度 {LEVEL_NAMES.get(u['strict'], u['strict'])}" if u.get("strict") else ""
        c = counts.get(u["id"], {})
        lines.append(f"\n{u['id']} {u['title']}{ulock}{strict} — 題庫 {c.get('active', 0)} 題、草稿 {c.get('draft', 0)} 題")
        for o in u.get("objectives") or []:
            lines.append(f"  🎯 {o}")
        for k in u.get("concepts") or []:
            if k in concepts:
                lines.append(f"  · {k} {concepts[k]['name']}")
    return "\n".join(lines)


def lint_result(g: str, out: dict) -> str:
    """加題、改題的結果（給 AI 修題用）：沒有任何答案原文。"""
    block = [c for c, s in out["codes"] if s == lint.BLOCK]
    warn = [c for c, s in out["codes"] if s == lint.WARN]
    if out["status"] == "active":
        lines = [f"✅ {out['id']} 通過檢查，進了題庫。"]
    else:
        lines = [f"📝 {out['id']} 沒通過檢查，留在草稿區："] + [f"  ✗ {c}：{lint.reason(c)}" for c in block]
        lines.append(f"修好用 /{g}_q_edit id={out['id']} …（改完會再檢查一次）")
    if warn:
        lines.append("提醒：" + "；".join(f"{c}（{lint.reason(c)}）" for c in warn))
    if out.get("reset"):
        lines.append("答案改了：這一題的複習紀錄重設，當新題。")
    return "\n".join(lines)


def drafts(g: str, rows: List[dict], reveal=None) -> str:
    """草稿區（沒過檢查的題，備課模式）。reveal＝None：本人看，含答案；經 AI 呼叫時 reveal(題) 為真的才放答案與 check
    （只有 AI 自己寫、從來沒進過題庫的草稿；本人出的題、進過題庫又改回草稿的題一律不給，審查 A1）。"""
    if not rows:
        return "📝 草稿區是空的：交進來的題都通過檢查了。"
    out = [f"📝 草稿區（{len(rows)} 題；沒通過檢查，不會出在練習裡）"]
    for r in rows[:30]:
        why = "、".join(lint.reason(c) for c in r.get("blocked") or [])
        if reveal is None or reveal(r):
            ans = f"答案：{grade.canonical_answer(r) or '（沒有）'}；check：{r.get('check') or '（沒填）'}"
        else:
            ans = "答案：（本人出的題或進過題庫的題，不給 AI 看；請本人修）"
        out.append(f"• {r['id']}（{r.get('kind')}）{str(r.get('stem') or '')[:60]}\n  {ans}\n  ✗ {why}")
    if len(rows) > 30:
        out.append(f"…還有 {len(rows) - 30} 題")
    out.append(f"改題：/{g}_q_edit id=… ；刪：/{g}_q_rm ids=…")
    return "\n".join(out)


def stats(g: str, course: dict, rows: List[dict], progress: dict) -> str:
    lines = [f"📈 {course['id']} {course['title']}：精熟 {progress['mastered']}／{progress['total']} 個概念"]
    for r in rows:
        rate = "—" if r["rate"] is None else f"{round(r['rate'] * 100)}%"
        lines.append(f"• {r['id']} {r['title']}：答了 {r['answered']} 題、正確率 {rate}；學過 {r['learned']}／{r['items']} 題；"
                     f"明天到期 {r['due_tomorrow']}、後天 {r['due_after']}")
    lines.append("（正確率只算每一題第一次作答；精熟要不靠任何幫助、跨兩天、至少三題不同的題）")
    return "\n".join(lines)
