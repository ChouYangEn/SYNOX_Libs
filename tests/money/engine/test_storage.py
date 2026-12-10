"""儲存層的接縫（M7；engine/storage.py、engine/tables.py）：只整理、不改行為。

1. 用哪一個實作經 paths 的 context 傳；沒給＝LocalSqliteStorage。
2. db.write() 成功 commit 之後才叫 after_commit（試算、沒改到東西、丟錯都不叫），一批一次。
3. 封存、匯出經 snapshot；匯入、開新的經 replace，而且 book_epoch 一定變大（換回舊的封存也一樣）。
4. tables.py 登記了每一張表；有 audit 的表跟 batches.PRIMARY_KEYS 一模一樣；
   引擎裡每一句寫入（INSERT／UPDATE／DELETE）的表，不是有 audit、就是寫了為什麼不用（擋住 B24 那種漏掉的）。
資料一律是假的。
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from money_engine import db, paths, storage, tables
from money_engine.services import batches, book, transactions as tx

from .conftest import ENGINE


class Recording(storage.LocalSqliteStorage):
    """照原本的做法存，另外記下每一次呼叫。"""

    def __init__(self):
        self.calls = []

    def open(self, home=None, **kw):
        self.calls.append(("open",))
        return super().open(home, **kw)

    def close(self, conn):
        self.calls.append(("close",))
        super().close(conn)

    def snapshot(self, conn, dst):
        self.calls.append(("snapshot", Path(dst).name))
        return super().snapshot(conn, dst)

    def replace(self, conn, src):
        self.calls.append(("replace",))
        super().replace(conn, src)

    def after_commit(self, conn, batch_id):
        self.calls.append(("after_commit", batch_id))


@pytest.fixture
def rec(home):
    r = Recording()
    with paths.use_home(home, today=paths.current().today, storage=r):
        yield r


def expense(w, amount=120):
    cash = w.conn.execute("SELECT id FROM accounts WHERE name = '現金'").fetchone()[0]
    return tx.create(w, kind="expense", amount=amount, date="2037-10-09", description="範例便當", account_id=cash)


def test_default_is_local_sqlite():
    assert isinstance(paths.storage(), storage.LocalSqliteStorage)
    conn = paths.storage().open()
    try:
        assert db.schema_version(conn) == len(db.MIGRATIONS)
        assert storage.book_epoch(conn) == 0
    finally:
        paths.storage().close(conn)


def test_after_commit_once_per_committed_batch(rec):
    conn = rec.open()
    with db.write(conn, actor="test") as w:
        expense(w)
        done = w.batch_id
    with db.write(conn, actor="test", dry_run=True) as w:      # 試算：不叫
        expense(w)
    with db.write(conn, actor="test"):                         # 沒改到東西：不叫
        pass
    with pytest.raises(RuntimeError):
        with db.write(conn, actor="test") as w:                # 丟錯：不叫
            expense(w)
            raise RuntimeError("範例")
    assert [c for c in rec.calls if c[0] == "after_commit"] == [("after_commit", done)]
    rec.close(conn)


def test_archive_and_export_go_through_snapshot(rec):
    conn = rec.open()
    book.archive(conn, "範例")
    book.export_to(conn)
    assert [c[0] for c in rec.calls].count("snapshot") == 2
    rec.close(conn)


def test_replace_bumps_the_epoch_even_back_to_an_old_copy(rec):
    conn = rec.open()
    with db.write(conn, actor="test") as w:
        expense(w)
    first = book.export_to(conn)["path"]                       # epoch 0 的那本
    book.new_book(conn)
    assert storage.book_epoch(conn) == 1 and ("replace",) in rec.calls
    book.import_from(conn, first)                              # 換回 epoch 0 的那本：還是要變大
    assert storage.book_epoch(conn) == 2
    assert conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 1
    rec.close(conn)


def test_old_book_without_the_row_counts_as_zero(rec):
    conn = rec.open()
    conn.execute("DELETE FROM meta WHERE key = 'book_epoch'")
    assert storage.book_epoch(conn) == 0
    book.new_book(conn)
    assert storage.book_epoch(conn) == 1
    rec.close(conn)


# ── 資料表清單 ─────────────────────────────────────────────────────────────────

def schema_tables(conn):
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'")}


def test_every_table_is_listed_with_its_primary_key():
    conn = db.connect()
    try:
        assert schema_tables(conn) == set(tables.by_name())
        for t in tables.TABLES:
            pk = [r["name"] for r in conn.execute(f"PRAGMA table_info({t.name})") if r["pk"]]
            assert pk == [t.pk], t.name
            assert t.identity in ("ulid", "natural", "serial", "local"), t.name
            assert bool(t.natural) == (t.identity == "natural"), t.name
            assert t.audited or t.why, t.name
    finally:
        conn.close()


def test_audited_tables_match_what_undo_knows():
    assert tables.audited() == batches.PRIMARY_KEYS


WRITE_SQL = re.compile(r"\b(?:INSERT(?: OR \w+)? INTO|UPDATE|DELETE FROM)\s+([a-z_]+)\b")


def written_tables():
    found = {}
    for folder, _dirs, files in os.walk(ENGINE):
        for name in files:
            if name.endswith(".py"):
                text = Path(folder, name).read_text(encoding="utf-8")
                for table in WRITE_SQL.findall(text):
                    found.setdefault(table, set()).add(name)
    return found


def test_every_written_table_has_audit_or_a_reason():
    known = tables.by_name()
    for table, files in written_tables().items():
        assert table in known, (table, sorted(files))
        t = known[table]
        assert t.audited or t.why, (table, sorted(files))


def test_the_check_catches_a_table_left_out_of_undo(monkeypatch):
    """B24 的樣子：一張會寫的表忘了登記撤銷（PRIMARY_KEYS 少一張）——對照會紅。"""
    monkeypatch.delitem(batches.PRIMARY_KEYS, "merchant_aliases")
    assert tables.audited() != batches.PRIMARY_KEYS
