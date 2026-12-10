"""帳本：整本匯出成一個檔、從檔案匯入、開一本新的。

- 一本帳＝一個 SQLite 檔（帳本資料夾裡的 ledger.db）。匯出就是把整本複製成一個 .db 檔，別台電腦匯入就是整本帳。
- 換帳本（匯入、開新的）一律先把現在這本**封存**到帳本資料夾的 archive/，不刪除；要回去就再匯入封存的那個檔。
- 用 Connection.backup() 換內容，不搬檔案：網站或聊天助理正開著帳本也換得了（backup 會自己拿鎖），
  WAL 裡還沒寫回的資料也一起帶走。
- 暫存的檔（匯入前的檢查、開新的那本）也放在帳本資料夾裡（tmp/），不放共用的暫存資料夾。
- 匯入的檔先在暫存處打開、跑 migration（舊版匯出的也能用），檢查是記帳工具的帳本、版本不比程式新，才換上。
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

from .. import clock, db, paths
from ..errors import Conflict, InvalidInput, NotFound
from . import standalone_import

REQUIRED_TABLES = {"accounts", "categories", "transactions", "periods", "settings"}
MAX_IMPORT_BYTES = 500 * 1024 * 1024


def archive_dir() -> Path:
    folder = paths.data_dir() / "archive"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _tmp_dir() -> Path:
    folder = paths.data_dir() / "tmp"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _stamp() -> str:
    return clock.now().strftime("%Y%m%d-%H%M%S")


def copy_to(src: sqlite3.Connection, dest_path: Path) -> Path:
    """整本複製到 dest_path（先寫 .partial，寫完才改名，不會留下半個檔）。LocalSqliteStorage.snapshot 用的；
    其他地方一律經 paths.storage().snapshot（storage.py）。"""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    partial = dest_path.with_suffix(".partial")
    partial.unlink(missing_ok=True)
    out = sqlite3.connect(str(partial))
    try:
        src.backup(out)
    finally:
        out.close()
    partial.replace(dest_path)
    return dest_path


def describe(conn: sqlite3.Connection) -> dict[str, Any]:
    """一本帳的大概：幾筆、從哪天到哪天、資料庫格式。"""
    row = conn.execute("SELECT COUNT(*), MIN(date), MAX(date) FROM transactions WHERE status = 'active'").fetchone()
    return {"schema": db.schema_version(conn), "transactions": row[0], "first_date": row[1], "last_date": row[2]}


def info(conn: sqlite3.Connection) -> dict[str, Any]:
    f = db.main_db_file(conn)
    archives = sorted(archive_dir().glob("*.db"), reverse=True)
    return {**describe(conn), "db_file": str(f) if f else None, "archive_dir": str(archive_dir()),
            "archives": [{"name": a.name, "bytes": a.stat().st_size} for a in archives[:20]]}


def archive(conn: sqlite3.Connection, reason: str) -> Path:
    """把現在這本封存成 <帳本資料夾>/archive/ledger-<時間>-<原因>.db。"""
    safe = "".join(ch for ch in reason if ch.isalnum() or ch in "-_") or "archive"
    return paths.storage().snapshot(conn, archive_dir() / f"ledger-{_stamp()}-{safe}.db")


def relative(path: Path | str) -> str:
    """檔案資料夾裡的位置（給人看、給指令再用；不給完整的資料夾位置：隔離規則 9）。"""
    full = Path(path).resolve()
    try:
        return full.relative_to(paths.files_root()).as_posix()
    except ValueError:
        return full.name


def export_to(conn: sqlite3.Connection, dest: Path | str | None = None) -> dict[str, Any]:
    """整本複製成一個 .db（搬家、換電腦用這個；畫面下載的 CSV 只是給人看的，匯不回來）。
    dest 不給＝檔案資料夾的 exports/；給的是資料夾（沒有副檔名）就在裡面自己取名。"""
    dest = paths.confined(dest, default=paths.files_root() / "exports")   # 只能寫在這本帳的檔案資料夾裡
    if dest.is_dir() or not dest.suffix:
        dest = dest / f"記帳-{_stamp()}.db"
    if dest.suffix.lower() != ".db":
        raise InvalidInput("整本帳的檔名要是 .db 結尾", fields={"file": dest.name})
    if dest.exists():
        raise Conflict(f"已經有 {dest.name} 了", hint="換一個檔名，或不給檔名讓它自己取")
    paths.storage().snapshot(conn, dest)
    return {"path": str(dest), "file": relative(dest), "bytes": dest.stat().st_size, **describe(conn)}


def _replace(conn: sqlite3.Connection, source_path: Path) -> None:
    """用 source_path 的內容整本換掉 conn 這本（conn 的檔案位置不變）：經 storage（book_epoch 加一）。"""
    paths.storage().replace(conn, source_path)


def restore_from(conn: sqlite3.Connection, source_path: Path) -> None:
    """把 source_path 整本寫進 conn（LocalSqliteStorage.replace 用的；其他地方經 _replace）。"""
    src = sqlite3.connect(str(source_path))
    try:
        src.backup(conn)
    finally:
        src.close()


def check_file(path: Path | str) -> dict[str, Any]:
    """這個檔是不是記帳工具的帳本；是的話先跑 migration（在暫存副本上），回大概的內容與暫存副本的位置。"""
    path = Path(path)
    if not path.is_file():
        raise NotFound(f"找不到檔案 {path.name}")
    if path.stat().st_size > MAX_IMPORT_BYTES:
        raise InvalidInput("檔案太大，不像是一本帳")
    with open(path, "rb") as f:
        if f.read(16) != b"SQLite format 3\x00":
            raise InvalidInput("這不是記帳工具的帳本檔（要是「匯出」產生的 .db 檔）")
    staged = Path(tempfile.mkdtemp(prefix="ledger-import-", dir=str(_tmp_dir()))) / "book.db"
    shutil.copyfile(path, staged)
    wal = Path(f"{path}-wal")                                # 直接拿別人正在用的帳本檔：還沒寫回的在 -wal 裡
    if wal.is_file():
        shutil.copyfile(wal, f"{staged}-wal")
    converted = None
    try:
        try:
            probe = sqlite3.connect(str(staged), isolation_level=None)
            try:
                probe.execute("PRAGMA schema_version").fetchone()           # 壞檔在這裡就會丟 DatabaseError
                tables = {r[0] for r in probe.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
                version = probe.execute("PRAGMA user_version").fetchone()[0]
                if REQUIRED_TABLES <= tables and standalone_import.looks_like(probe):
                    converted = standalone_import.convert(probe)            # 單機版的帳本：在暫存副本上就地轉換
            finally:
                probe.close()
        except sqlite3.DatabaseError:
            raise InvalidInput("這個檔壞掉了，打不開") from None
        missing = REQUIRED_TABLES - tables
        if missing:
            raise InvalidInput("這不是記帳工具的帳本（少了 " + "、".join(sorted(missing)) + "）")
        if converted is None and version > len(db.MIGRATIONS):
            raise Conflict("這本帳是比較新的版本做的，先把這台電腦的記帳工具更新再匯入")
        book = db.connect(staged)                             # 舊版的帳本在這裡補上新的資料表
        try:
            summary = describe(book)
            if converted is not None:
                converted["opens"] = _smoke(book)
        finally:
            book.close()
    except BaseException:
        shutil.rmtree(staged.parent, ignore_errors=True)
        raise
    return {**summary, "from_schema": version, "staged": str(staged), "converted": converted}


def _smoke(conn: sqlite3.Connection) -> bool:
    """轉好的帳本用這個工具打得開、總覽與每一期的數字算得出來（算不出來就丟錯，整個放棄）。"""
    from . import home, stats
    home.home(conn)
    for (key,) in conn.execute("SELECT key FROM periods ORDER BY start_date").fetchall():
        stats.period_summary(conn, key)
    return True


def preview(conn: sqlite3.Connection, path: Path | str) -> dict[str, Any]:
    """先檢查不換（dry run）：那個檔是不是帳本、有幾筆、從哪天到哪天，跟現在這本比一比。什麼都不動。"""
    source = paths.confined(path)                             # 只能讀這本帳的檔案資料夾裡的檔
    checked = check_file(source)
    try:
        files = _attachments(source, Path(checked["staged"]), copy=False)
    finally:
        shutil.rmtree(Path(checked["staged"]).parent, ignore_errors=True)
    incoming = {k: checked[k] for k in ("schema", "transactions", "first_date", "last_date", "from_schema")}
    return {"file": relative(source), "incoming": incoming, "current": describe(conn), "dry_run": True,
            "converted": checked["converted"], "attachments": files}


def import_from(conn: sqlite3.Connection, path: Path | str) -> dict[str, Any]:
    """整本換成那個檔（現在這本先封存到 archive/，要回去就再匯入封存的那個檔）。"""
    source = paths.confined(path)                             # 只能讀這本帳的檔案資料夾裡的檔
    checked = check_file(source)
    try:
        archived = archive(conn, "before-import")
        _replace(conn, Path(checked["staged"]))
        files = _attachments(source, Path(checked["staged"]), copy=True)
    finally:
        shutil.rmtree(Path(checked["staged"]).parent, ignore_errors=True)
    return {"file": relative(source), "archived": str(archived), "archived_file": relative(archived), **describe(conn),
            "converted": checked["converted"], "attachments": files}


def _attachments(source: Path, staged: Path, *, copy: bool) -> dict[str, Any]:
    """收據檔：帳本裡記的是相對位置（attachments/ 底下）。匯入的檔旁邊有 attachments/ 資料夾就照同樣的位置複製進來；
    找不到的列出來（不擋：帳照樣換，只是那幾張收據看不到）。copy=False＝只數一數（dry run）。"""
    probe = sqlite3.connect(str(staged))
    try:
        rels = [r[0] for r in probe.execute("SELECT DISTINCT path FROM attachments ORDER BY path")] \
            if probe.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'attachments'").fetchone() else []
    finally:
        probe.close()
    target = paths.data_dir() / "attachments"
    found, copied, missing = 0, 0, []
    for rel in rels:
        try:
            src = paths.confined(source.parent / "attachments" / rel)
            dst = (target / rel).resolve()
            if target.resolve() not in dst.parents:
                raise InvalidInput("收據的位置不對")
        except InvalidInput:
            missing.append(rel)
            continue
        if dst.is_file():
            found += 1
        elif src.is_file():
            found += 1
            if copy:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
                copied += 1
        else:
            missing.append(rel)
    return {"total": len(rels), "found": found, "copied": copied, "missing": missing[:20], "missing_count": len(missing)}


def replace_with_seed(conn: sqlite3.Connection, seed: Any = None) -> None:
    """不封存，直接把 conn 這本換成用 seed 建的空帳本（呼叫端自己確定現在這本可以丟：例如第一次使用、還沒記過帳）。"""
    folder = Path(tempfile.mkdtemp(prefix="ledger-new-", dir=str(_tmp_dir())))
    try:
        fresh = db.connect(folder / "book.db", seed=seed)    # 跑完 migration＝預設類別、帳戶、設定
        fresh.close()
        _replace(conn, folder / "book.db")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def new_book(conn: sqlite3.Connection, *, seed: Any = None) -> dict[str, Any]:
    """封存現在這本，換成一本只有預設類別與帳戶的空帳本（seed：用哪一套起始資料，見 seed.config）。"""
    archived = archive(conn, "before-new")
    replace_with_seed(conn, seed)
    return {"archived": str(archived), **describe(conn)}


def export_rows(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    """整本帳攤平成 (表名, 那一列的 JSON)：給只能下載 CSV 的地方做整本備份（每一張表、每一列都在）。"""
    tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' "
                                         "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    out: list[tuple[str, str]] = [("_schema", json.dumps({"version": db.schema_version(conn)}))]
    for table in tables:
        for row in conn.execute(f'SELECT * FROM "{table}"'):
            out.append((table, json.dumps({k: row[k] for k in row.keys()}, ensure_ascii=False, sort_keys=True)))
    return out
