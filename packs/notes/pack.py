"""📓 子彈筆記（Bullet Journal，Ryder Carroll 的快速記錄法；0.2.0 起「隨手記」和舊的 /bj 子彈筆記合成這一個）：

  /note <內容>          記一筆到今天：沒寫符號＝– 筆記；開頭 • * . 是任務、○ o 是事件、– - 是筆記（或 kind=task|event|note）
  /note_today           今天的每日記錄（• 待做  × 完成  > 已遷移  ✗ 不做了  ○ 事件  – 筆記）
  /note_month [YYYY-MM] 月誌：有記東西的每一天＋這個月還沒做完的任務
  /note_migrate         遷移：以前沒做完的任務一件一件問（搬到今天／已完成／不做了／略過），按鈕
  /note_done <編號>     任務打勾
  /note_find [關鍵字]   找（不寫＝最近 30 筆）；舊的 /note_list 照樣能打
  /note_rm <編號>       刪掉一筆
  /note_col [名稱]      主題清單（collection）：不寫＝列出全部；寫名稱＝看那一本。記進去用 /note <內容> col=<名稱>
  /note_clear           全部刪掉（DANGER：AI 要做會先送確認卡）
  /note_import <…>      把舊的 /bj 子彈筆記搬過來：在舊工具打 /bj_export，照它回的一則一則貼回來（同一筆不會搬兩次）

資料經 pack.store.of(user)（保管箱，密文）：
    {"entries": [{id, kind: task|event|note, text, day: "YYYY-MM-DD", state: open|done|migrated|cancelled,
                  col: "", from: 舊編號|null, at: 秒, src?: "bj:<舊 id>"}], "next_id": 1}
0.1.x 的隨手記存 {"items": [{text, at}]}：SYNOX 載入前由 migrations.py 升上來（data_schema 1）；這裡讀到舊格式也會就地換掉（保險）。
不連網、不開檔、不開別的程式。遷移卡片的按鈕 24 小時後過期（每個在等人的東西都有期限）。
"""

import re
import time
from datetime import date, datetime

from isdtelekit.core.channel import buttons
from isdtelekit.core.registry import DANGER, WRITE, Field

from synox.packs import kit


def now() -> datetime:
    """現在時間（測試換掉這一個）。"""
    return datetime.now()


def empty() -> dict:
    """新的空資料（每次都是新的 dict 和 list，不拿模組層級的常數淺拷貝）。"""
    return {"entries": [], "next_id": 1}


KINDS = ("task", "event", "note")
KIND_NAMES = {"task": "任務", "event": "事件", "note": "筆記"}
PREFIXES = (("task", ("•", "·", "* ", ". ", "[] ", "[ ] ", "□")),
            ("event", ("○", "◯", "o ", "O ", "@ ")),
            ("note", ("–", "—", "- ")))
MIGRATE_PREFIX = "notem:"          # 跟舊 bullet 的 bjm: 分開：兩個同時裝著也不會搶同一顆按鈕
MIGRATE_TTL = 24 * 3600
STATE_MARK = {"open": "•", "done": "×", "migrated": ">", "cancelled": "✗"}
KIND_MARK = {"event": "○", "note": "–"}
WEEK_NAMES = "一二三四五六日"
RECENT = 30
# /bj_export 的格式（舊 bullet 0.1.4 寫、這裡讀）："bj1 " ＋ 一筆一段、段跟段用 ¶ 隔開；
# 一段＝id|YYYYMMDD|t/e/n|o/d/m/x|from|col|text（text 在最後，裡面有 | 也沒關係）
EXPORT_TAG = "bj1"
EXPORT_KIND = {"t": "task", "e": "event", "n": "note"}
EXPORT_STATE = {"o": "open", "d": "done", "m": "migrated", "x": "cancelled"}


def check_ymd(value: str):
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", value or "")
    if not m:
        return "要是 YYYY-MM-DD（例如 2026-11-12）"
    try:
        date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return "不是真的日期"
    return None


def check_month(value: str):
    m = re.match(r"^(\d{4})-(\d{2})$", value or "")
    return None if m and 1 <= int(m.group(2)) <= 12 else "要是 YYYY-MM（例如 2026-11）"


def check_col(value: str):
    v = value.strip()
    return None if 0 < len(v) <= 30 and not re.search(r"[\r\n=]", v) else "名稱 1–30 個字，不能有換行或 ="


def classify(text: str):
    """'• 買牛奶' → ('task', '買牛奶')；沒有開頭符號＝筆記（隨手記的習慣：打什麼就記什麼，不猜）。"""
    t = text.strip()
    for kind, marks in PREFIXES:
        for mark in marks:
            if t.startswith(mark) and len(t) > len(mark.strip()):
                return kind, t[len(mark):].strip()
    return "note", t


