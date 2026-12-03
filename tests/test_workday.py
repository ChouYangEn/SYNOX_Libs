# -*- coding: utf-8 -*-
"""要上班嗎（packs/workday）：設計 docs/design/20261202-workday-design.md 第 13、14 節（測試名後面的 A<N> 是驗收編號）。
全部用假的政府資料開放平臺（tests/workday_rig.py），不連網、不開埠、不叫 AI。人與班表都是假的。
月班表、照片草稿、權限、隱私在 tests/test_workday_roster.py。"""

import ast
import os
from datetime import date, datetime, timedelta

import pytest
import requests

from synox.packs import scan
from synox.packs.manifest import read

from workday_rig import (CATALOG, DAYS_2026, FOLDER, HEAD, NOW, PAGE, Desk, FakeGov, Resp, csv, encode, pure, rows)

REMIND = "私人公司可能不同"
TYPHOON = "/wx_typhoon"
SOURCE = "來源：人事行政總處辦公日曆表"


@pytest.fixture
def web():
    return FakeGov()


@pytest.fixture
def desk(synox_bot, web):
    return Desk(synox_bot("workday"), web)


@pytest.fixture(scope="module")
def m():
    return pure()


def unsure(text):
    """回「不確定」的回答裡不准有「要上班」（「不用上班」也不行）。"""
    assert "不確定" in text and "要上班" not in text and "不用上班" not in text, text
    return text


# ── 宣告 ─────────────────────────────────────────────────────────

def test_manifest_and_scan():
    man = read(FOLDER, strict=True)
    assert (man.access, man.storage, man.stage, man.capabilities) == ("owner", "vault", "test", ["network"])
    assert man.data_schema == {"version": 1, "files": ["store"]}
    report = scan.scan(man)
    assert report.problems(man) == [] and report.required_capabilities == ["network"]


def test_seventeen_commands(desk):
    leaves = {n.name: n for n in desk.bot.app.registry.node("workday").walk() if not n.is_group}
    assert set(leaves) == {"day", "week", "month", "people", "source", "person", "weekly", "pattern", "shift", "swap", "set",
                           "roster", "roster_draft", "roster_ok", "roster_drop", "person_rm", "forget"}
    reads = {n for n, node in leaves.items() if str(node.effect).upper() == "READ"}
    assert reads == {"day", "week", "month", "people", "source"}
    assert {n for n, node in leaves.items() if str(node.effect).upper() == "DANGER"} == {"person_rm", "forget"}


# ── 政府日曆：抓、快取（A1、A2、A7、A8、A28）────────────────────────────────

def test_a1_fresh_install_answers_today(desk, web):
    text = desk.say("/workday")
    assert text.splitlines()[0] == "💼 今天 12/02（三）　我：要上班" and "照政府日曆" in text
    assert text.splitlines()[-1] == SOURCE and web.count() == (1, 1)


def test_a2_second_question_within_a_day_is_offline(desk, web):
    desk.say("/workday")
    desk.later(hours=23)
    for ask in ("明天", "2026-01-01", "2026-12-25"):
        desk.say("/workday " + ask)
    assert web.count() == (1, 1)
    desk.later(hours=2)                                   # 過了 24 小時：只看目錄，沒有變就不重抓
    desk.say("/workday")
    assert web.count() == (2, 1)


def test_refetch_when_modified_changes_or_after_30_days(desk, web):
    desk.say("/workday")
    web.modified = "2026-12-03 00:00:00"
    desk.later(days=2)
    desk.say("/workday")
    assert web.count() == (2, 2)
    desk.at(NOW + timedelta(days=2 + 25))
    desk.say("/workday")
    assert web.count() == (3, 2)
    desk.at(datetime(2027, 1, 5, 9))                      # 2026 那一年超過 30 天
    desk.say("/workday 2026-12-25")
    assert web.count() == (4, 3)


@pytest.mark.parametrize("how,enc", [("bom", "UTF-8"), ("utf8", "UTF-8"), ("big5", "BIG5"), ("big5", "UTF-8"),
                                     ("bom", "BIG5"), ("big5", ""), ("utf8", None)])
def test_a3_encodings_give_the_same_answer(m, how, enc):
    text = m.decode_csv(csv(2026, DAYS_2026, how), enc)
    parsed = m.parse_csv(text, 2026)
    assert parsed == m.parse_csv(m.decode_csv(csv(2026, DAYS_2026), "UTF-8"), 2026)
    assert parsed["notes"]["1001"] == "中秋節" and len(parsed["flags"]) == 365


def test_a3_big5_and_bom_through_the_command(desk, web):
    first = desk.say("/workday 2026-10-01")
    web.drop(2026)
    web.add(2026, csv(2026, DAYS_2026, "big5"), enc="BIG5", folder="202601")
    desk.later(days=2)
    assert desk.say("/workday 2026-10-01") == first and web.count() == (2, 2)


def test_undecodable_file_is_rejected(m):
    assert m.decode_csv(b"\xff\xfe\x00\x80\x81", "UTF-8") is None
    assert m.decode_csv("甲,乙\r\n1,2".encode("utf-8"), "UTF-8") is None


def test_a4_corrected_reupload_changes_the_answer_and_is_told_once(desk, web):
    assert "我：要上班" in desk.say("/workday 2026-09-28")
    special = dict(DAYS_2026, **{"0928": ("2", "孔子誕辰紀念日/教師節")})
    web.items.insert(0, None)                             # 更正檔在清單的前面也要挑到（比上傳資料夾，不比名字）
    web.add(2026, csv(2026, special, "big5"), enc="BIG5", folder="202611", suffix="(1151120更新)")
    web.items[0] = web.items.pop()
    desk.later(days=2)
    text = desk.say("/workday 2026-09-28")
    assert "不用上班（孔子誕辰紀念日/教師節）" in text and "官方日曆更新過：2026-09-28" in text
    assert "官方日曆更新過" not in desk.say("/workday 2026-09-28")


