# -*- coding: utf-8 -*-
"""輸入文字的切段（CONTRACT 第 5 節）：純文字 → 一段一段，照規則（不叫模型）。

只用標準函式庫，不碰檔案、不認識 SYNOX（跟 engine 的其他檔一樣）。切在哪裡只看三件事（§5.2）：
每次存的一段（source_text 裡用空行隔開）、空行、行首是 `＋` 的行。所以同樣的字一定切出同樣的段
（分三則訊息打跟一次打完結果一樣）。關鍵字只決定「建議放哪一塊」，不決定斷在哪。

行首三個符號全形半形都收（§5.1）：`＋`/`+`（新的一塊，可帶步驟）、`＞`/`>`（引文）、`＃`/`#`（標籤）。
真的要用這三個字當開頭就在前面加 `\\`（放進積木時拿掉；原文保留）。
"""
from __future__ import annotations

import re

from .taxonomy import detect_signals

PLUS = ("＋", "+")
GT = ("＞", ">")
HASH = ("＃", "#")
_LEADING_WS = " 　\t"
_MARKS = "＋+＞>＃#"


def _lstrip_ws(line: str) -> str:
    return line.lstrip(_LEADING_WS)


def step_lookup(steps: list) -> dict:
    """{步驟 id／label／每個 word（小寫）: 步驟 id}（給 `＋<步驟>` 對名字）。"""
    out: dict = {}
    for s in steps or []:
        sid = str(s.get("id") or "")
        if not sid:
            continue
        out.setdefault(sid.lower(), sid)
        label = str(s.get("label") or "")
        if label:
            out.setdefault(label.lower(), sid)
        for w in s.get("words") or []:
            if isinstance(w, str) and w:
                out.setdefault(w.lower(), sid)
    return out


def _parse_step(rest: str, steps_index: dict):
    """`＋` 後面的字 → (步驟 id 或 None, 內容)。對不到步驟＝整行都是內容（§5.1）。"""
    m = re.match(r"^[ 　\t]*([^\s：:]+)", rest)
    if not m:
        return None, rest.strip()
    token = m.group(1)
    sid = steps_index.get(token.lower())
    if sid is None:
        return None, rest.strip()
    after = rest[m.end():].lstrip(_LEADING_WS + "：:")
    return sid, after.strip()


def _parse_tags(line: str) -> list:
    """一行標籤 → [標籤…]（一行可以好幾個，用空白隔開；每個拿掉開頭的 ＃/#）。"""
    out = []
    for tok in re.split(r"[\s　]+", line.strip()):
        t = tok.lstrip("".join(HASH)).strip()
        if t and t not in out:
            out.append(t)
    return out


def detect_step(text: str, rules: dict) -> str:
    """一段話的建議步驟（§5.2）：分數最高的線索的第一個步驟；都沒對到＝events。不叫模型。"""
    best, best_score = "events", 0.0
    for s in detect_signals(text or "", rules):
        flow = s["rule"].get("flow") or []
        if not flow:
            continue
        score = float(s["rule"].get("weight", 1)) * min(len(s["words"]), 3)
        if score > best_score:
            best_score, best = score, flow[0]
    return best


def segment_text(full_text: str, rules: dict, steps: list) -> dict:
    """整天的原文 → {"segments": [{text, step, explicit, quotes?, tags?}], "tags": [整天的標籤]}。

    `rules`＝suggest.json（挑步驟用）；`steps`＝詞彙表的 17 個步驟（對 `＋<步驟>`）。切法見檔頭與 §5.2。"""
    steps_index = step_lookup(steps)
    lines = (full_text or "").replace("\r\n", "\n").split("\n")
    segments: list = []
    day_tags: list = []
    cur: dict | None = None
    prev_blank = True

    def flush():
        nonlocal cur
        if cur is not None:
            text = "\n".join(cur["lines"]).strip()
            if text or cur["quotes"]:
                seg = {"text": text, "step": cur["step"] or detect_step(text, rules),
                       "explicit": cur["explicit"]}
                if cur["quotes"]:
                    seg["quotes"] = list(cur["quotes"])
                if cur["tags"]:
                    seg["tags"] = list(cur["tags"])
                segments.append(seg)
        cur = None

    def ensure():
        nonlocal cur
        if cur is None:
            cur = {"lines": [], "step": None, "explicit": False, "quotes": [], "tags": []}

    for raw_line in lines:
        stripped = _lstrip_ws(raw_line)
        if not stripped:
            flush()
            prev_blank = True
            continue
        # `\` 跳脫：這一行其實是普通內容
        if stripped[0] == "\\" and len(stripped) > 1 and stripped[1] in _MARKS:
            ensure()
            cur["lines"].append(stripped[1:])
            prev_blank = False
            continue
        first = stripped[0]
        if first in PLUS:
            flush()
            ensure()
            sid, content = _parse_step(stripped[1:], steps_index)
            cur["step"] = sid
            cur["explicit"] = sid is not None
            if content:
                cur["lines"].append(content)
            prev_blank = False
            continue
        if first in GT:
            quote = stripped[1:].strip()
            if cur is None:
                ensure()
            if quote:
                cur["quotes"].append(quote)
            prev_blank = False
            continue
        if first in HASH:
            tags = _parse_tags(stripped)
            for t in tags:
                if t not in day_tags:
                    day_tags.append(t)
            if cur is not None:
                for t in tags:
                    if t not in cur["tags"]:
                        cur["tags"].append(t)
            prev_blank = False
            continue
        ensure()
        cur["lines"].append(stripped)
        prev_blank = False
    flush()
    return {"segments": segments, "tags": day_tags}
