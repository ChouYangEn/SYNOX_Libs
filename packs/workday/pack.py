"""💼 要上班嗎（workday）：今天、明天或某一天要不要上班——替自己，也替伴侶、家人、重要的人。

指令（群組名一律從 pack.group 拿，這裡寫 /workday 只是說明）：
  查   /workday [誰] [哪天]、/workday_week [誰] [從哪天]、/workday_month [誰] [YYYY-MM]、/workday_people [名字]、
       /workday_source [更新]
  改   /workday_person、/workday_weekly、/workday_pattern、/workday_shift、/workday_swap、/workday_set、
       /workday_roster（只有本人）、/workday_roster_draft（給 AI：交草稿）、/workday_roster_ok（只有本人）、/workday_roster_drop
  刪   /workday_person_rm（危險）、/workday_forget（只有本人）

答案只有三種：要上班、不用上班、不確定（說原因）。查不到就是不確定，絕對不回「要上班」。
一天只看最上面有資料的那一層：單日調整 ＞ 月班表 ＞ 基本規則（照政府日曆／只認週末與國定假日／固定每週／輪班循環／只看月班表）。

政府日曆（行政院人事行政總處「政府行政機關辦公日曆表」，政府資料開放平臺資料集 14718，政府資料開放授權條款－第1版）：
執行時上網抓。先讀目錄（data.gov.tw，網址寫死）拿每一年的下載網址，再抓那一年的 CSV（網址來自目錄：一定 https、
主機在 gov.tw 底下、轉址也一樣檢查、大小有上限）。快取在這個人自己的保管箱（key="govcal"）：24 小時內不再看目錄；
目錄的修改時間變了、網址換了、或超過 30 天就重抓，重抓後不一樣的日子下一次回答會說。請求裡沒有任何使用者的資料。

這個人的資料（pack.store.of(user)，保管箱、密文；伺服器版每人一份）：
  主檔（預設那一份，data_schema version 1）：{"v": 1, "settings": {...}, "seq", "draft_seq", "people": [...], "drafts": [...]}
  key="govcal"：政府日曆的快取（不算使用者資料，形狀不對就整份丟掉重抓）
對象只存暱稱、別名、班別、月班表、單日調整；不存真名、原因、地點。

照片班表：工具看不到圖。對話 AI 讀圖後呼叫 roster_draft 交草稿 → 工具檢查、排成月曆、帶按鈕直接傳給本人；
只有本人按〔存起來〕（綁在只給本人的 roster_ok 上）才存。roster、roster_ok、forget 在 pack.json 的 callers 只給人。

程式的分段（上面的段不依賴下面的）：1 常數 → 2 zhdate（共用）→ 3 政府日曆的純邏輯 → 4 班表的純邏輯 →
5 抓（唯一碰網路的地方：new_session()）→ 6 排字 → 7 install。now() 是唯一碰時鐘的地方。測試換掉 now 與 new_session，不連網。
"""

import hashlib
import json
import re
import secrets
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urljoin, urlsplit

import requests

from isdtelekit.core.registry import DANGER, WRITE, Field

from synox.packs import kit

# ── 1 常數 ────────────────────────────────────────────────────────────

CATALOG_URL = "https://data.gov.tw/api/v2/rest/dataset/14718"
DATASET_PAGE = "https://data.gov.tw/dataset/14718"
LICENSE_URL = "https://data.gov.tw/license"
LICENSE_NAME = "政府資料開放授權條款－第1版"
DATASET_NAME = "中華民國政府行政機關辦公日曆表（政府資料開放平臺資料集 14718）"
PROVIDER = "行政院人事行政總處"
ATTRIBUTION = "資料來源：行政院人事行政總處／政府資料開放平臺（政府資料開放授權條款）"
# 授權條款附件「顯名聲明」的格式（條款要求照這個寫，沒寫視同沒有取得授權）：提供機關 [年份] [資料名稱]＋下面這句＋條款網址
LICENSE_NOTICE = ("此開放資料依政府資料開放授權條款 (Open Government Data License) 進行公眾釋出，"
                  "使用者於遵守本條款各項規定之前提下，得利用之。")
SOURCE_LINE = "來源：人事行政總處辦公日曆表"
GOV_KEY = "govcal"

TIMEOUT = 15                         # 秒（連線、每次讀）
TOTAL_TIME = 40                      # 秒：一個指令連網加起來最多這麼久，超過就當抓不到
MAX_CANDS = 3                        # 同一年最多試幾個候選檔
CATALOG_MAX = 2 * 1024 * 1024        # 目錄最多讀多少（現在約 20 KB）
CSV_MAX = 256 * 1024                 # 一年的 CSV 最多讀多少（現在約 6.5 KB）
MAX_HOPS = 3                         # 最多跟幾次轉址（每一次都檢查網址）
CHECK_TTL = 24 * 3600                # 多久再看一次目錄
REFETCH_AGE = 30 * 24 * 3600         # 那一年多久一定重抓一次
RETRY = 3600                         # 有快取、該重抓卻沒抓到：隔多久再試（這段時間的回答都會說）
STALE_WARN = 7 * 24 * 3600           # 連不上、而且上次確認超過這麼久：回答多一句
MAX_YEARS = 4                        # 快取最多幾年
MAX_CHANGED = 20                     # 「官方日曆更新了哪幾天」最多列幾天（更多的寫總共幾天）
OFF_MIN, OFF_MAX = 90, 200           # 一年的放假天數在這之外＝檔案不對（光週末就有 104 天左右）
BAD_FLAGS_MAX = 10                   # 一年最多幾天的標記看不懂；更多＝檔案不對

MAX_PEOPLE = 12
MAX_ALIASES = 3
NAME_MAX = 12
MAX_SHIFTS = 24
CODE_MAX = 6
SHIFT_NAME_MAX = 8
CYCLE_MAX = 62
MAX_DRAFTS = 3
DRAFT_TTL = 48 * 3600
MAX_ROSTERS = 14
MAX_OVERRIDES = 200
KEEP_MONTHS = 13                     # 月班表、單日調整留幾個月；月班表也只收前後這麼多個月
YEAR_MIN, YEAR_MAX = 1912, 2200      # 收的年份（更遠的一定是打錯）
PREFIX = "wd:"                       # 按鈕的 callback_data：wd:<草稿>:<nonce>:<動作>
AI_LINE = "〔給 AI 的摘要〕"

ME = "me"
ME_WORDS = ("我", "自己", "me")
ALL_WORDS = ("全部", "大家", "all")
RESERVED = ("我", "自己", "me", "全部", "大家", "all")
BAD_CODE_CHARS = ":：=,，、;；"

BASES = {"gov": "照政府日曆", "private": "只認週末與國定假日", "weekly": "固定每週", "pattern": "輪班循環",
         "roster": "只看月班表"}
BASE_WORDS = {"gov": "gov", "政府": "gov", "政府日曆": "gov", "照政府日曆": "gov",
              "private": "private", "私人": "private", "只認週末與國定假日": "private", "週末與國定假日": "private",
              "weekly": "weekly", "每週": "weekly", "固定每週": "weekly", "每周": "weekly",
              "pattern": "pattern", "循環": "pattern", "輪班": "pattern", "輪班循環": "pattern",
              "roster": "roster", "月班表": "roster", "只看月班表": "roster"}
ON_WORDS = ("開", "on", "要", "是", "true", "1", "開啟")
OFF_WORDS = ("關", "off", "不要", "否", "false", "0", "關掉", "關閉")
KINDS = {"leave": "休假", "swap": "換班", "extra": "加班"}
KIND_WORDS = {"休假": "leave", "請假": "leave", "leave": "leave", "換班": "swap", "swap": "swap",
              "加班": "extra", "extra": "extra"}

# 內建代號（刻意很少；沒有時間）。單一字母不內建：各地意思不同
BUILTIN_OFF = ("休", "例", "例假", "休假", "公休", "輪休", "off")
BUILTIN_ON = ("上班", "早", "中", "晚", "夜", "小夜", "大夜", "日", "白")
# 常見排法的名字（存的仍然是展開後的格子）
CYCLES = {"做二休二": ("上班", "上班", "休", "休"),
          "做四休二": ("上班", "上班", "上班", "上班", "休", "休"),
          "做五休二": ("上班", "上班", "上班", "上班", "上班", "休", "休"),
          "四班二輪": ("日", "日", "休", "休", "夜", "夜", "休", "休")}

GOV_TEXT = {"weekend": "週末", "bujia": "補假", "adjust": "調整放假"}
REMIND_KINDS = ("holiday", "bujia", "adjust", "makeup")
REMIND_TEXT = "這是政府機關的日曆；私人公司可能不同，以公司公告為準。"
TYPHOON_TEXT = "不含颱風等臨時停班；裝了天氣工具可以打 /wx_typhoon 查。"
WEEKDAYS = "一二三四五六日"

YMD_CN = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*[日號号]?")
MONTH_RE = re.compile(r"^\s*(\d{4})\s*[-/.年]\s*(\d{1,2})\s*月?\s*$")
ROC_RE = re.compile(r"^\s*(\d{2,3})\s*年")
GOV_HOST_RE = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+gov\.tw|gov\.tw")
MODIFIED_RE = re.compile(r"[0-9][0-9:/.TZ +-]{7,30}")
FOLDER_RE = re.compile(r"files/(\d{6})/")
TIME_RE = re.compile(r"^(前晚|前一晚)?\s*(\d{1,2}):(\d{2})\s*[-~～－到至]\s*(\d{1,2}):(\d{2})$")
SPLIT_CELLS = re.compile(r"[\s,，、;；]+")
PAIR_RE = re.compile(r"^(\d{1,2}(?:/\d{1,2})?)(?:[-~～–](\d{1,2}(?:/\d{1,2})?))?[:：=](.+)$")
# 問句裡跟日期一起出現、不影響意思的字；剩下別的字＝看不懂（不要把「某某 明天」當成在問我）
FILLER = re.compile(r"^(?:[我要不用會有是否嗎呢的？?\s]|需要|沒有|上班|放假|休息|補班)*$")
DAY_REF = re.compile(r"^(?:(\d{1,2})/)?(\d{1,2})$")
LEGEND_SPLIT = re.compile(r"[;；\n]+")
LEGEND_ITEM = re.compile(r"^(\S+?)\s*[=＝]\s*(.+)$")


def now() -> datetime:
    """現在時間（UTC+8；台灣沒有日光節約時間）。唯一碰時鐘的地方，測試會換掉。"""
    return datetime.now(tz8())


def tz8():
    return timezone(timedelta(hours=8))


def new_session():
    """HTTP 傳輸（每個指令一個新的，不共用）。唯一產生傳輸的地方；測試換成假的（不連網）。
    auth 給一個什麼都不做的：requests 就不會去讀這台電腦的 .netrc、把帳密帶出去。"""
    session = requests.Session()
    session.auth = lambda request: request
    return session


def ticks() -> float:
    """量一個指令連網用了多久（不是日期時間）。測試會換掉。"""
    return time.monotonic()


def stamp(when: datetime) -> int:
    """時間 → 秒（沒有時區的當成 UTC+8）。"""
    if when.tzinfo is None:
        when = when.replace(tzinfo=tz8())
    return int(when.timestamp())


def clock(ts) -> str:
    try:
        return datetime.fromtimestamp(int(ts), tz8()).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OverflowError, OSError):
        return "?"


class Oops(Exception):
    """要回給使用者的一句話（指令不做任何改動）。ai：經 AI 叫的時候改回這一句（不列出沒有被問到的人）。"""

    def __init__(self, text: str, ai=None):
        super().__init__(text)
        self.ai = ai


class GovError(Exception):
    """政府日曆抓不到、看不懂（一句話）。soon：連線的問題（等一下可能就好），不是檔案本身壞掉。"""

    def __init__(self, text: str, soon: bool = False):
        super().__init__(text)
        self.soon = soon


# ── 2 zhdate（正本 packs/_shared/zhdate.py；scripts/sync_shared.py 複製）────────────

# >>> zhdate（正本 packs/_shared/zhdate.py；不要直接改這段，改正本再跑 scripts/sync_shared.py）
import re as _re
from dataclasses import dataclass as _dataclass
from datetime import date as _date, timedelta as _timedelta

WEEK_NAMES = "一二三四五六日"
_CN = {"零": 0, "〇": 0, "一": 1, "二": 2, "兩": 2, "两": 2, "三": 3, "四": 4, "五": 5,
       "六": 6, "七": 7, "八": 8, "九": 9}
_NUM = r"(?:\d{1,2}|[零〇一二兩两三四五六七八九十]{1,3})"
_WD = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6,
       "1": 0, "2": 1, "3": 2, "4": 3, "5": 4, "6": 5, "7": 6}
_PERIOD = r"(早上|上午|中午|下午|晚上|傍晚|凌晨|半夜|早|晚)?"
_DATE_PATTERNS = (
    ("ymd", _re.compile(r"(?<!\d)(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")),
    ("md", _re.compile(r"(?<![\d/])(\d{1,2})/(\d{1,2})(?![\d/])")),
    ("md_cn", _re.compile(r"(" + _NUM + r")月(" + _NUM + r")[日號号]?")),
    ("rel", _re.compile(r"(大後天|大后天|後天|后天|明天|明日|明晚|明早|今天|今日|今晚|今早)")),
    ("week", _re.compile(r"(下下|下|這|这|本)?(?:個|个)?(?:週|周|星期|禮拜|礼拜)([一二三四五六日天1-7])")),
    ("after", _re.compile(r"(" + _NUM + r")\s*(天|週|周|個禮拜|个礼拜)[後后]")),
    ("day", _re.compile(r"(?<![\d月/])(\d{1,2})[號号]")),
)
_TIME_HM = _re.compile(_PERIOD + r"\s*(\d{1,2}):(\d{2})(?!\d)")
_TIME_CN = _re.compile(_PERIOD + r"\s*(" + _NUM + r")\s*[點点](?![點点])\s*(半|(" + _NUM + r")\s*分?)?")
_TIME_AMPM = _re.compile(r"(?<![\dA-Za-z:])(\d{1,2})(?::(\d{2}))?\s*([ap])\.?m\.?(?![a-z])", _re.IGNORECASE)
_NOON = _re.compile(r"中午")
_RANGE_SEP = _re.compile(r"^\s*(?:-|~|～|－|–|到|至)\s*")
_EVENING_WORDS = ("今晚", "明晚")


def cn_int(s: str) -> int:
    """'14'→14、'三'→3、'十二'→12、'二十三'→23。看不懂丟 ValueError。"""
    s = s.strip()
    if s.isdigit():
        return int(s)
    if s == "十":
        return 10
    if "十" in s:
        a, _, b = s.partition("十")
        if (a and a not in _CN) or (b and b not in _CN):
            raise ValueError(s)
        return (_CN[a] if a else 1) * 10 + (_CN[b] if b else 0)
    if len(s) == 1 and s in _CN:
        return _CN[s]
    raise ValueError(s)


@_dataclass
class When:
    """parse_when 的結果。day：日期（沒看到＝None）；start／end：'HH:MM'（沒看到＝None）；
    rest：拿掉日期、時間之後剩下的字；error：看到了但不是真的日期／時間。"""
    day: object = None
    start: object = None
    end: object = None
    rest: str = ""
    error: str = ""

    @property
    def all_day(self) -> bool:
        return self.start is None


def _safe_date(y: int, m: int, d: int):
    try:
        return _date(y, m, d)
    except ValueError:
        return None


def _roll_year(today, m: int, d: int):
    """月／日沒寫年：今年的那一天已經過了就算明年的。"""
    found = _safe_date(today.year, m, d)
    if found is None:
        return None
    if found < today:
        found = _safe_date(today.year + 1, m, d)
    return found


