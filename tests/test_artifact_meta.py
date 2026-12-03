# -*- coding: utf-8 -*-
"""公開頁的同步標頭（docs/ARTIFACTS.md「同步標頭」，scripts/artifact_meta.py）：

- docs/site/ 的每一頁 <head> 最上面剛好一段 artifact-url／artifact-rev／artifact-lock，值＝docs/artifacts.json；
- commit 進來的 lock 一定是空的（留著鎖＝有人改到一半就 commit 了）；
- lock／release／bump／set-url 在暫存的工具庫上：rev 照日期（UTC+8）往上加、頁面版本重新蓋、產生器與檢查都對得上。
"""
import datetime
import hashlib
import json
import os
import re
import shutil

import pytest

import artifact_meta as am
import build_site
from conftest import ROOT

SITE = os.path.join(ROOT, "docs", "site")
PAGES = sorted(n for n in os.listdir(SITE) if n.endswith(".html"))
STAMP = re.compile(r"(<span data-stamp>)(.*?)(</span>)", re.S)
EXACT = re.compile(r'<meta charset="utf-8">\n'
                   r'<meta name="artifact-url"  content="([^"]*)">\n'
                   r'<meta name="artifact-rev"  content="([^"]*)">\n'
                   r'<meta name="artifact-lock" content="([^"]*)">\n'
                   r'<!-- artifact-lock format when taken:  session=<session-id>; since=<ISO time>; '
                   r'note=<what is being changed> -->\n')
TZ8 = datetime.timezone(datetime.timedelta(hours=8))


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def _stamp_ok(text):
    found = STAMP.findall(text)
    digest = hashlib.sha256(STAMP.sub(r"\1\3", text).encode("utf-8")).hexdigest()[:10]
    return len(found) == 1 and found[0][1].startswith(digest + " · ")


def _at(day, hour=10):
    y, m, d = map(int, day.split("-"))
    return datetime.datetime(y, m, d, hour, 0, tzinfo=TZ8)


# ── 這個 repo ─────────────────────────────────────────────────────────

def _entries():
    data = am.load(ROOT)
    return [(s, e) for s in ("pages", "unpublished") for e in data.get(s) or []]


@pytest.mark.parametrize("name", PAGES)
def test_every_page_has_one_header_equal_to_the_registry(name):
    text = _read(os.path.join(SITE, name))
    assert am.count_blocks(text) == 1 and len(re.findall(r'name="artifact-(?:url|rev|lock)"', text)) == 3
    m = EXACT.search(text)
    assert m, "標頭要緊接在 <meta charset> 下面、照固定的四行（跑 python scripts/build_site.py）"
    assert text.index(m.group(0)) < text.index("<title>") < text.index("</head>")
    url, rev, lock = m.groups()
    local = f"docs/site/{name}"
    section, entry = am.find(am.load(ROOT), local)
    assert entry is not None, "沒登記在 docs/artifacts.json（跑 python scripts/build_site.py）"
    assert {"url": url, "rev": rev, "lock": lock} == am.meta_for(local, ROOT)
    assert re.match(r"^\d{4}-\d{2}-\d{2}\.\d+$", rev) and entry["rev"] == rev
    assert lock == "" and entry["lock"] == "", "commit 進來的鎖一定是空的：發佈完要 release，再 commit"
    if section == "pages":
        assert re.match(r"^https://claude\.ai/artifact/[A-Za-z0-9]+$", url) and url == entry["url"]
        assert f'data-online="{url}"' in text
    else:
        assert url == am.NO_URL and "url" not in entry and 'data-online=""' in text
    assert _stamp_ok(text)


def test_registry_lists_each_page_once_and_only_real_files():
    locals_ = [e["local"] for _, e in _entries()]
    assert len(locals_) == len(set(locals_)), "同一頁登記了兩次"
    assert set(locals_) == {f"docs/site/{n}" for n in PAGES}
    for section, entry in _entries():
        assert set(entry) >= {"title", "local", "tool", "made_by", "rev", "lock"}, entry
        assert (section == "pages") == bool(entry.get("url")), entry


def test_registry_file_is_in_its_canonical_form():
    """scripts 寫回 docs/artifacts.json 不會產生無關的 diff：檔案本來就是 dumps() 的樣子。"""
    assert _read(os.path.join(ROOT, "docs", "artifacts.json")) == am.dumps(am.load(ROOT))


