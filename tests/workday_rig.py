# -*- coding: utf-8 -*-
"""workday 測試共用的假東西：記憶體裡的政府資料開放平臺（目錄＋每年的 CSV）與一個小操作台。不連網、不叫 AI。
節日名稱是公開的；日期的安排、人、班表全部是測試自己定的。"""

import json
import os
import sys
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

from isdtelekit.testing import OWNER_ID

from conftest import PACKS, load_module

NAME = "workday"
FOLDER = os.path.join(PACKS, NAME)
NOW = datetime(2026, 12, 2, 9, 30)                   # 星期三
CATALOG = "https://data.gov.tw/api/v2/rest/dataset/14718"
PAGE = "https://data.gov.tw/dataset/14718"
HEAD = "西元日期,星期,是否放假,備註"
# 假的安排：2026-10-01（四）節日、10-02（五）補假、10-05（一）調整放假、10-10（六）補行上班、12-25（五）節日
DAYS_2026 = {"0101": ("2", "開國紀念日"), "1001": ("2", "中秋節"), "1002": ("2", "補假"), "1005": ("2", "調整放假"),
             "1010": ("0", "補行上班"), "1225": ("2", "行憲紀念日")}
DAYS_2027 = {"0101": ("2", "開國紀念日")}


def rows(year, special=None):
    out, day = [], date(year, 1, 1)
    while day.year == year:
        flag, note = (special or {}).get(day.strftime("%m%d"), ("2" if day.weekday() >= 5 else "0", ""))
        out.append(f"{day:%Y%m%d},{'一二三四五六日'[day.weekday()]},{flag},{note}")
        day += timedelta(days=1)
    return out


def encode(lines, how="bom"):
    text = "\r\n".join(lines) + "\r\n"
    return text.encode({"bom": "utf-8-sig", "utf8": "utf-8", "big5": "cp950"}[how])


def csv(year, special=None, how="bom", head=HEAD):
    return encode([head] + rows(year, special), how)


class Resp:
    def __init__(self, status=200, content=b"", headers=None):
        self.status_code, self.body, self.headers, self.read = status, content, dict(headers or {}), 0

    def iter_content(self, chunk_size=1):
        for i in range(0, len(self.body), chunk_size):
            self.read += 1
            yield self.body[i:i + chunk_size]

    def close(self):
        pass


class FakeGov:
    """requests.Session 的替身：只認 data.gov.tw 與 www.dgpa.gov.tw；記下每一次請求。"""

    def __init__(self):
        self.calls, self.files, self.items = [], {}, []
        self.modified = "2026-07-15 11:29:25"
        self.fail = {}                                # host → Exception 或 Resp
        self.add(2026, csv(2026, DAYS_2026))
        self.add(2027, csv(2027, DAYS_2027))

    def add(self, year, content, *, folder="202507", enc="UTF-8", suffix="", url=None, desc=None, fmt="CSV"):
        name = f"{year}-{len(self.items)}"
        url = url or f"https://www.dgpa.gov.tw/FileConversion?filename=dgpa/files/{folder}/{name}.csv&nfix=&name=x.csv"
        self.items.append({"resourceDescription": desc or f"{year - 1911}年中華民國政府行政機關辦公日曆表{suffix}",
                           "resourceFormat": fmt, "resourceCharacterEncoding": enc, "resourceDownloadUrl": url})
        self.files[url] = content
        return url

    def drop(self, year):
        self.items = [i for i in self.items if not i["resourceDescription"].startswith(f"{year - 1911}年")]

    def catalog(self):
        return {"success": True, "result": {"modifiedDate": self.modified, "distribution": self.items}}

    def get(self, url, timeout=None, headers=None, allow_redirects=True, stream=False):
        host = urlsplit(url).hostname
        assert host in ("data.gov.tw", "www.dgpa.gov.tw"), url
        assert url.startswith("https://") and timeout and stream and allow_redirects is False
        self.calls.append({"url": url, "headers": dict(headers or {})})
        if host in self.fail:
            if isinstance(self.fail[host], Exception):
                raise self.fail[host]
            return self.fail[host]
        if url == CATALOG:
            return Resp(200, json.dumps(self.catalog(), ensure_ascii=False).encode("utf-8"))
        got = self.files[url]
        return got if isinstance(got, Resp) else Resp(200, got)

    def count(self):
        """(讀了幾次目錄, 抓了幾次 CSV)"""
        cat = sum(1 for c in self.calls if c["url"] == CATALOG)
        return cat, len(self.calls) - cat


class Desk:
    """真的 SYNOX（synox_bot 或 host_bot）＋假的政府網站＋可以換的「現在」。"""

    def __init__(self, bot, web):
        self.bot, self.web = bot, web
        self.module = sys.modules["synox_pack_workday"]
        self.module.new_session = lambda: web
        self.at(NOW)

    def at(self, when):
        self.when = when
        self.module.now = lambda: self.when

    def later(self, **kw):
        self.at(self.when + timedelta(**kw))

    @property
    def api(self):
        return self.bot.api

    def say(self, text):
        n = len(self.api.sent)
        self.bot.say(OWNER_ID, text)
        return "\n".join(m.text for m in self.api.sent[n:])

    def press(self, data, message_id=None):
        n = len(self.api.sent)
        self.bot.press(OWNER_ID, data, message_id=message_id)
        return "\n".join(m.text for m in self.api.sent[n:])

    def buttons(self):
        return self.bot.buttons(OWNER_ID)

    def button(self, act):
        return next(b for b in self.buttons() if b.endswith(":" + act))

    @property
    def store(self):
        pack = next(p for p in self.bot.app.extras["synox_packs"] if p.name == NAME)
        return pack.store.of(self.bot.app.users.get_or_create(OWNER_ID))

    def main(self):
        return self.store.load({})

    def gov(self):
        return self.store.load({}, key="govcal")

    def person(self, name):
        return next(p for p in self.main()["people"] if p["name"] == name)

    def ai(self, *steps):
        """假 AI 這一輪依序叫這些工具；回 AI 拿到的每個工具結果。"""
        adapter = self.bot.app.extras["synox_agent"].adapter
        before = len(adapter.calls)
        adapter.script.extend(list(steps) + ["好"])
        self.bot.talk(OWNER_ID, "請幫我")
        return [m[-1].content for m, _t in adapter.calls[before:] if m and m[-1].role == "tool"]

    def tool_names(self):
        return {t.name for t in self.bot.app.extras["synox_agent"].adapter.calls[-1][1]}


def q(tool, **args):
    return {"tool": f"workday__{tool}", "args": {k: str(v) for k, v in args.items()}}


def pure():
    """pack.py 的純函式（不裝進 SYNOX）。"""
    return load_module(NAME)
