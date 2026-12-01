"""引擎說「不行」的方式：Refused(給人看的一句話, code)。bridge 把它變成「❌ …」；給 AI 的字也是同一句（不含任何答案）。"""
from __future__ import annotations


class Refused(Exception):
    def __init__(self, text: str, code: str = "refused"):
        super().__init__(text)
        self.text = str(text)
        self.code = str(code)


class Locked(Refused):
    """這個主題被管理者鎖住了（類別鎖，ADR-0017 #14）。訊息同時給人與 AI，明講不要教。"""

    def __init__(self, cats):
        cats = sorted(set(cats))
        super().__init__(f"🔒 這個主題的內容類別（{'、'.join(cats)}）被這台 SYNOX 的管理者鎖住了："
                         "不能出題、不能練習，也請不要教這個主題。", "locked")
        self.cats = cats
