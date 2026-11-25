# -*- coding: utf-8 -*-
"""Phase 3D：② 編輯／① 隨手寫分頁的「就地預覽」（app/js/preview.js）靠什麼資料畫、以及「勾選題只畫選到的」規則。

就地預覽是前端（瀏覽器）用 DOM 畫的，headless 測不到實際畫面；這裡鎖住它依賴的兩件事：
1. 引擎自己的 render（engine/document.py build_document）對「N 選 2」的勾選題會給出 N 個 chip、剛好 2 個 selected——
   preview.js 就是照這個語意「只畫 selected 的、沒選到的收進「＋(N−2)」」。
2. 畫面的讀（show／blocks／preview）確實把前端畫圖需要的結構攤出來：
   show 的積木實例帶答案（選到哪幾個 id）、blocks 給那一題的全部選項（算得出「＋N」的 N）、preview 列出帶編號的塊。
全部用假資料。"""

import importlib
import os

import pytest

from conftest import PACKS, load_module
from isdtelekit.testing import OWNER_ID

PREVIEW_JS = os.path.join(PACKS, "diary", "app", "js", "preview.js")

M = load_module("diary")
PKG = M.__name__
DOC = importlib.import_module(PKG + ".engine.document")
TPL = importlib.import_module(PKG + ".engine.templates")


def test_multichoice_render_marks_only_selected():
    """N 選 2：build_document 給 N 個 chip、剛好 2 個 selected、順序照選項——preview.js「只畫選到的＋＋N」的依據。"""
    from datetime import date

    opts = [TPL.Option(id=f"o{i}", label=f"選項{i}") for i in range(5)]
    f = TPL.TField(id="q", label="挑兩三個", kind="multi_choice", options=opts)
    sec = TPL.Section(id="b", title="那一塊", color="#b5623c", fields=[f])
    t = TPL.Template(id="x", name="測試組合", sections=[sec])
    e = DOC.Entry(id=1, entry_date=date(2026, 1, 2), template_id="x", answers={"q": ["o0", "o2"]})

    rd = DOC.build_document(e, t)
    rf = rd.sections[0].fields[0]
    assert len(rf.chips) == 5, "勾選題要帶全部選項（前端才算得出沒選到的有幾個）"
    assert sum(1 for c in rf.chips if c.selected) == 2
    assert [c.label for c in rf.chips if c.selected] == ["選項0", "選項2"]
    assert rf.is_empty is False
    # preview.js 畫「選到的」2 個、把沒選到的 3 個收進「＋3」
    assert sum(1 for c in rf.chips if not c.selected) == 3


def test_unanswered_multichoice_is_empty_and_dropped():
    """一題都沒選＝is_empty（drop_empty 會丟掉）；preview.js 也一樣不畫這一題。"""
    from datetime import date

    opts = [TPL.Option(id="a", label="甲"), TPL.Option(id="b", label="乙")]
    f = TPL.TField(id="q", label="挑", kind="multi_choice", options=opts)
    sec = TPL.Section(id="b", title="塊", fields=[f])
    t = TPL.Template(id="x", name="X", sections=[sec])
    e = DOC.Entry(id=1, entry_date=date(2026, 1, 2), template_id="x", answers={})
    rd = DOC.build_document(e, t)
    assert rd.sections == [], "整塊只有一個沒答的勾選題時應被 drop_empty 丟掉"


# ── Gate 3 修正：就地預覽的結語抬頭用這一篇真正的 closing_label，不再寫死「給主的話」 ──────────
def test_preview_closing_label_uses_entry_not_constant():
    """preview.js 的 buildDoc 以前 ship `closing_label: DEFAULT_CLOSING_LABEL`，右欄預覽永遠印「給主的話」，
    即使這一篇的組合其實是「寫給自己的話」。修正後要讀 entry.closing_label（退回常數只當預設）。
    就地預覽是瀏覽器 DOM 畫的，headless 測不到畫面，所以鎖原始碼：引用了 entry.closing_label、
    而且不再有「不帶 entry 退路、直接 ship 常數」的那一行。"""
    src = open(PREVIEW_JS, encoding="utf-8").read()
    assert "entry.closing_label" in src, "buildDoc 要讀 entry 自己的 closing_label"
    assert "closing_label: DEFAULT_CLOSING_LABEL" not in src, \
        "不可以再無條件 ship 常數當 closing_label（要 (entry && entry.closing_label) || DEFAULT_CLOSING_LABEL）"
    # 常數本身還在（當真的沒有 closing_label 時的預設）
    assert "DEFAULT_CLOSING_LABEL" in src