def test_generators_carry_the_header_in_their_templates():
    for tpl, place in (("site_index_template.html", "{{{artifact_meta}}}"), ("site_tool_template.html", "{{{artifact_meta}}}"),
                       ("wardrobe_template.html", "{{ARTIFACT_META}}")):
        text = _read(os.path.join(ROOT, "scripts", tpl))
        assert f'<meta charset="utf-8">\n{place}\n' in text, tpl
    import build_costumes
    assert EXACT.search(build_costumes.page_html())


def test_build_site_check_is_clean():
    assert build_site.meta_problems() == []
    assert build_site.check() == []


# ── rev ──────────────────────────────────────────────────────────────

def test_next_rev_is_date_aware_and_never_goes_down():
    assert am.next_rev("2026-12-02.0", "2026-12-02") == "2026-12-02.1"
    assert am.next_rev("2026-12-02.9", "2026-12-02") == "2026-12-02.10"
    assert am.next_rev("2026-12-01.5", "2026-12-02") == "2026-12-02.1"            # 換日從 1 起算
    assert am.next_rev("", "2026-12-02") == "2026-12-02.1"
    assert am.next_rev("2026-12-03.2", "2026-12-02") == "2026-12-03.3"            # 時鐘倒退也不會變小


def test_today_uses_utc_plus_8():
    late_utc = datetime.datetime(2026, 12, 1, 17, 30, tzinfo=datetime.timezone.utc)   # 台灣已經 12/2 01:30
    assert am.today(late_utc) == "2026-12-02"
    assert am.now_iso(late_utc) == "2026-12-02T01:30:00+08:00"


def test_header_values_are_escaped_and_read_back():
    meta = {"url": am.NO_URL, "rev": "2026-12-02.1", "lock": 'session=a; since=x; note=改 "標題" & <b>'}
    text = am.apply('<html>\n<head>\n<meta charset="utf-8">\n<title>t</title>\n</head></html>', meta)
    assert '&quot;標題&quot; &amp; &lt;b&gt;' in text and am.read(text) == meta
    assert am.apply(text, meta) == text and am.count_blocks(text) == 1          # 再放一次＝換掉，不會變兩段


# ── 暫存的工具庫 ──────────────────────────────────────────────────────

FAKE = "fake-tool"
SESSION = "test-session-1"


@pytest.fixture
def lib(tmp_path, monkeypatch):
    """notes（手寫、已發佈）＋ fake-tool（產生的頁、還沒發佈）＋ extra.html（手寫、還沒發佈）。"""
    real_today = am.today                      # 沒給 now 時的「今天」也固定：新頁登記的 rev 不能跟著真的時鐘走
    monkeypatch.setattr(am, "today", lambda now=None: real_today(now or _at("2026-12-02")))
    root = tmp_path / "libs"
    (root / "packs").mkdir(parents=True)
    (root / "docs" / "site").mkdir(parents=True)
    shutil.copy(os.path.join(ROOT, "VERSION"), root / "VERSION")
    (root / "catalog.json").write_text(json.dumps({"bundles": {}}), encoding="utf-8")
    shutil.copy(os.path.join(ROOT, "docs", "site-tools.json"), root / "docs" / "site-tools.json")
    data = am.load(ROOT)
    data["pages"] = [e for e in data["pages"] if e["local"] in (build_site.INDEX_PAGE, "docs/site/notes.html")]
    for e in data["pages"]:                    # 固定起點：真的登記表會隨每次發佈前進，測試不能跟著它變
        e.update(rev="2026-12-02.0", lock="")
    data["unpublished"] = []
    am.save(data, str(root))
    shutil.copy(os.path.join(SITE, "notes.html"), root / "docs" / "site" / "notes.html")
    for name in ("notes", FAKE):
        shutil.copytree(os.path.join(ROOT, "packs", "notes"), root / "packs" / name, ignore=shutil.ignore_patterns("__pycache__"))
    raw = json.loads((root / "packs" / FAKE / "pack.json").read_text(encoding="utf-8"))
    raw.update({"name": FAKE, "title": "🧪 假工具", "summary": "測試用", "version": "0.0.1", "stage": "test", "group": "fake"})
    (root / "packs" / FAKE / "pack.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    (root / "docs" / "site" / "extra.html").write_text(
        '<!DOCTYPE html>\n<html>\n<head>\n<meta charset="utf-8">\n<title>另一頁</title>\n</head>\n<body>\n'
        '<p class="stamp" data-online="">線上版 還沒發佈 · 本機版 docs/site/extra.html · 頁面版本 <span data-stamp></span></p>\n'
        '</body>\n</html>\n', encoding="utf-8")
    build_site.write(str(root))
    return str(root)


