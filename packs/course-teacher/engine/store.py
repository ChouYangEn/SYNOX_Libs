"""讀寫這個人的 5 份文件（v0；PLAN 第 8.2 節）。backend 是 bridge 交進來的 pack.store.of(user)（保管箱，密文）。

一次操作只開需要的文件（lazy）；改過的才寫回（save()）。主檔是 pack.store 的主檔（key=None），其他是 store:<key>。"""
from __future__ import annotations

from . import model
from .errors import Refused


def _key(doc: str):
    return None if doc == "store" else doc


class Docs:
    def __init__(self, backend):
        self._backend = backend
        self._data = {}
        self._dirty = set()

    def get(self, doc: str) -> dict:
        if doc not in model.DOCS:
            raise KeyError(doc)
        if doc not in self._data:
            raw = self._backend.load(None, key=_key(doc))
            if raw is not None and not isinstance(raw, dict):
                # 讀到的不是一份文件（壞掉、被手改）：不要當成空的再存回去蓋掉
                raise Refused("自學家教的資料讀不懂（可能壞掉了），先不動它；請找管理者看保管箱。", "corrupt")
            if isinstance(raw, dict) and isinstance(raw.get("v"), int) and raw["v"] > model.VERSION:
                raise Refused("資料比這版工具新（可能退回了舊版），請升級自學家教再用。", "too_new")
            self._data[doc] = model.complete(doc, raw)
        return self._data[doc]

    def touch(self, *docs: str) -> None:
        for doc in docs:
            self.get(doc)
            self._dirty.add(doc)

    def save(self) -> None:
        """主檔（store：場次、目前這一題的狀態、編號計數器）**先**寫，其他的後寫。中途斷掉時：
        主檔已經寫了＝這一題已經結束、編號已經用掉，頂多少一筆排程或紀錄；反過來先寫其他的，
        重新交同一題會排兩次、記兩筆，新題還會沿用舊編號蓋掉剛存的題。"""
        for doc in sorted(self._dirty, key=lambda d: (d != "store", d)):
            self._backend.save(self._data[doc], key=_key(doc))
        self._dirty.clear()

    # 常用的捷徑
    @property
    def store(self) -> dict:
        return self.get("store")

    @property
    def settings(self) -> dict:
        return self.get("store")["settings"]

    @property
    def courses(self) -> dict:
        return self.get("courses")

    @property
    def items(self) -> dict:
        return self.get("items")["items"]

    @property
    def cards(self) -> dict:
        return self.get("cards")["cards"]

    @property
    def log(self) -> dict:
        return self.get("log")


def next_id(store: dict, kind: str, prefix: str) -> str:
    """每份文件自己的計數器，前綴＋base36（c1、u3、k12、q1a、x7f）；不重用。"""
    n = int(store["next"].get(kind) or 1)
    store["next"][kind] = n + 1
    return prefix + base36(n)


def base36(n: int) -> str:
    digits = "0123456789abcdefghijklmnopqrstuvwxyz"
    out = ""
    n = int(n)
    while True:
        n, r = divmod(n, 36)
        out = digits[r] + out
        if n == 0:
            return out