def _date_from(kind: str, m, today):
    """一個日期 match → date；不是真的日期回 None。"""
    g = m.groups()
    if kind == "ymd":
        return _safe_date(int(g[0]), int(g[1]), int(g[2]))
    if kind in ("md", "md_cn"):
        try:
            return _roll_year(today, cn_int(g[0]), cn_int(g[1]))
        except ValueError:
            return None
    if kind == "rel":
        word = g[0]
        offset = 3 if word.startswith("大") else 2 if word[0] in "後后" else 1 if word[0] == "明" else 0
        return today + _timedelta(days=offset)
    if kind == "week":
        prefix, wd = g[0] or "", _WD[g[1]]
        monday = today - _timedelta(days=today.weekday())
        if prefix == "下下":
            return monday + _timedelta(days=14 + wd)
        if prefix == "下":
            return monday + _timedelta(days=7 + wd)
        if prefix:                                   # 這週、本週
            return monday + _timedelta(days=wd)
        return today + _timedelta(days=(wd - today.weekday()) % 7)   # 沒寫：最近的那一天（今天也算）
    if kind == "after":
        try:
            n = cn_int(g[0])
        except ValueError:
            return None
        return today + _timedelta(days=n if g[1] == "天" else 7 * n)
    if kind == "day":
        d = int(g[0])
        found = _safe_date(today.year, today.month, d)
        if found is not None and found >= today:
            return found
        y, mo = (today.year + 1, 1) if today.month == 12 else (today.year, today.month + 1)
        return _safe_date(y, mo, d)
    return None


def _standalone(text: str, m) -> bool:
    """前後是空白或句子頭尾（『今天的事 今天』裡後面那個才是日期）。"""
    return (m.start() == 0 or text[m.start() - 1].isspace()) and (m.end() == len(text) or text[m.end()].isspace())


def _first_date(text: str, today):
    """日期寫法 → (kind, match)：前後有空白的優先，其次最前面的；同一個位置取最長的。"""
    best = None
    for kind, pattern in _DATE_PATTERNS:
        for m in pattern.finditer(text):
            key = (0 if _standalone(text, m) else 1, m.start(), -(m.end() - m.start()))
            if best is None or key < best[0]:
                best = (key, kind, m)
    return (best[1], best[2]) if best else (None, None)


def _apply_period(period: str, hour: int, evening: bool) -> int:
    if period in ("下午", "晚上", "傍晚", "晚") or (evening and not period):
        return hour + 12 if hour < 12 else hour
    if period == "中午":
        return hour + 12 if hour < 3 else hour
    if period in ("凌晨", "半夜") and hour == 12:
        return 0
    return hour


def _match_time(text: str, evening: bool, pos_only: bool = False):
    """第一個時間寫法 → (start, end, (開始, 結束) 位置) 或 None。pos_only：只認從開頭開始的（區間的後半）。"""
    found = []
    for pattern, kind in ((_TIME_HM, "hm"), (_TIME_CN, "cn"), (_TIME_AMPM, "ampm")):
        m = pattern.match(text) if pos_only else pattern.search(text)
        if m:
            found.append((m.start(), kind, m))
    if not found:
        return None
    found.sort(key=lambda t: (t[0], -(t[2].end() - t[2].start())))     # 同一個位置取最長的（2:30pm 不是 2:30）
    _pos, kind, m = found[0]
    try:
        if kind == "hm":
            period, hour, minute = m.group(1) or "", int(m.group(2)), int(m.group(3))
            hour = _apply_period(period, hour, evening)
        elif kind == "cn":
            period, hour = m.group(1) or "", cn_int(m.group(2))
            half, mins = m.group(3), m.group(4)
            minute = 30 if half == "半" else (cn_int(mins) if mins else 0)
            hour = _apply_period(period, hour, evening)
        else:
            hour, minute = int(m.group(1)), int(m.group(2) or 0)
            if hour > 12:
                return "bad", None, (m.start(), m.end())
            hour = (hour % 12) + (12 if m.group(3).lower() == "p" else 0)
    except ValueError:
        return "bad", None, (m.start(), m.end())
    if not (0 <= hour < 24 and 0 <= minute < 60):
        return "bad", None, (m.start(), m.end())
    return f"{hour:02d}:{minute:02d}", m.group(1) if kind != "ampm" else "", (m.start(), m.end())


def _cut(text: str, start: int, end: int) -> str:
    return text[:start] + " " + text[end:]


def _tidy(text: str) -> str:
    text = _re.sub(r"\s+", " ", text).strip(" ，,、：:")
    if text.startswith("的"):                     # 「明天的會議」拿掉明天 → 「的會議」
        text = text[1:]
    return text.strip(" ，,、：:")


def parse_when(text: str, today) -> When:
    """在一句話裡找一個日期、一個時間（或時間區間），拿掉之後剩下的當標題。

    日期：2026-11-12、2026/11/12、11/12、11月12日、今天、明天、後天、大後天、今晚、明早、
         週五／星期五／禮拜五（最近的那一天，今天也算）、這週五、下週一、下下週三、3天後、2週後、15號。
    時間：14:00、14:00-15:30、下午2點、下午兩點半、晚上8點15分、9am、2:30pm、中午（12:00）。
    沒寫年的日期已經過了就算明年；『15號』過了就算下個月。"""
    w = When(rest=text or "")
    rest = w.rest
    kind, m = _first_date(rest, today)
    evening = False
    if m is not None:
        day = _date_from(kind, m, today)
        if day is None:
            w.error = f"「{m.group(0)}」不是真的日期"
            return w
        w.day = day
        evening = m.group(0) in _EVENING_WORDS
        rest = _cut(rest, m.start(), m.end())
    hit = _match_time(rest, evening)
    if hit is not None:
        start, period, (a, b) = hit
        if start == "bad":
            w.error = f"「{rest[a:b].strip()}」不是真的時間"
            return w
        w.start = start
        tail = rest[b:]
        sep = _RANGE_SEP.match(tail)
        if sep:
            second = _match_time(tail[sep.end():], evening or period in ("下午", "晚上", "傍晚", "晚"), pos_only=True)
            if second is not None and second[0] != "bad":
                end = second[0]
                if end <= start and int(end[:2]) < 12:            # 「下午2點到4點」：後半沒寫下午
                    end = f"{int(end[:2]) + 12:02d}{end[2:]}"
                if end > start:
                    w.end = end
                    b = b + sep.end() + second[2][1]
        rest = _cut(rest, a, b)
    elif _NOON.search(rest):
        noon = _NOON.search(rest)
        w.start = "12:00"
        rest = _cut(rest, noon.start(), noon.end())
    w.rest = _tidy(rest)
    return w


def check_ymd(value: str):
    """Field(check=…)：YYYY-MM-DD。回錯誤訊息或 None。"""
    m = _re.match(r"^(\d{4})-(\d{2})-(\d{2})$", value or "")
    if not m or _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3))) is None:
        return "要是 YYYY-MM-DD（例如 2026-11-12）"
    return None


def day_label(day, today) -> str:
    """'今天 11/09（一）'、'明天 11/10（二）'、'11/14（六）'；不同年加年份。"""
    names = {0: "今天", 1: "明天", 2: "後天", -1: "昨天"}
    diff = (day - today).days
    base = f"{day.month:02d}/{day.day:02d}（{WEEK_NAMES[day.weekday()]}）"
    if day.year != today.year:
        base = f"{day.year}/" + base
    return f"{names[diff]} {base}" if diff in names else base
# <<< zhdate

# ── 3 政府日曆的純邏輯（不碰網路、不碰 store、不碰時鐘）─────────────────────────


def clean_remote(text, limit: int) -> str:
    """外面抓回來、會存起來或顯示的字：只留看得見的字、空白併成一個、限制長度。"""
    return "".join(ch if ch.isprintable() else " " for ch in " ".join(str(text or "")[:limit * 4].split()))[:limit].strip()


def roc_year(desc: str):
    """'116年中華民國政府…' → 2027；不是這個形狀、或年份離譜，回 None。"""
    m = ROC_RE.match(str(desc or ""))
    year = int(m.group(1)) + 1911 if m else 0
    return year if 2000 <= year <= YEAR_MAX else None


def upload_folder(url: str) -> int:
    """下載網址裡的上傳資料夾 files/<YYYYMM>/ → 數字（沒有＝0）。"""
    m = FOLDER_RE.search(str(url or ""))
    return int(m.group(1)) if m else 0


def pick_resources(catalog) -> tuple:
    """目錄（data.gov.tw 回的 JSON）→ (modifiedDate 原字串, {西元年: [候選…，新的在前]})。
    候選：{"url", "desc", "enc"}。跳過不是 CSV 的、名字有 Google 的、開頭不是「民國年＋年」的。形狀不對丟 GovError。"""
    if not isinstance(catalog, dict) or catalog.get("success") is not True:
        raise GovError("政府資料開放平臺回的目錄形狀不對")
    result = catalog.get("result")
    dist = result.get("distribution") if isinstance(result, dict) else None
    if not isinstance(dist, list):
        raise GovError("政府資料開放平臺回的目錄沒有檔案清單")
    found = {}
    for pos, item in enumerate(dist):
        if not isinstance(item, dict):
            continue
        if str(item.get("resourceFormat") or "").strip().lower() != "csv":
            continue
        desc = str(item.get("resourceDescription") or "").strip()
        if "google" in desc.lower():
            continue
        year = roc_year(desc)
        url = str(item.get("resourceDownloadUrl") or "").strip()
        if year is None or not url:
            continue
        found.setdefault(year, []).append((upload_folder(url), pos, {"url": url, "desc": clean_remote(desc, 80),
                                                                     "enc": str(item.get("resourceCharacterEncoding") or "")}))
    out = {year: [c for _f, _p, c in sorted(rows, key=lambda r: (r[0], r[1]), reverse=True)]
           for year, rows in found.items()}
    if not out:
        raise GovError("政府資料開放平臺的目錄裡找不到任何一年的日曆")
    return clean_remote(result.get("modifiedDate"), 40), out


def _header_ok(text: str) -> bool:
    for line in re.split(r"\r\n|\r|\n", text):
        if line.strip():
            return "西元日期" in line and "是否放假" in line
    return False


def decode_csv(raw: bytes, enc: str):
    """照目錄寫的編碼解（UTF-8 會去掉 BOM；BIG5 用 cp950）；解不開或表頭不對就換另一種。都不行回 None。"""
    big5 = str(enc or "").replace("-", "").lower() in ("big5", "cp950", "big5hkscs")
    for codec in (("cp950", "utf-8-sig") if big5 else ("utf-8-sig", "cp950")):
        try:
            text = raw.decode(codec)
        except UnicodeDecodeError:
            continue
        if _header_ok(text):
            return text
    return None


def split_csv_line(line: str) -> list:
    """一列 → 欄位。逗號分隔；雙引號包起來的欄位裡的逗號不拆，兩個雙引號＝一個雙引號。"""
    out, cur, quoted, i = [], [], False, 0
    while i < len(line):
        ch = line[i]
        if quoted:
            if ch == '"':
                if i + 1 < len(line) and line[i + 1] == '"':
                    cur.append('"')
                    i += 1
                else:
                    quoted = False
            else:
                cur.append(ch)
        elif ch == '"':
            quoted = True
        elif ch == ",":
            out.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
        i += 1
    out.append("".join(cur))
    return [c.strip() for c in out]


def days_in_year(year: int) -> int:
    return (date(year + 1, 1, 1) - date(year, 1, 1)).days


def parse_csv(text: str, year: int) -> dict:
    """一年的 CSV → {"flags": 一年一串（第 i 個字是第 i 天：0 上班、2 放假、? 看不懂）, "notes": {MMDD: 備註}}。
    欄位照表頭的名字找；每一天剛好一列、沒有重複、沒有別年的日期，不然丟 GovError。"""
    lines = [ln for ln in re.split(r"\r\n|\r|\n", text or "") if ln.strip()]
    if not lines:
        raise GovError("官方日曆的檔案是空的")
    head = split_csv_line(lines[0].lstrip("﻿"))
    try:
        col_day, col_flag = head.index("西元日期"), head.index("是否放假")
    except ValueError:
        raise GovError("官方日曆的表頭看不懂")
    col_note = head.index("備註") if "備註" in head else None
    first = date(year, 1, 1)
    flags = ["" for _ in range(days_in_year(year))]
    notes = {}
    for line in lines[1:]:
        cells = split_csv_line(line)
        raw_day = cells[col_day] if col_day < len(cells) else ""
        if not re.fullmatch(r"[0-9]{8}", raw_day):
            raise GovError(f"官方日曆有一列的日期看不懂（{clean_remote(raw_day, 12)}）")
        try:
            day = date(int(raw_day[:4]), int(raw_day[4:6]), int(raw_day[6:]))
        except ValueError:
            raise GovError(f"官方日曆有不存在的日期（{raw_day}）")
        if day.year != year:
            raise GovError(f"{year} 年的官方日曆裡混進了別年的日期（{raw_day}）")
        idx = (day - first).days
        if flags[idx]:
            raise GovError(f"官方日曆的 {raw_day} 出現兩次")
        flag = cells[col_flag] if col_flag < len(cells) else ""
        flags[idx] = flag if flag in ("0", "2") else "?"
        note = cells[col_note] if col_note is not None and col_note < len(cells) else ""
        note = clean_remote(note, 40)
        if note:
            notes[raw_day[4:]] = note
    missing = sum(1 for f in flags if not f)
    if missing:
        raise GovError(f"{year} 年的官方日曆少了 {missing} 天")
    if flags.count("?") > BAD_FLAGS_MAX or not OFF_MIN <= flags.count("2") <= OFF_MAX:
        raise GovError(f"{year} 年的官方日曆不像真的（放假 {flags.count('2')} 天、看不懂 {flags.count('?')} 天）")
    return {"flags": "".join(flags), "notes": notes}


def gov_kind(flag: str, note: str, day: date) -> str:
    """一天分成：work 一般上班日、weekend 一般週末、holiday 節日、bujia 補假、adjust 調整放假、makeup 週末補行上班、unknown 看不懂。"""
    weekend = day.weekday() >= 5
    if flag == "0":
        return "makeup" if weekend else "work"
    if flag == "2":
        if weekend:
            return "weekend"
        if "補假" in (note or ""):
            return "bujia"
        if "調整放假" in (note or ""):
            return "adjust"
        return "holiday"
    return "unknown"


def year_day(entry: dict, day: date) -> tuple:
    """快取裡的一年 → 那一天的 (flag, note)。"""
    idx = (day - date(day.year, 1, 1)).days
    flags = str(entry.get("flags") or "")
    flag = flags[idx] if 0 <= idx < len(flags) else "?"
    return flag, str((entry.get("notes") or {}).get(f"{day.month:02d}{day.day:02d}") or "")


def flag_changes(old: dict, new: dict, year: int) -> list:
    """重抓前後不一樣的日子（YYYY-MM-DD）：上班／放假變了，或種類變了（節日 ↔ 補假 ↔ 調整放假，會改變私人公司的答案）。"""
    out = []
    for i in range(days_in_year(year)):
        day = date(year, 1, 1) + timedelta(days=i)
        if gov_kind(*year_day(old, day), day) != gov_kind(*year_day(new, day), day):
            out.append(day.isoformat())
    return out


def usable_candidates(cands: list, old) -> list:
    """這一次可以試的候選（新的在前）。有快取時絕對不退回比快取還舊的檔：
    快取那一份還在清單上＝只收它與比它新的；不在了＝只收清單最前面那一份，而且上傳資料夾不能比快取的舊。"""
    if old is None:
        return cands[:MAX_CANDS]
    for i, cand in enumerate(cands):
        if cand["url"] == old.get("url"):
            return cands[:i + 1][:MAX_CANDS]
    top, had = upload_folder(cands[0]["url"]), upload_folder(old.get("url"))
    return [] if top and top < had else cands[:1]


def empty_gov() -> dict:
    return {"v": 1, "checked_at": 0, "catalog_modified": "", "published": [], "years": {}, "changed": None,
            "error": None, "failed": {}}


