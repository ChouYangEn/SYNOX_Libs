# -*- coding: utf-8 -*-
"""Phase 2A：積木／組合／實例的資料模型、內建內容、遷移。

這份測的是「新模型」那一面（舊的扁平畫法由 test_diary_parity.py 守）：
- 內建內容：127 積木（124＋3）、41 組合展開回舊題組都過 parse、對照表涵蓋 135 段落／379 題。
- **實例畫法逐位元組一致**：把每個內建題組的一份假答案，(a) 用舊的扁平方式畫、(b) 轉成實例再用 entry_to_document 畫，
  兩邊的純文字、卡片 SVG、4 版型 HTML 一個位元組都不差 → 「render 吃實例清單」沒有改變輸出。
- 遷移（CONTRACT 第 4 節）：一篇轉換後每一題都找得到（lossless）、一天多篇併成一篇、題組已刪降成純文字、形狀不對進 hidden kept。
全部用假資料。"""

import hashlib
import importlib
import json
import os

import pytest

from conftest import PACKS, ROOT, load_module

M = load_module("diary")
PKG = M.__name__
BL = importlib.import_module(PKG + ".engine.blocks")
CV = importlib.import_module(PKG + ".engine.convert")
VO = importlib.import_module(PKG + ".engine.vocab")
CONTENT = M.Content(os.path.join(PACKS, "diary", "content"))

ORIGINALS = json.load(open(os.path.join(ROOT, "tests", "fixtures", "diary_templates_v1_original.json"),
                            encoding="utf-8"))
LAYOUTS = ["letter", "ledger", "manuscript", "postcard"]


class MemStore:
    def __init__(self):
        self.data = {}

    def load(self, default=None, key=None):
        raw = self.data.get(key)
        return default if raw is None else json.loads(raw)

    def save(self, data, key=None):
        self.data[key] = json.dumps(data, ensure_ascii=False)


def book():
    return M.Book(MemStore(), CONTENT, seed=False)


def tpl(tid):
    return M.parse_template(CONTENT.templates()[tid])


def sha(t):
    return hashlib.sha256(t.encode("utf-8")).hexdigest()


# ── 內建內容 ─────────────────────────────────────────────────────────

def test_content_has_127_blocks_124_builtin_plus_3_generic():
    raws = CONTENT.blocks_raw()
    assert len(raws) == 127
    for g in ("note", "quote", "kept"):
        assert g in raws
    builtin = [b for b in raws if b not in ("note", "quote", "kept")]
    assert len(builtin) == 124


def test_all_blocks_load_and_option_refs_resolve():
    secs = CONTENT.block_sections()          # load_blocks 會解 {"set": id}；對不到會丟
    assert len(secs) == 127
    # 至少 thanks-list 與 passage-line 併過的積木在
    for b in ("thanks-list", "prayer-list", "notes-list", "passage-line", "capsule-thing", "peak", "valley"):
        assert b in secs


def test_all_41_composes_expand_and_parse():
    tpls = CONTENT.templates()
    assert len(tpls) == 41
    for tid, raw in tpls.items():
        t = M.parse_template(raw)            # 展開後的舊形狀要過 parse
        assert t.sections


def test_migrate_map_covers_every_section_and_field():
    mig = CONTENT.migrate()
    assert len(mig) == 41
    assert sum(len(v["blocks"]) for v in mig.values()) == 135
    assert sum(len(v["fields"]) for v in mig.values()) == 379


# ── 實例畫法逐位元組一致（最關鍵）───────────────────────────────────────

def _fake_flat(t):
    answers = {}
    for s in t.sections:
        for f in s.fields:
            if f.kind in ("choice", "scale"):
                answers[f.id] = f.options[0].id if f.options else ""
            elif f.kind == "multi_choice":
                answers[f.id] = [f.options[0].id, f.options[-1].id] if len(f.options) > 1 else \
                    ([f.options[0].id] if f.options else [])
            elif f.kind == "list":
                answers[f.id] = [f"假 {f.id} 甲", f"假 {f.id} 乙"]
            elif f.kind == "fill":
                n = (f.pattern or "{}").count("{}")
                answers[f.id] = [f"格{i}" for i in range(n)]
            else:
                answers[f.id] = f"假內容 {f.id}。"
    return {"id": 7, "entry_date": "2030-02-03", "title": "逐位元組測試",
            "template_id": t.id, "theme": "linen", "layout": "letter", "answers": answers,
            "closing": "最後一句假的結語。", "field_colors": {}, "provenance": {},
            "created_at": "2030-02-03T08:00:00", "updated_at": "2030-02-03T21:00:00"}


