"""帳本存在哪裡、怎麼開關：所有「整本」的動作都經這裡（之後要同步、加密，換一個實作就好，其他檔不動）。

    BookStorage            介面：open(home)、close(conn)、snapshot(conn, dst)、replace(conn, src)、after_commit(conn, batch_id)
    LocalSqliteStorage     預設：帳本資料夾裡的一個 SQLite 檔（就是現在的做法）

用哪一個實作經 paths 的 context 傳（`paths.use_home(..., storage=...)`；沒給＝LocalSqliteStorage），不放模組層級。
呼叫的地方：
- bridge/session.py 的 _connect／_close：只呼叫 open／close。
- db.write()：commit 成功之後呼叫 after_commit(conn, batch_id)（試算、沒改到東西、失敗都不呼叫）。
- book.py：封存、匯出呼叫 snapshot；匯入、開新的呼叫 replace（整本換掉：meta 的 book_epoch 加一，同步要整本重新對齊）。

這一版不連網、不同步、不加密（擁有者決定）；這裡只是接縫，行為跟原本一模一樣。
"""
from __future__ import annotations

from typing import Any


class BookStorage:
    """一本帳怎麼存：子類別覆寫這幾個方法。每個方法都在 paths 的 context 裡被呼叫（帳本資料夾已經設好）。"""

    def open(self, home: Any = None, **kw: Any):
        """開這本帳 → 連線（已經跑完 migration）。"""
        raise NotImplementedError

    def close(self, conn) -> None:
        """關這本帳。"""
        raise NotImplementedError

    def snapshot(self, conn, dst) -> Any:
        """整本複製一份到 dst（封存、匯出）；回 dst。"""
        raise NotImplementedError

    def replace(self, conn, src) -> None:
        """用 src 的內容整本換掉這本（匯入、開新的）；換完 book_epoch 要比換之前大。"""
        raise NotImplementedError

    def after_commit(self, conn, batch_id: str) -> None:
        """一批寫入成功 commit 之後（同步在這裡記下要送出去的變更）。預設什麼都不做。"""
        return None


class LocalSqliteStorage(BookStorage):
    """帳本資料夾裡的一個 SQLite 檔（WAL）；沒有同步、沒有加密。"""

    def open(self, home: Any = None, **kw: Any):
        from . import db
        return db.connect(f"{home}/{db.DB_NAME}" if home else None, **kw)

    def close(self, conn) -> None:
        conn.close()

    def snapshot(self, conn, dst) -> Any:
        from .services import book
        return book.copy_to(conn, dst)

    def replace(self, conn, src) -> None:
        from .services import book
        before = book_epoch(conn)
        book.restore_from(conn, src)
        bump_epoch(conn, before)


def book_epoch(conn) -> int:
    """這本帳被整本換掉過幾次（meta 的 book_epoch；沒換過的帳本沒有這一列＝0。
    不另開 migration：第一次整本換掉時才寫這一列，帳本版本與既有的資料都不用動）。"""
    row = conn.execute("SELECT value FROM meta WHERE key = 'book_epoch'").fetchone()
    return int(row[0]) if row else 0


def bump_epoch(conn, before: int) -> int:
    """整本換掉之後：book_epoch ＝ max(換之前, 換上來那本) ＋ 1（換回舊的封存也一定變大）。"""
    epoch = max(before, book_epoch(conn)) + 1
    conn.execute("INSERT INTO meta (key, value) VALUES ('book_epoch', ?) "
                 "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (epoch,))
    return epoch