def clean_gov(raw) -> dict:
    """快取的形狀不對（或版本不是 1）＝當成沒有快取。"""
    if not isinstance(raw, dict) or raw.get("v") != 1 or not isinstance(raw.get("years"), dict):
        return empty_gov()
    out = empty_gov()
    out["checked_at"] = raw.get("checked_at") if isinstance(raw.get("checked_at"), int) else 0
    out["catalog_modified"] = clean_remote(raw.get("catalog_modified"), 40)
    published = raw.get("published") if isinstance(raw.get("published"), list) else []
    out["published"] = sorted(y for y in published if isinstance(y, int) and YEAR_MIN <= y <= YEAR_MAX)
    for y, entry in raw["years"].items():
        if not re.fullmatch(r"[0-9]{4}", str(y)) or not YEAR_MIN <= int(y) <= YEAR_MAX or not isinstance(entry, dict):
            continue
        flags, notes = entry.get("flags"), entry.get("notes")
        if not isinstance(flags, str) or len(flags) != days_in_year(int(y)) or not isinstance(notes, dict) \
                or not isinstance(entry.get("fetched_at"), int):
            continue
        out["years"][str(y)] = {"flags": flags, "notes": {str(k): clean_remote(v, 40) for k, v in notes.items()},
                                "desc": clean_remote(entry.get("desc"), 80), "url": str(entry.get("url") or ""),
                                "fetched_at": entry["fetched_at"], "older": entry.get("older") is True,
                                "catalog_modified": clean_remote(entry.get("catalog_modified"), 40)}
    changed, error, failed = raw.get("changed"), raw.get("error"), raw.get("failed")
    if isinstance(changed, dict) and isinstance(changed.get("days"), list):
        out["changed"] = {"at": changed.get("at"), "days": [x for x in changed["days"] if isinstance(x, str)]}
    if isinstance(error, dict):
        out["error"] = {"at": error.get("at"), "what": str(error.get("what") or ""), "text": str(error.get("text") or "")}
    if isinstance(failed, dict):
        out["failed"] = {str(y): at for y, at in failed.items() if isinstance(at, int)}
    return out


# ── 4 班表的純邏輯（不碰網路、不碰 store、不碰時鐘）───────────────────────────


def fold(text) -> str:
    """比名字、代號用：全形英數字轉半形、去頭尾空白、不分大小寫。"""
    out = []
    for ch in str(text or ""):
        o = ord(ch)
        if 0xFF01 <= o <= 0xFF5E:
            ch = chr(o - 0xFEE0)
        elif o == 0x3000:
            ch = " "
        out.append(ch)
    return "".join(out).strip().casefold()


def hm(minutes: int) -> str:
    minutes %= 1440
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def month_key(year: int, month: int) -> str:
    return f"{year:04d}-{month:02d}"


def month_index(year: int, month: int) -> int:
    return year * 12 + month - 1


def days_in_month(year: int, month: int) -> int:
    nxt = date(year + (month == 12), month % 12 + 1, 1)
    return (nxt - date(year, month, 1)).days


def parse_month(text: str):
    """'2026-12'、'2026/12'、'2026年12月' → (2026, 12)；不是這個形狀回 None。"""
    m = MONTH_RE.match(str(text or ""))
    if not m or not 1 <= int(m.group(2)) <= 12 or not YEAR_MIN <= int(m.group(1)) <= YEAR_MAX:
        return None
    return int(m.group(1)), int(m.group(2))


def check_code(code: str) -> str:
    """代號的規則；回錯誤訊息或空字串。"""
    if not code or len(code) > CODE_MAX:
        return f"代號「{code[:10]}」要 1～{CODE_MAX} 個字"
    if any(ch.isspace() or ch in BAD_CODE_CHARS for ch in code):
        return f"代號「{code}」不能有空白或 {BAD_CODE_CHARS}"
    if not code.isprintable():
        return "代號裡有看不見的字（零寬字元之類），拿掉再試"
    if code in ("?", "？"):
        return "「?」是「看不清楚」的記號，不能當代號"
    return ""


def parse_time(text: str):
    """'07:00-15:00'、'22:00-06:00'（到隔天）、'08:00-08:00'（24 小時）、'前晚23:00-07:00'（前一晚開始）
    → (start, minutes, eve)；看不懂回 None。"""
    m = TIME_RE.match(str(text or "").strip())
    if not m:
        return None
    h1, m1, h2, m2 = (int(m.group(i)) for i in (2, 3, 4, 5))
    if not (0 <= h1 < 24 and 0 <= m1 < 60 and 0 <= h2 <= 24 and 0 <= m2 < 60) or (h2 == 24 and m2):
        return None
    start, end = h1 * 60 + m1, h2 * 60 + m2
    minutes = (end - start) % 1440 or 1440
    return hm(start), minutes, bool(m.group(1))


def shift_from(spec: str) -> dict:
    """'休'、'上班'、'07:00-15:00 早班'、'前晚23:00-07:00 大夜' → 班別；看不懂丟 Oops。"""
    spec = str(spec or "").replace("\u3000", " ").strip()
    first, _, rest = spec.partition(" ")
    name = rest.strip()
    if fold(first) in BUILTIN_OFF or first in ("休息",):
        sh = {"name": name, "work": False, "start": None, "minutes": None, "eve": False}
    elif fold(first) in ("上班", "班", "on"):
        sh = {"name": name, "work": True, "start": None, "minutes": None, "eve": False}
    else:
        m = re.match(r"^((?:前晚|前一晚)?\s*\d{1,2}:\d{2}\s*[-~～－到至]\s*\d{1,2}:\d{2})\s*(.*)$", spec)
        parsed = parse_time(m.group(1)) if m else None
        if parsed is None:
            raise Oops(f"看不懂「{spec[:30]}」：寫 休、上班，或時間（07:00-15:00、22:00-06:00、前晚23:00-07:00），後面可以加名稱")
        name = m.group(2).strip()
        sh = {"name": name, "work": True, "start": parsed[0], "minutes": parsed[1], "eve": parsed[2]}
    if len(sh["name"]) > SHIFT_NAME_MAX:
        raise Oops(f"班別名稱最多 {SHIFT_NAME_MAX} 個字")
    said = fold(sh["name"])
    if not said.isprintable():
        raise Oops("班別名稱裡有看不見的字，拿掉再試")
    if sh["work"] and (said in BUILTIN_OFF or said.endswith(("休", "休假", "休息", "放假", "不用上班"))):
        raise Oops(f"「{spec[:30]}」前後矛盾：寫的是上班，名稱卻是「{sh['name']}」")
    if not sh["work"] and (said in BUILTIN_ON or said in ("on", "班") or said.rstrip("班") in BUILTIN_ON):
        raise Oops(f"「{spec[:30]}」前後矛盾：寫的是休，名稱卻是「{sh['name']}」")
    return sh


def parse_legend(text: str) -> dict:
    """班表上的圖例 'A=07:00-15:00 早班; N=22:00-06:00 大夜; 例=休' → {代號: 班別}；寫錯丟 Oops。"""
    out = {}
    for part in LEGEND_SPLIT.split(str(text or "")):
        part = part.strip()
        if not part:
            continue
        m = LEGEND_ITEM.match(part)
        if not m:
            raise Oops(f"圖例看不懂「{part[:30]}」（寫法：A=07:00-15:00 早班; 例=休）")
        code = m.group(1).strip()
        bad = check_code(code)
        if bad:
            raise Oops("圖例：" + bad)
        if find_key(out, code) is not None:
            raise Oops(f"圖例的「{code}」寫了兩次（大小寫、全形半形當成同一個代號）")
        out[code] = shift_from(m.group(2))
    if len(out) > MAX_SHIFTS:
        raise Oops(f"圖例最多 {MAX_SHIFTS} 個代號")
    return out


def _day_ref(text: str, year: int, month: int, n: int) -> int:
    m = DAY_REF.match(text)
    if not m:
        raise Oops(f"看不懂日期「{text}」")
    if m.group(1) is not None and int(m.group(1)) != month:
        raise Oops(f"「{text}」的月份跟 {month_key(year, month)} 不一樣")
    d = int(m.group(2))
    if not 1 <= d <= n:
        raise Oops(f"{month} 月沒有 {d} 號（這個月有 {n} 天）")
    return d


def _cell(token: str) -> str:
    if token in ("?", "？"):
        return "?"
    bad = check_code(token)
    if bad:
        raise Oops(bad)
    return token


def parse_days(text: str, year: int, month: int) -> list:
    """班表的文字 → 那個月每一天一格（代號、'?' 看不清楚、'' 沒給）。兩種寫法不能混用：
    照順序（'早 早 休 …'，個數一定等於天數）；寫日期（'1:早 2:早 3-4:休 12/5:夜'，沒寫到的日子＝空）。"""
    n = days_in_month(year, month)
    text = re.sub(r"\s*([:：=])\s*", r"\1", str(text or "").strip())
    tokens = [t for t in SPLIT_CELLS.split(text) if t]
    if not tokens:
        raise Oops("沒有給任何一天")
    dated = [bool(re.search(r"[:：=]", t)) for t in tokens]
    if any(dated) and not all(dated):
        raise Oops("「照順序」與「寫日期」兩種寫法不能混用：要嘛每一天照順序一格，要嘛每一格都寫「日:代號」")
    if not dated[0]:
        if len(tokens) != n:
            more = "只給了" if len(tokens) < n else "給了"
            raise Oops(f"{month} 月有 {n} 天，{more} {len(tokens)} 格")
        return [_cell(t) for t in tokens]
    cells, seen = ["" for _ in range(n)], set()
    for token in tokens:
        m = PAIR_RE.match(token)
        if not m:
            raise Oops(f"看不懂「{token[:20]}」（寫法：1:早、3-4:休、12/5:夜）")
        a = _day_ref(m.group(1), year, month, n)
        b = _day_ref(m.group(2), year, month, n) if m.group(2) else a
        if b < a:
            raise Oops(f"「{token[:20]}」的日期是倒過來的")
        code = _cell(m.group(3))
        for d in range(a, b + 1):
            if d in seen:
                raise Oops(f"{d} 號寫了兩次")
            seen.add(d)
            cells[d - 1] = code
    return cells


def parse_unsure(text: str, n: int) -> list:
    out = []
    for token in SPLIT_CELLS.split(str(text or "").strip()):
        if not token:
            continue
        if not re.fullmatch(r"[0-9]{1,2}", token) or not 1 <= int(token) <= n:
            raise Oops(f"看不清楚的日子要寫 1～{n} 的數字（「{token[:10]}」不是）")
        out.append(int(token))
    return sorted(set(out))


def builtin_shift(code: str):
    if fold(code) in BUILTIN_OFF:
        return {"name": "", "work": False, "start": None, "minutes": None, "eve": False}
    if code in BUILTIN_ON:
        return {"name": "", "work": True, "start": None, "minutes": None, "eve": False}
    return None


def find_key(shifts: dict, code: str):
    """班別表裡跟這個代號算同一個的鍵（一模一樣的優先，再不分大小寫、全形半形）；沒有＝None。"""
    if code in shifts:
        return code
    return next((key for key in shifts if fold(key) == fold(code)), None)


def resolve_code(shifts: dict, code: str):
    """代號 → 班別：先查這個人的，再查內建的；都沒有＝None（不認得）。"""
    key = find_key(shifts, code)
    return shifts[key] if key is not None else builtin_shift(code)


def merge_legend(shifts: dict, legend: dict) -> tuple:
    """圖例併進班別表（已經定義過的不蓋掉）→ (要加的, 跟已經定義的不一樣的 [(圖例的代號, 已經有的鍵)], 放不下的代號)。"""
    add, clash, skipped = {}, [], []
    for code, sh in legend.items():
        key = find_key(shifts, code)
        if key is not None:
            if meaning(code, shifts[key]) != meaning(code, sh):
                clash.append((code, key))
        elif len(shifts) + len(add) >= MAX_SHIFTS:
            skipped.append(code)
        else:
            add[code] = sh
    return add, clash, skipped


def used_in(person: dict, code: str, but_month: str = "") -> list:
    """這個代號還用在這個人的哪裡（改它的意思，那裡的答案也跟著變）。"""
    f, out = fold(code), []
    if any(fold(c) == f for c in person.get("weekly") or []):
        out.append("固定每週")
    if any(fold(c) == f for c in (person.get("pattern") or {}).get("cycle") or []):
        out.append("輪班循環")
    out += [f"{ym} 月班表" for ym, r in sorted(person["rosters"].items())
            if ym != but_month and any(fold(c) == f for c in r.get("cells") or [])]
    if any(fold(o.get("code")) == f for o in person["overrides"].values()):
        out.append("單日調整")
    return out


def unknown_codes(shifts: dict, cells) -> list:
    out = []
    for c in cells:
        if c and c != "?" and resolve_code(shifts, c) is None and c not in out:
            out.append(c)
    return out


def shift_text(code: str, sh: dict) -> str:
    """'大夜 22:00–隔天 06:00'、'早 前一晚 23:00 上班，到當天 07:00'、'早'。"""
    name = sh.get("name") or code
    start = sh.get("start")
    minutes = sh.get("minutes")
    if not start or not minutes:
        return name
    s = int(start[:2]) * 60 + int(start[3:])
    end = s + int(minutes)
    if sh.get("eve"):
        return f"{name} 前一晚 {start} 上班，到{'當天' if end >= 1440 else '前一晚'} {hm(end)}"
    return f"{name} {start}–{'隔天 ' if end >= 1440 else ''}{hm(end)}"


def meaning(code: str, sh) -> str:
    """一個代號的意思，一定寫出是上班還是休（不能只寫名稱：名稱是人或 AI 取的）。"""
    if sh is None:
        return "不認得（不確定）"
    if not sh.get("work"):
        return "休" + (f"（{sh['name']}）" if sh.get("name") else "")
    text = shift_text(code, sh)
    return "上班" if text == "上班" else text + "（上班）"


def has_times(person: dict) -> bool:
    return any(sh.get("start") and sh.get("minutes") for sh in person.get("shifts", {}).values())


def pattern_code(pattern: dict, day: date):
    cycle = pattern.get("cycle") or []
    try:
        anchor = date.fromisoformat(pattern.get("anchor") or "")
    except ValueError:
        return None
    if not cycle:
        return None
    return cycle[(day - anchor).days % len(cycle)]


def answer(state: str, **kw) -> dict:
    out = {"state": state, "label": "", "why": "", "layer": "", "gov": False, "notes": [], "code": None,
           "shift": None, "kind": None}
    out.update(kw)
    return out


def from_code(person: dict, code: str, layer: str, unknown_hint: str) -> dict:
    sh = resolve_code(person.get("shifts", {}), code)
    if sh is None:
        return answer("unsure", code=code, layer=layer,
                      why=f"班表寫「{code}」，還不知道這個代號是上班還是休。{unknown_hint}")
    if sh.get("work"):
        return answer("work", code=code, shift=sh, layer=layer, label=shift_text(code, sh))
    return answer("off", code=code, shift=sh, layer=layer, label=sh.get("name") or code)


