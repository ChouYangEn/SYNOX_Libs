# -*- coding: utf-8 -*-
"""packs/diary 跟原本的每日日記程式逐字一樣：純文字、四種版型的 HTML、卡片 SVG、挑題組、
命令列寫入的每一種合併情況。期望值是 scripts/dump_diary_parity.py 從原本的 Python 後端錄下來的（tests/fixtures/diary_parity.json）。"""

import hashlib
import json
import os
from datetime import datetime

import pytest

from conftest import PACKS, ROOT, load_module

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "diary_parity.json")
with open(FIXTURE, encoding="utf-8") as _f:
    FX = json.load(_f)

M = load_module("diary")
CONTENT = M.Content(os.path.join(PACKS, "diary", "content"))
ORIGINAL = FX["templates"]


class MemStore:
    def __init__(self):
        self.data = {}

    def load(self, default=None, key=None):
        raw = self.data.get(key)
        return default if raw is None else json.loads(raw)

    def save(self, data, key=None):
        self.data[key] = json.dumps(data, ensure_ascii=False)


def book():
    b = M.Book(MemStore(), CONTENT)
    # 只看原本那 21 個題組（之後加的新題組不影響比對）
    b.setup["hidden_templates"] = [t for t in CONTENT.templates() if t not in ORIGINAL]
    return b


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def entry_of(raw):
    return M.Entry.from_row({**raw, "created_at": raw["created_at"], "updated_at": raw["updated_at"]})


def test_original_templates_are_shipped_unchanged():
    assert set(ORIGINAL) <= set(CONTENT.templates())


@pytest.mark.parametrize("case", FX["renders"], ids=[c["name"] for c in FX["renders"]])
def test_renders_match_the_original(case):
    b = book()
    e = entry_of(case["entry"])
    t = b.get_template(case["template"]) if case["template"] else M.recovery_template(e)
    doc = M.build_document(e, t)
    assert doc.to_plain_text() == case["text"]
    assert doc.word_count == case["word_count"]
    for key, want in case["html"].items():
        layout, theme, gift, msg = key.split("|", 3)
        d = M.build_document(e.copy(layout=layout, theme=theme), t)
        page = b.render_html(d, gift_cover=gift == "1", gift_message=msg)
        full = FX["full"].get(f"{case['name']}|{key}")
        if full is not None:
            assert page == full
        assert sha(page) == want, key
    for key, want in case["svg"].items():
        paper, width = key.split("|")
        svg = M.render_document_svg(doc, width=int(width), paper=paper)
        full = FX["full"].get(f"{case['name']}|svg|{paper}|{width}")
        if full is not None:
            assert svg == full
        assert sha(svg) == want, key


def test_suggest_and_categories_match_the_original():
    b = book()
    rules = CONTENT.json("suggest.json", {})
    assert sha(json.dumps(rules, ensure_ascii=False, sort_keys=True)) == FX["rules_sha"]
    templates = b.all_templates()
    assert [t.id for t in templates] == ORIGINAL
    for case in FX["suggest"]:
        got = M.suggest(case["text"], templates, rules=rules, faith=case["faith"], default_id="three-lines", limit=5)
        assert got == case["result"], case["text"]
    assert M.categories(templates) == FX["categories"]


def _inst(b, block_id):
    row = b.day_row(datetime(2026, 11, 2).date())
    return next(i for i in row["instances"] if i["block"] == block_id and not i.get("hidden"))


def test_command_line_writes_assemble_the_days_one_entry():
    """0.2.0 的命令列寫入（一天一篇、積木實例）。取代 0.1.0 的「一天一個題組一篇」write-parity：

    同一天分多次、用不同組合寫，照舊寫法（template + 舊題目 id）定址，全部組裝進**今天這一篇**（不開第二篇），
    什麼都不丟；overwrite 點名換、AI 整理標記、略過不認得的題目、找不到題組的錯誤都照舊。
    （輸出逐位元組不變由 test_renders_match_the_original 守；這裡只管寫入與一天一篇。）"""
    b = book()
    M.now = lambda: datetime(2026, 11, 2, 21, 0)
    d = M.Diary(b)

    # 1) 先用隨手記寫一句（純文字進第一題）→ 今天這一篇、created
    r, _t = d.put(date_="2026-11-02", template="jot", payload_raw="今天的第一句", merge="fill")
    assert r["created"] is True and r["entry"]["date"] == "2026-11-02"
    assert _inst(b, "notes-list")["answers"]["notes"] == ["今天的第一句"]

    # 2) 同一天換三行日記寫（舊寫法：template + 舊題目 id fact）→ 不開第二篇，是「更新」同一篇；不認得的題目略過
    r, _t = d.put(date_="2026-11-02", template="three-lines",
                  payload_raw='{"answers": {"fact": "下雨", "nope": "x"}, "title": "雨天"}', merge="fields")
    assert r["created"] is False                                   # 一天一篇：第二次是更新
    assert "fact" in r["filled"] and {"field": "nope", "why": "這個題組沒有這一題"} in r["ignored"]
    assert _inst(b, "three-lines-three")["answers"]["fact"] == "下雨"   # 舊題目 id 定址寫對了積木

    # 3) 只有一篇，什麼都沒掉（隨手記那句與三行日記都在、標題在）
    shown, _txt = d.show(date_="2026-11-02")
    assert shown["count"] == 1
    text = shown["entries"][0]["text"]
    assert "今天的第一句" in text and "下雨" in text and "雨天" in text

    # 4) overwrite 點名換掉已寫的題（DANGER 由指令層擋；這裡直接驗寫入語義）
    r, _t = d.put(date_="2026-11-02", template="three-lines", payload_raw='{"answers": {"fact": "放晴了"}}',
                  merge="fill", overwrite="fact")
    assert "fact" in r["overwritten"]
    assert _inst(b, "three-lines-three")["answers"]["fact"] == "放晴了"

    # 5) merge=fill 不蓋已寫的；AI 整理要附原文、會標記
    r, _t = d.put(date_="2026-11-02", template="three-lines", payload_raw='{"answers": {"fact": "又下了"}}',
                  merge="fill")
    assert "fact" in r["kept"] and _inst(b, "three-lines-three")["answers"]["fact"] == "放晴了"
    r, _t = d.put(date_="2026-11-02", template="three-lines", author="ai",
                  payload_raw='{"answers": {"feel": "平靜"}, "source_text": "作者今天的原話"}')
    assert "feel" in r["filled"]
    three = _inst(b, "three-lines-three")
    assert isinstance(three.get("marks", {}).get("feel"), dict) and three["answers"]["feel"] == "平靜"
    assert b.day_row(datetime(2026, 11, 2).date())["source_text"] == "作者今天的原話"

    # 6) 找不到題組＝錯誤（照舊）
    try:
        d.put(date_="2026-11-02", template="nope", payload_raw="x")
        assert False, "應該要丟 DiaryError"
    except M.DiaryError:
        pass

    # 7) list 一天一列（一天一篇）
    rows = d.list_(30)[0]["entries"]
    assert [i["date"] for i in rows] == ["2026-11-02"]
