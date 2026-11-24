# -*- coding: utf-8 -*-
"""scripts/diary_migrate_check.py 在編出來的匯出檔上要跑得完：每一篇一致、壞掉的一列算「預期內跳過」、不是匯出檔回 2。"""

import json
import os
import sys

from conftest import ROOT

sys.path.insert(0, os.path.join(ROOT, "scripts"))
import diary_migrate_check as dmc  # noqa: E402

FIXTURE = os.path.join(ROOT, "tests", "fixtures", "fdjw_export_fake.json")


def test_fake_export_round_trips_clean(capsys):
    # schema 2（積木模型）：內建與自己存過的題組逐位元組一致；題組已刪的那一篇降成純文字（§4.5，刻意不逐位元組一樣、內容仍在）。
    assert dmc.main([FIXTURE]) == 0
    out = capsys.readouterr().out
    assert "4 matched, 0 differed, 1 degraded as expected, 1 skipped as expected" in out


def test_report_json_lists_every_row():
    with open(FIXTURE, encoding="utf-8") as f:
        report = dmc.check(json.load(f))
    assert [r["status"] for r in report["results"]] == \
        ["MATCH"] * 3 + ["EXPECTED_DEGRADE", "MATCH", "SKIPPED_EXPECTED"]
    assert report["diff"] == 0 and report["degraded"] == 1 and report["import_counts"]["entries"] == 5


def test_not_an_export_exits_2(tmp_path, capsys):
    bad = tmp_path / "x.json"
    bad.write_text('{"format": "something.else"}', encoding="utf-8")
    assert dmc.main([str(bad)]) == 2