def gov_answer(person: dict, day: date, gov) -> dict:
    """基本規則是 gov 或 private 的一天。gov(day, need) → {"ok": True, "flag", "note"} 或 {"ok": False, "why"}。"""
    base = person.get("base")
    layer = BASES[base]
    weekend = day.weekday() >= 5
    if base == "private" and weekend:
        g = gov(day, True)                       # 只為了「公務機關這天補行上班」那一句；查不到照樣是週末
        notes = []
        if g.get("ok") and gov_kind(g["flag"], g["note"], day) == "makeup":
            notes.append("公務機關這天補行上班。")
        return answer("off", label="週末", layer=layer, notes=notes, gov=bool(g.get("ok")))
    if base == "private" and day.month == 5 and day.day == 1:
        return answer("off", label="勞動節", layer=layer)
    g = gov(day, True)
    if not g.get("ok"):
        return answer("unsure", layer=layer, why=g.get("why") or "現在查不到官方日曆。")
    kind = gov_kind(g["flag"], g["note"], day)
    note = g["note"]
    if kind == "unknown":
        return answer("unsure", layer=layer, gov=True, kind=kind, why="官方資料這一天的標記看不懂。")
    if base == "gov":
        notes = [REMIND_TEXT] if person.get("remind") and kind in REMIND_KINDS else []
        if kind in ("work", "makeup"):
            return answer("work", layer=layer, gov=True, kind=kind, label=note if kind == "makeup" else "",
                          notes=notes)
        return answer("off", layer=layer, gov=True, kind=kind, notes=notes,
                      label=note or GOV_TEXT.get(kind, "放假"))
    if kind == "work":
        return answer("work", layer=layer, gov=True, kind=kind)
    if kind == "bujia":
        return answer("unsure", layer=layer, gov=True, kind=kind,
                      why="公務機關補假；你公司的補假日以公司公告為準。")
    if kind == "adjust":
        return answer("work", layer=layer, gov=True, kind=kind, notes=["公務機關這天調整放假。"])
    return answer("off", layer=layer, gov=True, kind=kind, label=note or "國定假日")


def holiday_hint(day: date, gov) -> list:
    """照循環、每週、月班表的人：那一年的政府日曆剛好在快取裡、那天是節日，多一句（不為了這一句連網）。"""
    g = gov(day, False)
    if not g.get("ok"):
        return []
    kind = gov_kind(g["flag"], g["note"], day)
    if kind in ("holiday", "bujia") or (kind == "weekend" and g["note"]):
        return [f"這天是國定假日（{g['note'] or '放假'}）。"]
    return []


def with_hint(out: dict, day: date, gov) -> dict:
    hint = holiday_hint(day, gov)
    if hint:
        out["notes"] = out["notes"] + hint
        out["gov"] = True                       # 這一句來自政府日曆：回答要標來源
    return out


def day_of(person: dict, day: date, gov, cmd: str = "/workday") -> dict:
    """一個人某一天的答案。從上往下第一個有資料的那一層：單日調整 ＞ 月班表 ＞ 基本規則。草稿永遠不算。
    cmd：指令群組（pack.json 的 group），只用在「怎麼補」的那一句。"""
    name = person.get("name") or "我"
    hint = f"用 {cmd}_shift {name} <代號> 休｜上班｜時間 定義。"
    iso = day.isoformat()
    ov = person.get("overrides", {}).get(iso)
    if ov:
        layer = "單日調整（" + KINDS.get(ov.get("kind"), "換班") + "）"
        return from_code(person, str(ov.get("code") or ""), layer, hint)
    roster = person.get("rosters", {}).get(month_key(day.year, day.month))
    if roster:
        cells = roster.get("cells") or []
        cell = cells[day.day - 1] if day.day <= len(cells) else ""
        layer = "照月班表" + ("（從照片讀的）" if roster.get("src") == "photo" else "")
        if cell == "?":
            return answer("unsure", layer=layer, why=f"月班表這一天沒寫清楚；用 {cmd}_swap {name} {iso} <代號> 補上。")
        if cell:
            out = from_code(person, cell, layer, hint)
            return with_hint(out, day, gov)
    base = person.get("base")
    if base in ("gov", "private"):
        return gov_answer(person, day, gov)
    if base == "weekly":
        week = person.get("weekly")
        if not week:
            return answer("unsure", layer=BASES[base], why=f"還沒設固定每週；用 {cmd}_weekly {name} <週一到週日七個代號>。")
        out = from_code(person, week[day.weekday()], BASES[base], hint)
        if out["state"] == "work" and person.get("holidays") == "off":
            g = gov(day, True)
            if not g.get("ok"):
                return answer("unsure", layer=BASES[base], why=g.get("why") or "現在查不到官方日曆。")
            kind = gov_kind(g["flag"], g["note"], day)
            if kind == "unknown":
                return answer("unsure", layer=BASES[base], gov=True, kind=kind, why="官方資料這一天的標記看不懂。")
            if kind in ("holiday", "bujia", "adjust"):
                return answer("off", layer=BASES[base] + "（遇到國定假日放假）", gov=True, kind=kind,
                              label=g["note"] or GOV_TEXT.get(kind, "放假"))
            out["gov"] = True
            return with_hint(out, day, gov)      # 國定假日剛好在週末：答案照每週，但要說
        return with_hint(out, day, gov)
    if base == "pattern":
        code = pattern_code(person.get("pattern") or {}, day)
        if code is None:
            return answer("unsure", layer=BASES[base], why=f"還沒設輪班循環；用 {cmd}_pattern {name} <循環> <起點>。")
        out = from_code(person, code, BASES[base], hint)
        return with_hint(out, day, gov)
    if roster:
        return answer("unsure", layer=BASES["roster"],
                      why=f"{day.month} 月的班表沒有寫這一天；用 {cmd}_swap {name} {iso} <代號> 補上。")
    return answer("unsure", layer=BASES["roster"],
                  why=f"還沒有 {day.month} 月的班表；用 {cmd}_roster {name} {month_key(day.year, day.month)} <每一天…>。")


def neighbor_lines(person: dict, day: date, gov_cached, cmd: str = "/workday") -> list:
    """跨夜班：昨天的班還沒下班、今晚要去上明天的班（只在這個人有設了時間的班別時才看；不改變答案）。"""
    if not has_times(person):
        return []
    out = []
    prev = day_of(person, day - timedelta(days=1), gov_cached, cmd)
    sh = prev.get("shift")
    if prev["state"] == "work" and sh and sh.get("start") and sh.get("minutes") and not sh.get("eve"):
        end = int(sh["start"][:2]) * 60 + int(sh["start"][3:]) + int(sh["minutes"])
        if end > 1440:
            out.append(f"昨天的{sh.get('name') or prev['code']}到今天 {hm(end)} 才下班")
    nxt = day_of(person, day + timedelta(days=1), gov_cached, cmd)
    sh = nxt.get("shift")
    if nxt["state"] == "work" and sh and sh.get("start") and sh.get("eve"):
        out.append(f"今晚 {sh['start']} 要去上明天的{sh.get('name') or nxt['code']}")
    return out


def short(ans: dict) -> str:
    """一格的短寫法（月曆、七天、十四天）：上班＝代號或「班」、休＝代號或「休」、不確定＝「？」（不認得的代號加 ？）。"""
    if ans["state"] == "unsure":
        return f"{ans['code']}？" if ans.get("code") else "？"
    if ans.get("code"):
        return ans["code"]
    return "班" if ans["state"] == "work" else "休"


def one_line(text: str) -> str:
    return " ".join(text.splitlines())


def verdict(ans: dict) -> str:
    if ans["state"] == "work":
        return "要上班" + (f"（{ans['label']}）" if ans["label"] else "")
    if ans["state"] == "off":
        return "不用上班" + (f"（{ans['label']}）" if ans["label"] else "")
    return "不確定"


# ── 4b 主檔（純函式：形狀、清理、找人）──────────────────────────────────────


def new_person(pid: str, name: str, base: str) -> dict:
    return {"id": pid, "name": name, "aliases": [], "base": base, "remind": True, "holidays": "ignore",
            "shifts": {}, "weekly": None, "pattern": None, "rosters": {}, "overrides": {}}


def empty() -> dict:
    return {"v": 1, "settings": {"typhoon_hint": True}, "seq": 0, "draft_seq": 0,
            "people": [new_person(ME, "我", "gov")], "drafts": []}


def clean(raw) -> dict:
    """讀進來的主檔 → 完整的形狀（缺的補上、壞的丟掉；「我」永遠在）。回新的 dict。"""
    d = empty()
    if not isinstance(raw, dict):
        return d
    if isinstance(raw.get("settings"), dict):
        d["settings"]["typhoon_hint"] = raw["settings"].get("typhoon_hint") is not False
    for key in ("seq", "draft_seq"):
        if isinstance(raw.get(key), int):
            d[key] = raw[key]
    people = []
    for p in raw.get("people") or []:
        if not isinstance(p, dict) or not isinstance(p.get("id"), str) or not isinstance(p.get("name"), str):
            continue
        q = new_person(p["id"], p["name"], p.get("base") if p.get("base") in BASES else "roster")   # 不認得的規則：先回不確定
        q["aliases"] = [a for a in p.get("aliases") or [] if isinstance(a, str)][:MAX_ALIASES]
        q["remind"] = p.get("remind") is not False
        q["holidays"] = "off" if p.get("holidays") == "off" else "ignore"
        for key in ("shifts", "rosters", "overrides"):
            if isinstance(p.get(key), dict):
                q[key] = p[key]
        if isinstance(p.get("weekly"), list) and len(p["weekly"]) == 7:
            q["weekly"] = p["weekly"]
        if isinstance(p.get("pattern"), dict):
            q["pattern"] = p["pattern"]
        people.append(q)
    if not any(p["id"] == ME for p in people):
        people.insert(0, new_person(ME, "我", "gov"))
    for p in people:
        if p["id"] == ME:
            p["name"] = "我"
    d["people"] = people
    d["drafts"] = [x for x in raw.get("drafts") or [] if isinstance(x, dict) and isinstance(x.get("id"), str)]
    return d


def tidy(d: dict, today: date, now_ts: int) -> None:
    """寫入前的清理：比今天早 13 個月以上的月班表與單日調整、48 小時沒確認的草稿。"""
    cutoff = month_index(today.year, today.month) - KEEP_MONTHS
    for p in d["people"]:
        for ym in list(p["rosters"]):
            got = parse_month(ym)
            if got is None or month_index(*got) < cutoff:
                del p["rosters"][ym]
        for iso in list(p["overrides"]):
            try:
                day = date.fromisoformat(iso)
            except ValueError:
                day = date(1, 1, 1)
            if month_index(day.year, day.month) < cutoff:
                del p["overrides"][iso]
    d["drafts"] = [x for x in d["drafts"] if now_ts - int(x.get("at") or 0) < DRAFT_TTL]


def find_person(d: dict, text: str):
    t = fold(text)
    if not t:
        return None
    if t in ME_WORDS:
        return next(p for p in d["people"] if p["id"] == ME)
    for p in d["people"]:
        if fold(p["name"]) == t or any(fold(a) == t for a in p["aliases"]):
            return p
    return None


def by_id(d: dict, pid):
    return next((p for p in d["people"] if p["id"] == pid), None)


def names_line(d: dict) -> str:
    return "、".join(p["name"] for p in d["people"])


def need_person(d: dict, text: str, cmd: str = "/workday") -> dict:
    who = (text or "").strip() or "我"
    p = find_person(d, who)
    if p is None:
        raise Oops(f"找不到「{who[:20]}」。記了的人：{names_line(d)}。要加人：{cmd}_person <名字>",
                   ai=f"找不到「{who[:20]}」。請使用者說清楚是誰；要加人：{cmd}_person <名字>")
    return p


def check_name(d: dict, name: str, self_id=None, what: str = "") -> None:
    """名字、別名能不能用；不能就丟 Oops（what：前面加的字，例如「別名：」）。"""
    name = (name or "").strip()
    if not name or len(name) > NAME_MAX:
        raise Oops(f"{what}名字要 1～{NAME_MAX} 個字")
    if any(ch.isspace() or not ch.isprintable() for ch in name):
        raise Oops(what + "名字不能有空白或看不見的字")
    if fold(name) in RESERVED:
        raise Oops(f"{what}「{name}」是保留字（我、自己、me、全部、大家、all）")
    for p in d["people"]:
        if p["id"] == self_id:
            continue
        if fold(p["name"]) == fold(name) or any(fold(a) == fold(name) for a in p["aliases"]):
            raise Oops(f"{what}「{name}」已經是 {p['name']} 的名字或別名", ai=f"{what}「{name}」已經有人用了")


ROC_CN = re.compile(r"(?:民國|民国)?\s*(?<!\d)(\d{2,3})\s*年\s*(" + _NUM + r")\s*月\s*(" + _NUM + r")\s*[日號号]?")
ROC_SLASH = re.compile(r"(?:民國|民国)?\s*(?<![\d/.-])(\d{3})[/.-](\d{1,2})[/.-](\d{1,2})(?![\d/.-])")
YEAR_WORD = re.compile(r"([去今明後])年\s*的?\s*(" + _NUM + r")\s*[/月]\s*(" + _NUM + r")\s*[日號号]?")
MONTH_WORD = re.compile(r"(上|這|这|本|下)(?:個|个)?月\s*的?\s*(" + _NUM + r")\s*[日號号]")
PAST_WORD = re.compile(r"昨天|昨日|前天")


def iso_text(m, year: int, month: int, day) -> str:
    """一段日期寫法 → YYYY-MM-DD（不存在的日子照寫，交給 zhdate 說「不是真的日期」）；數字看不懂就原字不動。"""
    try:
        return f" {year:04d}-{int(month) if isinstance(month, int) else cn_int(month):02d}-{cn_int(day):02d} "
    except ValueError:
        return m.group(0)


