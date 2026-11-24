"""把日記的畫面（web.app）掛到 SYNOX 上。

跟記帳本一樣（packs/money/pack.py 的 install、CONTRACT.md 第 8 節）：
- 畫面的「讀」＝同名唯讀指令回的那一包資料（只有 `meta` 是畫面專用的，見 CONTRACT.md 8.1）；
- 畫面的「動作」＝同名、同危險程度的指令。

這一版是**外殼**：只掛現在就有的那些指令——0.1.0 的讀，以及 `title`、`switch` 兩個會寫入的動作。
新的 22 個指令（compose、answer_set、block_* …）是 Phase 2／3，還不存在，所以不掛。

隔離照 CONTRACT.md 9.4：開這個人的日記本、持鎖、存檔都由入口（pack.py）給的 `book_of`／`locked`
兩個函式做；這個橋接檔不碰保管箱、不碰檔案，也沒有模組層級的可變狀態（只有函式與常數表）。
"""
from __future__ import annotations

from synox.packs import kit

from ..engine.errors import DiaryError
from .diary import Diary


def register(pack, book_of, locked) -> None:
    """install() 的最後一行呼叫：把畫面的讀與動作掛上。
    `book_of(user)` 回這個人的 Book、`locked(user)` 是他的寫入鎖（都由 pack.py 給，碰保管箱的部分留在那裡）。
    舊版 SYNOX 沒有工具服務（沒有 app_read）時安靜跳過——指令照樣能用。"""
    if not hasattr(pack, "app_read"):
        return

    def read_handler(fn):
        def handler(user, params):
            try:
                with locked(user):
                    return _data(fn(Diary(book_of(user)), params or {}))
            except DiaryError as e:
                raise kit.AppError(str(e))
        return handler

    def action_handler(fn):
        def handler(user, values):
            try:
                with locked(user):
                    book = book_of(user)
                    out = fn(Diary(book), values or {})
                    book.commit()
                    return _data(out)
            except DiaryError as e:
                raise kit.AppError(str(e))
        return handler

    for name, fn in _READS.items():
        pack.app_read(name, read_handler(fn))
    for name, fn in _ACTIONS.items():
        pack.app_action(name, action_handler(fn))


def _data(out):
    """Diary 的方法回 (data, text)；畫面只要 data（一定是 dict）。meta 直接回 dict。"""
    if isinstance(out, tuple):
        out = out[0]
    return dict(out or {})


def _int(params, name, default):
    try:
        return int(str(params.get(name) or "").strip() or default)
    except (TypeError, ValueError):
        return default


def _str(params, name):
    return str(params.get(name) or "")


def _opt(params, name):
    v = params.get(name)
    return v if v not in (None, "") else None


def _meta(d, params):
    """畫面專用的讀（不是指令）：寫入序號與今天是哪一天。外殼版本只回這兩樣。"""
    db = d.book.db
    seq = int(db.get("next_entry", 1)) + int(db.get("next_revision", 1))
    return {"write_seq": seq, "today": d.day("today").isoformat()}


# 畫面的讀：名字 → 怎麼從 Diary 拿那一包資料。除了 meta，每一個都有同名、現在就有的唯讀指令。
_READS = {
    "meta": _meta,
    "settings": lambda d, p: d.settings(_str(p, "key")),
    "list": lambda d, p: d.list_(_int(p, "n", 30)),
    "templates": lambda d, p: d.templates(structure=_str(p, "structure"), reflection=_str(p, "reflection"),
                                          flow=_str(p, "flow"), tag=_str(p, "tag")),
    "template": lambda d, p: d.templates(tid=_str(p, "template"), brief=False),
    "categories": lambda d, p: d.categories(),
    "layouts": lambda d, p: d.layouts(),
    "themes": lambda d, p: d.themes(),
    "show": lambda d, p: d.show(id=_opt(p, "id"), date_=_opt(p, "date"), template=_opt(p, "template")),
    "history": lambda d, p: d.history(_str(p, "id")),
    "trash": lambda d, p: d.trash(),
    "backups": lambda d, p: d.backups(),
    "setup": lambda d, p: d.setup_status(),
}

# 畫面的動作：名字 → Diary 的那個動作。這一版只有 title、switch 兩個會寫入的（都是現在就有的指令）。
_ACTIONS = {
    "title": lambda d, v: d.set_title(_str(v, "id"), _str(v, "title")),
    "switch": lambda d, v: d.switch(_str(v, "id"), _str(v, "template")),
}