def _page(lib, name):
    return _read(os.path.join(lib, "docs", "site", name))


def _entry(lib, name):
    return am.find(am.load(lib), f"docs/site/{name}")


def test_build_site_registers_new_pages_as_unpublished(lib):
    for name, made_by in ((f"{FAKE}.html", am.GENERATED_BY), ("extra.html", am.HAND)):
        section, entry = _entry(lib, name)
        assert section == "unpublished" and entry["made_by"] == made_by and entry["lock"] == ""
        assert re.match(r"^\d{4}-\d{2}-\d{2}\.0$", entry["rev"]) and "url" not in entry
        text = _page(lib, name)
        assert am.read(text) == {"url": am.NO_URL, "rev": entry["rev"], "lock": ""} and _stamp_ok(text)
    assert _entry(lib, "extra.html")[1]["title"] == "另一頁"
    assert build_site.check(lib) == [] and build_site.write(lib) == []


def test_check_catches_a_header_that_differs_from_the_registry(lib):
    path = os.path.join(lib, "docs", "site", "notes.html")
    text = _page(lib, "notes.html")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text.replace('name="artifact-rev"  content="', 'name="artifact-rev"  content="1'))
    assert any("notes.html" in p and "同步標頭" in p for p in build_site.check(lib))
    assert "docs/site/notes.html" in build_site.write(lib)
    assert build_site.check(lib) == [] and _stamp_ok(_page(lib, "notes.html"))


def test_removed_tool_drops_its_unpublished_entry(lib):
    shutil.rmtree(os.path.join(lib, "packs", FAKE))
    build_site.write(lib)
    assert _entry(lib, f"{FAKE}.html") == (None, None)
    assert build_site.check(lib) == []


@pytest.mark.parametrize("name", ["notes.html", f"{FAKE}.html", "extra.html", "index.html"])
def test_lock_then_release_round_trip(lib, name):
    start = _entry(lib, name)[1]["rev"]
    r = am.lock(name, SESSION, "改第二段", root=lib, now=_at("2026-12-02", 9))
    day = "2026-12-02"
    assert r["rev"] == am.next_rev(start, day)
    assert r["lock"] == f"session={SESSION}; since=2026-12-02T09:00:00+08:00; note=改第二段"
    text = _page(lib, name)
    assert am.read(text) == {k: r[k] for k in ("url", "rev", "lock")} and _stamp_ok(text)
    assert build_site.check(lib) == []                    # 產生器也照登記放同一個鎖
    with pytest.raises(am.MetaError):
        am.lock(name, "other-session", "也想改", root=lib)
    with pytest.raises(am.MetaError):
        am.release(name, "other-session", root=lib)
    r2 = am.release(name, SESSION, root=lib, now=_at("2026-12-02", 9))
    assert r2["rev"] == am.next_rev(r["rev"], day) and r2["lock"] == ""
    text = _page(lib, name)
    assert am.read(text)["lock"] == "" and _stamp_ok(text)
    entry = _entry(lib, name)[1]
    assert (entry["rev"], entry["lock"]) == (r2["rev"], "")
    assert build_site.check(lib) == [] and build_site.write(lib) == []


def test_lock_rolls_over_to_a_new_day(lib):
    am.lock("notes", SESSION, "x", root=lib, now=_at("2026-12-02"))
    am.release("notes", SESSION, root=lib, now=_at("2026-12-02"))
    assert _entry(lib, "notes.html")[1]["rev"] == "2026-12-02.2"
    r = am.lock("notes", SESSION, "x", root=lib, now=_at("2026-12-03"))
    assert r["rev"] == "2026-12-03.1"
    assert am.release("notes", SESSION, root=lib, now=_at("2026-12-03"))["rev"] == "2026-12-03.2"


