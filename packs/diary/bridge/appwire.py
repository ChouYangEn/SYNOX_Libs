"""把日記的畫面（web.app）掛到 SYNOX 上。

跟記帳本一樣（packs/money/pack.py 的 install、CONTRACT.md 第 8 節）：
- 畫面的「讀」＝同名唯讀指令回的那一包資料（只有 `meta` 是畫面專用的，見 CONTRACT.md 8.1）；
- 畫面的「動作」＝同名、同危險程度的指令。

Phase 3（3A）：除了 0.1.0 的讀與 `title`、`switch`，再掛上積木編輯那一批——
- 讀：`show_source`、`preview`、`blocks`、`vocab`（都有同名的唯讀指令）；
- 動作：`compose`、`answer_set`、`text_replace`、`undo`、`block_add`、`block_rm`（DANGER）、
  `block_move`、`block_repeat`、`color_set`、`emoji_set`、`theme_set`、`layout_set`（都有同名、同程度的指令）。
畫面的 `meta` 讀也一併補上積木編輯會用到的 `write_seq`（指令維護的那一個）、今天有沒有等 AI 整理的（`pending`）、
有沒有可以 `undo` 的（CONTRACT.md 8.1）。③ 積木與設定（3C）再掛上詞彙／積木庫／組合庫／設定／備份的動作（讀＝既有的 settings／setup／blocks／vocab／backups，不用再加）。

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


def _bool(params, name):
    """yes／true／1／是／要 ＝ True（CONTRACT 9.1）。字串以外的值直接 bool()。"""
    v = params.get(name)
    if isinstance(v, str):
        return v.strip().lower() in ("yes", "true", "1", "是", "要", "y", "on", "好")
    return bool(v)


def _meta(d, params):
    """畫面專用的讀（不是指令；CONTRACT 8.1）：寫入序號、今天是哪一天、幾點換日、
    今天有沒有等 AI 整理的（pending）、有沒有可以 undo 的。寫入序號用指令維護的那一個
    （engine/book.py 的 write_seq：每次對日記的寫入都 +1），畫面照它判斷要不要重畫。"""
    db = d.book.db
    today = d.day("today")
    row = d.book.day_row(today)
    return {"write_seq": int(db.get("write_seq", 0)),
            "today": today.isoformat(),
            "day_start_hour": int(d.book.prefs().get("day_start_hour", 0) or 0),
            "pending": bool(row.get("pending")) if row else False,
            "undo": d.book.can_undo()}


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
    # Phase 3：編輯分頁用的讀（都有同名的唯讀指令，CONTRACT 7.3、8.1）
    "show_source": lambda d, p: d.show_source(date_=_opt(p, "date"), no=_str(p, "no")),
    "preview": lambda d, p: d.preview(date_=_opt(p, "date"), layout=_opt(p, "layout"),
                                      theme=_opt(p, "theme"), numbers=_opt(p, "numbers")),
    "blocks": lambda d, p: d.blocks(block=_str(p, "block"), step=_str(p, "step"), tag=_str(p, "tag"),
                                    q=_str(p, "q"), own=_str(p, "own")),
    "vocab": lambda d, p: d.vocab(_str(p, "kind")),
}

# 畫面的動作：名字 → Diary 的那個動作（同名、同危險程度的指令）。block_rm 是 DANGER（CONTRACT 8.2）。
_ACTIONS = {
    "title": lambda d, v: d.set_title(_str(v, "id"), _str(v, "title")),
    "switch": lambda d, v: d.switch(_str(v, "id"), _str(v, "template")),
    # Phase 3：編輯分頁的動作（CONTRACT 7.3）
    "compose": lambda d, v: d.compose(date_=_opt(v, "date"), text=_str(v, "text"),
                                      template=_opt(v, "template"), pending=_bool(v, "pending")),
    "answer_set": lambda d, v: d.answer_set(no=_str(v, "no"), field=_str(v, "field"), value=_str(v, "value"),
                                            date_=_opt(v, "date"), row=_opt(v, "row"),
                                            mode=_str(v, "mode"), author=_str(v, "author")),
    "text_replace": lambda d, v: d.text_replace(find=_str(v, "find"), replace=_str(v, "replace"),
                                                no=_str(v, "no"), scope=_str(v, "scope"),
                                                date_=_opt(v, "date"), dry=_bool(v, "dry")),
    "undo": lambda d, v: d.undo(),
    # Gate 3（Phase 3）：安全網——刪一天（DANGER）、放回歷史版本、從垃圾桶救回（都有同名、同程度的指令）。
    "rm": lambda d, v: d.rm(_str(v, "id")),
    "restore": lambda d, v: d.restore(_str(v, "revision")),
    "undelete": lambda d, v: d.undelete(_str(v, "id")),
    "block_add": lambda d, v: d.block_add(block=_str(v, "block"), date_=_opt(v, "date"), at=_opt(v, "at"),
                                          title=_opt(v, "title"), text=_opt(v, "text")),
    "block_rm": lambda d, v: d.block_rm(no=_str(v, "no"), date_=_opt(v, "date")),
    "block_move": lambda d, v: d.block_move(no=_str(v, "no"), to=_str(v, "to"), date_=_opt(v, "date")),
    "block_repeat": lambda d, v: d.block_repeat(no=_str(v, "no"), date_=_opt(v, "date"), count=_int(v, "count", 1)),
    "color_set": lambda d, v: d.color_set(no=_str(v, "no"), color=_str(v, "color"),
                                          field=_str(v, "field"), date_=_opt(v, "date")),
    "emoji_set": lambda d, v: d.emoji_set(no=_str(v, "no"), emoji=_str(v, "emoji"), date_=_opt(v, "date")),
    "theme_set": lambda d, v: d.theme_set(theme=_str(v, "theme"), date_=_opt(v, "date")),
    "layout_set": lambda d, v: d.layout_set(layout=_str(v, "layout"), date_=_opt(v, "date")),
    # Phase 3（3C）：③ 積木與設定的動作（CONTRACT 7.3；block_delete／tpl_rm／backup_restore 是 DANGER）
    "vocab_add": lambda d, v: d.vocab_add(kind=_str(v, "kind"), value=_str(v, "value"), alias=_str(v, "alias")),
    "vocab_rm": lambda d, v: d.vocab_rm(kind=_str(v, "kind"), value=_str(v, "value")),
    "block_save": lambda d, v: d.block_save(json_raw=_str(v, "json"), frm=_str(v, "from"),
                                            bid=_str(v, "id"), title=_str(v, "title")),
    "block_delete": lambda d, v: d.block_delete(_str(v, "block"), _bool(v, "force")),
    "block_restore": lambda d, v: d.block_restore(_str(v, "block")),
    "tpl_save": lambda d, v: d.tpl_save(_str(v, "json")),
    "tpl_rm": lambda d, v: d.tpl_rm(_str(v, "template"), _bool(v, "force")),
    "tpl_restore": lambda d, v: d.tpl_restore(_str(v, "template")),
    "settings_set": lambda d, v: d.settings_set(_str(v, "key"), _str(v, "value")),
    "backup": lambda d, v: d.backup(),
    "backup_restore": lambda d, v: d.backup_restore(_str(v, "name")),
}
