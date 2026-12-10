"""測試用的假 xlsx：zipfile 寫幾個 XML（不用第三方套件），引擎與 SYNOX 那一層的測試共用。

字串放共用字串表、日期寫成序號（跟試算表軟體存的一樣）；命名空間用假的 urn（讀的那一邊不看命名空間）。
"""
from __future__ import annotations

import io
import zipfile
from datetime import date, datetime
from xml.sax.saxutils import escape

EPOCH = datetime(1899, 12, 30)


def serial(d) -> float:
    if isinstance(d, datetime):
        delta = d - EPOCH
        return delta.days + delta.seconds / 86400
    return (d - EPOCH.date()).days


def col_name(n: int) -> str:
    out = ""
    while n:
        n, r = divmod(n - 1, 26)
        out = chr(65 + r) + out
    return out


def make_xlsx(sheets: dict[str, list[list]], extra: dict[str, bytes] | None = None) -> bytes:
    """{工作表: [[列的值…]…]} → xlsx 的 bytes。字串放共用字串表，日期寫成序號（跟試算表軟體存的一樣）。"""
    shared: list[str] = []

    def cell(r, c, v):
        ref = f"{col_name(c)}{r}"
        if v is None:
            return ""
        if isinstance(v, (date, datetime)):
            v = serial(v)
        if isinstance(v, bool):
            return f'<c r="{ref}" t="b"><v>{int(v)}</v></c>'
        if isinstance(v, (int, float)):
            return f'<c r="{ref}"><v>{v}</v></c>'
        if v not in shared:
            shared.append(v)
        return f'<c r="{ref}" t="s"><v>{shared.index(v)}</v></c>'

    files = {}
    names = list(sheets)
    for i, name in enumerate(names, start=1):
        rows = "".join(f'<row r="{r}">' + "".join(cell(r, c, v) for c, v in enumerate(vals, start=1)) + "</row>"
                       for r, vals in enumerate(sheets[name], start=1))
        files[f"xl/worksheets/sheet{i}.xml"] = ('<worksheet xmlns="urn:test:main"><sheetData>' + rows
                                                + "</sheetData></worksheet>").encode()
    files["xl/workbook.xml"] = ('<workbook xmlns="urn:test:main" xmlns:r="urn:test:rel"><sheets>'
                                + "".join(f'<sheet name="{escape(n)}" sheetId="{i}" r:id="rId{i}"/>'
                                          for i, n in enumerate(names, start=1))
                                + "</sheets></workbook>").encode()
    files["xl/_rels/workbook.xml.rels"] = ('<Relationships xmlns="urn:test:pkg">'
                                           + "".join(f'<Relationship Id="rId{i}" Target="worksheets/sheet{i}.xml"/>'
                                                     for i in range(1, len(names) + 1))
                                           + "</Relationships>").encode()
    files["xl/sharedStrings.xml"] = ('<sst xmlns="urn:test:main">' + "".join(f"<si><t>{escape(s)}</t></si>" for s in shared)
                                     + "</sst>").encode()
    files.update(extra or {})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()
