"""讀 xlsx 檔的**儲存格的值**（只用標準函式庫：zipfile＋xml.etree；不算公式、不讀樣式、不寫檔）。

試算表存檔時每一格公式的結果也會存一份（<v>），這裡只讀那一份。日期在檔裡是數字（1900 系統的序號），
要當日期讀的地方用 `as_date()` 換（這個檔不猜哪一格是日期）。

防怪檔（R5）：檔案本身、解開後的總大小、工作表數、格子數都有上限；XML 裡有 DOCTYPE／ENTITY 就拒絕
（不讓實體展開炸記憶體）；讀不懂一律回白話的錯。內容由呼叫端讀好傳進來（statements/files.py），這裡不碰檔案。

    book = load(data)                  # bytes → Workbook
    book.sheetnames                    # ["記帳", ...]
    ws = book["記帳"]                  # Sheet：ws.cell(列, 欄).value、ws.max_row、ws.max_column、ws.title
    ws.rows(min_row=2)                 # 每一列的值（tuple，從第 1 欄起）
"""
from __future__ import annotations

import io
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from typing import Any

from ..errors import InvalidInput

MAX_FILE = 5 * 1024 * 1024                 # 檔案最大 5MB（跟對帳單一樣）
MAX_UNZIPPED = 60 * 1024 * 1024            # 解開後全部加起來最多 60MB
MAX_SHEETS = 60
MAX_CELLS = 400_000
REF = re.compile(r"^([A-Z]{1,3})(\d{1,7})$")
EPOCH = (1899, 12, 30)                      # 1900 系統的第 0 天（含當年把 1900 當閏年的那一天）
UNSAFE = (b"<!DOCTYPE", b"<!ENTITY")
SERIAL_LOW, SERIAL_HIGH = 20000, 80000      # 當日期讀的序號範圍（約 1954～2119）：範圍外的數字（合計、金額）不當日期


class Cell:
    __slots__ = ("row", "column", "value")

    def __init__(self, row: int, column: int, value: Any):
        self.row, self.column, self.value = row, column, value

    @property
    def coordinate(self) -> str:
        return f"{letters(self.column)}{self.row}"


class Sheet:
    def __init__(self, title: str, cells: dict[tuple[int, int], Any]):
        self.title = title
        self._cells = cells
        self.max_row = max((r for r, _c in cells), default=0)
        self.max_column = max((c for _r, c in cells), default=0)

    def cell(self, row: int, column: int) -> Cell:
        return Cell(row, column, self._cells.get((row, column)))

    def rows(self, min_row: int = 1, max_row: int | None = None) -> list[tuple]:
        last = self.max_row if max_row is None else min(max_row, self.max_row)
        return [tuple(self._cells.get((r, c)) for c in range(1, self.max_column + 1)) for r in range(min_row, last + 1)]

    def cells(self, min_row: int = 1, max_row: int | None = None) -> list[Cell]:
        """有值的格子，照列、欄的順序。"""
        last = self.max_row if max_row is None else max_row
        return [Cell(r, c, v) for (r, c), v in sorted(self._cells.items()) if min_row <= r <= last]


class Workbook:
    def __init__(self, sheets: list[Sheet]):
        self._sheets = sheets
        self.sheetnames = [s.title for s in sheets]

    def __contains__(self, name: str) -> bool:
        return name in self.sheetnames

    def __getitem__(self, name: str) -> Sheet:
        for s in self._sheets:
            if s.title == name:
                return s
        raise KeyError(name)


def letters(column: int) -> str:
    out = ""
    while column:
        column, rest = divmod(column - 1, 26)
        out = chr(65 + rest) + out
    return out


def _column(text: str) -> int:
    n = 0
    for ch in text:
        n = n * 26 + ord(ch) - 64
    return n


def as_date(value: Any) -> date | None:
    """一格的值 → 日期（序號、datetime、date、「2030/1/5」「2030-01-05」）；不是日期回 None。
    檔裡的日期是序號（數字）：只有 SERIAL_LOW～SERIAL_HIGH 的數字當日期，其他數字不是。"""
    stamp = as_datetime(value)
    return stamp.date() if stamp else None


def as_datetime(value: Any) -> datetime | None:
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    if isinstance(value, (int, float)) and not isinstance(value, bool) and SERIAL_LOW <= value < SERIAL_HIGH:
        return datetime(*EPOCH) + timedelta(days=float(value))
    m = re.match(r"^\s*(\d{4})[/-](\d{1,2})[/-](\d{1,2})(?:\s+(\d{1,2}):(\d{2}))?", str(value or ""))
    if m:
        try:
            return datetime(int(m[1]), int(m[2]), int(m[3]), int(m[4] or 0), int(m[5] or 0))
        except ValueError:
            return None
    return None