# ── 畫面讀的路徑：前端畫就地預覽要的資料真的讀得到 ──────────────────────────────

def _unwrap(resp):
    status, body = resp
    if isinstance(body, dict) and body.get("ok") is True and "data" in body:
        return status, body["data"]
    return status, body


@pytest.fixture
def opened(synox_bot):
    from synox.web import apps
    from synox.web.apps.testing import AppClient, FakeListen

    bot = synox_bot("diary")
    manager = apps.of(bot.app)
    manager.listen = FakeListen()
    manager.start("diary", by=OWNER_ID, via="web")
    client = AppClient(manager, "diary")
    client.enter(client.open_from_console(OWNER_ID))
    return bot, client


def test_template_read_exposes_closing_label(opened):
    """就地預覽／② 編輯靠 `template`（或 `templates`）讀拿到組合自己的 closing_label 來補到 entry 上
    （show 不帶這個欄位）。鎖住這條資料路：template 讀要給得出 closing_label，而且不同組合真的不一樣。"""
    bot, client = opened
    status, tpls = _unwrap(client.read("templates"))
    assert status == 200
    labels = {}
    for t in tpls["templates"]:
        assert "closing_label" in t, t.get("id")
        labels[t["id"]] = t["closing_label"]
    # 單一組合的讀也帶 closing_label
    some_id = next(iter(labels))
    status, one = _unwrap(client.read("template", template=some_id))
    assert status == 200 and one["template"]["closing_label"] == labels[some_id]
    # 至少有一個組合的結語抬頭不是預設的「給主的話」——這正是以前被寫死蓋掉的情形
    assert any(v and v != "給主的話" for v in labels.values()), "應該有組合用自訂的結語抬頭"


def test_reads_expose_selected_ids_and_full_options(opened):
    """show 給選到的 id、blocks 給全部選項、preview 列出帶編號的塊——preview.js 畫「只畫選到的＋＋N」所需的全部資料。"""
    bot, client = opened

    # 今天先開一篇（jot），再加一塊有勾選題的積木（become-picture 的 quality 是 multi_choice）。假資料。
    status, _ = _unwrap(client.do("compose", {"template": "jot", "text": "今天去散步"}))
    assert status == 200
    status, added = _unwrap(client.do("block_add", {"block": "become-picture"}))
    assert status == 200, "block_add 沒走通：%r" % (added,)

    # 在那一塊的 quality 題選兩個（照 ② 編輯分頁送法：逗號接起來）。
    status, after = _unwrap(client.do("answer_set",
                                      {"no": "become-picture#1", "field": "quality", "value": "honest,gentle"}))
    assert status == 200, "answer_set 沒走通：%r" % (after,)

    # show：那一塊的實例帶著選到的兩個 id（前端畫「選到的」）。
    status, shown = _unwrap(client.read("show", date="today"))
    assert status == 200
    insts = shown["entries"][0]["instances"]
    bp = next(i for i in insts if i.get("block") == "become-picture")
    assert set(bp["answers"]["quality"]) == {"honest", "gentle"}

    # blocks：那一題的全部選項（前端算「＋N」的 N；要比選到的多）。
    status, blk = _unwrap(client.read("blocks", block="become-picture"))
    assert status == 200
    qfield = next(f for f in blk["block"]["fields"] if f["id"] == "quality")
    assert qfield["kind"] == "multi_choice"
    assert len(qfield["options"]) > 2, "全部選項要比選到的多，才有「＋N」可以展開"

    # preview：帶編號的塊清單（前端用來對紙色／版型，也是編號來源）。
    status, pv = _unwrap(client.read("preview", date="today"))
    assert status == 200 and pv["blocks"], "preview 要列出帶編號的塊"
    assert any(b.get("block") == "become-picture" for b in pv["blocks"])
    assert "theme" in pv and "layout" in pv
