"""詞彙表（vocab）：載入、檢查、合併使用者自己加的。只用標準函式庫，不碰檔案、不認識 SYNOX。

內建詞彙表在 `content/vocab.json`（由 pack.py 的 Content 讀進來，傳 dict 進來，引擎不碰檔案）；
使用者自己加的、藏起來的存在 `diary.setup` 的 `vocab`（由 Book 傳進來）。
積木與組合存檔時，`{"set": id}` 這種引用照這裡的 check_set() 檢查（第 2.4、3.6 節）。

分工：這個檔是純邏輯（驗證、合併、解析選項組）；真正的存檔在 engine/book.py，指令在 bridge/diary.py。
`steps`（17 個，跟 FLOW_TOKENS 同一份）、`reflection`（4 層，跟 REFLECTIONS 同一份）由引擎固定，使用者不能加減；
其餘 kind（moods、tags、option_sets、pens、emoji、people）可以加、可以藏。"""
from __future__ import annotations

import json
import re
from typing import Any

from .templates import FLOW_TOKENS, REFLECTIONS, Option, _ID_RE

# 引擎固定、使用者不能加減的 kind（寫在分類與組合檢查裡）
FIXED_KINDS = ("steps", "reflection")
# 使用者可以加、可以藏的 kind
USER_KINDS = ("moods", "tags", "option_sets", "pens", "emoji", "people")
VOCAB_KINDS = FIXED_KINDS + USER_KINDS
MAX_PENS = 24                                   # 跟 prefs.MAX_PALETTE 同一個上限（第 2.4 節：最多 24 色）
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


# ══════════════════════════════════════════════════════════════════════════
# 載入內建詞彙表（content/vocab.json 的 dict）：驗證、正規化
# ══════════════════════════════════════════════════════════════════════════

def _options(raw: Any, where: str) -> list[Option]:
    if not isinstance(raw, list) or not raw:
        raise ValueError(f"{where} 的 options 要是一個非空的清單")
    out, seen = [], set()
    for o in raw:
        if not isinstance(o, dict):
            raise ValueError(f"{where} 的每個選項要是 {{id, label}}")
        oid, label = str(o.get("id") or ""), str(o.get("label") or "")
        if not _ID_RE.match(oid):
            raise ValueError(f"{where} 的選項 id「{oid}」只能用英數字、- 與 _")
        if not label:
            raise ValueError(f"{where} 的選項「{oid}」沒有 label")
        if oid in seen:
            raise ValueError(f"{where} 的選項 id 重複：{oid}")
        seen.add(oid)
        out.append(Option(id=oid, label=label))
    return out


