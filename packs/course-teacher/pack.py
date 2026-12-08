"""🎓 自學家教（course-teacher）的入口：install() 把 bridge 的指令表、按鈕、面板掛到 SYNOX 上。

    指令      kit.command(group, cmd.name, …)        /<group>（今天）、/<group>_quiz、/<group>_ans …（group 在 pack.json）
    按鈕      app.registry.bind_callback("mt:", …)   綁在只給本人的 ans 指令上：按的人一定是本人
    面板      pack.web_route("today", …)             只有數字與課名，不顯示題目

資料只經 pack.store.of(user)（保管箱，密文；engine/store.py 的 5 份文件）。不連網、不叫 AI、不開程式、不寫檔案。
經 AI 呼叫時（api.via_ai）：回的字照樣是 bridge 產生的（沒有答案），另外多送一行精簡 JSON 給 AI；
出題的那一則帶按鈕、直接給本人（AI 只拿到前 300 字）。這個檔要以套件身分載入（pack.json python.package=true）。
"""
import json
from datetime import datetime

from isdtelekit.core.registry import DANGER, READ, WRITE, Field
from synox.packs import kit

from .bridge import commands, views
from .engine import clock, plan, policy, session, stats
from .engine.errors import Locked, Refused
from .engine.store import Docs

EFFECTS = {"READ": READ, "WRITE": WRITE, "DANGER": DANGER}
LOCK_PREF = "courseteacher.lock"   # pack.json agent.prefs 宣告的鍵：被鎖住的內容類別（ADR-0017 #14；跟群組名無關）
AI_LINE = "〔給 AI 的摘要〕"


def now():                          # 唯一碰時鐘的地方（測試會換掉）
    return datetime.now()


def install(app, pack):
    group = pack.group
    g = pack.manifest.group
    nodes = {}
    for cmd in commands.table(Field, kit.checks):
        nodes[cmd.name] = kit.command(group, cmd.name, _handler(pack, cmd, g), cmd.summary, fields=cmd.fields,
                                      positional=cmd.positional, effect=EFFECTS[cmd.effect], default=cmd.default,
                                      ai=cmd.ai and not cmd.human)
    try:
        app.registry.bind_callback(views.PREFIX, nodes["ans"].path, _on_button(pack, g))
    except ValueError:
        pass                        # pack reload：舊的前綴還綁著（SYNOX 已知限制），沿用舊的那一個
    pack.web_route("today", lambda user: _today_route(pack, user))


def _locks(pack, user, chat_id):
    """類別鎖：擁有者在 SYNOX「習慣與規則」設的 mentor.lock（pack.prefs）。舊版 SYNOX、測試的假 pack 沒有 prefs＝沒鎖。"""
    prefs = getattr(pack, "prefs", None)
    if not callable(prefs):
        return []
    try:
        return policy.locks_from((prefs(user, chat_id) or {}).get(LOCK_PREF))
    except Exception:
        return []


def _not_human_now():
    """只給本人的指令自己再檢查一次（真正的邊界是 pack.json 的 callers）：AI、排程、背景工作叫的一律拒。"""
    return kit.caller().kind in ("ai", "schedule", "system")


def _handler(pack, cmd, g):
    def handler(api, chat_id, user, values):
        via_ai = getattr(api, "via_ai", False) is True
        if cmd.human and (via_ai or _not_human_now()):
            raise kit.Refused(kit.NOT_HUMAN)
        docs = Docs(pack.store.of(user))
        locks = _locks(pack, user, chat_id)
        origin = "ai" if (via_ai or kit.caller().kind == "ai") else "human"
        ctx = commands.Ctx(docs, clock.to_t(now()), locks, origin, g)
        try:
            if docs.store.get("locks") != locks:
                docs.touch("store")
                docs.store["locks"] = locks          # 按鈕回呼拿不到 prefs：用最近一次看到的
            reply = cmd.run(ctx, values)
            docs.save()
        except Refused as e:
            _emit(api, chat_id, commands.Reply(f"❌ {e.text}", ai={"error": e.code, "message": e.text}), via_ai)
            return
        _emit(api, chat_id, reply, via_ai)
    return handler


def _emit(api, chat_id, reply, via_ai):
    """單一出口：先送主要的那一則（可能帶按鈕）、再送其他的（出題的那一則一定帶按鈕）；
    經 AI 呼叫時最後多送一行精簡 JSON（純文字送回同一個聊天＝SYNOX 只交給 AI，不給人看）。"""
    if reply.text:
        api.send_message(chat_id, reply.text, reply_markup=reply.markup)
    for text, markup in reply.more:
        if text:
            api.send_message(chat_id, text, reply_markup=markup)
    if via_ai and reply.ai is not None:
        api.send_message(chat_id, AI_LINE + json.dumps(compact(reply.ai), ensure_ascii=False, separators=(",", ":")))


def compact(value):
    """給 AI 的精簡 JSON 再瘦一點（小模型的 context 很小）：拿掉空的欄位（None、""、[]、{}）；False 與 0 有意思，留著。"""
    if isinstance(value, dict):
        out = {k: compact(v) for k, v in value.items()}
        return {k: v for k, v in out.items() if v not in (None, "", [], {})}
    if isinstance(value, list):
        return [compact(v) for v in value]
    return value


