"""單機版記帳本（資料庫版本 36）→ 這個工具的帳本。

使用者把單機版的 .db 放進自己的檔案資料夾，打 /money_book_import <檔名>（先 dry_run=yes）。
book.check_file 先把檔複製到暫存處，認出是單機版的帳本就交給這裡轉（只碰暫存的那一份，原檔不動），
轉完才跑這個工具自己的 migration。任何一步不對就丟錯，整個放棄，現在這本帳不動。

兩邊的資料表幾乎一樣，差在：
1. 類別少了 system_key（程式用代號找類別）：照 refdata.SYSTEM_KEYS 用名字對；對不到的補一個停用的同名細項，列在報告。
2. 有兩個用途的代號不一樣（顯示的名字不動，只改代號）：舊代號只放 sha256 的前 24 碼（去識別化：不把個人用語寫進 repo），
   帳本裡每一個用途代號拿來算雜湊比對。改的地方：各表的用途欄位、period_plans 與 reviews 的 JSON、
   audit_log 的快照與 entity_id（撤銷會把整列照 audit 寫回去，不改的話撤銷舊批次會把舊代號寫回來）。
3. 設定：補幣別與時差（新台幣、+8），拿掉這個工具沒有的（review.* 裡不認得的、import.*）。
4. 版本：user_version 改成 1（這個工具的起點），之後照常跑自己的 migration；meta 記 imported_standalone_version。

只用 sqlite3 的連線（呼叫端開好、關掉）：這個檔不碰檔案、不連網。
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from typing import Any

from ..errors import InvalidInput
from . import refdata, settings

VERSION = 36
# sha256(舊代號).hexdigest()[:24] → 新代號
OLD_BUCKETS: dict[str, str] = {"6038ac4d789347a54e09f7f4": "giving", "97fe21bcd36ae81c1cb0fb7d": "saving"}
# 用途代號出現的欄位
BUCKET_COLUMNS: dict[str, tuple[str, ...]] = {
    "buckets": ("id",), "category_groups": ("bucket_id",), "categories": ("bucket_override",), "accounts": ("bucket_id",),
    "recurring": ("bucket_id",), "bucket_setaside": ("bucket_id",), "bucket_skips": ("bucket_id",),
    "bucket_moves": ("from_bucket", "to_bucket")}
JSON_COLUMNS: dict[str, tuple[str, ...]] = {
    "period_plans": ("buckets", "group_budgets"),
    "reviews": ("suggestion", "metrics", "problems", "good", "watch", "strategy"),
    "audit_log": ("before", "after")}
TRANSFER_PURPOSE = {"lend": "lend", "collect": "collect", "card_payment": "card_payment", "transfer": "other",
                    "debt.self_loan": "debt", "debt.credit_loan": "debt", "payroll.pension": "pension"}
INCOME_KEYS = ("income.other", "salary")
SPARE_GROUP = "系統用（舊帳本補的）"
ADDED_SETTINGS = {"tz_offset": 8, "currency.code": "TWD", "currency.symbol": "NT$", "currency.decimals": 0}
# 不比對的表：這次轉換本來就會改的、或只屬於這一台的
NOT_COMPARED = ("settings", "meta", "categories", "category_groups", "sqlite_sequence")
SYNC_PREFIX = "_csk_"                  # 單機版的雲端同步狀態（這個工具不同步：整個拿掉）


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:24]


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def _columns(conn: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in conn.execute(f"PRAGMA table_info('{table}')")]


def looks_like(conn: sqlite3.Connection) -> bool:
    """是單機版的帳本嗎（不管版本）：有用途表與類別表、類別沒有 system_key。"""
    tables = _tables(conn)
    return {"buckets", "categories", "transactions", "settings"} <= tables and "system_key" not in _columns(conn, "categories")


def check_version(conn: sqlite3.Connection) -> None:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version < VERSION:
        raise InvalidInput(f"這是比較舊的單機版帳本（資料庫版本 {version}）",
                           hint="先用單機版 0.19 打開一次（它會自己升到版本 36），再把 .db 複製過來匯入")
    if version > VERSION:
        raise InvalidInput(f"這本單機版帳本的資料庫版本是 {version}，這一版只認得 {VERSION}",
                           hint="單機版已經停在版本 36；檔案可能不是單機版做的")


def renames(conn: sqlite3.Connection) -> dict[str, str]:
    """這本帳裡要改的用途代號：{舊: 新}。"""
    out = {}
    for (bid,) in conn.execute("SELECT id FROM buckets"):
        new = OLD_BUCKETS.get(_hash(str(bid)))
        if new and new != bid:
            out[str(bid)] = new
    return out


def _rekey(value: Any, mapping: dict[str, str]) -> Any:
    """JSON 裡的用途代號（字典的 key、剛好等於代號的字串、包在字串裡的 JSON）一起換。"""
    if isinstance(value, dict):
        return {mapping.get(k, k): _rekey(v, mapping) for k, v in value.items()}
    if isinstance(value, list):
        return [_rekey(v, mapping) for v in value]
    if isinstance(value, str):
        if value in mapping:
            return mapping[value]
        text = value.strip()
        if text[:1] in "{[" and any(old in text for old in mapping):
            try:
                inner = json.loads(text)
            except ValueError:
                return value
            return json.dumps(_rekey(inner, mapping), ensure_ascii=False)
    return value


def _rekey_text(text: str | None, mapping: dict[str, str]) -> str | None:
    if not text or not any(old in text for old in mapping):
        return text
    try:
        data = json.loads(text)
    except ValueError:
        return text
    return json.dumps(_rekey(data, mapping), ensure_ascii=False)


def snapshot(conn: sqlite3.Connection, mapping: dict[str, str] | None = None) -> dict[str, Any]:
    """轉換前後要一樣的數字：每張表的列數、交易依種類加總、每個帳戶的推算餘額、交易表的內容摘要、
    每一期計畫的各用途（舊代號換成新的再比）。"""
    mapping = mapping or {}
    counts = {t: conn.execute(f"SELECT COUNT(*) FROM '{t}'").fetchone()[0]
              for t in sorted(_tables(conn)) if t not in NOT_COMPARED and not t.startswith(("sqlite_", SYNC_PREFIX))}
    by_kind = {r[0]: r[1] for r in conn.execute(
        "SELECT kind, SUM(amount) FROM transactions WHERE status = 'active' GROUP BY kind")}
    balances = {r[0]: r[1] for r in conn.execute(
        "SELECT a.id, COALESCE((SELECT SUM(CASE WHEN t.kind = 'income' THEN t.amount ELSE -t.amount END) FROM transactions t "
        "WHERE t.status = 'active' AND t.account_id = a.id), 0) + COALESCE((SELECT SUM(t.amount) FROM transactions t "
        "WHERE t.status = 'active' AND t.kind = 'transfer' AND t.to_account_id = a.id), 0) FROM accounts a")}
    digest = hashlib.sha256()
    for row in conn.execute("SELECT * FROM transactions ORDER BY id"):
        digest.update(json.dumps(list(row), ensure_ascii=False, default=str).encode("utf-8"))
    plans = {}
    for period, buckets in conn.execute("SELECT period, buckets FROM period_plans ORDER BY period"):
        data = json.loads(buckets or "{}")
        plans[period] = {mapping.get(k, k): v for k, v in data.items()}
    return {"counts": counts, "by_kind": by_kind, "balances": balances, "transactions": digest.hexdigest(), "plans": plans}


def _system_keys(conn: sqlite3.Connection) -> dict[str, Any]:
    conn.execute("ALTER TABLE categories ADD COLUMN system_key TEXT")
    conn.execute("CREATE UNIQUE INDEX ux_category_system_key ON categories(system_key) WHERE system_key IS NOT NULL")
    matched, added = [], []
    for key, name in refdata.SYSTEM_KEYS.items():
        kind = "transfer" if key in TRANSFER_PURPOSE else ("income" if key in INCOME_KEYS else "expense")
        row = conn.execute("SELECT id, kind FROM categories WHERE name = ?", (name,)).fetchone()
        if row is not None and row[1] == kind:
            conn.execute("UPDATE categories SET system_key = ? WHERE id = ?", (key, row[0]))
            matched.append(name)
            continue
        # 對不到（被改名、刪掉，或同名但種類不同）：補一個停用的，程式找不到開著的就照「沒有」處理（B11）
        gid = _spare_group(conn)
        label = name if row is None else f"{name}（系統）"
        conn.execute("INSERT INTO categories (name, group_id, kind, transfer_purpose, active, system_key) VALUES (?,?,?,?,0,?)",
                     (label, gid, kind, TRANSFER_PURPOSE.get(key), key))
        added.append(label)
    return {"matched": len(matched), "added": added}


def _spare_group(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT id FROM category_groups WHERE name = ?", (SPARE_GROUP,)).fetchone()
    if row is not None:
        return row[0]
    sort = (conn.execute("SELECT MAX(sort) FROM category_groups").fetchone()[0] or 0) + 1
    return conn.execute("INSERT INTO category_groups (name, bucket_id, sort, active) VALUES (?, NULL, ?, 0)",
                        (SPARE_GROUP, sort)).lastrowid


def _rename_buckets(conn: sqlite3.Connection, mapping: dict[str, str]) -> int:
    changed = 0
    if not mapping:
        return 0
    taken = {r[0] for r in conn.execute("SELECT id FROM buckets")}
    for old, new in mapping.items():
        if new in taken:
            raise InvalidInput(f"這本單機版帳本同時有新舊兩種用途代號（{new}），轉不了",
                               hint="把檔案原樣留著，回報給開發的人")
    tables = _tables(conn)
    for table, cols in BUCKET_COLUMNS.items():
        if table not in tables:
            continue
        have = _columns(conn, table)
        for col in cols:
            if col not in have:
                continue
            for old, new in mapping.items():
                changed += conn.execute(f"UPDATE {table} SET {col} = ? WHERE {col} = ?", (new, old)).rowcount
    for table, cols in JSON_COLUMNS.items():
        if table not in tables:
            continue
        have = _columns(conn, table)
        key = "period" if table == "period_plans" else "id"
        for col in cols:
            if col not in have:
                continue
            for pk, text in conn.execute(f"SELECT {key}, {col} FROM {table}").fetchall():
                new_text = _rekey_text(text, mapping)
                if new_text != text:
                    conn.execute(f"UPDATE {table} SET {col} = ? WHERE {key} = ?", (new_text, pk))
                    changed += 1
    for old, new in mapping.items():
        changed += conn.execute("UPDATE audit_log SET entity_id = ? WHERE entity = 'buckets' AND entity_id = ?",
                                (new, old)).rowcount
    return changed


def _audit_system_keys(conn: sqlite3.Connection) -> None:
    """categories 的 audit 快照補上 system_key（撤銷舊批次時寫回去的那一列才有這一欄）。"""
    keys = {r[0]: r[1] for r in conn.execute("SELECT id, system_key FROM categories")}
    for aid, before, after in conn.execute("SELECT id, before, after FROM audit_log WHERE entity = 'categories'").fetchall():
        out = []
        for text in (before, after):
            if not text:
                out.append(text)
                continue
            data = json.loads(text)
            if isinstance(data, dict) and "system_key" not in data:
                data["system_key"] = keys.get(data.get("id"))
                text = json.dumps(data, ensure_ascii=False)
            out.append(text)
        conn.execute("UPDATE audit_log SET before = ?, after = ? WHERE id = ?", (out[0], out[1], aid))


def _settings(conn: sqlite3.Connection) -> dict[str, list[str]]:
    added = []
    for key, value in ADDED_SETTINGS.items():
        if conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, json.dumps(value))).rowcount:
            added.append(key)
    known = tuple(settings.EDITABLE)
    dropped = [r[0] for r in conn.execute("SELECT key FROM settings").fetchall()
               if r[0].startswith("import.") or (r[0].startswith("review.") and r[0] not in known)]
    for key in dropped:
        conn.execute("DELETE FROM settings WHERE key = ?", (key,))
    return {"added": added, "dropped": dropped}


def _drop_sync(conn: sqlite3.Connection) -> dict[str, int]:
    """單機版開過雲端同步的話，帳本裡有同步的狀態表（_csk_ 開頭）與觸發器；這個工具不同步，全部拿掉（帳本的資料不動）。
    meta 只留 write_seq（裝置編號這類只屬於那一台的不帶過來）。"""
    triggers = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'").fetchall()]
    for name in triggers:
        conn.execute(f'DROP TRIGGER IF EXISTS "{name}"')
    tables = [t for t in _tables(conn) if t.startswith(SYNC_PREFIX)]
    for name in tables:
        conn.execute(f'DROP TABLE IF EXISTS "{name}"')
    meta = conn.execute("DELETE FROM meta WHERE key <> 'write_seq'").rowcount if "meta" in _tables(conn) else 0
    return {"triggers": len(triggers), "tables": len(tables), "meta": meta}


def leftovers(conn: sqlite3.Connection, mapping: dict[str, str]) -> list[str]:
    """轉完之後還找得到舊代號的地方（表.欄）；給人看的字（通知、小日記、交易說明）不算。"""
    if not mapping:
        return []
    skip = {("notifications", "text"), ("notifications", "title"), ("day_notes", "note"), ("transactions", "description"),
            ("transactions", "note"), ("reviews", "summary"), ("reviews", "title"), ("reviews", "reply")}
    out = []
    for table in sorted(_tables(conn)):
        if table.startswith("sqlite_"):
            continue
        for col in _columns(conn, table):
            if (table, col) in skip:
                continue
            for old in mapping:
                hit = conn.execute(f'SELECT 1 FROM "{table}" WHERE CAST("{col}" AS TEXT) = ? '
                                   f'OR instr(CAST("{col}" AS TEXT), ?) > 0 LIMIT 1', (old, f'"{old}"')).fetchone()
                if hit:
                    out.append(f"{table}.{col}")
                    break
    return out


def convert(conn: sqlite3.Connection) -> dict[str, Any]:
    """把連線上的單機版帳本（已經是暫存的副本）就地轉成這個工具的格式；回報告。失敗就丟錯（呼叫端整個放棄）。"""
    check_version(conn)
    mapping = renames(conn)
    names = {r[0]: r[1] for r in conn.execute("SELECT id, name FROM buckets")}
    before = snapshot(conn, mapping)
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.execute("BEGIN")
    try:
        sync = _drop_sync(conn)
        system = _system_keys(conn)
        changed = _rename_buckets(conn, mapping)
        _audit_system_keys(conn)
        setting = _settings(conn)
        conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('imported_standalone_version', ?)", (VERSION,))
        conn.execute("PRAGMA user_version = 1")
        broken = conn.execute("PRAGMA foreign_key_check").fetchall()
        if broken:
            raise InvalidInput(f"轉換後有 {len(broken)} 個連結對不上（{broken[0][0]}），沒有換",
                               hint="把檔案原樣留著，回報給開發的人")
        after = snapshot(conn)
        diff = [k for k in before if before[k] != after[k]]
        if diff:
            raise InvalidInput("轉換前後的數字對不起來（" + "、".join(diff) + "），沒有換", hint="把檔案原樣留著，回報給開發的人")
        left = leftovers(conn, mapping)
        if left:
            raise InvalidInput("轉換後還有舊的用途代號（" + "、".join(left[:3]) + "），沒有換", hint="把檔案原樣留著，回報給開發的人")
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    finally:
        conn.execute("PRAGMA foreign_keys = ON")
    if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        raise InvalidInput("轉換後的帳本檢查沒過（integrity_check），沒有換", hint="把檔案原樣留著，回報給開發的人")
    return {"kind": "standalone", "from_version": VERSION,
            "buckets": [{"name": names[old], "to": new} for old, new in mapping.items()],
            "system_keys": system, "settings": setting, "changed_rows": changed, "sync_dropped": sync,
            "compared": sorted(before), "transactions": before["counts"].get("transactions", 0)}