def _option_set(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("option_set 要是一個物件")
    sid, label = str(raw.get("id") or ""), str(raw.get("label") or "")
    if not _ID_RE.match(sid):
        raise ValueError(f"option_set id「{sid}」只能用英數字、- 與 _")
    opts = _options(raw.get("options"), f"option_set「{sid}」")
    return {"id": sid, "label": label or sid, "options": [{"id": o.id, "label": o.label} for o in opts]}


def _pen(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("墨水色要是 {hex, name}")
    hex_ = str(raw.get("hex") or "").strip()
    if not _HEX_RE.match(hex_):
        raise ValueError(f"墨水色「{hex_}」要寫成 #RRGGBB")
    name = str(raw.get("name") or "").strip() or hex_
    return {"hex": hex_.lower(), "name": name}


def _person(raw: Any) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("人名要是 {name, aliases}")
    name = str(raw.get("name") or "").strip()
    if not name:
        raise ValueError("人名不能是空的")
    aliases = [str(a).strip() for a in (raw.get("aliases") or []) if str(a).strip()]
    return {"name": name, "aliases": list(dict.fromkeys(aliases))}


def _str_list(raw: Any, where: str) -> list[str]:
    if not isinstance(raw, list):
        raise ValueError(f"{where} 要是一個清單")
    out = []
    for v in raw:
        s = str(v).strip()
        if s and s not in out:
            out.append(s)
    return out


def blank() -> dict:
    """一份合法但幾乎空的詞彙表（steps／reflection 照引擎固定那份，其餘空）：vocab.json 壞掉時的保底。"""
    return {
        "steps": [{"id": sid, "label": FLOW_TOKENS[sid], "words": [], "block": ""} for sid in FLOW_TOKENS],
        "reflection": [{"id": rid, "label": REFLECTIONS[rid]} for rid in REFLECTIONS],
        "option_sets": [], "moods": [], "tags": [], "pens": [], "emoji": [], "people": [],
    }


def load_vocab(builtin: Any) -> dict:
    """驗證、正規化內建的 content/vocab.json，回一份乾淨的 dict。壞掉就丟 ValueError。

    `steps`／`reflection` 必須跟引擎的 FLOW_TOKENS／REFLECTIONS 是同一組 id（不能漂移）。"""
    if not isinstance(builtin, dict):
        raise ValueError("vocab.json 要是一個物件")

    # steps：id 必須＝FLOW_TOKENS（同一份）；label 以 FLOW_TOKENS 為準；words／block 從檔案來
    steps, step_ids = [], []
    for raw in builtin.get("steps", []):
        if not isinstance(raw, dict):
            raise ValueError("每個 step 要是一個物件")
        sid = str(raw.get("id") or "")
        if sid not in FLOW_TOKENS:
            raise ValueError(f"step「{sid}」不在 17 個步驟裡（FLOW_TOKENS）")
        steps.append({"id": sid, "label": FLOW_TOKENS[sid],
                      "words": _str_list(raw.get("words", []), f"step「{sid}」的 words"),
                      "block": str(raw.get("block") or "")})
        step_ids.append(sid)
    if set(step_ids) != set(FLOW_TOKENS) or len(step_ids) != len(FLOW_TOKENS):
        raise ValueError("vocab.json 的 steps 要剛好對上 17 個步驟（FLOW_TOKENS），不能多也不能少")

    # reflection：id 必須＝REFLECTIONS（同一份），照高低排
    refl, refl_ids = [], []
    for raw in builtin.get("reflection", []):
        if not isinstance(raw, dict):
            raise ValueError("每個 reflection 要是一個物件")
        rid = str(raw.get("id") or "")
        if rid not in REFLECTIONS:
            raise ValueError(f"reflection「{rid}」不在 4 個層級裡")
        refl.append({"id": rid, "label": REFLECTIONS[rid]})
        refl_ids.append(rid)
    if refl_ids != list(REFLECTIONS):
        raise ValueError("vocab.json 的 reflection 要剛好是 4 個層級、照高低排")

    # option_sets：id 不重複
    option_sets, seen_sets = [], set()
    for raw in builtin.get("option_sets", []):
        os_ = _option_set(raw)
        if os_["id"] in seen_sets:
            raise ValueError(f"option_set id 重複：{os_['id']}")
        seen_sets.add(os_["id"])
        option_sets.append(os_)

    return {
        "steps": steps,
        "reflection": refl,
        "option_sets": option_sets,
        "moods": _str_list(builtin.get("moods", []), "moods"),
        "tags": _str_list(builtin.get("tags", []), "tags"),
        "pens": [_pen(p) for p in builtin.get("pens", [])],
        "emoji": _str_list(builtin.get("emoji", []), "emoji"),
        "people": [_person(p) for p in builtin.get("people", [])],
    }


# ══════════════════════════════════════════════════════════════════════════
# 合併內建＋使用者（加的、藏的）→ 最終的詞彙表
# ══════════════════════════════════════════════════════════════════════════

def _user_part(user: Any) -> tuple[dict, dict]:
    """把 setup['vocab'] 拆成 (added, hidden)，缺的補空。"""
    user = user if isinstance(user, dict) else {}
    added = user.get("added") if isinstance(user.get("added"), dict) else {}
    hidden = user.get("hidden") if isinstance(user.get("hidden"), dict) else {}
    return added, hidden


def _key_of(kind: str, item: Any) -> str:
    """一個項目拿來比對「加過沒」「藏了沒」的鍵。"""
    if kind == "pens":
        return str(item.get("hex", "")).lower() if isinstance(item, dict) else str(item).lower()
    if kind == "option_sets":
        return str(item.get("id", "")) if isinstance(item, dict) else str(item)
    if kind == "people":
        return str(item.get("name", "")) if isinstance(item, dict) else str(item)
    return str(item)


def merge(builtin: dict, user: Any) -> dict:
    """內建（扣掉藏的）＋使用者加的 → 每個 kind 的最終清單。builtin 須已經過 load_vocab()。"""
    added, hidden = _user_part(user)
    out: dict = {"steps": [dict(s) for s in builtin["steps"]],
                 "reflection": [dict(r) for r in builtin["reflection"]]}
    for kind in USER_KINDS:
        hide = {str(h).lower() if kind == "pens" else str(h) for h in (hidden.get(kind) or [])}
        base = [it for it in builtin.get(kind, []) if _key_of(kind, it) not in hide]
        base_keys = {_key_of(kind, it) for it in base}
        extra = []
        for raw in (added.get(kind) or []):
            k = _key_of(kind, raw)
            if k and k not in base_keys:
                base_keys.add(k)
                extra.append(raw)
        out[kind] = base + extra
    return out


# ══════════════════════════════════════════════════════════════════════════
# option_sets：引用檢查（`{"set": id}`）與解析——給組合／積木用的機制
# ══════════════════════════════════════════════════════════════════════════

def option_sets_by_id(eff: dict) -> dict:
    return {s["id"]: s for s in eff.get("option_sets", [])}


def check_set(set_id: str, eff: dict) -> str | None:
    """`{"set": id}` 對得到詞彙表的 option_set 嗎？對得到回 None，對不到回一句人話（第 2.4 節）。"""
    if set_id in option_sets_by_id(eff):
        return None
    have = "、".join(s["id"] for s in eff.get("option_sets", [])) or "（還沒有任何選項組）"
    return f"找不到選項組「{set_id}」（有：{have}）"


def resolve_options(spec: Any, eff: dict) -> list[Option]:
    """把一個 field 的 options 解析成 [Option]：直接寫的 `[{id,label},…]`，或引用 `{"set": id}`。

    這是給組合／積木存檔與畫圖用的機制（2A 的積木會用）。對不到的 set 丟 ValueError（帶人話）。"""
    if isinstance(spec, dict) and "set" in spec:
        sid = str(spec.get("set") or "")
        problem = check_set(sid, eff)
        if problem:
            raise ValueError(problem)
        return [Option(id=o["id"], label=o["label"]) for o in option_sets_by_id(eff)[sid]["options"]]
    if isinstance(spec, list):
        return _options(spec, "options")
    raise ValueError("options 要是一個清單，或 {\"set\": id}")


def referenced_set_ids(templates: list) -> set:
    """掃過一堆題組／積木，找出有哪些 option_set 被 `{"set": id}` 引用（給「還有人在用就不能刪」用）。

    接受已解析的 Template（看 sections[].fields[].options 的原始 spec），也接受原始 dict。目前內建題組還是把選項
    直接寫在欄位裡，所以通常是空集合；2A 把積木接上 `{"set": …}` 之後，這裡就會抓到。"""
    used: set = set()

    def scan_fields(fields):
        for f in fields or []:
            opts = f.get("options") if isinstance(f, dict) else getattr(f, "options", None)
            if isinstance(opts, dict) and "set" in opts:
                used.add(str(opts.get("set") or ""))

    for t in templates or []:
        sections = t.get("sections") if isinstance(t, dict) else getattr(t, "sections", None)
        for s in sections or []:
            fields = s.get("fields") if isinstance(s, dict) else getattr(s, "fields", None)
            scan_fields(fields)
    used.discard("")
    return used


# ══════════════════════════════════════════════════════════════════════════
# 加一個詞 / 拿掉一個詞：驗證＋正規化（純邏輯；真正存檔在 Book）
# ══════════════════════════════════════════════════════════════════════════

def prepare_add(kind: str, value: str, alias: str, eff: dict) -> Any:
    """驗證、正規化一個要加的詞；回「要存進 added[kind] 的那一筆」。不合就丟 ValueError（人話）。

    - moods／tags／emoji：value＝那個字（純字串）
    - people：value＝對的寫法、alias＝聽錯的寫法（逗號分開）
    - option_sets：value 是 JSON 物件 {id, label, options}
    - pens：value＝「#RRGGBB 名字」"""
    value = (value or "").strip()
    if kind in FIXED_KINDS:
        human = "步驟" if kind == "steps" else "反思層級"
        raise ValueError(f"{human}是固定的，不能加（它們跟分類、組合檢查綁在一起）")
    if kind not in USER_KINDS:
        raise ValueError(f"不認識的詞彙類別：{kind}（可以加的：{'、'.join(USER_KINDS)}）")
    if not value:
        raise ValueError("要加的詞不能是空的")

    if kind in ("moods", "tags", "emoji"):
        return value
    if kind == "people":
        aliases = [a.strip() for a in re.split(r"[，,]", alias or "") if a.strip()]
        return _person({"name": value, "aliases": aliases})
    if kind == "pens":
        if len([p for p in eff.get("pens", [])]) >= MAX_PENS:
            raise ValueError(f"墨水色最多 {MAX_PENS} 色，先拿掉幾個再加")
        parts = value.split(None, 1)
        hex_ = parts[0]
        name = parts[1].strip() if len(parts) > 1 else ""
        return _pen({"hex": hex_, "name": name})
    if kind == "option_sets":
        try:
            raw = json.loads(value)
        except ValueError as e:
            raise ValueError(f"選項組要是一個 JSON 物件：{{\"id\", \"label\", \"options\"}}（{e}）") from None
        os_ = _option_set(raw)
        if os_["id"] in option_sets_by_id(eff):
            raise ValueError(f"已經有選項組「{os_['id']}」了（先拿掉或換個 id）")
        return os_
    raise ValueError(f"不認識的詞彙類別：{kind}")


def plan_remove(kind: str, value: str, builtin: dict, user: Any, in_use: set) -> dict:
    """盤算怎麼拿掉一個詞：回 {"kind", "key", "action", "builtin"}。不能拿就丟 ValueError（人話）。

    action＝"hide"（內建的→藏起來）或 "drop"（自己加的→刪掉）。option_sets 還有人在用就不能拿。"""
    value = (value or "").strip()
    if kind in FIXED_KINDS:
        human = "步驟" if kind == "steps" else "反思層級"
        raise ValueError(f"{human}是固定的，不能拿掉")
    if kind not in USER_KINDS:
        raise ValueError(f"不認識的詞彙類別：{kind}（可以拿的：{'、'.join(USER_KINDS)}）")
    if not value:
        raise ValueError("要拿掉哪一個？給它的字（pens 給 #hex、option_sets 給 id、people 給名字）")

    key = value.lower() if kind == "pens" else value
    eff = merge(builtin, user)
    present = {_key_of(kind, it) for it in eff.get(kind, [])}
    if key not in present:
        raise ValueError(f"詞彙表的 {kind} 裡沒有「{value}」")

    if kind == "option_sets" and value in in_use:
        raise ValueError(f"還有積木在用選項組「{value}」，不能拿掉（先把那些積木改成別的選項）")

    builtin_keys = {_key_of(kind, it) for it in builtin.get(kind, [])}
    is_builtin = key in builtin_keys
    return {"kind": kind, "key": key, "action": "hide" if is_builtin else "drop", "builtin": is_builtin}


def summary(eff: dict) -> dict:
    """每個 kind 有幾個（給 /diary_vocab 不指定 kind 時的摘要）。"""
    return {kind: len(eff.get(kind, [])) for kind in VOCAB_KINDS}