def _button_locks(pack, user, chat_id, docs):
    """按鈕也每次重讀類別鎖（審查 A4：這一場中途才鎖的也要擋）；沒有 pack.prefs（舊版 SYNOX、測試的假 pack）才用存著的那一份。"""
    if callable(getattr(pack, "prefs", None)):
        return _locks(pack, _Clicker(user), chat_id)
    return list(docs.store.get("locks") or [])


class _Clicker:
    """按鈕回呼只有按的人的 tg_id（int）；pack.prefs 要的是「有 tg_id 的使用者」，給它這個就夠。"""
    def __init__(self, tg_id):
        self.tg_id = tg_id


def _on_button(pack, g):
    """按鈕：mt:go（開始／繼續）、mt:<場次>:<nonce>:<動作>（a/t 作答、f 翻面、r 自評、g 看解答、s 跳過、x 結束）。按的人一定是本人（綁在 ans 上，SYNOX 先 authorize）。"""
    def on_button(api, cb):
        user = cb.clicker_id
        docs = Docs(pack.store.of(user))
        ctx = commands.Ctx(docs, clock.to_t(now()), _button_locks(pack, user, cb.chat_id, docs), "human", g)
        data = cb.data[len(views.PREFIX):]
        try:
            if data == "go":
                api.answer_callback_query(cb.cq_id)
                reply = _go(ctx)
            else:
                reply = _act(api, cb, ctx, data)
                if reply is None:
                    return
            docs.save()
        except Refused as e:
            api.answer_callback_query(cb.cq_id, text=e.text[:180])
            return
        _emit(api, cb.chat_id, reply, False)
    return on_button


def _go(ctx):
    """〔開始〕／〔繼續〕：有進行中的一場就重送目前這一題（被刪、回到草稿、被鎖了就換下一題），沒有就開一場。"""
    if session.current(ctx.docs):
        if session.resume(ctx.docs, ctx.t, ctx.locks) is not None:
            return commands.Reply(more=[commands.question_reply(ctx)])
        return commands.Reply(more=commands.end_session(ctx))
    return commands.quiz(ctx, {})


def _act(api, cb, ctx, data):
    parts = data.split(":")
    if len(parts) != 3:
        api.answer_callback_query(cb.cq_id, text="看不懂這顆按鈕")
        return None
    sid, nonce, act = parts
    if not session.check_button(ctx.docs, sid, nonce):
        api.answer_callback_query(cb.cq_id, text="⌛ 這張卡已經過了")
        api.remove_buttons(cb.chat_id, cb.message_id)
        return None
    _s, att, item = session.current_item(ctx.docs)
    hit = session.item_lock(ctx.docs, item, ctx.locks)
    if hit:
        raise Locked(hit)                                       # 這一場中途才鎖的：按鈕也不再作答
    api.answer_callback_query(cb.cq_id)
    if act.startswith("a") and act[1:].isdigit() and item.get("kind") == "choice":
        given = "ABCDEFGHIJ"[int(act[1:])] if int(act[1:]) < 10 else ""
    elif act in ("t1", "t0") and item.get("kind") == "tf":
        given = "對" if act == "t1" else "錯"
    elif act == "f" and item.get("kind") == "self":
        session.flip(ctx.docs, ctx.locks)
        api.remove_buttons(cb.chat_id, cb.message_id)
        s, att, item = session.current_item(ctx.docs)
        text, markup = views.back_side(s, att, item)
        return commands.Reply(text, markup)
    elif act[:1] == "r" and act[1:] in ("1", "2", "3", "4") and item.get("kind") == "self":
        api.remove_buttons(cb.chat_id, cb.message_id)
        return commands.rate(ctx, {"grade": ("again", "hard", "good", "easy")[int(act[1:]) - 1]})
    elif act == "g" and item.get("kind") != "self":
        api.remove_buttons(cb.chat_id, cb.message_id)
        return commands.giveup(ctx, {})
    elif act == "s":
        api.remove_buttons(cb.chat_id, cb.message_id)
        return commands.next_(ctx, {})
    elif act == "x":
        api.remove_buttons(cb.chat_id, cb.message_id)
        return commands.stop(ctx, {})
    else:
        return None
    api.remove_buttons(cb.chat_id, cb.message_id)
    out = session.answer(ctx.docs, given, ctx.t, ctx.locks)
    return commands._after_answer(ctx, out)


def _today_route(pack, user):
    """工具頁的小面板（GET /today）：今天的數字、每門課的精熟進度。只回這個人自己的；不含任何題目。"""
    docs = Docs(pack.store.of(user))
    t = clock.to_t(now())
    locks = list(docs.store.get("locks") or [])
    s = plan.summary(docs, t, locks)
    ms = stats.mastery(docs)
    rows = []
    for cid, c in docs.courses["courses"].items():
        prog = stats.course_progress(docs, cid, ms)
        rows.append({"id": cid, "title": c.get("title", ""), "mastered": prog["mastered"], "total": prog["total"],
                     "locked": bool(policy.locked(locks, c))})
    return {"day": s["day"], "due": s["due"], "new": s["new"], "minutes": s["minutes"], "done": s["done_today"],
            "courses": rows}
