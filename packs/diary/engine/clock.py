"""現在時間：引擎與橋接取用時間的單一入口（clock.now()）。

這個工具原本是一個 3,970 行的檔，`now` 是那個檔的模組全域；測試用「換掉模組的 now」把時間固定住
（tests/test_diary*.py 的 `module.now = ...`，而且是在物件建好之後才換）。拆成套件後，引擎（Book）與
橋接（Diary）都呼叫 clock.now()；pack.py 載入時把這裡的 now 轉接到它自己的模組全域 now（一次普通的
函式呼叫，不碰模組表、不用反射），所以那個測試手法照舊有效。沒有 pack.py 轉接時（理論上不會發生），
等於 datetime.now()。
"""
from __future__ import annotations

from datetime import datetime


def now() -> datetime:
    return datetime.now()