def test_same_session_can_relock_and_owner_can_force_release(lib):
    am.lock("notes", SESSION, "x", root=lib, now=_at("2026-12-02"))
    assert am.lock("notes", SESSION, "y", root=lib, now=_at("2026-12-02"))["rev"].endswith(".2")
    with pytest.raises(am.MetaError):
        am.release("notes", root=lib)                       # 沒說是誰：不清
    assert am.release("notes", root=lib, force=True, now=_at("2026-12-02"))["lock"] == ""


def test_lock_needs_a_session_id_and_a_note(lib):
    for session, note in (("", "x"), ("has space", "x"), ("a;b", "x"), (SESSION, "  ")):
        with pytest.raises(am.MetaError):
            am.lock("notes", session, note, root=lib)
    assert _entry(lib, "notes.html")[1]["lock"] == ""


def test_bump_keeps_the_lock(lib):
    am.lock("notes", SESSION, "x", root=lib, now=_at("2026-12-02"))
    lock = _entry(lib, "notes.html")[1]["lock"]
    r = am.bump("notes", root=lib, now=_at("2026-12-02"))
    assert r["rev"] == "2026-12-02.2" and r["lock"] == lock and _stamp_ok(_page(lib, "notes.html"))


def test_first_publish_of_a_generated_page(lib):
    """尚無 → bump（.1，第一次發佈不帶 url）→ set-url（.2，帶 url 再發佈）：頁尾、入口頁卡片、登記都改好。"""
    name = f"{FAKE}.html"
    assert am.bump(name, root=lib, now=_at("2026-12-02"))["rev"].endswith(".1")
    url = "https://claude.ai/artifact/FakeToolPage123"
    r = am.set_url(FAKE, url, root=lib, now=_at("2026-12-02"))
    assert r["url"] == url and r["rev"].endswith(".2") and r["lock"] == "" and r["index_changed"]
    section, entry = _entry(lib, name)
    assert section == "pages" and entry["url"] == url
    text = _page(lib, name)
    assert f'data-online="{url}"' in text and am.read(text)["url"] == url and _stamp_ok(text)
    index = _page(lib, "index.html")
    assert f'href="{url}"' in index and _stamp_ok(index)
    assert build_site.check(lib) == [] and build_site.write(lib) == []
    assert dict(build_site.republish_list(lib))[f"docs/site/{name}"] == url
    with pytest.raises(am.MetaError):
        am.set_url(FAKE, "https://claude.ai/artifact/Another1", root=lib)       # 已經有網址：不另開一個


def test_first_publish_of_a_hand_written_page(lib):
    url = "https://claude.ai/artifact/ExtraPage456"
    am.bump("extra", root=lib, now=_at("2026-12-02"))
    am.set_url("extra", url, root=lib, now=_at("2026-12-02"))
    text = _page(lib, "extra.html")
    assert f'data-online="{url}">線上版 <a href="{url}">{url}</a> · 本機版' in text
    assert am.read(text) == {"url": url, "rev": "2026-12-02.2", "lock": ""} and _stamp_ok(text)
    assert build_site.check(lib) == []


def test_set_url_refuses_bad_or_taken_urls(lib):
    for bad in ("", "https://example.com/artifact/x", "https://claude.ai/artifact/"):
        with pytest.raises(am.MetaError):
            am.set_url("extra", bad, root=lib)
    notes_url = _entry(lib, "notes.html")[1]["url"]
    with pytest.raises(am.MetaError):
        am.set_url("extra", notes_url, root=lib)
    assert _entry(lib, "extra.html")[0] == "unpublished"


