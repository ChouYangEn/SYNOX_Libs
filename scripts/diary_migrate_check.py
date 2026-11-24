# -*- coding: utf-8 -*-
"""日記搬家的安全網：原本每日日記程式的「匯出全部」JSON → 匯入 packs/diary → 兩邊各畫一次 → 逐篇比對。

    <SYNOX 的 Python> scripts/diary_migrate_check.py <匯出檔.json> [--show-diff] [--json]

做的事（全在記憶體裡，不連網、不開埠、不叫 AI、不寫任何檔、不碰任何真的日記本）：
1. 讀匯出檔，確認 packs/diary 認得它（pack 的 is_export，跟匯入指令同一條規則）。
2. 「來源那邊」：直接從匯出檔的每一列（entries[i]）用匯出檔自己的題組與版型畫出 純文字／HTML 頁面／卡片 SVG。
3. 「匯入那邊」：把整個匯出檔交給 pack 匯入的程式（Book.import_all，就是 `import` 指令用的那個），
   再把存進去的每一篇用同樣的方式畫出來。
4. 逐篇比：兩邊一樣＝MATCH；畫出來不一樣＝DIFF（指出哪一種輸出、加 --show-diff 看第一個不一樣的地方）；
   匯入時被跳過的＝SKIPPED_EXPECTED（來源本來就讀不懂、或同日期同標題同題組重複的算「預期內」，
   來源讀得懂卻沒進來的算 DIFF）。
結束碼：0＝每一篇都一致（預期內跳過的不算錯）；1＝有 DIFF；2＝檔案打不開或不是匯出檔。

這只驗證「舊匯出 → 現在這版日記」的來回，是搬家前的保險；之後換成區塊模型時，同一支腳本還能拿來當基準。
用真資料時，自己的檔放在 repo 以外；預設輸出只印篇號、日期、題組 id 與「一致／不一致」，
不印日記內容（--show-diff 才會印第一個不一樣的那一行，自己斟酌）。
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
from datetime import date, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import _synox  # noqa: E402

PACK_FILE = os.path.join(os.path.dirname(HERE), "packs", "diary", "pack.py")
CONTENT = os.path.join(os.path.dirname(HERE), "packs", "diary", "content")


def load_pack():
    """照 SYNOX loader 的方式載入 packs/diary（pack.json python.package=true：pack.py 是薄入口，用相對 import 找 engine/、bridge/）：
    以套件載入（submodule_search_locations 指到工具資料夾、先放進 sys.modules 再執行），不寫 .pyc。"""
    _synox.ensure()
    name = "synoxlibs_diary_migrate_check"
    for stale in [n for n in sys.modules if n == name or n.startswith(name + ".")]:
        del sys.modules[stale]
    spec = importlib.util.spec_from_file_location(name, PACK_FILE, submodule_search_locations=[os.path.dirname(PACK_FILE)])
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    before = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        with open(PACK_FILE, "rb") as f:
            exec(compile(f.read(), PACK_FILE, "exec"), module.__dict__)
    finally:
        sys.dont_write_bytecode = before
    return module


class MemStore:
    """pack.store 的記憶體版（存的時候真的轉一次 JSON）。"""

    def __init__(self):
        self.data = {}

    def load(self, default=None, key=None):
        raw = self.data.get(key)
        return default if raw is None else json.loads(raw)

    def save(self, data, key=None):
        self.data[key] = json.dumps(data, ensure_ascii=False)


def first_diff(a: str, b: str) -> str:
    la, lb = a.splitlines(), b.splitlines()
    for i in range(max(len(la), len(lb))):
        x = la[i] if i < len(la) else "<no line>"
        y = lb[i] if i < len(lb) else "<no line>"
        if x != y:
            return f"line {i + 1}: source {x[:80]!r} != imported {y[:80]!r}"
    return "(only trailing newline differs)"


def source_entry(M, raw, index):
    """匯出檔的一列 → Entry；讀不懂就丟例外（跟 pack 匯入「讀不懂就跳過」同一個標準）。"""
    if not isinstance(raw, dict):
        raise ValueError("row is not an object")
    day = date.fromisoformat(str(raw["entry_date"]))
    if not isinstance(raw.get("template_id"), str) or not raw["template_id"]:
        raise ValueError("template_id")
    for k in ("answers", "field_colors", "provenance"):
        if raw.get(k) is not None and not isinstance(raw[k], dict):
            raise ValueError(k)
    created = raw.get("created_at") or datetime(2026, 1, 1).isoformat(timespec="seconds")
    return M.Entry.from_row({**raw, "id": raw.get("id", index), "entry_date": day.isoformat(),
                             "created_at": created, "updated_at": raw.get("updated_at") or created})


def render_all(M, book, entry, template):
    doc = M.build_document(entry, template)
    return {"text": doc.to_plain_text(), "html": book.render_html(doc), "svg": M.render_document_svg(doc)}


def build_source_book(M, document):
    """來源那邊的日記本：內建內容＋匯出檔自己帶的題組與版型（不經 import_all，獨立做一遍）。"""
    book = M.Book(MemStore(), M.Content(CONTENT))
    templates = {}
    for raw in document.get("templates") or []:
        try:
            t = M.parse_template(raw)
            templates[t.id] = t
        except (ValueError, KeyError, TypeError):
            continue
    for layout in document.get("layouts") or []:
        if isinstance(layout, dict) and layout.get("id") and isinstance(layout.get("html"), str):
            meta = layout["meta"] if isinstance(layout.get("meta"), dict) else {}
            book.setup["layouts"][layout["id"]] = {"html": layout["html"], "meta": meta}
    return book, templates


def check(document: dict, show_diff: bool = False) -> dict:
    M = load_pack()
    if not M.is_export(document):
        raise ValueError("not an export-all file (format must end in .export, version 1, "
                         "and at least one of entries/templates/layouts must be a list)")
    rows = list(document.get("entries") or [])
    src_book, src_templates = build_source_book(M, document)

    src = []                                    # (row index, Entry or None, error or None)
    for i, raw in enumerate(rows):
        try:
            src.append((i, source_entry(M, raw, i + 1), None))
        except (KeyError, ValueError, TypeError) as e:
            src.append((i, None, f"{type(e).__name__}: {e}"))

    imp_book = M.Book(MemStore(), M.Content(CONTENT))
    counts = imp_book.import_all(document, replace=False)       # pack 真正的匯入程式（schema 2：一天一篇、積木實例）
    pool = {}
    for row in imp_book.list_days(limit=100_000):               # 現在回的是 schema 2 的 row（dict）
        pool.setdefault((row.get("entry_date"), row.get("title", ""), row.get("template_id")), []).append(row)

    def _flat_values(entry):
        out = []
        for v in (entry.answers or {}).values():
            out.extend(str(x) for x in v) if isinstance(v, list) else out.append(str(v))
        if entry.closing:
            out.append(str(entry.closing))
        return [v for v in out if v.strip()]

    results, seen = [], set()
    for i, entry, err in src:
        r = rows[i] if isinstance(rows[i], dict) else {}
        label = {"row": i, "date": r.get("entry_date"), "template": r.get("template_id")}
        if entry is None:
            results.append({**label, "status": "SKIPPED_EXPECTED",
                            "detail": f"source row unreadable ({err}); import skips it too"})
            continue
        key = (entry.entry_date.isoformat(), entry.title, entry.template_id)
        mates = pool.get(key) or []
        if not mates:
            if key in seen:
                results.append({**label, "status": "SKIPPED_EXPECTED",
                                "detail": "same date+title+template as an earlier row; merge rule skips it"})
            else:
                results.append({**label, "status": "DIFF", "detail": "readable in source but missing after import"})
            continue
        seen.add(key)
        got = mates.pop(0)
        resolvable = entry.template_id in src_templates or src_book.get_template(entry.template_id) is not None
        i_doc = imp_book.render_day(got)                         # 匯入那邊：吃實例清單畫
        i_text = i_doc.to_plain_text()
        if not resolvable:
            # 題組已刪：降成純文字（§4.5），畫面跟 0.1.0 刻意不逐位元組一樣；只驗「內容有沒有留著」
            missing = [v for v in _flat_values(entry) if v not in i_text]
            res = {**label, "status": "EXPECTED_DEGRADE" if not missing else "DIFF"}
            if missing:
                res["detail"] = f"deleted-template entry lost content after degrade: {missing[:3]}"
            results.append(res)
            continue
        s_tpl = src_templates.get(entry.template_id) or src_book.get_template(entry.template_id)
        s_out = render_all(M, src_book, entry, s_tpl)
        i_out = {"text": i_text, "html": imp_book.render_html(i_doc), "svg": M.render_document_svg(i_doc)}
        bad = [k for k in ("text", "html", "svg") if s_out[k] != i_out[k]]
        res = {**label, "status": "DIFF" if bad else "MATCH",
               "outputs": {k: ("different" if k in bad else "same") for k in s_out}}
        if bad:
            res["detail"] = "; ".join(f"{k} differs" + (f" ({first_diff(s_out[k], i_out[k])})" if show_diff else "")
                                      for k in bad)
        results.append(res)
    return {"entries_in_file": len(rows), "import_counts": counts, "results": results,
            "matched": sum(r["status"] == "MATCH" for r in results),
            "diff": sum(r["status"] == "DIFF" for r in results),
            "degraded": sum(r["status"] == "EXPECTED_DEGRADE" for r in results),
            "skipped_expected": sum(r["status"] == "SKIPPED_EXPECTED" for r in results)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="export-all JSON -> import into packs/diary -> render both sides -> per-entry diff")
    ap.add_argument("export", help="the export-all JSON file")
    ap.add_argument("--show-diff", action="store_true", help="on DIFF, print the first differing line (shows some content)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv)
    try:
        with open(args.export, encoding="utf-8") as f:
            document = json.load(f)
    except (OSError, ValueError) as e:
        print(f"cannot read {args.export}: {e}", file=sys.stderr)
        return 2
    try:
        report = check(document, args.show_diff)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        c = report["import_counts"]
        print(f"export file: {report['entries_in_file']} entries; pack import: {c['entries']} imported, "
              f"{c['skipped_entries']} skipped, {c['templates']} templates, {c['layouts']} layouts")
        for r in report["results"]:
            print(f"  [{r['status']:<16}] entry #{r['row'] + 1}  {r['date']}  {r['template']}")
            if r["status"] != "MATCH" and r.get("detail"):
                print(f"      {r['detail']}")
        print(f"result: {report['matched']} matched, {report['diff']} differed, "
              f"{report['degraded']} degraded as expected, {report['skipped_expected']} skipped as expected "
              f"(compared: plain text / HTML page / card SVG)")
    return 1 if report["diff"] else 0


if __name__ == "__main__":
    sys.exit(main())
