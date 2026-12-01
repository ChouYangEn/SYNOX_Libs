"""學習日：從「每天幾點開始」（預設凌晨 4 點）到隔天同一時間算一天，熬夜不會被算成兩天。

時間存 UTC 的整數秒（t）；換成這台電腦的本地時間才算學習日。這個檔不讀時鐘（「現在」由 bridge 交進來）。"""
from __future__ import annotations

from datetime import date, datetime, timedelta

DAY_SECONDS = 86400


def to_t(when) -> int:
    """datetime（本地時間）或數字 → UTC 整數秒。"""
    if isinstance(when, datetime):
        return int(when.timestamp())
    return int(when)


def learning_day(t: int, day_starts_at: int = 4) -> date:
    """t 屬於哪一個學習日（本地時間減掉分界的小時數之後的日期）。"""
    return (datetime.fromtimestamp(int(t)) - timedelta(hours=int(day_starts_at))).date()


def day_start(day: date, day_starts_at: int = 4) -> int:
    """這個學習日開始的那一刻（本地時間 day 的 day_starts_at 點）→ UTC 整數秒。"""
    return int(datetime(day.year, day.month, day.day, int(day_starts_at)).timestamp())


def next_day_start(t: int, day_starts_at: int = 4) -> int:
    """下一個學習日開始的那一刻。"""
    return day_start(learning_day(t, day_starts_at) + timedelta(days=1), day_starts_at)


def day_key(t: int, day_starts_at: int = 4) -> str:
    return learning_day(t, day_starts_at).isoformat()
