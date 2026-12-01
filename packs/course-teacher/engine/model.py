"""資料的形狀與預設值（PLAN 第 8 節，資料第 1 版）。每個函式回**新的**一份，不拿模組層級的東西淺拷貝。

migrations.py 有自己的一份（SYNOX 規定遷移步驟不能 import 工具自己的模組）；tests 比對兩邊一致。"""
from __future__ import annotations

VERSION = 1
# data_schema.files 的 store:<key>；主檔是 None（pack.store 的主檔）
DOCS = ("store", "courses", "items", "cards", "log")
KINDS = ("choice", "multi", "tf", "num", "text", "self")
STRICTNESS = ("strict", "normal", "gentle")
BLOOM = ("remember", "understand", "apply", "analyze", "evaluate", "create")
LEVELS = ("beginner", "intermediate", "advanced")
RECENT_MAX = 20000            # store:log 的 recent 最多幾筆；更舊的併進 daily（原文丟掉）
ITEMS_MAX = 5000              # 題庫上限（PLAN 第 8.2 節的預算）
GIVEN_MAX = 500               # 紀錄裡的答案原文最多幾個字


def settings() -> dict:
    return {"day_starts_at": 4, "new_per_day": 10, "max_reviews_per_day": 120, "minutes_per_day": 20,
            "strictness": "normal", "keep_answers": True}


def store() -> dict:
    # locks：最近一次指令看到的類別鎖（pack.prefs 的 courseteacher.lock）；按鈕回呼拿不到 prefs，用這一份（ADR-0017 #14）
    return {"v": VERSION, "settings": settings(), "session": None, "locks": [],
            "next": {"course": 1, "unit": 1, "concept": 1, "item": 1, "session": 1}}


def courses() -> dict:
    return {"v": VERSION, "courses": {}, "units": {}, "concepts": {}}


def items() -> dict:
    return {"v": VERSION, "items": {}}


def cards() -> dict:
    return {"v": VERSION, "cards": {}}


def log() -> dict:
    return {"v": VERSION, "recent": [], "daily": {}}


def empty(doc: str) -> dict:
    if doc == "store":
        return store()
    if doc == "courses":
        return courses()
    if doc == "items":
        return items()
    if doc == "cards":
        return cards()
    if doc == "log":
        return log()
    raise KeyError(doc)


def complete(doc: str, data) -> dict:
    """讀進來的資料補齊缺的鍵（舊資料、手改過的資料）；不是 dict 就換成空的。"""
    base = empty(doc)
    if not isinstance(data, dict):
        return base
    for key, value in base.items():
        if key not in data or (isinstance(value, dict) and not isinstance(data.get(key), dict) and key != "session"):
            data[key] = value
    if doc == "store":
        merged = settings()
        merged.update({k: v for k, v in (data.get("settings") or {}).items() if k in merged})
        data["settings"] = merged
        nxt = {"course": 1, "unit": 1, "concept": 1, "item": 1, "session": 1}
        nxt.update({k: v for k, v in (data.get("next") or {}).items() if isinstance(v, int)})
        data["next"] = nxt
    if doc == "store" and not isinstance(data.get("locks"), list):
        data["locks"] = []
    if doc == "log" and not isinstance(data.get("recent"), list):
        data["recent"] = []
    data["v"] = VERSION
    return data