def upgrade(d) -> bool:
    """舊的隨手記 {"items": [{text, at}]} → entries（一則一筆 – 筆記，記在當天，編號照舊的順序 1、2、3…）。
    原地改；有改回 True。跟 migrations.py 的 migrate_0_to_1 同一個規則（tests/test_notes.py 比對）。"""
    if not isinstance(d, dict) or "items" not in d:
        return False
    items = d.pop("items") or []
    entries = d.setdefault("entries", [])
    next_id = int(d.get("next_id") or 1)
    for it in items:
        if not isinstance(it, dict) or not str(it.get("text") or "").strip():
            continue
        at = int(it.get("at") or 0)
        entries.append({"id": next_id, "kind": "note", "text": str(it["text"]).strip(),
                        "day": datetime.fromtimestamp(at).date().isoformat(), "state": "open", "col": "",
                        "from": None, "at": at})
        next_id += 1
    d["next_id"] = next_id
    return True


def mark(e: dict) -> str:
    return STATE_MARK.get(e.get("state", "open"), "•") if e["kind"] == "task" else KIND_MARK[e["kind"]]


def line(e: dict, with_day: bool = False) -> str:
    day = ""
    if with_day:
        d = date.fromisoformat(e["day"])
        day = f"{d.month:02d}/{d.day:02d} "
    col = f"〔{e['col']}〕" if with_day and e.get("col") else ""
    return f"[{e['id']}] {day}{mark(e)} {col}{e['text']}"


def migrate_candidates(entries, today: date):
    iso = today.isoformat()
    return sorted((e for e in entries if e["kind"] == "task" and e.get("state", "open") == "open"
                   and not e.get("col") and e["day"] < iso), key=lambda e: e["id"])


def parse_export(raw: str):
    """/bj_export 的一段 → ([紀錄], [看不懂的段])。紀錄：{old, day, kind, state, from, col, text}。"""
    raw = (raw or "").strip()
    if not raw.startswith(EXPORT_TAG + " "):
        return None, []
    rows, bad = [], []
    for part in raw[len(EXPORT_TAG) + 1:].split("¶"):
        part = part.strip()
        if not part:
            continue
        cells = part.split("|", 6)
        try:
            old, ymd, k, s, frm, col, text = cells
            day = date(int(ymd[:4]), int(ymd[4:6]), int(ymd[6:8])).isoformat() if len(ymd) == 8 else ""
            row = {"old": int(old), "day": day, "kind": EXPORT_KIND[k], "state": EXPORT_STATE[s],
                   "from": int(frm) if frm else None, "col": col.strip(), "text": text.strip()}
        except (ValueError, KeyError):
            bad.append(part[:20])
            continue
        if not row["day"] or not row["text"] or (row["col"] and check_col(row["col"])):
            bad.append(part[:20])
            continue
        if row["kind"] != "task":
            row["state"] = "open"
        rows.append(row)
    return rows, bad