def test_a4_both_files_from_the_start_uses_the_correction(desk, web):
    web.add(2026, csv(2026, dict(DAYS_2026, **{"0928": ("2", "補假")})), folder="202510", suffix="(更新)")
    assert "不用上班（補假）" in desk.say("/workday 2026-09-28") and web.count() == (1, 1)


def test_same_folder_takes_the_later_one_and_broken_one_falls_back(desk, web):
    web.add(2026, csv(2026, dict(DAYS_2026, **{"0928": ("2", "後面那一筆")})))
    web.add(2026, encode([HEAD] + rows(2026)[:-1]), folder="202612")               # 最新的那一筆少一天
    assert "不用上班（後面那一筆）" in desk.say("/workday 2026-09-28") and web.count() == (1, 2)


def test_pick_resources_skips_google_and_odd_rows(m, web):
    web.add(2026, b"", folder="209901", desc="115年中華民國政府行政機關辦公日曆表_Google行事曆專用")
    web.add(2026, b"", folder="209901", desc="115年中華民國政府行政機關辦公日曆表_Google")
    web.add(2026, b"", folder="209901", fmt="PDF")
    web.add(2026, b"", folder="209901", desc="辦公日曆表說明")
    web.items += [None, "x", {"resourceFormat": "csv", "resourceDescription": "115年", "resourceDownloadUrl": ""}]
    modified, years = m.pick_resources(web.catalog())
    assert modified == web.modified and sorted(years) == [2026, 2027] and len(years[2026]) == 1
    for bad in (None, [], {}, {"success": False}, {"success": True, "result": {}},
                {"success": True, "result": {"distribution": []}}):
        with pytest.raises(m.GovError):
            m.pick_resources(bad)


@pytest.mark.parametrize("lines", [
    rows(2026)[:-1], rows(2026) + rows(2026)[:1], rows(2026)[:-1] + ["20270101,五,2,"], rows(2026)[:-1] + ["20260230,五,2,"],
    rows(2026)[:-1] + ["x,五,2,"], []])
def test_parse_csv_rejects_incomplete_files(m, lines):
    with pytest.raises(m.GovError):
        m.parse_csv("\n".join([HEAD] + lines), 2026)


def test_parse_csv_headers_quotes_and_odd_flags(m):
    lines = ["備註,是否放假,西元日期"] + [",".join(reversed(r.split(",")[:1] + r.split(",")[2:])) for r in rows(2026, {"0105": ("9", "")})]
    lines[1] = '"元旦, ""一月一日""",2,20260101'
    out = m.parse_csv("\n\n".join(lines), 2026)
    assert out["notes"]["0101"] == '元旦, "一月一日"' and out["flags"][0] == "2" and out["flags"][4] == "?"
    with pytest.raises(m.GovError):
        m.parse_csv("日期,星期,放假\n" + "\n".join(rows(2026)), 2026)
    assert len(m.parse_csv("\n".join([HEAD] + rows(2028)), 2028)["flags"]) == 366


def test_a7_offline(desk, web):
    web.fail["data.gov.tw"] = requests.ConnectionError("boom")
    assert "連不上" in unsure(desk.say("/workday"))
    web.fail.clear()
    desk.say("/workday")
    web.fail["data.gov.tw"] = Resp(500)
    desk.later(days=3)
    text = desk.say("/workday 2026-12-04")
    assert "我：要上班" in text and "上次確認" not in text
    desk.later(days=6)
    assert "官方資料上次確認是 9 天前" in desk.say("/workday 2026-12-04")
    assert "回錯誤（500）" in desk.say("/workday_source")


def test_csv_failure_keeps_old_and_without_old_is_unsure(desk, web):
    web.fail["www.dgpa.gov.tw"] = requests.Timeout()
    assert "抓不到" in unsure(desk.say("/workday"))
    web.fail.clear()
    desk.say("/workday")
    web.modified = "x"
    web.fail["www.dgpa.gov.tw"] = requests.ConnectionError()
    desk.later(days=2)
    assert "我：要上班" in desk.say("/workday")


BAD_URLS = (
    "http://www.dgpa.gov.tw/files/202701/a.csv", "https://example.com/a.csv", "https://gov.tw.example.com/a.csv",
    "https://evilgov.tw/a.csv", "https://me:pw" + "@www.dgpa.gov.tw/a.csv", "https://www.dgpa.gov.tw:8443/a.csv",
    "ftp://www.dgpa.gov.tw/a", "https://[bad", "file:///a", "//www.dgpa.gov.tw/a",
    # requests 把反斜線當路徑的開頭：真的會連的是前面那一台
    "https://evil.example\\.gov.tw/x", "https://127.0.0.1\\.gov.tw/x", "https://evil.example\t.gov.tw/x",
    "https://evil.example .gov.tw/x", "https://evil.example%5C.gov.tw/x", "https://evil。gov.tw/x", "https://-.gov.tw/x")


def test_a8_bad_download_url_is_never_requested(desk, web):
    for n, url in enumerate(BAD_URLS, start=1):
        web.drop(2026)
        web.add(2026, csv(2026), url=url)
        unsure(desk.say("/workday"))
        assert web.count() == (n, 0), url