def test_legacy_manual_registration_is_merged(lib):
    """照舊步驟把網址直接加進 pages（沒有 rev／lock）：build_site 合併成一筆，rev 沿用。"""
    data = am.load(lib)
    rev = am.find(data, f"docs/site/{FAKE}.html")[1]["rev"]
    data["pages"].append({"title": "假工具", "url": "https://claude.ai/artifact/Manual789", "local": f"docs/site/{FAKE}.html",
                          "tool": FAKE, "made_by": "產生"})
    with open(os.path.join(lib, "docs", "artifacts.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    assert any("artifacts.json" in p for p in build_site.check(lib))
    build_site.write(lib)
    section, entry = _entry(lib, f"{FAKE}.html")
    assert section == "pages" and entry["rev"] == rev and entry["lock"] == ""
    assert [e["local"] for _, e in [(s, e) for s in ("pages", "unpublished") for e in am.load(lib)[s]]].count(
        f"docs/site/{FAKE}.html") == 1
    assert build_site.check(lib) == []


# ── 比對線上版 ────────────────────────────────────────────────────────

def _online(tmp_path, text):
    path = tmp_path / "online.html"
    path.write_text(text, encoding="utf-8", newline="\n")
    return str(path)


def test_compare_verdicts(lib, tmp_path):
    local = _page(lib, "notes.html")
    assert am.compare("notes", _online(tmp_path, local), root=lib)["verdict"].startswith("一致")
    older = am.apply(local, {**am.read(local), "rev": "2026-01-01.1"})
    r = am.compare("notes", _online(tmp_path, older), root=lib)
    assert r["verdict"].startswith("本機領先") and r["ok"]
    newer = am.apply(local, {**am.read(local), "rev": "2999-01-01.1"})
    r = am.compare("notes", _online(tmp_path, newer), root=lib)
    assert r["verdict"].startswith("本機落後") and not r["ok"]
    taken = am.apply(local, {**am.read(local), "lock": "session=someone-else; since=x; note=y"})
    r = am.compare("notes", _online(tmp_path, taken), root=lib)
    assert r["verdict"].startswith("鎖被占用") and not r["ok"]
    assert am.compare("notes", _online(tmp_path, taken), root=lib, session="someone-else")["ok"]
    bare = am.BLOCK.sub("", local)
    assert am.compare("notes", _online(tmp_path, bare), root=lib)["verdict"].startswith("線上沒有標頭")


def test_compare_strips_the_platform_wrapper(lib, tmp_path):
    """Artifact 的 read 讀回來的頁外面多一層平台的殼；拆掉後跟本機一樣才算「一致」，殼裡面有改就不是。"""
    local = _page(lib, "notes.html")
    shell = "<!doctype html><html><head><meta charset=utf8><style>body{margin:0}</style></head><body>\n"
    wrapped = shell + local + "\n</body></html>"
    assert am.unwrap_online(wrapped) == local
    assert am.unwrap_online(local) == local                              # 沒有殼就原樣
    assert am.compare("notes", _online(tmp_path, wrapped), root=lib)["verdict"].startswith("一致")
    edited = shell + local.replace("</body>", "<p>線上多一行</p></body>", 1) + "\n</body></html>"
    assert not am.compare("notes", _online(tmp_path, edited), root=lib)["verdict"].startswith("一致")
    no_rev = local.replace('name="artifact-rev"', 'name="artifact-revision"')
    assert am.compare("notes", _online(tmp_path, no_rev), root=lib)["verdict"].startswith("衝突")
    edited = local.replace("<title>", "<title>改過 ")
    assert am.compare("notes", _online(tmp_path, edited), root=lib)["verdict"].startswith("本機領先")


def test_command_line(lib, tmp_path, capsys):
    assert am.main(["--root", lib, "show"]) == 0
    assert "docs/site/notes.html  [一致]" in capsys.readouterr().out
    assert am.main(["--root", lib, "lock", "notes.html", "--session", SESSION, "--note", "改字"]) == 0
    assert "lock session=" + SESSION in capsys.readouterr().out
    assert am.main(["--root", lib, "lock", "notes", "--session", "other", "--note", "x"]) == 2
    assert "別的 session" in capsys.readouterr().out
    online = _online(tmp_path, _page(lib, "notes.html"))
    assert am.main(["--root", lib, "compare", "notes", online, "--session", SESSION]) == 0
    assert am.main(["--root", lib, "release", "docs/site/notes.html", "--session", SESSION]) == 0
    assert am.main(["--root", lib, "compare", "notes", online, "--session", SESSION]) == 0   # 線上鎖是自己的、本機 rev 較新
    assert am.main(["--root", lib, "compare", "notes", online]) == 3          # 沒說自己是誰：線上的鎖算別人的
    assert am.main(["--root", lib, "bump", "extra"]) == 0
    assert am.main(["--root", lib, "set-url", "extra", "https://claude.ai/artifact/CliPage1"]) == 0
    out = capsys.readouterr().out
    assert "https://claude.ai/artifact/CliPage1" in out
    assert build_site.check(lib) == []
