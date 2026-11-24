"""使用者改得了的事：訊息就是要回給他的那一句。pack.py 與 engine／bridge 共用這一個例外。"""
from __future__ import annotations

class DiaryError(Exception):
    """使用者改得了的事；訊息就是要回給他的那一句。"""