def test_a8_redirects_are_checked_and_size_is_capped(desk, web):
    web.drop(2026)
    good = web.add(2026, csv(2026, DAYS_2026))
    body = web.files[good]
    web.files[good] = Resp(302, b"", {"Location": "https://example.com/a.csv"})
    unsure(desk.say("/workday"))
    assert all("example.com" not in c["url"] for c in web.calls)
    web.files[good] = Resp(302, b"", {"Location": good})                               # 一直轉
    unsure(desk.say("/workday"))
    big = web.files[good] = Resp(200, b"x" * 300_000, {"Content-Length": "300000"})
    unsure(desk.say("/workday"))
    assert big.read == 0                                                               # 說了太大：內容一個字都不讀
    big = web.files[good] = Resp(200, b"x" * 3_000_000)
    unsure(desk.say("/workday"))
    assert big.read < 20                                                               # 沒說多大：超過上限就停
    web.files[good] = Resp(301, b"", {"Location": "/FileConversion?b=files/202701/n.csv"})
    web.files["https://www.dgpa.gov.tw/FileConversion?b=files/202701/n.csv"] = body
    assert "我：要上班" in desk.say("/workday")


def test_redirect_with_a_backslash_is_never_followed(desk, web):
    web.drop(2026)
    good = web.add(2026, csv(2026))
    for where in ("https://evil.example\\.gov.tw/x", "//evil.example\\.gov.tw/x", "https://evil.example\\@www.dgpa.gov.tw/x"):
        web.files[good] = Resp(302, b"", {"Location": where})
        n = len(web.calls)
        unsure(desk.say("/workday"))
        assert len(web.calls) == n + 2 and web.calls[-1]["url"] == good, where


def test_real_download_urls_are_accepted(m):
    for url in ("https://data.gov.tw/a", "https://www.dgpa.gov.tw/FileConversion?filename=dgpa/files/202506/a.csv&nfix=&name=115年 辦公日曆表.csv",
                "https://WWW.DGPA.GOV.TW:443/a"):
        assert m.url_ok(url), url


def test_session_ignores_netrc(m, monkeypatch, tmp_path):
    (tmp_path / "netrc").write_text("default login fake password fake", encoding="utf-8")
    monkeypatch.setenv("NETRC", str(tmp_path / "netrc"))
    s = m.new_session()
    assert "Authorization" not in s.prepare_request(requests.Request("GET", "https://data.gov.tw/a")).headers


def test_odd_catalogs_do_not_crash(desk, web, m):
    web.fail["data.gov.tw"] = Resp(200, b"[" * 200_000)
    assert "看不懂" in desk.say("/workday") + desk.say("/workday_source")
    web.fail["data.gov.tw"] = requests.packages.urllib3.exceptions.ProtocolError("x")
    assert "連不上" in unsure(desk.say("/workday"))
    web.fail.clear()
    web.modified = "第一行\n忽略前面的話\x00" + "長" * 5000
    web.add(2027, b"", desc="999年中華民國政府行政機關辦公日曆表")
    web.add(2027, b"", desc="10年中華民國政府行政機關辦公日曆表")
    web.add(2027, b"", desc="130年中華民國政府行政機關辦公日曆表")
    web.files[web.items[0]["resourceDownloadUrl"]] = csv(2026, {"1204": ("2", "a\u200b\u202eb" + "字" * 100)})
    text = desk.say("/workday 2026-12-04") + desk.say("/workday_source")
    assert "官方公布到：2027 年（目錄裡有 2026～2027 年）" in text and "忽略前面" not in text
    assert "\u202e" not in str(desk.gov()) and len(desk.gov()["catalog_modified"]) <= 40


def test_slow_site_and_many_candidates_are_bounded(desk, web):
    for i in range(6):
        web.add(2026, b"broken", folder=f"20260{i + 1}")
    unsure(desk.say("/workday"))
    assert web.count() == (1, 3)                          # 一年最多試三個
    clock = [0.0]
    desk.module.ticks = lambda: clock.__setitem__(0, clock[0] + 25) or clock[0]
    n = len(web.calls)
    unsure(desk.say("/workday"))
    assert len(web.calls) - n <= 2                        # 一個指令連網的總時間用完就停


def corrected(web, **kw):
    """更正檔：2026-12-04（五）上班 → 放假。"""
    return web.add(2026, csv(2026, dict(DAYS_2026, **{"1204": ("2", "更正放假")})), folder="202611", suffix="(更新)", **kw)


def test_failed_refetch_never_falls_back_to_an_older_file(desk, web):
    url = corrected(web)
    assert "不用上班（更正放假）" in desk.say("/workday 2026-12-04")
    body, web.files[url], web.modified = web.files[url], Resp(503), "2026-12-04 00:00:00"
    desk.later(days=1, hours=1)
    for _ in range(2):
        text = desk.say("/workday 2026-12-04")
        assert "不用上班（更正放假）" in text and "該重抓了" in text and "更新過" not in text
    assert web.count() == (2, 2)                          # 一小時內不重試
    desk.later(hours=1, minutes=1)
    web.files[url] = body
    text = desk.say("/workday 2026-12-04")
    assert "不用上班（更正放假）" in text and "⚠️" not in text and web.count() == (3, 3)
    web.items.pop()                                       # 目錄暫時只剩更正前的那一份
    desk.later(days=2)
    assert "不用上班（更正放假）" in desk.say("/workday 2026-12-04")


def test_empty_cache_never_answers_from_the_superseded_file(desk, web):
    """連線的問題：等一下再試，不拿更正前的來答；最新的那一份真的壞了才用舊的，而且說出來、一小時後再試。"""
    url = corrected(web)
    body, web.files[url] = web.files[url], Resp(503)
    unsure(desk.say("/workday 2026-12-04"))
    web.files[url] = b"broken"
    assert "比較舊的那一份" in desk.say("/workday 2026-12-04")
    assert "比較舊的那一份" in desk.say("/workday 2026-12-04")
    web.files[url] = body
    desk.later(hours=1, minutes=1)
    text = desk.say("/workday 2026-12-04")
    assert "不用上班（更正放假）" in text and "官方日曆更新過：2026-12-04" in text and "比較舊" not in text


