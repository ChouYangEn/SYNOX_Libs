"""每一張表：主鍵、身分怎麼認、要不要同步、寫入有沒有 audit（給之後的同步決定全域編號；測試拿它對 batches.PRIMARY_KEYS）。

身分（identity）：
- "ulid"     本來就全域唯一（t_／b_ 加 ULID）：兩台裝置各自新增也不會撞。
- "natural"  有自然鍵（natural 那幾欄）：兩台裝置都新增同一個東西時會對到同一列。
- "serial"   整數流水號：兩台各自新增會撞號，同步要做 id 對照。
- "local"    只屬於這一台（不同步）。

audited：寫入一律經 db.write 而且每一列都記 audit（撤銷靠它）。沒有 audit 的表一定要在 why 寫為什麼可以不用。
新增一張表：這裡加一列（tests/money/engine/test_storage.py 會擋沒登記的表、沒 audit 也沒寫原因的寫入）。
這一版不同步（擁有者決定）；sync 欄是給之後用的。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Table:
    name: str
    pk: str
    identity: str                 # ulid／natural／serial／local
    natural: tuple = ()           # identity＝natural 時的自然鍵
    sync: bool = True
    audited: bool = True
    why: str = ""                 # audited=False 的原因


TABLES: tuple[Table, ...] = (
    Table("transactions", "id", "ulid"),
    Table("batches", "id", "ulid", audited=False, why="批次本身就是紀錄（audit_log 掛在它底下）"),
    Table("txn_items", "id", "serial", audited=False,
          why="交易的品項：跟著交易一起寫、一起撤銷（交易的 audit 快照裡有完整的品項）"),
    Table("settings", "key", "natural", ("key",)),
    Table("buckets", "id", "natural", ("id",)),
    Table("periods", "key", "natural", ("key",), audited=False,
          why="期別：照設定的起算日算出來、存起來不再重算；換起算日只影響之後的期"),
    Table("period_plans", "period", "natural", ("period",)),
    Table("day_notes", "date", "natural", ("date",)),
    Table("cash_leftover", "period_key", "natural", ("period_key",)),
    Table("accounts", "id", "natural", ("name",)),
    Table("category_groups", "id", "natural", ("name",)),
    Table("categories", "id", "natural", ("system_key", "group_id+name")),
    Table("quotes", "id", "natural", ("symbol", "as_of")),
    Table("dedup_pairs", "id", "serial"),
    Table("attachments", "id", "serial"),
    Table("card_statements", "id", "serial"),
    Table("statement_lines", "id", "serial"),
    Table("merchant_aliases", "id", "serial"),
    Table("debts", "id", "serial"),
    Table("debt_schedule", "id", "serial"),
    Table("balance_snapshots", "id", "serial"),
    Table("recurring", "id", "serial"),
    Table("bills", "id", "serial"),
    Table("invest_monthly", "id", "serial"),
    Table("holdings_snapshots", "id", "serial"),
    Table("reviews", "id", "serial"),
    Table("notifications", "id", "serial"),
    Table("bucket_setaside", "id", "serial"),
    Table("bucket_skips", "id", "serial"),
    Table("bucket_moves", "id", "serial"),
    Table("books", "id", "serial"),
    Table("trades", "id", "serial"),
    Table("holdings_counts", "id", "serial"),
    Table("audit_log", "id", "local", sync=False, audited=False, why="改動紀錄本身；每一台記自己的"),
    Table("meta", "key", "local", sync=False, audited=False,
          why="這一台的計數（write_seq、book_epoch、從哪裡匯入）"),
)


def by_name() -> dict[str, Table]:
    return {t.name: t for t in TABLES}


def audited() -> dict[str, str]:
    """有 audit 的表 → 主鍵（應該跟 batches.PRIMARY_KEYS 一模一樣）。"""
    return {t.name: t.pk for t in TABLES if t.audited}