def install(app, pack):
    g = pack.group

    def data(user):
        d = pack.store.of(user).load(None)
        if isinstance(d, dict) and "items" in d:          # 0.1.x 的舊格式（SYNOX 沒先升的話）：換掉並存回去
            pack.store.of(user).update(upgrade, empty())
            d = pack.store.of(user).load(None)
        return d or {}

    def entries(user):
        return list(data(user).get("entries", []))

    def change(user, fn):
        def run(d):
            upgrade(d)
            d.setdefault("entries", [])
            return fn(d)
        return pack.store.of(user).update(run, empty())

    def append(user, entry):
        def fn(d):
            entry["id"] = int(d.get("next_id") or 1)
            d["next_id"] = entry["id"] + 1
            d["entries"].append(entry)
            return entry["id"]
        return change(user, fn)

    def add(api, chat_id, user, values):
        kind, text = classify(values["text"])
        if values.get("kind"):
            kind = values["kind"].strip().lower()
        if not text:
            api.send_message(chat_id, "❌ 要寫內容。例：/note 想法、/note • 買牛奶、/note ○ 14:00 開會")
            return
        entry = {"kind": kind, "text": text, "day": values.get("date") or now().date().isoformat(),
                 "state": "open", "col": values.get("col", "").strip(), "from": None, "at": int(time.time())}
        append(user, entry)
        where = f"「{entry['col']}」" if entry["col"] else "今天"
        api.send_message(chat_id, f"📓 記到{where}：{line(entry)}")

    def today_(api, chat_id, user, values):
        today = now().date()
        all_entries = entries(user)
        rows = [e for e in all_entries if e["day"] == today.isoformat() and not e.get("col")]
        head = f"📓 {today.month:02d}/{today.day:02d}（{WEEK_NAMES[today.weekday()]}）"
        lines = [head] + ([line(e) for e in rows] or ["還沒記東西。/note 想法、/note • 買牛奶、/note ○ 14:00 開會"])
        old = migrate_candidates(all_entries, today)
        if old:
            lines.append(f"----\n以前還有 {len(old)} 件任務沒處理 → /note_migrate")
        api.send_message(chat_id, "\n".join(lines))

    def month(api, chat_id, user, values):
        today = now().date()
        key = values.get("month") or today.strftime("%Y-%m")
        rows = [e for e in entries(user) if e["day"].startswith(key) and not e.get("col")]
        if not rows:
            api.send_message(chat_id, f"📅 {key} 月誌：這個月還沒記東西。")
            return
        lines = [f"📅 {key} 月誌"]
        by_day = {}
        for e in rows:
            by_day.setdefault(e["day"], []).append(e)
        for day in sorted(by_day):
            d = date.fromisoformat(day)
            items = by_day[day]
            events = [e["text"] for e in items if e["kind"] == "event"]
            counts = []
            tasks = [e for e in items if e["kind"] == "task"]
            if tasks:
                counts.append(f"•{sum(1 for e in tasks if e.get('state', 'open') == 'open')}/{len(tasks)}")
            notes = sum(1 for e in items if e["kind"] == "note")
            if notes:
                counts.append(f"–{notes}")
            star = "▸" if d == today else " "
            text = "、".join(events[:3]) + ("…" if len(events) > 3 else "")
            lines.append(f"{star}{d.day:02d} {WEEK_NAMES[d.weekday()]} {('○ ' + text) if text else ''} {' '.join(counts)}"
                         .rstrip())
        open_tasks = [e for e in rows if e["kind"] == "task" and e.get("state", "open") == "open"]
        lines.append("----")
        lines.append(f"這個月還沒做完的任務（{len(open_tasks)}）" if open_tasks else "這個月的任務都處理完了 🎉")
        lines += [line(e, with_day=True) for e in open_tasks[:30]]
        api.send_message(chat_id, "\n".join(lines))

    def card(entry, left: int):
        d = date.fromisoformat(entry["day"])
        text = f"🔀 遷移（還有 {left} 件）\n{line(entry)}\n記在 {d.month:02d}/{d.day:02d}，現在要怎麼辦？"
        markup = buttons([("➡️ 搬到今天", f"{MIGRATE_PREFIX}m:{entry['id']}"), ("× 已完成", f"{MIGRATE_PREFIX}d:{entry['id']}")],
                         [("✗ 不做了", f"{MIGRATE_PREFIX}x:{entry['id']}"), ("略過", f"{MIGRATE_PREFIX}s:{entry['id']}")])
        return text, markup

    def migrate(api, chat_id, user, values):
        old = migrate_candidates(entries(user), now().date())
        if not old:
            api.send_message(chat_id, "🔀 沒有要遷移的任務 🎉")
            return
        text, markup = card(old[0], len(old))
        api.send_message(chat_id, text, reply_markup=markup)

    def on_migrate(api, cb):
        try:
            _, action, raw_id = cb.data.split(":", 2)
            entry_id = int(raw_id)
        except ValueError:
            api.answer_callback_query(cb.cq_id, text="看不懂這顆按鈕")
            return
        if action not in ("m", "d", "x", "s"):
            api.answer_callback_query(cb.cq_id, text="看不懂這顆按鈕")
            return
        if cb.message_date and time.time() - float(cb.message_date) > MIGRATE_TTL:
            api.answer_callback_query(cb.cq_id, text="⌛ 這張卡超過 24 小時了，請重新 /note_migrate")
            api.remove_buttons(cb.chat_id, cb.message_id)
            return
        user = cb.clicker_id
        today = now().date()

        def apply(d):
            lst = d["entries"]
            target = next((e for e in lst if e["id"] == entry_id), None)
            if target is None or target.get("state", "open") != "open" or target["kind"] != "task":
                return "gone"
            if action == "m":
                target["state"] = "migrated"
                new = {"kind": "task", "text": target["text"], "day": today.isoformat(), "state": "open", "col": "",
                       "from": target["id"], "at": int(time.time()), "id": int(d.get("next_id") or 1)}
                d["next_id"] = new["id"] + 1
                lst.append(new)
                return f"搬到今天了（新編號 {new['id']}）"
            if action == "d":
                target["state"] = "done"
                return "打勾了"
            if action == "x":
                target["state"] = "cancelled"
                return "劃掉了"
            return "略過"

        said = change(user, apply)
        api.answer_callback_query(cb.cq_id, text="這件已經處理過了" if said == "gone" else said)
        rest = [e for e in migrate_candidates(entries(user), today) if e["id"] > entry_id]
        if rest:
            text, markup = card(rest[0], len(rest))
            api.edit_message_text(cb.chat_id, cb.message_id, text, reply_markup=markup)
            return
        left = migrate_candidates(entries(user), today)
        tail = f"略過的還有 {len(left)} 件，下次 /note_migrate 再問。" if left else "以前的任務都處理完了。"
        api.edit_message_text(cb.chat_id, cb.message_id, f"🔀 這一輪遷移完成。{tail}\n今天的清單：/note_today")
        api.remove_buttons(cb.chat_id, cb.message_id)

    def done(api, chat_id, user, values):
        n = int(values["n"])

        def mark_done(d):
            e = next((x for x in d["entries"] if x["id"] == n), None)
            if e is None:
                return None
            if e["kind"] != "task":
                return "not_task", dict(e)
            was = e.get("state", "open")
            if was == "open":
                e["state"] = "done"
            return was, dict(e)

        found = change(user, mark_done)
        if found is None:
            api.send_message(chat_id, f"❌ 沒有 [{n}] 這一筆（/note_today 看編號）。")
            return
        was, e = found
        if was == "not_task":
            api.send_message(chat_id, f"[{n}] 是{KIND_NAMES[e['kind']]}，只有任務能打勾。")
        elif was != "open":
            api.send_message(chat_id, f"[{n}] 已經是 {mark(e)} 了：{e['text']}")
        else:
            api.send_message(chat_id, f"× 完成：{e['text']}")

    def rm(api, chat_id, user, values):
        n = int(values["n"])

        def drop(d):
            lst = d["entries"]
            for i, e in enumerate(lst):
                if e["id"] == n:
                    return lst.pop(i)
            return None

        gone = change(user, drop)
        if gone is None:
            api.send_message(chat_id, f"❌ 沒有 [{n}] 這一筆（/note_find 看編號）。")
            return
        api.send_message(chat_id, f"🗑 刪掉了：{line(gone)}")

    def find(api, chat_id, user, values):
        kw = values.get("keyword", "").strip()
        all_entries = entries(user)
        if kw:
            low = kw.lower()
            rows = [e for e in all_entries if low in e["text"].lower() or low in e.get("col", "").lower()]
            if not rows:
                api.send_message(chat_id, f"🔎 沒有含「{kw}」的。")
                return
            head = f"🔎 含「{kw}」的（{len(rows)} 筆）"
        else:
            if not all_entries:
                api.send_message(chat_id, "📓 還沒有記東西。/note <內容> 記一筆。")
                return
            rows = all_entries
            head = f"📓 最近 {min(len(rows), RECENT)} 筆（共 {len(rows)} 筆）"
        shown = rows[-RECENT:]
        more = [f"…更早的還有 {len(rows) - len(shown)} 筆，帶關鍵字找：/note_find <字>"] if len(rows) > len(shown) else []
        api.send_message(chat_id, "\n".join([head] + more + [line(e, with_day=True) for e in shown]))

    def col(api, chat_id, user, values):
        name = values.get("name", "").strip()
        all_entries = entries(user)
        if not name:
            counts = {}
            for e in all_entries:
                if e.get("col"):
                    counts[e["col"]] = counts.get(e["col"], 0) + 1
            if not counts:
                api.send_message(chat_id, "📚 還沒有主題清單。記一筆就有：/note 原子習慣 col=書單")
                return
            api.send_message(chat_id, "\n".join(["📚 主題清單"] + [f"• {k}（{v}）" for k, v in sorted(counts.items())]
                                                + ["看一本：/note_col <名稱>"]))
            return
        rows = [e for e in all_entries if e.get("col") == name]
        if not rows:
            api.send_message(chat_id, f"📚「{name}」是空的。記一筆：/note <內容> col={name}")
            return
        api.send_message(chat_id, "\n".join([f"📚 {name}（{len(rows)}）"] + [line(e) for e in rows]))

    def clear(api, chat_id, user, values):
        def wipe(d):
            count = len(d["entries"])
            d["entries"] = []
            return count
        count = change(user, wipe)
        api.send_message(chat_id, f"🗑 全部刪掉了（{count} 筆）。編號接著往下編，不會重複。")

    def import_(api, chat_id, user, values):
        rows, bad = parse_export(values["data"])
        if rows is None:
            api.send_message(chat_id, "❌ 這不是 /bj_export 給的內容。在舊的子彈筆記打 /bj_export，照它回的一則一則整段貼回來。")
            return

        def put(d):
            lst = d["entries"]
            by_src = {e["src"]: e["id"] for e in lst if e.get("src")}
            added = skipped = 0
            for r in rows:
                src = f"bj:{r['old']}"
                if src in by_src:
                    skipped += 1
                    continue
                new_id = int(d.get("next_id") or 1)
                d["next_id"] = new_id + 1
                lst.append({"id": new_id, "kind": r["kind"], "text": r["text"], "day": r["day"], "state": r["state"],
                            "col": r["col"], "from": by_src.get(f"bj:{r['from']}") if r["from"] else None,
                            "at": int(time.time()), "src": src})
                by_src[src] = new_id
                added += 1
            return added, skipped

        added, skipped = change(user, put)
        parts = [f"📥 從舊的子彈筆記搬進 {added} 筆"]
        if skipped:
            parts.append(f"{skipped} 筆之前搬過了，略過")
        if bad:
            parts.append(f"{len(bad)} 段看不懂，沒搬")
        api.send_message(chat_id, "，".join(parts) + "。看今天：/note_today；看月誌：/note_month")

    kit.command(g, "add", add, "記一筆（沒寫符號＝– 筆記；• 任務 ○ 事件）", default=True, effect=WRITE, positional=1,
                usage="<內容>（例：想法、• 買牛奶、○ 14:00 開會） [kind=task|event|note] [col=…] [date=YYYY-MM-DD]",
                fields=[Field("text", "內容（可以用 • ○ – 開頭指定種類；沒寫＝筆記）", required=True),
                        Field("kind", "種類 task／event／note（不寫＝看開頭符號，沒有就是筆記）", choices=KINDS),
                        Field("col", "記進哪一本主題清單（不寫＝今天的每日記錄）", check=check_col),
                        Field("date", "記在哪一天 YYYY-MM-DD（補記用；不寫＝今天）", check=check_ymd)])
    kit.command(g, "today", today_, "今天的每日記錄")
    kit.command(g, "month", month, "月誌（每一天＋還沒做完的任務）",
                fields=[Field("month", "月份 YYYY-MM（不寫＝這個月）", check=check_month)])
    migrate_node = kit.command(g, "migrate", migrate, "遷移：以前沒做完的任務，一件一件決定（按鈕）", effect=WRITE)
    kit.command(g, "done", done, "任務打勾（編號看 /note_today）", effect=WRITE,
                fields=[Field("n", "編號", required=True, check=kit.positive_int)])
    kit.command(g, "find", find, "找（帶關鍵字）；不寫＝最近 30 筆", legacy="/note_list",
                fields=[Field("keyword", "關鍵字")])
    kit.command(g, "rm", rm, "刪掉一筆（記錯時用）", effect=WRITE,
                fields=[Field("n", "編號", required=True, check=kit.positive_int)])
    kit.command(g, "col", col, "主題清單：不寫＝列出全部，寫名稱＝看那一本",
                fields=[Field("name", "清單名稱", check=check_col)])
    kit.command(g, "clear", clear, "全部刪掉（救不回來）", effect=DANGER)
    kit.command(g, "import", import_, "把舊的 /bj 子彈筆記搬過來（貼 /bj_export 給的內容）", effect=WRITE, ai=False,
                fields=[Field("data", "/bj_export 給的那一段", required=True)])
    try:
        app.registry.bind_callback(MIGRATE_PREFIX, migrate_node.path, on_migrate)
    except ValueError:
        pass        # pack reload：舊的前綴還綁著（SYNOX 已知限制），沿用舊的那一個

    def today_route(user):
        """Web UI 面板（panel.html）：今天的每日記錄＋以前沒處理的任務數。只回這個人自己的。"""
        today = now().date()
        all_entries = entries(user)
        rows = [e for e in all_entries if e["day"] == today.isoformat() and not e.get("col")]
        return {"today": today.isoformat(),
                "label": f"{today.month:02d}/{today.day:02d}（{WEEK_NAMES[today.weekday()]}）",
                "entries": [{"id": e["id"], "mark": mark(e), "kind": e["kind"], "state": e.get("state", "open"),
                             "text": e["text"]} for e in rows],
                "to_migrate": len(migrate_candidates(all_entries, today))}

    pack.web_route("today", today_route)