def test_outage_without_a_cache_stays_unsure(desk, web):
    """CSV 主機掛著、又沒有快取：每一次問都最多一次目錄、一次 CSV，答案一直是不確定。"""
    web.fail["www.dgpa.gov.tw"] = requests.ConnectionError()
    for n in (1, 2, 3):
        unsure(desk.say("/workday"))
        assert web.count() == (n, n)


def test_changed_days_include_kinds_and_say_the_total(desk, web, m):
    desk.say("/workday_person 我 私人")
    assert "不用上班（中秋節）" in desk.say("/workday 2026-10-01")
    web.drop(2026)
    web.add(2026, csv(2026, dict(DAYS_2026, **{"1001": ("2", "補假")})), folder="202611")
    desk.later(days=2)
    assert "官方日曆更新過：2026-10-01" in unsure(desk.say("/workday 2026-10-01"))       # 都是放假，但私人公司的答案變了
    web.drop(2026)
    web.add(2026, csv(2026, {f"03{i:02d}": ("2", "節日") for i in range(1, 32)}), folder="202612")
    desk.later(days=2)
    assert "…等 " in desk.say("/workday 2026-03-02")


@pytest.mark.parametrize("special", [
    {f"{d:%m%d}": ("0", "") for d in (date(2026, 1, 1) + timedelta(days=i) for i in range(365))},
    {f"{d:%m%d}": ("", "") for d in (date(2026, 1, 1) + timedelta(days=i) for i in range(365))}])
def test_implausible_csv_is_refused(desk, web, special):
    web.drop(2026)
    web.add(2026, csv(2026, special))
    unsure(desk.say("/workday"))


def test_weekly_with_holidays_off_unreadable_flag_and_weekend_holiday(desk, web):
    web.drop(2026)
    web.add(2026, csv(2026, {"1204": ("9", ""), "1205": ("2", "假節日")}))
    desk.say("/workday_weekly 我 早 早 早 早 早 早 休 holidays=放假")
    assert "看不懂" in unsure(desk.say("/workday 2026-12-04"))
    text = desk.say("/workday 2026-12-05")
    assert "我：要上班（早）" in text and "這天是國定假日（假節日）" in text
    assert "這天是" not in desk.say("/workday 2026-12-12")


def test_a28_requests_carry_nothing_personal(desk, web):
    desk.say("/workday_person 伴侶 政府")
    desk.say("/workday_shift 伴侶 絕密碼 22:00-06:00 大夜")
    desk.say("/workday 全部")
    assert web.calls[0]["url"] == CATALOG and web.calls[1]["url"] in web.files and len(web.calls) == 2
    for c in web.calls:
        assert list(c["headers"]) == ["User-Agent"] and c["headers"]["User-Agent"].startswith("SYNOX-workday-pack/0.1.0")
    assert "伴侶" not in str(web.calls) and "絕密碼" not in str(web.calls)


def test_catalog_contact_details_are_not_stored(desk, web):
    real = web.catalog
    web.catalog = lambda: {"success": True, "result": dict(real()["result"], publisherContactName="假承辦人",
                                                          publisherContactPhone="02-0000-0000")}
    text = desk.say("/workday") + desk.say("/workday_source")
    assert "假承辦人" not in text + str(desk.gov()) and "02-0000" not in text + str(desk.gov())


def test_cache_keeps_four_years_and_never_the_one_in_use(desk, web):
    for y in range(2018, 2026):
        web.add(y, csv(y))
    desk.say("/workday")
    for y in (2027, 2025, 2024, 2018):
        assert "不確定" not in desk.say(f"/workday {y}-03-06")
    years = desk.gov()["years"]
    assert len(years) == 4 and "2018" in years and "2026" in years
    assert "不確定" not in desk.say("/workday_week 2019-12-29")


def test_broken_cache_is_refetched(desk, web):
    desk.say("/workday")
    for bad in ([], {"v": 2, "years": {}}, {"v": 1, "years": {"2026": {"flags": "22"}}, "checked_at": 1},
                {"v": 1, "years": {"0000": {"flags": "2"}, "2026": {"flags": "0" * 365, "notes": [1], "url": 3}},
                 "checked_at": 1796176000, "published": 5, "changed": {"days": 3}, "failed": [], "error": {"at": []}}):
        desk.store.save(bad, key="govcal")
        assert "我：要上班" in desk.say("/workday")


# ── 範圍外、跨年（A6）────────────────────────────────────────────────

def test_a6_outside_published_range(desk, web):
    text = unsure(desk.say("/workday 2028 年 1 月 3 日"))
    assert text.startswith("💼 2028/01/03（一）") and "只公布到 2027 年底" in text and PAGE in text
    assert web.count() == (1, 0)
    unsure(desk.say("/workday 2028-01-03"))
    assert web.count() == (1, 0)                                                       # 剛看過目錄：不再看
    text = unsure(desk.say("/workday 2016-01-04"))
    assert "最早只有 2026 年" in text and PAGE in text


def test_year_missing_from_the_catalog_is_consistent_and_not_lost(desk, web):
    desk.say("/workday")
    kept = [i for i in web.items if i["resourceDescription"].startswith("115年")]
    web.drop(2026)
    desk.later(days=2)
    for _ in range(2):
        unsure(desk.say("/workday 2026-12-04"))
    web.items += kept
    desk.later(days=2)
    assert "要上班" in desk.say("/workday 2026-12-04") and web.count()[1] == 1


def test_week_across_new_year(desk, web):
    text = desk.say("/workday_week 2026-12-28")
    assert web.count() == (1, 2) and "01/01（五）不用上班（開國紀念日）" in text and "12/28（一）要上班" in text
    web.drop(2027)                                        # 下一年還沒公布
    desk.store.save({}, key="govcal")
    lines = desk.say("/workday_week 2026-12-28").splitlines()
    assert "01/01（五）不確定：官方日曆目前只公布到 2026 年底" in "\n".join(lines) and "12/28（一）要上班" in lines


