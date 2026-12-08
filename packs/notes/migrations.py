"""資料遷移（SYNOX ADR 0044；pack.json 的 data_schema）。SYNOX 在工具載入前對 store 跑一次。

0 版＝0.1.x 的隨手記：{"items": [{"text", "at"}]}。
1 版＝0.2.0 起的子彈筆記：{"entries": [{id, kind, text, day, state, col, from, at}], "next_id"}。
規矩：純函式、冪等、只用標準函式庫、不 import 工具自己的模組（pack.py 的 upgrade() 是同一個規則，tests/test_notes.py 比對）。"""

from datetime import datetime


def migrate_0_to_1(data):
    """舊的每一則筆記 → 一筆「– 筆記」，記在它當初記下的那一天，編號照原本的順序 1、2、3…。已經是 1 版的原樣回傳。"""
    if not isinstance(data, dict):
        data = {}
    if "items" not in data:
        data.setdefault("entries", [])
        data.setdefault("next_id", 1)
        return data
    items = data.pop("items") or []
    entries = data.setdefault("entries", [])
    next_id = int(data.get("next_id") or 1)
    for it in items:
        if not isinstance(it, dict) or not str(it.get("text") or "").strip():
            continue
        at = int(it.get("at") or 0)
        entries.append({"id": next_id, "kind": "note", "text": str(it["text"]).strip(),
                        "day": datetime.fromtimestamp(at).date().isoformat(), "state": "open", "col": "",
                        "from": None, "at": at})
        next_id += 1
    data["next_id"] = next_id
    return data