def spell_out(text: str, today: date) -> str:
    """zhdate 不認得的寫法先換成 YYYY-MM-DD：2028 年 1 月 3 日、民國 116 年 1 月 1 日、116/1/1、明年 1 月 1 日、下個月 1 號、昨天、前天。"""
    text = YMD_CN.sub(lambda m: f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}", text)
    text = ROC_CN.sub(lambda m: iso_text(m, int(m.group(1)) + 1911, m.group(2), m.group(3)), text)
    text = ROC_SLASH.sub(lambda m: iso_text(m, int(m.group(1)) + 1911, m.group(2), m.group(3)), text)
    text = YEAR_WORD.sub(lambda m: iso_text(m, today.year + "去今明後".index(m.group(1)) - 1, m.group(2), m.group(3)), text)

    def month_word(m):
        at = month_index(today.year, today.month) + {"上": -1, "下": 1}.get(m.group(1), 0)
        return iso_text(m, at // 12, at % 12 + 1, m.group(2))

    text = MONTH_WORD.sub(month_word, text)
    return PAST_WORD.sub(lambda m: f" {(today - timedelta(days=2 if m.group(0) == '前天' else 1)).isoformat()} ", text)


def near_date(month: int, day: int, today: date, back: int):
    """沒寫年的月／日：back 天以內剛過的那一天優先，不然是今天以後最近的那一天（2 月 29 日會找到下一個閏年）。"""
    for year in range(today.year - 1, today.year + 9):
        found = _safe_date(year, month, day)
        if found is not None and (found >= today or (today - found).days <= back):
            return found
    return None


def parse_day(text: str, today: date, back: int = 0) -> date:
    """日期的寫法（zhdate，加上 spell_out 的幾種）：今天、明天、週五、下週一、12/25、2026-12-25、3天後…；沒寫＝今天。
    back：沒寫年（月）的「12/1」「1號」，back 天以內剛過的話就是剛過的那一天（zhdate 一律算明年、下個月）。"""
    text = (text or "").strip()
    if not text:
        return today
    raw, text = text, spell_out(text, today)
    kind, hit = _first_date(text, today)
    try:
        found = None
        if kind in ("md", "md_cn"):
            found = near_date(cn_int(hit.group(1)), cn_int(hit.group(2)), today, back)
        elif kind == "day":
            found = _safe_date(today.year, today.month, cn_int(hit.group(1)))
            found = found if found is not None and 0 <= (today - found).days <= back else None
    except ValueError:
        found = None
    if found is not None:
        text = text[:hit.start()] + f" {found.isoformat()} " + text[hit.end():]
    w = parse_when(text, today)
    if w.error:
        raise Oops(w.error)
    if w.day is None or not FILLER.match(w.rest):
        raise Oops(f"看不懂「{raw[:30]}」是哪一天（例：今天、明天、週五、12/25、2026-12-25）")
    if not YEAR_MIN <= w.day.year <= YEAR_MAX:
        raise Oops(f"年份只收 {YEAR_MIN}～{YEAR_MAX}")
    return w.day


def looks_like_day(text: str, today: date) -> bool:
    if not (text or "").strip():
        return False
    try:
        parse_day(text, today)
    except Oops:
        return False
    return True


# ── 5 抓（唯一碰網路的地方）─────────────────────────────────────────────


def url_ok(url: str) -> bool:
    """一定 https、主機是 gov.tw 或 *.gov.tw、網址裡沒有帳密、埠只能是 443。
    urlsplit 與 requests（urllib3）拆網址的方式不一樣（反斜線：前者當主機的一部分、後者當路徑），所以反斜線與看不見的字
    一律不收、主機只准英數字與 - .，最後再看 requests 真的會連的那個網址是不是同一台主機。"""
    url = str(url or "")
    if "\\" in url or any(ord(ch) < 32 or 127 <= ord(ch) < 160 for ch in url):
        return False
    try:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        port = parts.port
        real = urlsplit(requests.Request("GET", url).prepare().url)
    except (ValueError, requests.RequestException):
        return False
    if real.scheme != "https" or (real.hostname or "").lower() != host or real.port != port or "@" in real.netloc:
        return False
    if parts.scheme != "https" or parts.username or parts.password or "@" in parts.netloc:
        return False
    if port not in (None, 443):
        return False
    return GOV_HOST_RE.fullmatch(host) is not None


# requests 會把大部分的錯包成 RequestException，但 urllib3 自己的錯有時候會漏出來
NET_ERRORS = (requests.RequestException, requests.packages.urllib3.exceptions.HTTPError, OSError, ValueError)


def get_capped(session, url: str, limit: int, version: str, left=None) -> bytes:
    """GET 一個 gov.tw 底下的 https 網址；自己跟轉址（每一次都檢查網址）、超過 limit 就不讀。失敗丟 GovError。
    left()：這個指令連網還剩幾秒（用完就不再等）。"""
    left = left or (lambda: TIMEOUT)
    current = url
    for _hop in range(MAX_HOPS + 1):
        if not url_ok(current):
            raise GovError("下載網址不是 gov.tw 底下的 https 網址，不抓")
        if left() <= 0:
            raise GovError("政府網站太慢，這次不等了", soon=True)
        try:
            resp = session.get(current, timeout=min(TIMEOUT, max(1, left())), allow_redirects=False, stream=True,
                               headers={"User-Agent": f"SYNOX-workday-pack/{version}"})
        except requests.Timeout:
            raise GovError("政府資料開放平臺逾時沒回應", soon=True)
        except NET_ERRORS:
            raise GovError("連不上政府資料開放平臺", soon=True)
        try:
            code = int(getattr(resp, "status_code", 0) or 0)
            if code in (301, 302, 303, 307, 308):
                current = urljoin(current, str((resp.headers or {}).get("Location") or ""))
                continue
            if code != 200:
                raise GovError(f"政府資料開放平臺回錯誤（{code}）", soon=code == 429 or code >= 500)
            length = str((resp.headers or {}).get("Content-Length") or "")
            if re.fullmatch(r"[0-9]+", length) and int(length) > limit:
                raise GovError("官方資料太大，不讀")
            chunks, size = [], 0
            try:
                for chunk in resp.iter_content(chunk_size=16384):
                    size += len(chunk or b"")
                    if size > limit:
                        raise GovError("官方資料太大，不讀")
                    chunks.append(chunk or b"")
                    if left() <= 0:
                        raise GovError("政府網站太慢，這次不等了", soon=True)
            except NET_ERRORS:
                raise GovError("讀官方資料讀到一半斷了", soon=True)
            return b"".join(chunks)
        finally:
            close = getattr(resp, "close", None)
            if callable(close):
                close()
    raise GovError("轉址太多次，不抓")


def fetch_catalog(session, version: str, left=None) -> tuple:
    raw = get_capped(session, CATALOG_URL, CATALOG_MAX, version, left)
    try:
        doc = json.loads(raw.decode("utf-8-sig"))
    except (ValueError, RecursionError):                # RecursionError：故意疊很多層的 JSON
        raise GovError("政府資料開放平臺回的目錄看不懂")
    return pick_resources(doc)


def fetch_year(session, cand: dict, year: int, version: str, left=None) -> dict:
    raw = get_capped(session, cand["url"], CSV_MAX, version, left)
    text = decode_csv(raw, cand.get("enc") or "")
    if text is None:
        raise GovError("官方日曆的檔案解不開（編碼或表頭不對）")
    return parse_csv(text, year)


class GovCal:
    """一個指令裡的政府日曆：讀快取；要用某一年時才判斷要不要看目錄（一個指令最多一次）、要不要重抓那一年；
    指令結束時 save() 存回這個人的保管箱。每個指令一個新的（不是模組層級的狀態）。"""

    def __init__(self, store, now_ts: int, today: date, version: str, factory=None, cmd: str = "/workday"):
        self.cmd = cmd
        self.store = store
        self.cache = clean_gov(store.load(None, key=GOV_KEY))
        self.now = now_ts
        self.today = today
        self.version = version
        self.factory = factory or new_session
        self._session = None
        self.catalog = None          # None 還沒讀；dict 讀到了（年 → 候選）；False 讀失敗
        self.status = {}             # 這個指令裡判斷過的年 → 狀態
        self.dirty = False
        self.used = False            # 這個指令的回答有沒有用到政府日曆
        self.stale = 0               # 連不上、照用快取：上次確認是幾天前（0＝不用說）
        self.warn = {}               # 年 → 這一年的表為什麼可能不是最新的（回答要說）
        self.problems = {}           # 年 → 這個指令裡重抓失敗的原因
        self._started = None         # 第一次連網的時刻（算總共花了多久）

    def left(self) -> float:
        if self._started is None:
            self._started = ticks()
        return TOTAL_TIME - (ticks() - self._started)

    def session(self):
        if self._session is None:
            self._session = self.factory()
        return self._session

    def read_catalog(self) -> None:
        if self.catalog is not None:
            return
        try:
            modified, cands = fetch_catalog(self.session(), self.version, self.left)
        except GovError as e:
            self.catalog = False
            self.cache["error"] = {"at": self.now, "what": "catalog", "text": str(e)}
            self.dirty = True
            return
        self.catalog = cands = {y: c for y, c in cands.items() if y <= self.today.year + 5}     # 更遠的一定是寫錯
        self.cache["checked_at"] = self.now
        self.cache["catalog_modified"] = modified
        self.cache["published"] = sorted(cands)
        self.cache["error"] = None
        self.dirty = True

    def ensure(self, year: int, force: bool = False) -> str:
        """ok／range（不在官方公布的範圍）／offline（連不上又沒有快取）／nofile（抓不到能用的檔又沒有快取）。"""
        if year in self.status and not force:
            return self.status[year]
        self.status[year] = out = self._ensure(year, force)
        return out

    def _ensure(self, year: int, force: bool) -> str:
        y = str(year)
        years = self.cache["years"]
        old = years.get(y)
        if not force and 0 <= self.now - self.cache["checked_at"] < CHECK_TTL:
            if year not in self.cache["published"]:
                return "range"                  # 目錄一天最多自動讀一次：剛看過、沒有這一年
            if old is not None and (y not in self.cache["failed"] or 0 <= self.now - self.cache["failed"][y] < RETRY):
                self._note(y, old)
                return "ok"
        self.read_catalog()
        if self.catalog is False:
            self.problems[year] = (self.cache.get("error") or {}).get("text") or "連不上政府資料開放平臺"
            if old is None:
                return "offline"
            if year not in self.cache["published"]:
                return "range"
            if self.now - self.cache["checked_at"] > STALE_WARN:
                self.stale = max(self.stale, (self.now - self.cache["checked_at"]) // 86400)
            self._note(y, old)
            return "ok"
        cands = self.catalog.get(year) or []
        if not cands:
            return "range"
        refetch = (force or old is None or y in self.cache["failed"] or cands[0]["url"] != old.get("url")
                   or self.cache["catalog_modified"] != old.get("catalog_modified")
                   or not 0 <= self.now - old["fetched_at"] <= REFETCH_AGE)
        if not refetch:
            return "ok"
        problem = "目錄現在列的檔比之前抓的舊"
        for cand in usable_candidates(cands, old):
            try:
                parsed = fetch_year(self.session(), cand, year, self.version, self.left)
            except GovError as e:
                problem = str(e)
                if e.soon:
                    break                       # 只是現在連不上：不要拿比較舊、可能已經更正過的那一份來回答
                continue
            entry = {"flags": parsed["flags"], "notes": parsed["notes"], "desc": cand["desc"], "url": cand["url"],
                     "fetched_at": self.now, "catalog_modified": self.cache["catalog_modified"],
                     "older": cand["url"] != cands[0]["url"]}
            if old is not None:
                diff = flag_changes(old, entry, year)
                if diff:
                    before = list((self.cache.get("changed") or {}).get("days") or [])
                    self.cache["changed"] = {"at": self.now, "days": sorted(set(before + diff))}
            years[y] = entry
            self.cache["failed"].pop(y, None)
            if entry["older"]:                  # 最新的那一份壞了、用比較舊的：說出來，過一陣子再試最新的
                self.cache["failed"][y] = self.now
                self.cache["error"] = {"at": self.now, "what": "csv", "text": problem}
                self.problems[year] = problem
            self._note(y, entry)
            self._trim(year)
            self.dirty = True
            return "ok"
        self.cache["error"] = {"at": self.now, "what": "csv", "text": problem}
        self.problems[year] = problem
        self.dirty = True
        if old is None:
            return "nofile"
        self.cache["failed"][y] = self.now
        self._note(y, old)
        return "ok"

    def _note(self, y: str, entry: dict) -> None:
        """這一年的表可能不是最新的：記下要說的那一句。"""
        if entry.get("older"):
            self.warn[y] = f"⚠️ {y} 年官方最新的檔現在不能用，這是照比較舊的那一份回答的，之後更正過的日子可能不對。"
        elif y in self.cache["failed"]:
            self.warn[y] = (f"⚠️ {y} 年的官方日曆該重抓了（可能更正過），但現在抓不到；"
                            f"先照 {clock(entry.get('fetched_at'))} 抓的回答。")

    def _trim(self, year: int) -> None:
        """最多留 MAX_YEARS 年：先留這個指令正在用的，再留離今年近的。"""
        years = self.cache["years"]
        using = {year} | {y for y, s in self.status.items() if s == "ok"}
        keep = sorted(years, key=lambda y: (int(y) not in using, abs(int(y) - self.today.year), -int(y)))
        for y in keep[max(MAX_YEARS, len(using)):]:
            del years[y]
            self.cache["failed"].pop(y, None)

    def why(self, status: str, year: int) -> str:
        if status == "range":
            pub = self.cache["published"]
            if not pub:
                return f"官方目錄裡現在找不到任何一年的日曆。\n{DATASET_PAGE}"
            if year < min(pub):
                return f"官方日曆最早只有 {min(pub)} 年。\n{DATASET_PAGE}"
            return f"官方日曆目前只公布到 {max(pub)} 年底（通常每年年中公布下一年）。\n{DATASET_PAGE}"
        if status == "offline":
            return "現在連不上政府資料開放平臺，等一下再試。"
        return "現在抓不到能用的官方日曆檔案，等一下再試（" + self.cmd + "_source 看最近一次失敗）。"

    def lookup(self, day: date, need: bool = True) -> dict:
        """need=False：只看快取（不連網；不在快取＝ok False）。"""
        entry = self.cache["years"].get(str(day.year))
        if not need:
            if entry is None or day.year not in self.cache["published"]:
                return {"ok": False, "why": ""}
            flag, note = year_day(entry, day)
            return {"ok": True, "flag": flag, "note": note}
        status = self.ensure(day.year)
        if status != "ok":
            return {"ok": False, "why": self.why(status, day.year)}
        flag, note = year_day(self.cache["years"][str(day.year)], day)
        return {"ok": True, "flag": flag, "note": note}

    def notices(self) -> list:
        """用到政府日曆的回答後面：官方日曆更新了哪幾天（講過一次就清掉）、上次確認是幾天前。"""
        out = []
        changed = self.cache.get("changed")
        if changed and changed.get("days"):
            days = changed["days"]
            more = f"…等 {len(days)} 天" if len(days) > MAX_CHANGED else ""
            out.append("📢 官方日曆更新過：" + "、".join(days[:MAX_CHANGED]) + more + " 跟之前抓的不一樣（已經照新的回答）。")
            self.cache["changed"] = None
            self.dirty = True
        out += [self.warn[y] for y in sorted(self.warn)]
        if self.stale:
            out.append(f"（官方資料上次確認是 {self.stale} 天前；現在連不上，照之前抓的回答。）")
        return out

    def save(self) -> None:
        if self.dirty:
            self.store.save(self.cache, key=GOV_KEY)
            self.dirty = False


# ── 6 排字 ────────────────────────────────────────────────────────────


def md(day: date) -> str:
    return f"{day.month:02d}/{day.day:02d}"


def mdy(day: date, today: date) -> str:
    """不是今年就把年寫出來。"""
    return md(day) if day.year == today.year else f"{day.year}/{md(day)}"


def week_words(today: date) -> dict:
    """'這週'、'本星期'、'下周'、'下下禮拜'、'上週' → 那一週的星期一。"""
    monday = today - timedelta(days=today.weekday())
    return {head + tail: monday + timedelta(days=7 * n)
            for head, n in (("上", -1), ("上個", -1), ("這", 0), ("這個", 0), ("这", 0), ("本", 0), ("下", 1), ("下個", 1), ("下下", 2), ("下下個", 2))
            for tail in ("週", "周", "禮拜", "礼拜", "星期")}


def grid(year: int, month: int, cells: list) -> list:
    """月曆（週一開頭）：每格「日＋短字」。"""
    lines = [" 一   二   三   四   五   六   日"]
    first = date(year, month, 1).weekday()
    row = ["    "] * first
    for d, c in enumerate(cells, start=1):
        row.append(f"{d:>2}{':' if c[:1].isdigit() else ''}{c}")        # 代號是數字：11 號的 2 不能看成 112
        if len(row) == 7:
            lines.append(" ".join(row).rstrip())
            row = []
    if row:
        lines.append(" ".join(row).rstrip())
    return lines


def strip14(person: dict, start: date, gov, days: int = 14, cmd: str = "/workday") -> list:
    """接下來 N 天，一天一格（一行七格）。"""
    cells = []
    for i in range(days):
        day = start + timedelta(days=i)
        cells.append(f"{md(day)} {WEEKDAYS[day.weekday()]} {short(day_of(person, day, gov, cmd))}")
    return ["　".join(cells[i:i + 7]) for i in range(0, len(cells), 7)]


def counts_line(cells: list) -> str:
    tally = {}
    for c in cells:
        if c and c != "?":
            tally[c] = tally.get(c, 0) + 1
    parts = [f"{k} {v}" for k, v in tally.items()]
    if cells.count("?"):
        parts.append(f"看不清楚 {cells.count('?')}")
    if cells.count(""):
        parts.append(f"沒給 {cells.count('')}")
    return "　".join(parts)


def roster_cells_view(cells: list) -> list:
    return ["·" if c == "" else c for c in cells]


def years_text(cache: dict) -> str:
    pub = cache.get("published") or []
    return f"{min(pub)}～{max(pub)} 年" if pub else "各年度"


def base_text(p: dict) -> str:
    base = p["base"]
    text = BASES[base]
    if base == "gov":
        text += "（提醒：" + ("開" if p["remind"] else "關") + "）"
    elif base == "weekly" and p.get("weekly"):
        text += "：" + " ".join(p["weekly"]) + ("（遇到國定假日放假）" if p["holidays"] == "off" else "")
    elif base == "pattern" and p.get("pattern"):
        pat = p["pattern"]
        text += f"（{len(pat.get('cycle') or [])} 天一輪，{pat.get('anchor')} 是第 1 格）：" + " ".join(pat.get("cycle") or [])
    return text


def shifts_text(p: dict) -> str:
    if not p["shifts"]:
        return "（沒有自己定義的；內建：休、例、休假、公休、輪休、OFF＝休；上班、早、中、晚、夜、小夜、大夜、日、白＝上班）"
    parts = []
    for code, sh in p["shifts"].items():
        parts.append(f"{code}＝{meaning(code, sh)}")
    return "；".join(parts)


# ── 7 install ─────────────────────────────────────────────────────────


def install(app, pack):
    g = pack.group
    cmd = "/" + pack.manifest.group
    version = str(getattr(pack.manifest, "version", "") or "0")

    def store(user):
        return pack.store.of(user)

    def today_ts():
        when = now()
        return when.date(), stamp(when)

    def load(user) -> dict:
        return clean(store(user).load({}))

    def mutate(user, fn):
        """讀 → 補形狀 → 清理 → fn(主檔) → 存；回 fn 的回傳值。fn 丟 Oops＝什麼都不存。"""
        today, ts = today_ts()
        box = {}

        def apply(raw):
            d = clean(raw)
            tidy(d, today, ts)                  # 先清再改：過期的草稿按了也存不進去
            box["result"] = fn(d)
            raw.clear()
            raw.update(d)
            return box["result"]

        return store(user).update(apply, {})

    def gov_for(user):
        today, ts = today_ts()
        return GovCal(store(user), ts, today, version, factory=lambda: new_session(), cmd=cmd)

    def day_at(person, day, gov):
        return day_of(person, day, gov, cmd)

    def need(d, text):
        return need_person(d, text, cmd)

    def via_ai(api) -> bool:
        return getattr(api, "via_ai", False) is True

    def human_only(api):
        """只給本人的指令自己再檢查一次（真正的邊界是 pack.json 的 callers）。"""
        if via_ai(api) or kit.caller().kind in ("ai", "schedule", "system"):
            raise kit.Refused(kit.NOT_HUMAN)

    def run(handler):
        def wrapped(api, chat_id, user, values):
            try:
                handler(api, chat_id, user, values)
            except Oops as e:
                api.send_message(chat_id, f"❌ {e.ai if e.ai and via_ai(api) else e}")
        return wrapped

    def gov_fn(cal):
        def gov(day, need):
            out = cal.lookup(day, need)
            if out.get("ok") and need:
                cal.used = True
            return out
        return gov

    def cached_fn(cal):
        return lambda day, need: cal.lookup(day, False)

    def tail(cal) -> list:
        lines = []
        if cal.used:
            lines += cal.notices()
            lines.append(SOURCE_LINE)
        cal.save()
        return lines

    def describe(person, day, today, cal, settings) -> tuple:
        """一個人一天 → (答案, 說明的幾行, 給「全部」用的短說明〔不含是哪一層、不含提示〕)。"""
        ans = day_at(person, day, gov_fn(cal))
        if ans["gov"]:
            cal.used = True
        extra = ([ans["why"]] if ans["state"] == "unsure" else []) + list(ans["notes"])
        if ans["state"] == "unsure" and "\n" in ans["why"]:
            lines = [x for x in extra if x]                       # 範圍外：原因與資料集網址各一行
        else:
            text = ans["layer"]
            for x in extra:
                if x:
                    text += ("" if not text or text.endswith("。") else "。") + x
            lines = [text] if text else []
        near = neighbor_lines(person, day, cached_fn(cal), cmd)
        if near:
            lines.append("；".join(near))
        if ans["state"] == "work" and person["base"] in ("gov", "private") and settings["typhoon_hint"] \
                and 0 <= (day - today).days <= 1:
            lines.append(TYPHOON_TEXT)
        return ans, lines, [x.replace("\n", " ") for x in extra if x] + near

    # ── 查 ────────────────────────────────────────────────────────────

    def split_who_date(d, who_text, date_text, today, allow_all=True):
        """第一個字不是對象的名字（也不是「全部」），就把整句當日期。"""
        who_text, date_text = (who_text or "").strip(), (date_text or "").strip()
        if not who_text:
            return "我", date_text
        if allow_all and fold(who_text) in ALL_WORDS:
            return "全部", date_text
        if find_person(d, who_text) is not None:
            return who_text, date_text
        joined = (who_text + " " + date_text).strip()
        try:
            parse_day(joined, today)
        except Oops:
            lost = f"找不到「{who_text[:20]}」這個人，也看不懂是哪一天。"
            raise Oops(f"{lost}記了的人：{names_line(d)}", ai=lost)
        return "我", joined

    def day_(api, chat_id, user, values):
        today, _ts = today_ts()
        d = load(user)
        who, when = split_who_date(d, values.get("who"), values.get("date"), today)
        day = parse_day(when, today, 31)
        cal = gov_for(user)
        label = day_label(day, today)
        if who == "全部":
            lines, hint = [f"💼 {label}"], False
            for p in d["people"]:
                ans, more, brief = describe(p, day, today, cal, d["settings"])
                hint = hint or TYPHOON_TEXT in more
                mark = "：" if ans["state"] == "unsure" else " · "
                lines.append(f"{p['name']}　{verdict(ans)}" + (mark + " · ".join(brief) if brief else ""))
            if hint:
                lines.append(TYPHOON_TEXT)
        else:
            p = need(d, who)
            ans, more, _brief = describe(p, day, today, cal, d["settings"])
            lines = [f"💼 {label}　{p['name']}：{verdict(ans)}"] + more
        api.send_message(chat_id, "\n".join(lines + tail(cal)))

    def week_(api, chat_id, user, values):
        today, _ts = today_ts()
        d = load(user)
        weeks = week_words(today)
        who_text, when = (values.get("who") or "").strip(), (values.get("date") or "").strip()
        if who_text in weeks and not when:
            who_text, when = "", who_text
        who, when = split_who_date(d, who_text, when, today)
        start = weeks.get(when) or parse_day(when, today, 31)
        cal = gov_for(user)
        gov = gov_fn(cal)
        days = [start + timedelta(days=i) for i in range(7)]
        if who == "全部":
            people = d["people"]
            lines = [f"💼 {mdy(start, today)}（{WEEKDAYS[start.weekday()]}）起七天", "　　　　　" + "　".join(p["name"] for p in people)]
            reasons = []
            for day in days:
                row = []
                for p in people:
                    ans = day_at(p, day, gov)
                    if ans["gov"]:
                        cal.used = True
                    row.append(short(ans))
                    if ans["state"] == "unsure":
                        why = f"{p['name']}：{one_line(ans['why'])}"
                        if why not in reasons:
                            reasons.append(why)
                lines.append(f"{md(day)} {WEEKDAYS[day.weekday()]}　" + "　".join(row))
            if reasons:
                lines.append("？＝不確定：" + "；".join(reasons))
        else:
            p = need(d, who)
            lines = [f"💼 {p['name']}：{mdy(start, today)}（{WEEKDAYS[start.weekday()]}）起七天"]
            for day in days:
                ans = day_at(p, day, gov)
                if ans["gov"]:
                    cal.used = True
                why = f"：{one_line(ans['why'])}" if ans["state"] == "unsure" else ""
                lines.append(f"{md(day)}（{WEEKDAYS[day.weekday()]}）{verdict(ans)}{why}")
        api.send_message(chat_id, "\n".join(lines + tail(cal)))

    def month_(api, chat_id, user, values):
        today, _ts = today_ts()
        d = load(user)
        who_text, month_text = (values.get("who") or "").strip(), (values.get("month") or "").strip()
        if who_text and not month_text and find_person(d, who_text) is None \
                and (parse_month(who_text) or re.fullmatch(r"[0-9]{1,2}\s*月|[這本上下]個?月", who_text)):
            who_text, month_text = "", who_text
        p = need(d, who_text)
        if not month_text or month_text in ("這個月", "這月", "本月"):
            ym = (today.year, today.month)
        elif month_text in ("下個月", "下月"):
            ym = (today.year + (today.month == 12), today.month % 12 + 1)
        elif month_text in ("上個月", "上月"):
            ym = (today.year - (today.month == 1), (today.month - 2) % 12 + 1)
        else:
            ym = parse_month(month_text)
            m = re.fullmatch(r"([0-9]{1,2})\s*月?", month_text)
            if ym is None and m and 1 <= int(m.group(1)) <= 12:
                ym = (today.year + (today.month - int(m.group(1)) > 6), int(m.group(1)))    # 十二月說「1月」＝下一個一月
            if ym is None:
                raise Oops("月份寫 YYYY-MM（例 2026-12）、12月、這個月、下個月")
        year, month = ym
        cal = gov_for(user)
        gov = gov_fn(cal)
        answers = [day_at(p, date(year, month, i), gov) for i in range(1, days_in_month(year, month) + 1)]
        if any(a["gov"] for a in answers):
            cal.used = True
        cells = [short(a) for a in answers]
        lines = [f"🗓 {p['name']} · {year} 年 {month} 月"] + grid(year, month, cells)
        lines.append(f"上班 {sum(a['state'] == 'work' for a in answers)}　休 {sum(a['state'] == 'off' for a in answers)}"
                     f"　不確定 {sum(a['state'] == 'unsure' for a in answers)}")
        reasons = []
        for a in answers:
            if a["state"] == "unsure":
                why = one_line(a["why"])
                if why not in reasons:
                    reasons.append(why)
        if reasons:
            lines.append("？＝不確定：" + "；".join(reasons[:4]))
        api.send_message(chat_id, "\n".join(lines + tail(cal)))

    def people_(api, chat_id, user, values):
        d = load(user)
        name = (values.get("name") or "").strip()
        if not name:
            lines = [f"👥 記了 {len(d['people'])} 個人"]
            for p in d["people"]:
                if via_ai(api):
                    lines.append(f"{p['name']}　{BASES[p['base']]}")
                else:
                    alias = f"（{'、'.join(p['aliases'])}）" if p["aliases"] else ""
                    lines.append(f"{p['name']}{alias}　{base_text(p)}")
            lines.append(f"看一個人的設定：{cmd}_people <名字>；加人：{cmd}_person <名字>")
            api.send_message(chat_id, "\n".join(lines))
            return
        p = need(d, name)
        months = sorted(p["rosters"])
        lines = [f"👤 {p['name']}", f"基本規則：{base_text(p)}"]
        if p["aliases"]:
            lines.append("別名：" + "、".join(p["aliases"]))
        lines.append("班別：" + shifts_text(p))
        lines.append("月班表：" + ("、".join(months) if months else "沒有"))
        lines.append(f"單日調整：{len(p['overrides'])} 筆")
        api.send_message(chat_id, "\n".join(lines))

    def source_(api, chat_id, user, values):
        action = (values.get("action") or "").strip()
        cal = gov_for(user)
        lines = []
        if action:
            if action not in ("更新", "update", "refresh"):
                raise Oops(f"只收「更新」：{cmd}_source 更新")
            years = sorted({int(y) for y in cal.cache["years"]} | {cal.today.year})
            results = {y: cal.ensure(y, force=True) for y in years}
            if cal.catalog is False:
                lines.append("⚠️ 現在連不上政府資料開放平臺；下面是之前抓的。")
            else:
                ok = [str(y) for y, s in results.items() if s == "ok" and y not in cal.problems]
                lines.append(f"🔄 重新抓過了：{'、'.join(ok)} 年。" if ok else "⚠️ 沒有任何一年重抓成功。")
                for y, s in results.items():
                    if s == "range":
                        lines.append(f"⚠️ {y} 年：官方目錄裡現在沒有")
                    elif y in cal.problems:
                        kept = "；先用手上那一份" if s == "ok" else ""
                        lines.append(f"⚠️ {y} 年：重抓失敗（{cal.problems[y]}）{kept}")
            notes = cal.notices()
            lines += notes
        c = cal.cache
        lines += ["📚 政府行政機關辦公日曆表",
                  f"資料集：{DATASET_NAME}", DATASET_PAGE,
                  f"提供機關：{PROVIDER}",
                  f"授權：{LICENSE_NAME}　{LICENSE_URL}",
                  ATTRIBUTION,
                  f"{PROVIDER} {years_text(c)} 中華民國政府行政機關辦公日曆表",
                  LICENSE_NOTICE,
                  f"政府資料開放授權條款：{LICENSE_URL}"]
        if c["published"]:
            lines.append(f"官方公布到：{max(c['published'])} 年（目錄裡有 {min(c['published'])}～{max(c['published'])} 年）")
        if c["years"]:
            lines.append("快取：" + "；".join(f"{y} 年（{clock(e.get('fetched_at'))} 抓的，{e.get('desc') or '?'}）"
                                          for y, e in sorted(c["years"].items())))
        else:
            lines.append(f"快取：還沒抓過（問一次 {cmd}，或打 {cmd}_source 更新）")
        if MODIFIED_RE.fullmatch(c["catalog_modified"]):
            lines.append(f"目錄的修改時間：{c['catalog_modified']}")
        if c["checked_at"]:
            lines.append(f"上次確認：{clock(c['checked_at'])}")
        if c.get("error"):
            err = c["error"]
            lines.append(f"最近一次失敗：{clock(err.get('at'))} {err.get('text') or ''}")
        lines.append("這是政府行政機關的辦公日曆；私人公司、輪班的人不一定照它，以官方公告為準。")
        cal.save()
        api.send_message(chat_id, "\n".join(lines))

    # ── 改 ────────────────────────────────────────────────────────────

    def after_lines(user, pid, start, cal=None) -> list:
        """改完之後：這個人接下來 14 天（給人看 AI 有沒有弄錯）。"""
        p = by_id(load(user), pid)
        cal = cal or gov_for(user)
        lines = [f"接下來 14 天（{p['name']}）："] + strip14(p, start, gov_fn(cal), cmd=cmd)
        return lines + tail(cal)

    def unknown_note(p, cells) -> list:
        bad = unknown_codes(p["shifts"], cells)
        if not bad:
            return []
        return [f"⚠️ 不認得的代號：{'、'.join(bad)}（那幾天會回「不確定」）；定義：{cmd}_shift {p['name']} <代號> 休｜上班｜時間"]

    def no_dates(name):
        if looks_like_day(name, now().date()):
            raise Oops(f"「{name}」看起來像日期，換一個名字")

    def person_(api, chat_id, user, values):
        name = (values.get("name") or "").strip()
        base_word = (values.get("base") or "").strip()
        remind = (values.get("remind") or "").strip()
        alias = (values.get("alias") or "").strip()
        rename = (values.get("rename") or "").strip()
        base = None
        if base_word:
            base = BASE_WORDS.get(fold(base_word)) or BASE_WORDS.get(base_word)
            if base is None:
                raise Oops("規則寫：政府、私人、每週、循環、月班表")
        if remind and fold(remind) not in ON_WORDS + OFF_WORDS:
            raise Oops("提醒寫 開 或 關")

        def change(d):
            p = find_person(d, name)
            said = []
            if p is None:
                check_name(d, name)
                no_dates(name)
                if len(d["people"]) >= MAX_PEOPLE:
                    raise Oops(f"最多記 {MAX_PEOPLE} 個人（含我）")
                d["seq"] += 1
                p = new_person(f"p{d['seq']}", name, base or "roster")
                d["people"].append(p)
                said.append(f"加好了：{name}（{BASES[p['base']]}）")
            elif base:
                said.append(f"{p['name']}：{BASES[p['base']]} → {BASES[base]}")
                p["base"] = base
            if remind:
                p["remind"] = fold(remind) in ON_WORDS
                said.append("提醒「私人公司可能不同」：" + ("開" if p["remind"] else "關"))
            if alias:
                if alias in ("清掉", "無"):
                    p["aliases"] = []
                    said.append("別名清掉了")
                else:
                    check_name(d, alias, what="別名：")
                    no_dates(alias)
                    if len(p["aliases"]) >= MAX_ALIASES:
                        raise Oops(f"別名最多 {MAX_ALIASES} 個（alias=清掉 全部拿掉）")
                    p["aliases"].append(alias)
                    said.append(f"別名加了「{alias}」")
            if rename:
                if p["id"] == ME:
                    raise Oops("「我」不能改名")
                check_name(d, rename, p["id"])
                no_dates(rename)
                said.append(f"改名：{p['name']} → {rename}")
                p["name"] = rename
            if not said:
                said.append(f"{p['name']}：{base_text(p)}（沒有改什麼）")
            return p["id"], p["base"], said

        pid, base_now, said = mutate(user, change)
        lines = ["👤 " + "；".join(said)]
        if base_now == "weekly":
            lines.append(f"設每週：{cmd}_weekly <名字> <週一到週日七個代號>")
        elif base_now == "pattern":
            lines.append(f"設循環：{cmd}_pattern <名字> 做二休二 <起點>")
        elif base_now == "roster":
            lines.append(f"還沒有班表的月份會回「不確定」；存班表：{cmd}_roster <名字> <YYYY-MM> <每一天…>，或傳照片給 AI")
        api.send_message(chat_id, "\n".join(lines + after_lines(user, pid, now().date())))

    def weekly_(api, chat_id, user, values):
        today, _ts = today_ts()
        codes = [t for t in SPLIT_CELLS.split((values.get("week") or "").strip()) if t]
        if len(codes) != 7:
            raise Oops(f"要七個代號（週一到週日），給了 {len(codes)} 個")
        for c in codes:
            bad = check_code(c)
            if bad:
                raise Oops(bad)
        hol = (values.get("holidays") or "").strip()
        if hol and hol not in ("照常", "放假"):
            raise Oops("holidays 寫 照常 或 放假")

        def change(d):
            p = need(d, values.get("who"))
            before = base_text(p)
            p["weekly"] = codes
            p["base"] = "weekly"
            if hol:
                p["holidays"] = "off" if hol == "放假" else "ignore"
            return p["id"], before, base_text(p), unknown_note(p, codes)

        pid, before, after, warn = mutate(user, change)
        lines = [f"📅 改了：{before} → {after}"] + warn + after_lines(user, pid, today)
        api.send_message(chat_id, "\n".join(lines))

    def pattern_(api, chat_id, user, values):
        today, _ts = today_ts()
        tokens = [t for t in SPLIT_CELLS.split((values.get("cycle") or "").strip()) if t]
        start_text = (values.get("start") or "").strip()
        pos = (values.get("pos") or "").strip()
        if not start_text and len(tokens) > 1 and looks_like_day(tokens[-1], today):
            start_text = tokens.pop()
        if not tokens:
            raise Oops("循環寫用空白隔開的代號（日 日 休 休 夜 夜 休 休），或 做二休二、做四休二、做五休二、四班二輪")
        if len(tokens) == 1 and tokens[0] in CYCLES:
            cycle = list(CYCLES[tokens[0]])
        else:
            cycle = tokens
        if not 1 <= len(cycle) <= CYCLE_MAX:
            raise Oops(f"循環要 1～{CYCLE_MAX} 格")
        for c in cycle:
            bad = check_code(c)
            if bad:
                raise Oops(bad)
        if start_text and pos:
            raise Oops("起點（start）與今天是第幾格（pos）二選一")
        if pos:
            if not re.fullmatch(r"[0-9]{1,2}", pos) or not 1 <= int(pos) <= len(cycle):
                raise Oops(f"pos 寫 1～{len(cycle)}：今天是一輪裡的第幾格")
            anchor = today - timedelta(days=int(pos) - 1)
        else:
            anchor = parse_day(start_text, today, 183)

        if via_ai(api) and len(cycle) >= 28 and anchor.day == 1 and len(cycle) == days_in_month(anchor.year, anchor.month):
            raise Oops(f"從 1 號起剛好一個月（{len(cycle)} 格）：這是月班表，不是循環。用 {cmd}_roster_draft 交草稿給本人確認；"
                       f"真的是這麼長的循環，請本人自己打 {cmd}_pattern")

        def change(d):
            p = need(d, values.get("who"))
            p["pattern"] = {"anchor": anchor.isoformat(), "cycle": cycle}
            p["base"] = "pattern"
            return p["id"], p["name"], unknown_note(p, cycle)

        pid, name, warn = mutate(user, change)
        lines = [f"🔁 {name}：輪班循環，{len(cycle)} 天一輪，{anchor.isoformat()} 是第 1 格（{' '.join(cycle)}）"] + warn
        api.send_message(chat_id, "\n".join(lines + after_lines(user, pid, today)))

    def shift_(api, chat_id, user, values):
        today, _ts = today_ts()
        code = (values.get("code") or "").strip()
        bad = check_code(code)
        if bad:
            raise Oops(bad)
        spec = (values.get("time") or "").strip()
        name = (values.get("name") or "").strip()
        remove = spec in ("刪掉", "刪除", "拿掉")
        sh = None if remove else shift_from((spec + " " + name).strip())

        def change(d):
            p = need(d, values.get("who"))
            key = find_key(p["shifts"], code) or code           # N 已經有了，再寫 n 就是改 N，不是多一個
            old = p["shifts"].get(key)
            also = used_in(p, key)
            also = f"\n⚠️ 「{key}」用在：{'、'.join(also)}；那裡的答案也照這個改" if also else ""
            if remove:
                if old is None:
                    raise Oops(f"{p['name']} 沒有定義「{code}」")
                del p["shifts"][key]
                return p["id"], f"{p['name']}：拿掉代號「{key}」{also}"
            if old is None and len(p["shifts"]) >= MAX_SHIFTS:
                raise Oops(f"一個人最多 {MAX_SHIFTS} 個代號")
            p["shifts"][key] = sh
            was = f"　{meaning(key, old)} → " if old is not None else "＝"
            return p["id"], f"{p['name']}：{key}{was}{meaning(key, sh)}{also}"

        pid, said = mutate(user, change)
        api.send_message(chat_id, "\n".join([f"⏰ {said}"] + after_lines(user, pid, today)))

    def swap_(api, chat_id, user, values):
        today, _ts = today_ts()
        d0 = load(user)
        p0 = need(d0, values.get("who"))
        day = parse_day(values.get("date"), today, 31)
        if month_index(day.year, day.month) < month_index(today.year, today.month) - KEEP_MONTHS:
            raise Oops(f"只收 {KEEP_MONTHS} 個月以內的日子")
        to = (values.get("to") or "").strip()
        kind_word = (values.get("kind") or "").strip()
        kind = None
        if kind_word:
            kind = KIND_WORDS.get(kind_word)
            if kind is None:
                raise Oops("種類寫 休假、換班、加班")
        restore = to in ("還原", "取消", "復原")
        if not restore:
            bad = check_code(to)
            if bad:
                raise Oops(bad)
        cal = gov_for(user)
        gov = gov_fn(cal)
        before = day_at(p0, day, gov)

        def change(d):
            p = by_id(d, p0["id"])
            iso = day.isoformat()
            if restore:
                if iso not in p["overrides"]:
                    raise Oops(f"{p['name']} {md(day)} 沒有單日調整")
                del p["overrides"][iso]
                return p
            if iso not in p["overrides"] and len(p["overrides"]) >= MAX_OVERRIDES:
                raise Oops(f"單日調整最多 {MAX_OVERRIDES} 筆")
            sh = resolve_code(p["shifts"], to)
            k = kind
            if k is None:
                k = "leave" if sh is not None and not sh.get("work") else "extra" if before["state"] == "off" else "swap"
            p["overrides"][iso] = {"code": to, "kind": k, "at": stamp(now())}
            return p

        p = mutate(user, change)
        after = day_at(p, day, gov)
        if before["gov"] or after["gov"]:
            cal.used = True
        head = f"🔀 {p['name']} {day_label(day, today)}："
        lines = [head + f"{verdict(before)} → {verdict(after)}" + ("（還原了單日調整）" if restore else
                                                                   f"〔{KINDS[p['overrides'][day.isoformat()]['kind']]}〕")]
        if after["state"] == "unsure":
            lines.append(after["why"])
        api.send_message(chat_id, "\n".join(lines + after_lines(user, p["id"], today, cal)))

    def set_(api, chat_id, user, values):
        key = (values.get("key") or "").strip()
        value = (values.get("value") or "").strip()
        if not key:
            d = load(user)
            api.send_message(chat_id, "⚙️ 設定\n颱風提示：" + ("開" if d["settings"]["typhoon_hint"] else "關")
                             + f"\n改：{cmd}_set 颱風提示 開｜關")
            return
        if key not in ("颱風提示", "typhoon", "typhoon_hint", "颱風"):
            raise Oops("現在只有一個設定：颱風提示 開｜關")
        if fold(value) not in ON_WORDS + OFF_WORDS:
            raise Oops("颱風提示寫 開 或 關")
        on = fold(value) in ON_WORDS

        def change(d):
            d["settings"]["typhoon_hint"] = on

        mutate(user, change)
        api.send_message(chat_id, "⚙️ 颱風提示：" + ("開" if on else "關"))

    # ── 月班表：本人直接存、AI 交草稿、本人確認 ───────────────────────────────

    def roster_month(text, today):
        ym = parse_month(text)
        if ym is None:
            raise Oops("月份寫 YYYY-MM（例 2026-12）")
        if abs(month_index(*ym) - month_index(today.year, today.month)) > KEEP_MONTHS:
            raise Oops(f"只收前後 {KEEP_MONTHS} 個月內的班表")
        return ym

    def store_roster(d, p, ym, cells, shifts, src, ts):
        """存進那個人的月班表；圖例的班別併進去（不蓋掉已經定義的；衝突、放不下的在 warn_lines 說）。"""
        key = month_key(*ym)
        if key not in p["rosters"] and len(p["rosters"]) >= MAX_ROSTERS:
            raise Oops(f"一個人最多存 {MAX_ROSTERS} 個月的班表；先刪掉不要的（{cmd}_roster {p['name']} <月份> 清掉）")
        add, _clash, skipped = merge_legend(p["shifts"], shifts)
        p["shifts"].update(add)
        p["rosters"][key] = {"cells": cells, "src": src, "at": ts}

    def warn_lines(p, ym, cells, shifts, unsure=()):
        """預覽與存好之後都列的：每個代號存了之後的意思、圖例跟現有的衝突、看不清楚、不認得的代號、會蓋掉幾天、留著幾筆單日調整。
        要在併圖例之前叫。"""
        add, clash, skipped = merge_legend(p["shifts"], shifts)
        merged = dict(p["shifts"], **add)
        out = []
        codes = [c for c in dict.fromkeys(cells) if c and c != "?"]
        if codes:
            out.append("代號的意思：" + "；".join(f"{c}＝{meaning(c, resolve_code(merged, c))}" for c in codes))
        for code, key in clash:
            out.append(f"⚠️ 圖例寫「{code}＝{meaning(code, shifts[code])}」，但 {p['name']} 的「{key}」已經定義成"
                       f"「{meaning(key, p['shifts'][key])}」：照已經定義的算（要改用 {cmd}_shift）")
        for code, sh in add.items():
            plain_one, also = builtin_shift(code), used_in(p, code, month_key(*ym))
            if plain_one is not None and plain_one["work"] != sh["work"]:
                out.append(f"⚠️ 圖例把內建的「{code}」從{meaning(code, plain_one)}改成{meaning(code, sh)}")
            if also:
                out.append(f"⚠️ 圖例的「{code}」也用在：{'、'.join(also)}；存了之後那裡也照「{meaning(code, sh)}」算")
        if skipped:
            out.append(f"⚠️ 班別已經 {MAX_SHIFTS} 個，圖例的 {'、'.join(skipped)} 放不下，不會存")
        blur = [i for i, c in enumerate(cells, start=1) if c == "?"]
        if blur:
            out.append(f"⚠️ 看不清楚：{'、'.join(str(i) for i in blur)}（請對照原圖；存了之後這幾天會回「不確定」）")
        bad = unknown_codes(merged, cells)
        if bad:
            out.append(f"⚠️ 不認得的代號：{'、'.join(bad)}（那幾天會回「不確定」；定義：{cmd}_shift {p['name']} <代號> 休｜上班｜時間）")
        old = p["rosters"].get(month_key(*ym))
        if old:
            diff = sum(1 for a, b in zip(old.get("cells") or [], cells) if a != b)
            out.append(f"⚠️ 會蓋掉現有的 {ym[1]} 月班表（有 {diff} 天不同）")
        prefix = month_key(*ym) + "-"
        kept = sum(1 for iso in p["overrides"] if iso.startswith(prefix))
        if kept:
            out.append(f"ℹ️ 這個月有 {kept} 筆單日調整會留著（單日調整優先）")
        return out

    def roster_(api, chat_id, user, values):
        human_only(api)
        today, ts = today_ts()
        ym = roster_month(values.get("month"), today)
        days_text = (values.get("days") or "").strip()
        clear = days_text in ("清掉", "刪掉", "清除")
        cells = None if clear else parse_days(days_text, *ym)
        shifts = parse_legend(values.get("legend")) if (values.get("legend") or "").strip() else {}

        def change(d):
            p = need(d, values.get("who"))
            if clear:
                if month_key(*ym) not in p["rosters"]:
                    raise Oops(f"{p['name']} 沒有 {month_key(*ym)} 的班表")
                del p["rosters"][month_key(*ym)]
                return p, []
            warn = warn_lines(p, ym, cells, shifts)
            store_roster(d, p, ym, cells, shifts, "text", ts)
            return p, warn

        p, warn = mutate(user, change)
        if clear:
            api.send_message(chat_id, f"🗑 刪掉了：{p['name']} {month_key(*ym)} 的班表（單日調整沒動）")
            return
        lines = [f"🗓 存好了：{p['name']} · {ym[0]} 年 {ym[1]} 月（{len(cells)} 格，打字的）"]
        lines += grid(ym[0], ym[1], roster_cells_view(cells)) + [counts_line(cells)] + warn
        api.send_message(chat_id, "\n".join(lines))

    def draft_buttons(x):
        base = f"{PREFIX}{x['id']}:{x['nonce']}:"
        return {"inline_keyboard": [[{"text": "✅ 存起來", "callback_data": base + "ok"},
                                     {"text": "🗑 不要", "callback_data": base + "drop"}]]}

    def who_buttons(d, x):
        base = f"{PREFIX}{x['id']}:{x['nonce']}:"
        btns = [{"text": p["name"], "callback_data": base + "who:" + p["id"]} for p in d["people"]]
        rows = [btns[i:i + 3] for i in range(0, len(btns), 3)]
        rows.append([{"text": "🗑 不要", "callback_data": base + "drop"}])
        return {"inline_keyboard": rows}

    def preview(d, x) -> str:
        ym = parse_month(x["month"])
        src = "AI 讀的" if x.get("src") == "photo" else "打字的"
        p = by_id(d, x.get("who"))
        head = f"📋 班表草稿 {x['id']} · " + (f"{p['name']} · " if p else "") + f"{ym[0]} 年 {ym[1]} 月（{src}，還沒存）"
        lines = [head] + grid(ym[0], ym[1], roster_cells_view(x["cells"])) + [counts_line(x["cells"])]
        new = merge_legend(p["shifts"], x.get("shifts") or {})[0] if p else x.get("shifts")
        if new:
            lines.append("圖例（會一起存，已經定義過的代號不會被蓋掉）：" + shifts_text({"shifts": new}))
        if p is None:
            lines.append("這是誰的班表？選一個人（選了才會出現「存起來」）。")
            return "\n".join(lines)
        lines += warn_lines(p, ym, x["cells"], x.get("shifts") or {})
        lines.append("請對照原圖。沒問題再按「存起來」。")
        return "\n".join(lines)

    def digest(d, x) -> str:
        """本人按〔存起來〕時看到的是什麼：整則預覽（含每個代號現在的意思）＋會被蓋掉的那一份。"""
        p = by_id(d, x.get("who"))
        old = (p["rosters"].get(x["month"]) or {}).get("cells") if p else None
        return hashlib.sha256(json.dumps([x.get("who"), preview(d, x), old], ensure_ascii=False).encode("utf-8")).hexdigest()

    def render(d, x) -> tuple:
        """排一次預覽：換新的 nonce（舊按鈕失效）、記下這次給人看的內容。回 (字, 按鈕)。"""
        x["nonce"] = secrets.token_hex(3)
        x["seen"] = digest(d, x)
        return preview(d, x), (draft_buttons(x) if by_id(d, x.get("who")) else who_buttons(d, x))

    CHANGED = "⚠️ 還沒存：跟你上次看到的預覽不一樣了（對象、代號的意思或現有的班表改過）。這是現在的樣子，請再看一次。\n"

    def roster_draft_(api, chat_id, user, values):
        today, ts = today_ts()
        ym = roster_month(values.get("month"), today)
        cells = parse_days(values.get("days"), *ym)
        shifts = parse_legend(values.get("legend")) if (values.get("legend") or "").strip() else {}
        blur = parse_unsure(values.get("unsure"), len(cells))
        for i in blur:
            cells[i - 1] = "?"
        who_text = (values.get("who") or "").strip()
        src = "photo" if via_ai(api) else "text"

        def change(d):
            p = find_person(d, who_text) if who_text else None
            d["draft_seq"] += 1
            x = {"id": f"d{d['draft_seq']}", "nonce": "", "who": p["id"] if p else None,
                 "month": month_key(*ym), "cells": cells, "shifts": shifts, "unsure": blur, "src": src, "at": ts}
            d["drafts"].append(x)
            while len(d["drafts"]) > MAX_DRAFTS:
                d["drafts"].pop(0)
            return (x,) + render(d, x) + ((warn_lines(p, ym, cells, shifts) if p else []),)

        x, text, markup, warn = mutate(user, change)
        api.send_message(chat_id, text, reply_markup=markup)
        if via_ai(api):
            d = load(user)
            p = by_id(d, x["who"])
            notes = []
            if blur:
                notes.append("看不清楚 " + "、".join(str(i) for i in blur))
            if any(w.startswith("⚠️ 不認得") for w in warn):
                notes.append("有不認得的代號")
            if any(w.startswith("⚠️ 會蓋掉") for w in warn):
                notes.append("會蓋掉現有的月班表")
            if any(w.startswith("⚠️ 圖例") for w in warn):
                notes.append("圖例跟現有的定義有出入（預覽上有寫，請他看）")
            who_line = f"對象：{p['name']}" if p else "對象：還沒指定（訊息上有按鈕讓本人選）"
            api.send_message(chat_id, AI_LINE + f"草稿 {x['id']} 建好了，還沒存進班表。{who_line}；月份：{x['month']}；"
                                                f"{len(cells)} 格。" + (f"\n提醒：{'；'.join(notes)}。" if notes else "")
                             + "\n要使用者本人按訊息上的「存起來」才會存；你不能替他存。請他對照原圖。")

    def commit(d, x, ts):
        """存進班表 → (True, 存好的那句話, None)；跟本人看到的預覽不一樣了 → 不存，(False, 新的預覽, 按鈕)。"""
        p = by_id(d, x.get("who"))
        if p is None:
            raise Oops("這份草稿還沒指定是誰的")
        if x.get("seen") != digest(d, x):
            text, markup = render(d, x)
            return False, CHANGED + text, markup
        ym, cells = parse_month(x["month"]), list(x["cells"])
        store_roster(d, p, ym, cells, dict(x.get("shifts") or {}), x.get("src") or "photo", ts)
        d["drafts"] = [y for y in d["drafts"] if y["id"] != x["id"]]
        return True, (f"✅ 存好了：{p['name']} · {ym[0]} 年 {ym[1]} 月的班表（{len(cells)} 格）\n"
                      f"之後問 {cmd} {p['name']} <哪天> 就會照這份回答；有錯用 {cmd}_swap 改一天。"), None

    def roster_ok_(api, chat_id, user, values):
        human_only(api)
        today, ts = today_ts()
        did = (values.get("id") or "").strip()
        who_text = (values.get("who") or "").strip()

        def change(d):
            x = next((y for y in d["drafts"] if y["id"] == did), None)
            if x is None:
                raise Oops(f"找不到草稿「{did[:10]}」（可能過期了、被擠掉了，或已經存過）")
            if who_text:
                p = need(d, who_text)
                x["who"] = p["id"]
            if by_id(d, x.get("who")) is None:
                raise Oops(f"這份草稿還沒指定是誰的：{cmd}_roster_ok {did} <名字>")
            return commit(d, x, ts)

        _saved, text, markup = mutate(user, change)
        api.send_message(chat_id, text, reply_markup=markup)

    def roster_drop_(api, chat_id, user, values):
        did = (values.get("id") or "").strip()

        def change(d):
            if not any(y["id"] == did for y in d["drafts"]):
                raise Oops(f"找不到草稿「{did[:10]}」")
            d["drafts"] = [y for y in d["drafts"] if y["id"] != did]

        mutate(user, change)
        api.send_message(chat_id, f"🗑 草稿 {did} 丟掉了，沒有存。")

    def on_button(api, cb):
        """〔存起來〕〔不要〕〔選人〕：綁在只給本人的 roster_ok 上（SYNOX 先檢查按的人有沒有 roster_ok 的權限）。"""
        user = cb.clicker_id
        parts = cb.data[len(PREFIX):].split(":")
        if len(parts) < 3:
            api.answer_callback_query(cb.cq_id, text="看不懂這顆按鈕")
            return
        did, nonce, act = parts[0], parts[1], ":".join(parts[2:])
        _today, ts = today_ts()

        def change(d):
            x = next((y for y in d["drafts"] if y["id"] == did and y.get("nonce") == nonce), None)
            if x is None:
                return "gone", None
            if act == "drop":
                d["drafts"] = [y for y in d["drafts"] if y["id"] != did]
                return "dropped", did
            if act.startswith("who:"):
                if by_id(d, act[4:]) is None:
                    return "nobody", None if by_id(d, x.get("who")) else (preview(d, x), who_buttons(d, x))
                x["who"] = act[4:]
                return "who", render(d, x)
            if act == "ok":
                if by_id(d, x.get("who")) is None:
                    return "needwho", None
                saved, text, markup = commit(d, x, ts)
                return ("saved", text) if saved else ("changed", (text, markup))
            return "bad", None

        try:
            what, data = mutate(user, change)
        except Oops as e:
            api.answer_callback_query(cb.cq_id, text=str(e)[:180])
            return
        if what == "gone":
            api.answer_callback_query(cb.cq_id, text="這份草稿已經不在了（過期、被擠掉，或已經存過）")
            api.remove_buttons(cb.chat_id, cb.message_id)
        elif what == "dropped":
            api.answer_callback_query(cb.cq_id, text="丟掉了")
            api.remove_buttons(cb.chat_id, cb.message_id)
            api.send_message(cb.chat_id, f"🗑 草稿 {data} 丟掉了，沒有存。")
        elif what == "nobody" and data is None:
            api.answer_callback_query(cb.cq_id, text="這個人已經刪掉了")
        elif what in ("who", "changed", "nobody"):
            api.answer_callback_query(cb.cq_id, text={"who": None, "changed": "還沒存：內容改過，請再看一次",
                                                      "nobody": "這個人已經刪掉了，請選別人"}[what])
            text, markup = data
            edit = getattr(api, "edit_message_text", None)
            done = edit(cb.chat_id, cb.message_id, text, reply_markup=markup) if callable(edit) and cb.message_id else {"ok": False}
            if isinstance(done, dict) and done.get("ok") is False:
                api.remove_buttons(cb.chat_id, cb.message_id)
                api.send_message(cb.chat_id, text, reply_markup=markup)
        elif what == "needwho":
            api.answer_callback_query(cb.cq_id, text="先選這是誰的班表")
        elif what == "saved":
            api.answer_callback_query(cb.cq_id, text="存好了")
            api.remove_buttons(cb.chat_id, cb.message_id)
            api.send_message(cb.chat_id, data)
        else:
            api.answer_callback_query(cb.cq_id, text="看不懂這顆按鈕")

    # ── 刪 ────────────────────────────────────────────────────────────

    def person_rm_(api, chat_id, user, values):
        name = (values.get("name") or "").strip()

        def change(d):
            p = need(d, name)
            if p["id"] == ME:
                raise Oops("「我」不能刪；要全部清掉用 " + cmd + "_forget（只有本人）")
            d["people"] = [q for q in d["people"] if q["id"] != p["id"]]
            d["drafts"] = [x for x in d["drafts"] if x.get("who") != p["id"]]
            return p["name"], [x["id"] for x in d["drafts"] if x.get("who") is None]

        gone, loose = mutate(user, change)
        more = f"\n還有沒指定是誰的草稿：{'、'.join(loose)}；是他的就用 {cmd}_roster_drop 丟掉" if loose else ""
        api.send_message(chat_id, f"🗑 刪掉了：{gone}（班別、月班表、單日調整、指到他的草稿一起刪）{more}")

    def forget_(api, chat_id, user, values):
        human_only(api)
        store(user).save({}, key=GOV_KEY)
        store(user).save({})
        api.send_message(chat_id, "🧹 全部清掉了：設定、所有人、班表、草稿、政府日曆的快取。")

    # ── 掛指令 ─────────────────────────────────────────────────────────

    who_f = Field("who", "誰（不寫＝我；全部＝每個人）", check=kit.checks.max_len(60))
    kit.command(g, "day", run(day_), "某一天要不要上班（不寫誰＝我、不寫哪天＝今天）", default=True, positional=2,
                usage="[誰] [哪天]（例：明天、伴侶 週六、全部）",
                fields=[who_f, Field("date", "哪一天（今天、明天、週五、12/25、2026-12-25…；不寫＝今天）", check=kit.checks.max_len(60))])
    kit.command(g, "week", run(week_), "從某天起七天，一天一行（全部＝每個人一欄）", positional=2,
                usage="[誰] [從哪天]",
                fields=[who_f, Field("date", "從哪一天起（不寫＝今天）")])
    kit.command(g, "month", run(month_), "一個人一個月，排成月曆", positional=2, usage="[誰] [YYYY-MM]",
                fields=[Field("who", "誰（不寫＝我）"), Field("month", "哪個月（YYYY-MM、12月、這個月、下個月；不寫＝這個月）")])
    kit.command(g, "people", run(people_), "列出記了哪些人與各自的基本規則；寫名字＝那個人的設定", positional=1,
                usage="[名字]", fields=[Field("name", "名字（不寫＝列出全部）")])
    kit.command(g, "source", run(source_), "政府日曆的來源、授權、公布到哪一年、快取狀態（更新＝馬上重新確認）",
                positional=1, usage="[更新]", fields=[Field("action", "寫「更新」＝馬上重新確認（會連網）")])
    kit.command(g, "person", run(person_), "加一個人，或改他的基本規則、提醒、別名、暱稱", effect=WRITE, positional=2,
                usage="<名字> [規則]（規則：政府／私人／每週／循環／月班表）",
                fields=[Field("name", "名字（暱稱，12 字內；別寫真名）", required=True),
                        Field("base", "基本規則：政府、私人（只認週末與國定假日）、每週、循環、月班表"),
                        Field("remind", "特殊日子提醒「私人公司可能不同」：開／關"),
                        Field("alias", "加一個別名（清掉＝全部拿掉）"),
                        Field("rename", "改成這個暱稱")])
    kit.command(g, "weekly", run(weekly_), "設固定每週（週一到週日七個代號），基本規則改成每週", effect=WRITE,
                positional=2, usage="<誰> <週一到週日七個代號>",
                fields=[Field("who", "誰", required=True), Field("week", "週一到週日七個代號（用空白隔開）", required=True),
                        Field("holidays", "國定假日：照常（照每週）／放假")])
    kit.command(g, "pattern", run(pattern_), "設輪班循環，基本規則改成循環", effect=WRITE, positional=2,
                usage="<誰> <循環> [起點]（例：伴侶 做二休二 12/1）",
                fields=[Field("who", "誰", required=True),
                        Field("cycle", "一輪的代號（用空白隔開），或 做二休二、做四休二、做五休二、四班二輪；後面可以接起點", required=True),
                        Field("start", "第一格落在哪一天（不寫＝今天）"),
                        Field("pos", "今天是一輪裡的第幾格（跟 start 二選一）")])
    kit.command(g, "shift", run(shift_), "定義或改一個班別代號（休、上班、或幾點到幾點）", effect=WRITE, positional=4,
                usage="<誰> <代號> <休｜上班｜時間｜刪掉> [名稱]（例：伴侶 夜 22:00-06:00 大夜）",
                fields=[Field("who", "誰", required=True), Field("code", "代號（班表上印的字，1～6 字）", required=True),
                        Field("time", "休、上班、時間（07:00-15:00、22:00-06:00、前晚23:00-07:00），或 刪掉", required=True),
                        Field("name", "給人看的名稱（8 字內，可以不寫）")])
    kit.command(g, "swap", run(swap_), "某一天改成別的：請假、換班、加班；還原＝拿掉調整", effect=WRITE, positional=3,
                usage="<誰> <哪天> <改成什麼｜還原>（例：我 12/24 休）",
                fields=[Field("who", "誰", required=True), Field("date", "哪一天", required=True),
                        Field("to", "改成什麼代號（休、上班、早…），或 還原", required=True),
                        Field("kind", "種類：休假／換班／加班（不寫自己判斷）")])
    kit.command(g, "roster", run(roster_), "本人直接存一個月的班表（清掉＝刪掉那個月的）", effect=WRITE, positional=3,
                usage="<誰> <YYYY-MM> <每一天…>（例：伴侶 2026-12 1:早 2:早 3-4:休）",
                fields=[Field("who", "誰", required=True), Field("month", "哪個月（YYYY-MM）", required=True),
                        Field("days", "每一天：照順序（早 早 休 …）或寫日期（1:早 3-4:休）；清掉＝刪掉那個月", required=True),
                        Field("legend", "班表上的圖例（A=07:00-15:00 早班; 例=休）")])
    kit.command(g, "roster_draft", run(roster_draft_), "交一份月班表草稿：排成月曆、帶按鈕給本人確認（不會直接存）",
                effect=WRITE, positional=3, usage="<誰> <YYYY-MM> <每一天…>",
                fields=[Field("who", "誰的班表（使用者說了才填；不知道就不填，會用按鈕問本人）"),
                        Field("month", "哪個月（YYYY-MM）", required=True),
                        Field("days", "那一列每一天的代號：照順序或寫日期（1:早 3-4:休）；看不清楚寫 ?、空白格寫 空",
                              required=True),
                        Field("legend", "班表上真的印了的圖例（A=07:00-15:00 早班; 例=休）"),
                        Field("unsure", "看不清楚的日子（用空白隔開的數字，例 7 19）")])
    ok_node = kit.command(g, "roster_ok", run(roster_ok_), "把草稿存進班表（按〔存起來〕就是這個）", effect=WRITE, positional=2,
                usage="<草稿> [誰]", fields=[Field("id", "草稿編號（例 d3）", required=True), Field("who", "誰的班表")])
    kit.command(g, "roster_drop", run(roster_drop_), "丟掉一份草稿", effect=WRITE, positional=1, usage="<草稿>",
                fields=[Field("id", "草稿編號（例 d3）", required=True)])
    kit.command(g, "set", run(set_), "看或改設定（颱風提示 開｜關）", effect=WRITE, positional=2, usage="[鍵] [值]",
                fields=[Field("key", "設定的鍵（颱風提示）"), Field("value", "開／關")])
    kit.command(g, "person_rm", run(person_rm_), "刪一個人與他的全部資料（班別、月班表、單日調整、草稿）",
                effect=DANGER, positional=1, usage="<名字>", fields=[Field("name", "名字", required=True)])
    kit.command(g, "forget", run(forget_), "全部清掉：設定、所有人、草稿、政府日曆快取（只有本人）", effect=DANGER,
                ai=False)
    try:
        app.registry.bind_callback(PREFIX, ok_node.path, on_button)
    except ValueError:
        pass                        # pack reload：舊的前綴還綁著（SYNOX 已知限制），沿用舊的那一個