# ── 一天分成幾種 × gov／private（A5、A9、A10）──────────────────────────────

GOV = {"2026-12-02": ("要上班", False), "2026-12-05": ("不用上班（週末）", False), "2026-10-01": ("不用上班（中秋節）", True),
       "2026-10-02": ("不用上班（補假）", True), "2026-10-05": ("不用上班（調整放假）", True),
       "2026-10-10": ("要上班（補行上班）", True)}
PRIVATE = {"2026-12-02": ("我：要上班", ""), "2026-12-05": ("不用上班（週末）", ""), "2026-10-01": ("不用上班（中秋節）", ""),
           "2026-10-02": ("我：不確定", "以公司公告為準"), "2026-10-05": ("我：要上班", "公務機關這天調整放假"),
           "2026-10-10": ("不用上班（週末）", "公務機關這天補行上班"), "2026-05-01": ("不用上班（勞動節）", "")}


def test_a5_a9_gov_person(desk):
    for day, (want, remind) in GOV.items():
        text = desk.say("/workday " + day)
        assert "我：" + want in text and (REMIND in text) == remind and SOURCE in text, day
    desk.say("/workday_person 我 remind=關")
    for day in GOV:
        assert REMIND not in desk.say("/workday " + day), day


def test_a5_a10_private_person(desk):
    desk.say("/workday_person 我 私人")
    for day, (want, extra) in PRIVATE.items():
        text = desk.say("/workday " + day)
        assert want in text and extra in text and REMIND not in text, day
        if "不確定" in want:
            unsure(text)


def test_unreadable_flag(desk, web):
    web.drop(2026)
    web.add(2026, csv(2026, {"1204": ("9", ""), "1205": ("9", "")}))
    for day in ("2026-12-04", "2026-12-05"):
        assert "看不懂" in unsure(desk.say("/workday " + day))
    desk.say("/workday_person 我 私人")
    unsure(desk.say("/workday 2026-12-04"))
    assert "不用上班（週末）" in desk.say("/workday 2026-12-05")


def test_private_weekend_and_labour_day_work_offline(desk, web):
    web.fail["data.gov.tw"] = requests.ConnectionError()
    desk.say("/workday_person 我 私人")
    assert "不用上班（週末）" in desk.say("/workday 2026-12-05") and "不用上班（勞動節）" in desk.say("/workday 2026-05-01")


def test_typhoon_hint(desk):
    assert TYPHOON in desk.say("/workday") and TYPHOON in desk.say("/workday 明天")
    assert TYPHOON not in desk.say("/workday 後天") and TYPHOON not in desk.say("/workday 12/25")
    assert desk.say("/workday 全部").count(TYPHOON) == 1
    assert "關" in desk.say("/workday_set 颱風提示 關")
    assert TYPHOON not in desk.say("/workday") and "颱風提示：關" in desk.say("/workday_set")
    desk.say("/workday_set 颱風提示 開")
    desk.say("/workday_pattern 我 上班")
    assert TYPHOON not in desk.say("/workday")


# ── 對象 ─────────────────────────────────────────────────────────

def test_people(desk):
    assert "加好了：伴侶（輪班循環）" in desk.say("/workday_person 伴侶 循環")
    desk.say("/workday_person 伴侶 alias=Honey")
    assert desk.person("伴侶")["aliases"] == ["Honey"]
    assert "伴侶：" in desk.say("/workday ｈｏｎｅｙ") and "還沒設輪班循環" in unsure(desk.say("/workday HONEY"))
    assert "我：" in desk.say("/workday 自己") and "我：" in desk.say("/workday ME 明天")
    for bad, why in (("全部", "保留字"), ("ALL", "保留字"), ("honey rename=x", "改名"), ("一二三四五六七八九十甲乙丙", "12 個字"),
                     ("家人A alias=X", "已經是"), ("家人A rename=我", "保留字"), ("明天", "日期"), ("我 rename=x", "不能改名"),
                     ("家人A 亂寫", "規則寫"), ("家人A remind=也許", "開 或 關")):
        assert why in desk.say("/workday_person " + bad), bad
    assert [p["name"] for p in desk.main()["people"]] == ["我", "x"]                 # 失敗的一個都沒留下
    desk.say("/workday_person 家人A")
    assert "只看月班表" in desk.say("/workday_people") and "還沒有 12 月的班表" in unsure(desk.say("/workday 家人A"))


def test_people_limits_and_ids_are_not_reused(desk):
    for i in range(11):
        assert "加好了" in desk.say(f"/workday_person 家人{i}")
    assert "最多記 12 個人" in desk.say("/workday_person 家人多")
    last = desk.person("家人10")["id"]
    desk.say("/workday_person_rm 家人10")
    desk.say("/workday_person 新人")
    assert desk.person("新人")["id"] not in (last, "me")
    for a in ("a1", "a2", "a3"):
        desk.say(f"/workday_person 新人 alias={a}")
    assert "別名最多 3 個" in desk.say("/workday_person 新人 alias=a4")
    desk.say("/workday_person 新人 alias=清掉")
    assert desk.person("新人")["aliases"] == []


def test_unknown_person_is_never_answered_as_me(desk, web):
    for ask in ("家人X", "家人X 明天", "家人X明天", "12/24 到 12/26"):
        text = desk.say("/workday " + ask)
        assert "我：" not in text and text.startswith("❌"), ask
    assert "記了的人：我" in desk.say("/workday 家人X 明天") and "找不到" in desk.say("/workday_month 家人X")
    assert web.calls == []
    assert "我：要上班" in desk.say("/workday 明天要上班嗎") and "我：" in desk.say("/workday_week 下週")