def _xml(zf: zipfile.ZipFile, name: str) -> ET.Element:
    data = zf.read(name)
    upper = data.upper()
    if any(word in upper for word in UNSAFE):
        raise InvalidInput("這個 xlsx 裡有不安全的內容（DOCTYPE／ENTITY），不讀")
    try:
        return ET.fromstring(data)
    except ET.ParseError:
        raise InvalidInput("這個 xlsx 壞掉了（裡面的 XML 讀不懂）", hint="用試算表軟體重新存一次") from None


def _local(tag: str) -> str:
    """{命名空間}名字 → 名字（只看元素自己的名字，不管命名空間）。"""
    return tag.rsplit("}", 1)[-1]


def _all(node: ET.Element, name: str) -> list[ET.Element]:
    return [e for e in node.iter() if _local(e.tag) == name]


def _child(node: ET.Element, name: str) -> ET.Element | None:
    return next((e for e in node if _local(e.tag) == name), None)


def _attr(node: ET.Element, name: str) -> str | None:
    """屬性（不管命名空間前綴：r:id 也是 id）。"""
    for key, value in node.attrib.items():
        if _local(key) == name:
            return value
    return None


def _shared(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    root = _xml(zf, "xl/sharedStrings.xml")
    return ["".join(t.text or "" for t in _all(si, "t")) for si in root if _local(si.tag) == "si"]


def _value(c: ET.Element, shared: list[str]) -> Any:
    kind = c.get("t", "n")
    if kind == "inlineStr":
        return "".join(t.text or "" for t in _all(c, "t"))
    v = _child(c, "v")
    if v is None or v.text is None:
        return None
    text = v.text
    if kind == "s":
        i = int(text)
        return shared[i] if 0 <= i < len(shared) else None
    if kind == "b":
        return text == "1"
    if kind in ("str", "e"):
        return text if kind == "str" else None            # 公式算出來的字；錯誤值（#N/A…）當成空的
    try:
        n = float(text)
    except ValueError:
        return text
    return int(n) if n.is_integer() and "." not in text and "E" not in text.upper() else n


def load(data: bytes) -> Workbook:
    """bytes → Workbook（只有值）。不是 xlsx、太大、怪檔都丟 InvalidInput。"""
    if len(data) > MAX_FILE:
        raise InvalidInput("檔案太大（超過 5MB）")
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise InvalidInput("這不是 xlsx 檔", hint="要是試算表軟體存的 xlsx 格式") from None
    with zf:
        infos = zf.infolist()
        if sum(i.file_size for i in infos) > MAX_UNZIPPED:
            raise InvalidInput("這個 xlsx 解開之後太大，不讀")
        names = {i.filename for i in infos}
        if "xl/workbook.xml" not in names:
            raise InvalidInput("這不是 xlsx 檔（裡面沒有活頁簿）")
        shared = _shared(zf)
        wb = _xml(zf, "xl/workbook.xml")
        rels = {}
        if "xl/_rels/workbook.xml.rels" in names:
            for r in _all(_xml(zf, "xl/_rels/workbook.xml.rels"), "Relationship"):
                target = r.get("Target", "")
                rels[r.get("Id")] = target.lstrip("/") if target.startswith("/") else "xl/" + target
        sheets, total = [], 0
        entries = _all(wb, "sheet")
        if len(entries) > MAX_SHEETS:
            raise InvalidInput(f"工作表太多（超過 {MAX_SHEETS} 張）")
        for i, s in enumerate(entries, start=1):
            target = rels.get(_attr(s, "id") if s.get("id") is None else s.get("id"), f"xl/worksheets/sheet{i}.xml")
            if target not in names:
                continue
            cells: dict[tuple[int, int], Any] = {}
            for c in _all(_xml(zf, target), "c"):
                m = REF.match(c.get("r", ""))
                if not m:
                    continue
                value = _value(c, shared)
                if value is None or value == "":
                    continue
                cells[(int(m[2]), _column(m[1]))] = value
                total += 1
                if total > MAX_CELLS:
                    raise InvalidInput("這個 xlsx 的格子太多，不讀")
            sheets.append(Sheet(s.get("name", f"Sheet{i}"), cells))
    return Workbook(sheets)