@pytest.mark.parametrize("tid", list(ORIGINALS))
def test_instance_render_is_byte_for_byte_identical_to_flat(tid):
    b = book()
    t = tpl(tid)
    row = _fake_flat(t)
    # (a) 舊扁平畫法
    secs = CONTENT.block_sections()
    mig = CONTENT.migrate().get(tid)
    # (b) 轉成實例，再用 entry_to_document
    conv = CV.convert_entry(row, mig, secs, closing_label=t.closing_label)
    for theme in ("letterpress", "linen", "midnight"):
        e_flat = M.Entry.from_row({**row, "theme": theme})
        d_flat = M.build_document(e_flat, t)
        d_inst = BL.entry_to_document({**conv, "theme": theme}, secs,
                                      template_name=t.name, closing_label=t.closing_label)
        assert d_inst.to_plain_text() == d_flat.to_plain_text(), tid
        assert d_inst.word_count == d_flat.word_count
        assert M.render_document_svg(d_inst, width=1080, paper="ruled") == \
            M.render_document_svg(d_flat, width=1080, paper="ruled"), tid
        for layout in LAYOUTS:
            df = M.build_document(M.Entry.from_row({**row, "theme": theme, "layout": layout}), t)
            di = BL.entry_to_document({**conv, "theme": theme, "layout": layout}, secs,
                                      template_name=t.name, closing_label=t.closing_label)
            assert b.render_html(di) == b.render_html(df), f"{tid}|{layout}|{theme}"


# ── 遷移（CONTRACT 第 4 節）─────────────────────────────────────────────

def test_convert_entry_is_lossless_every_old_answer_resolvable():
    """每一個舊答案都在新實例裡找得到（照對照表對回新題目 id；§4.3「一個字都不少」）。"""
    secs = CONTENT.block_sections()
    for tid in ("quick-checkin", "capsule", "peaks-valleys", "walk-with-jesus"):
        b = book()
        t = tpl(tid)
        row = _fake_flat(t)
        mig = CONTENT.migrate()[tid]
        conv = CV.convert_entry(row, mig, secs)
        # 把實例的答案照對照表的反向攤平，應該蓋回原本的每一個 key
        back = {}
        fields_map = mig["fields"]            # 舊 -> [i, 新]
        per_index = {}
        for old, (i, new) in fields_map.items():
            per_index.setdefault(i, {})[new] = old
        insts = [x for x in conv["instances"] if not x.get("hidden") and x["block"] != "kept"]
        for i, inst in enumerate(insts):
            for new, val in inst["answers"].items():
                old = per_index.get(i, {}).get(new)
                if old:
                    back[old] = val
        for k in row["answers"]:
            assert k in back, (tid, k)


def test_multi_entry_day_merges_into_one_nothing_dropped():
    secs = CONTENT.block_sections()
    b = book()
    t1 = tpl("jot")
    t2 = tpl("quick-checkin")
    r1 = _fake_flat(t1)
    r1.update(id=10, entry_date="2030-03-01", title="甲", closing="結語一")
    r2 = _fake_flat(t2)
    r2.update(id=13, entry_date="2030-03-01", title="乙", closing="結語二")
    c1 = CV.convert_entry(r1, CONTENT.migrate()["jot"], secs)
    c2 = CV.convert_entry(r2, CONTENT.migrate()["quick-checkin"], secs)
    merged = CV.merge_day([c2, c1])          # 故意亂序
    assert merged["id"] == 10                # 最小編號
    assert set(merged["merged_from"]) == {13}
    assert "甲" in merged["title"] and "乙" in merged["title"]
    # 兩篇的積木都在（jot 2 塊 + quick-checkin 3 塊）
    blocks_used = [i["block"] for i in merged["instances"]]
    assert blocks_used.count("notes-list") >= 1
    # 第二篇的結語變成一塊 note
    assert any(i["block"] == "note" and i.get("answers", {}).get("text") == "結語二" for i in merged["instances"])
    assert merged["closing"] == "結語一"


def test_unknown_template_degrades_to_plain_text_kept():
    secs = CONTENT.block_sections()
    row = {"id": 1, "entry_date": "2030-01-01", "template_id": "ghost-template",
           "title": "", "theme": "letterpress", "layout": "letter",
           "answers": {"foo": "一些字", "bar": ["甲", "乙"]}, "closing": "",
           "field_colors": {}, "provenance": {}, "created_at": "2030-01-01T00:00:00",
           "updated_at": "2030-01-01T00:00:00"}
    conv = CV.convert_entry(row, None, secs)
    assert len(conv["instances"]) == 1 and conv["instances"][0]["block"] == "kept"
    lines = conv["instances"][0]["answers"]["items"]
    assert any("foo：" in x for x in lines) and any("bar：甲" in x for x in lines)


def test_shape_wrong_answer_goes_to_hidden_kept():
    secs = CONTENT.block_sections()
    b = book()
    t = tpl("quick-checkin")
    row = _fake_flat(t)
    # wake 是 choice：塞一個不認得的選項 id
    row["answers"]["wake"] = "not-an-option"
    conv = CV.convert_entry(row, CONTENT.migrate()["quick-checkin"], secs)
    hidden = [i for i in conv["instances"] if i.get("hidden") and i["block"] == "kept"]
    assert any(any("wake：" in x for x in i["answers"]["items"]) for i in hidden)