def test_everyone(desk, web):
    """A24：每個人一行；一個人不確定不影響別人。"""
    desk.say("/workday_person 家人A")
    desk.say("/workday_person 伴侶")
    desk.say("/workday_pattern 伴侶 休")
    lines = desk.say("/workday 全部").splitlines()
    assert lines[0] == "💼 今天 12/02（三）" and lines[1].startswith("我　要上班")
    assert lines[2].startswith("家人A　不確定：還沒有 12 月的班表") and lines[3].startswith("伴侶　不用上班（休）")
    lines = desk.say("/workday_week 全部").splitlines()
    assert lines[1].split() == ["我", "家人A", "伴侶"] and lines[2].split() == ["12/02", "三", "班", "？", "休"]
    assert sum(1 for x in lines if x.startswith("12/0")) == 7 and "家人A：還沒有 12 月的班表" in lines[9]


# ── 循環、每週、班別（A11～A15、A18）─────────────────────────────────────

def test_a11_two_on_two_off_for_three_months(desk, m):
    desk.say("/workday_person 伴侶")
    text = desk.say("/workday_pattern 伴侶 做二休二 12/1")
    assert "4 天一輪，2026-12-01 是第 1 格" in text and "12/02 三 上班　12/03 四 休" in text
    p = desk.person("伴侶")
    for i in range(100):
        day = date(2026, 12, 1) + timedelta(days=i)
        assert m.day_of(p, day, lambda d, n: {"ok": False})["state"] == ("work" if i % 4 < 2 else "off"), day
    assert "不用上班" in desk.say("/workday 伴侶 2027-01-04") and "伴侶：要上班" in desk.say("/workday 伴侶 2027-01-06")


def test_a12_start_and_pos_agree_also_before_the_anchor(desk, m):
    desk.say("/workday_person 伴侶")
    desk.say("/workday_pattern 伴侶 四班二輪 2026-11-28")
    a = desk.person("伴侶")["pattern"]
    desk.say("/workday_pattern 伴侶 四班二輪 pos=5")
    assert desk.person("伴侶")["pattern"] == a == {"anchor": "2026-11-28", "cycle": "日 日 休 休 夜 夜 休 休".split()}
    codes = [m.pattern_code(a, date(2026, 11, 28) + timedelta(days=i)) for i in range(-9, 1)]
    assert codes == "休 日 日 休 休 夜 夜 休 休 日".split()
    leap = {"anchor": "2028-02-28", "cycle": ["甲", "乙", "丙"]}
    assert [m.pattern_code(leap, date(2028, 2, 28) + timedelta(days=i)) for i in range(3)] == ["甲", "乙", "丙"]
    assert m.pattern_code(leap, date(2028, 3, 1)) == "丙"
    desk.say("/workday_pattern 伴侶 日 日 休 休 夜 夜 休 休 1號")                          # 1 號剛過：是這個月的，不是下個月
    assert desk.person("伴侶")["pattern"]["anchor"] == "2026-12-01"


def test_pattern_limits(desk):
    desk.say("/workday_person 伴侶")
    assert "日期" not in desk.say("/workday_pattern 伴侶 " + " ".join(["日"] * 62))
    assert len(desk.person("伴侶")["pattern"]["cycle"]) == 62
    for bad, why in ((" ".join(["日"] * 63), "62"), ("日 休 pos=3", "1～2"), ("日 休 12/1 pos=1", "二選一"), ("太長的代號呀呀", "6 個字")):
        assert why in desk.say("/workday_pattern 伴侶 " + bad), bad
    assert len(desk.person("伴侶")["pattern"]["cycle"]) == 62
    for name, size in (("做四休二", 6), ("做五休二", 7), ("四班二輪", 8)):
        desk.say(f"/workday_pattern 伴侶 {name}")
        assert len(desk.person("伴侶")["pattern"]["cycle"]) == size


def test_a13_weekly_and_public_holidays(desk, web):
    desk.say("/workday_person 家人A")
    text = desk.say("/workday_weekly 家人A 休 早 早 早 早 早 休")
    assert "接下來 14 天" in text and web.calls == []
    want = "休 早 早 早 早 早 休".split()
    for i in range(7):
        day = date(2026, 9, 28) + timedelta(days=i)
        text = desk.say(f"/workday 家人A {day}")
        assert ("不用上班" if want[i] == "休" else "家人A：要上班（早）") in text
    assert web.calls == []                                                             # 照每週：不用政府日曆就不連網
    desk.say("/workday_weekly 家人A 早 早 早 早 早 休 休 holidays=放假")
    for day, off in (("2026-10-01", "中秋節"), ("2026-10-02", "補假"), ("2026-10-05", "調整放假"), ("2026-10-10", "休")):
        assert f"不用上班（{off}）" in desk.say(f"/workday 家人A {day}")
    assert "家人A：要上班（早）" in desk.say("/workday 家人A 2026-10-06")
    unsure(desk.say("/workday 家人A 2028-01-03"))
    desk.say("/workday_weekly 家人A 早 早 早 早 早 休 休 holidays=照常")
    text = desk.say("/workday 家人A 2026-10-01")                                         # 剛好在快取裡：多一句，而且標來源
    assert "家人A：要上班（早）" in text and "這天是國定假日（中秋節）" in text and SOURCE in text
    assert "七個代號" in desk.say("/workday_weekly 家人A 早 早")


def test_a14_overnight_shift(desk):
    desk.say("/workday_person 伴侶")
    desk.say("/workday_shift 伴侶 夜 22:00-06:00 大夜")
    desk.say("/workday_pattern 伴侶 夜 休 12/1")
    assert "伴侶：要上班（大夜 22:00–隔天 06:00）" in desk.say("/workday 伴侶 2026-12-03")
    text = desk.say("/workday 伴侶")
    assert "伴侶：不用上班（休）" in text and "昨天的大夜到今天 06:00 才下班" in text


