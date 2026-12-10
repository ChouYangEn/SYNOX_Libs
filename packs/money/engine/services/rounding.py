"""金額的四捨五入：整本帳只用這一個（B15）。

Python 的 round() 遇到 .5 取偶數（round(2.5) == 2），同一個數在不同畫面會差 1；這裡一律 .5 進位（離 0 遠的那邊）。
"""
from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


def half_up(value: int | float | Decimal) -> int:
    """四捨五入到整數（最小單位）：0.5 → 1、2.5 → 3、-2.5 → -3。"""
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