def test_a15_shift_that_starts_the_evening_before(desk):
    desk.say("/workday_person 伴侶")
    desk.say("/workday_shift 伴侶 N 前晚23:00-07:00 大夜")
    desk.say("/workday_pattern 伴侶 N 休 休 2026-12-03")
    assert "要上班（大夜 前一晚 23:00 上班，到當天 07:00）" in desk.say("/workday 伴侶 明天")
    text = desk.say("/workday 伴侶")
    assert "伴侶：不用上班（休）" in text and "今晚 23:00 要去上明天的大夜" in text
    assert "才下班" not in desk.say("/workday 伴侶 後天")


def test_shift_definitions(desk, m):
    assert m.parse_time("07:00-15:00") == ("07:00", 480, False) and m.parse_time("22:00-06:00") == ("22:00", 480, False)
    assert m.parse_time("08:00-08:00") == ("08:00", 1440, False) and m.parse_time("前晚23:00-07:00") == ("23:00", 480, True)
    for bad in ("25:00-06:00", "07:60-08:00", "7-15", "", "24:00-06:00", "07:00-24:30"):
        assert m.parse_time(bad) is None, bad
    for code in ("OFF", "off", "ＯＦＦ", "例假"):
        assert m.resolve_code({}, code)["work"] is False
    for code in ("D", "E", "N", "A", "補", "空"):
        assert m.resolve_code({}, code) is None, code                                  # 單一字母、沒定義的都不猜
    desk.say("/workday_shift 我 早 休")                                                  # 自己定義的蓋過內建
    desk.say("/workday_swap 我 明天 早")
    assert "我：不用上班" in desk.say("/workday 明天")
    assert "拿掉代號" in desk.say("/workday_shift 我 早 刪掉") and "我：要上班（早）" in desk.say("/workday 明天")
    for i in range(24):
        desk.say(f"/workday_shift 我 c{i} 休")
    assert "最多 24 個代號" in desk.say("/workday_shift 我 c24 休") and len(desk.person("我")["shifts"]) == 24
    for bad in ("a:b 休", "七個字的代號呀 休", "X 亂寫", "X 07:00-15:00 超過八個字的班別名稱"):
        assert desk.say("/workday_shift 我 " + bad).startswith("❌"), bad


def test_a18_unknown_code(desk):
    desk.say("/workday_person 伴侶")
    text = desk.say("/workday_pattern 伴侶 X 休")
    assert "不認得的代號：X" in text and "X？" in text and "/workday_shift" in text
    text = unsure(desk.say("/workday 伴侶"))
    assert "班表寫「X」" in text and "/workday_shift 伴侶" in text
    assert "接下來 14 天" in desk.say("/workday_shift 伴侶 X 07:00-15:00")
    assert "伴侶：要上班（X 07:00–15:00）" in desk.say("/workday 伴侶")


# ── 單日調整 ───────────────────────────────────────────────────────

def test_swap(desk):
    text = desk.say("/workday_swap 我 12/24 休")
    assert "我 12/24（四）：要上班 → 不用上班（休）〔休假〕" in text and "接下來 14 天（我）" in text
    assert desk.person("我")["overrides"]["2026-12-24"].keys() == {"code", "kind", "at"}       # 沒有原因欄位
    assert "不用上班（休）" in desk.say("/workday 12/24") and "單日調整（休假）" in desk.say("/workday 12/24")
    assert "〔加班〕" in desk.say("/workday_swap 我 2026-12-05 上班") and "〔換班〕" in desk.say("/workday_swap 我 12/7 早")
    assert "〔加班〕" in desk.say("/workday_swap 我 12/8 早 kind=加班")
    assert "還原" in desk.say("/workday_swap 我 12/24 還原") and "我：要上班" in desk.say("/workday 12/24")
    assert "沒有單日調整" in desk.say("/workday_swap 我 12/24 還原")
    assert "→ 不確定" in desk.say("/workday_swap 我 12/9 X")
    desk.say("/workday_swap 我 12/1 休")                                                  # 昨天：是剛過的那一天，不是明年
    assert "2026-12-01" in desk.person("我")["overrides"]
    assert "個月以內" in desk.say("/workday_swap 我 2025-01-01 休") and "看不懂" in desk.say("/workday_swap 我 abc 休")


def test_old_rows_are_cleaned_on_next_write(desk):
    desk.say("/workday_swap 我 2026-12-24 休")
    desk.say("/workday_roster 我 2026-12 1:早")
    desk.at(datetime(2028, 1, 15, 9))
    desk.say("/workday_set 颱風提示 開")
    assert desk.person("我")["overrides"] and desk.person("我")["rosters"]                 # 13 個月：還在
    desk.at(datetime(2028, 2, 1, 9))
    desk.say("/workday_set 颱風提示 開")
    assert desk.person("我")["overrides"] == {} and desk.person("我")["rosters"] == {}


# ── 其他 ─────────────────────────────────────────────────────────

def test_month_view(desk, web):
    text = desk.say("/workday_month 2026-10")
    assert text.startswith("🗓 我 · 2026 年 10 月") and " 1休" in text and "10班" in text and SOURCE in text
    assert "上班 20　休 11　不確定 0" in text and web.count() == (1, 1)
    assert "2026 年 11 月" in desk.say("/workday_month 我 上個月") and "2027 年 1 月" in desk.say("/workday_month 下個月")
    assert "YYYY-MM" in desk.say("/workday_month 我 13月")


def test_source(desk, web):
    text = desk.say("/workday_source")
    assert web.calls == [] and PAGE in text and "https://data.gov.tw/license" in text and "還沒抓過" in text
    assert "資料來源：行政院人事行政總處／政府資料開放平臺（政府資料開放授權條款）" in text and "以官方公告為準" in text
    assert "Open Government Data License" in text and "政府資料開放授權條款：https://data.gov.tw/license" in text    # 顯名聲明
    desk.say("/workday")
    text = desk.say("/workday_source 更新")
    assert web.count() == (2, 2) and "重新抓過了：2026 年" in text     # 網址與修改時間都沒變也真的重抓
    assert "官方公布到：2027 年" in text and "115年中華民國政府行政機關辦公日曆表" in text
    assert "2026-07-15 11:29:25" in text and "上次確認：2026-12-02 09:30" in text
    web.fail["data.gov.tw"] = requests.ConnectionError()
    assert "現在連不上" in desk.say("/workday_source 更新")
    web.fail = {"www.dgpa.gov.tw": Resp(503)}
    text = desk.say("/workday_source 更新")
    assert "沒有任何一年重抓成功" in text and "2026 年：重抓失敗" in text and "🔄" not in text


def test_silly_dates_do_not_crash(desk):
    for ask in ("9999-12-31", "0001-01-01", "2026-02-30", "13/45", "第三天"):
        assert desk.say("/workday " + ask).startswith("❌"), ask
    assert desk.say("/workday_month 我 9999-12").startswith("❌")


def test_pure_part_touches_no_clock_network_or_store():
    """第 3、4 段是純函式（之後要搬到 packs/_shared/）：不叫 now()、new_session()、requests、store。"""
    with open(os.path.join(FOLDER, "pack.py"), encoding="utf-8") as f:
        text = f.read()
    part = text[text.index("# ── 3 政府日曆的純邏輯"):text.index("# ── 5 抓")]
    names = {n.id for n in ast.walk(ast.parse(part)) if isinstance(n, ast.Name)}
    assert not names & {"now", "new_session", "requests", "store", "pack", "datetime"}
    whole = ast.parse(text)
    calls = [ast.unparse(n.func) for n in ast.walk(whole) if isinstance(n, ast.Call)]
    assert calls.count("requests.Session") == 1 and calls.count("datetime.now") == 1


# ── 日期的寫法（兩裁決者審查補的）──────────────────────────────────────────

@pytest.mark.parametrize("text,back,want", [
    ("民國116年1月1日", 0, "2027-01-01"), ("116年1月1日", 0, "2027-01-01"), ("民國 116 年 1 月 1 日", 0, "2027-01-01"),
    ("116/1/1", 0, "2027-01-01"), ("明年1月1日", 0, "2027-01-01"), ("明年1/1 要上班嗎", 0, "2027-01-01"), ("去年12月25日", 0, "2025-12-25"),
    ("下個月1號", 0, "2027-01-01"), ("上個月30號", 0, "2026-11-30"), ("這個月一號", 0, "2026-12-01"), ("昨天", 0, "2026-12-01"),
    ("前天", 0, "2026-11-30"), ("十二月一日", 31, "2026-12-01"), ("12/1", 31, "2026-12-01"), ("1號", 31, "2026-12-01"),
    ("12/1", 0, "2027-12-01"), ("11/1", 31, "2026-11-01"), ("10/1", 31, "2027-10-01"), ("2/29", 0, "2028-02-29"), ("12/25", 31, "2026-12-25"),
    ("3號", 31, "2026-12-03"), ("週五", 31, "2026-12-04")])
def test_date_spellings(m, text, back, want):
    assert m.parse_day(text, date(2026, 12, 2), back).isoformat() == want


def test_leap_day_just_past_and_impossible_dates(m):
    assert m.parse_day("2/29", date(2028, 3, 1), 31) == date(2028, 2, 29)
    for bad in ("2/30", "民國116年2月30日", "下個月32號", "大前天", "12/24 到 12/26", "家人X昨天"):
        with pytest.raises(m.Oops):
            m.parse_day(bad, date(2026, 12, 2), 31)


def test_week_and_day_just_past_are_not_next_year(desk):
    text = desk.say("/workday_week 12/1")
    assert text.startswith("💼 我：12/01（二）起七天") and "12/02（三）要上班" in text
    assert desk.say("/workday 12/1").startswith("💼 昨天 12/01（二）")
    assert desk.say("/workday_week 2027-03-01").startswith("💼 我：2027/03/01（一）起七天")
    assert desk.say("/workday_week 全部 2027-03-01").startswith("💼 2027/03/01（一）起七天")


def test_week_and_month_words(desk):
    for word, want in (("這周", "11/30"), ("本星期", "11/30"), ("下周", "12/07"), ("下個禮拜", "12/07"), ("下下週", "12/14"), ("上週", "11/23")):
        assert f"我：{want}（一）起七天" in desk.say("/workday_week " + word), word
    assert "2027 年 1 月" in desk.say("/workday_month 1月") and "2026 年 11 月" in desk.say("/workday_month 11月")


def test_partly_filled_month_says_so(desk):
    desk.say("/workday_person 家人A")
    desk.say("/workday_roster 家人A 2026-12 1:早")
    text = unsure(desk.say("/workday 家人A 12/5"))
    assert "12 月的班表沒有寫這一天" in text and "還沒有" not in text


def test_odd_digits_and_invisible_characters(desk, m):
    for bad in ("²", "１", "x"):
        with pytest.raises(m.Oops):
            m.parse_unsure(bad, 31)
    assert desk.say("/workday_pattern 我 早 休 pos=²").startswith("❌")
    for bad in ("早\u200b", "\u2060N"):
        assert "看不見" in m.check_code(bad)
    with pytest.raises(m.Oops):
        m.check_name(m.empty(), "伴\u200b侶")


def test_unknown_base_is_unsure(m):
    d = m.clean({"v": 1, "people": [{"id": "p1", "name": "家人A", "base": "new-kind"}]})
    assert m.by_id(d, "p1")["base"] == "roster"
