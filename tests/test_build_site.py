# -*- coding: utf-8 -*-
"""公開入口頁是產生的（scripts/build_site.py，docs/CONTRIBUTING-TOOLS.md）：

- docs/site/index.html 等於產生器現在的輸出；手寫的工具頁不會被動到；
- 加一個新工具資料夾（只有 pack.json，沒寫任何 HTML）→ 入口頁多一張卡片、多一頁簡單說明頁、index.json 也有它，
  下載連結照 scripts/links.py；登記了線上網址之後卡片改連線上頁；工具拿掉，產生的頁也跟著拿掉。
"""
import hashlib
import html as html_lib
import json
import os
import re
import shutil

import pytest

import build as build_script
import build_site
import links
import site_stamp
from conftest import PACK_NAMES, ROOT

STAMP = re.compile(r"(<span data-stamp>)(.*?)(</span>)", re.S)


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def _stamp_ok(html):
    found = STAMP.findall(html)
    digest = hashlib.sha256(STAMP.sub(r"\1\3", html).encode("utf-8")).hexdigest()[:10]
    return len(found) == 1 and found[0][1].startswith(digest + " · ")


# ── 這個 repo ─────────────────────────────────────────────────────────

def test_overview_is_what_the_generator_makes_now():
    assert build_site.check() == [], "跑 python scripts/build_site.py"


def test_every_tool_has_a_card_linking_its_online_page():
    page = _read(os.path.join(ROOT, "docs", "site", "index.html"))
    if build_site.is_hand_written(os.path.join(ROOT, build_site.INDEX_PAGE)):
        pytest.skip("入口頁已改手寫（線上版是正本）：卡片與版本字樣要手動改，見 docs/ARTIFACTS.md")
    assert build_site.GENERATED in page
    urls = build_site.online_urls()
    versions = links.current_versions()
    for name in PACK_NAMES:
        assert f"{name} · v{versions[name]}" in page, name
        url = urls.get(f"docs/site/{name}.html")
        if url:
            assert f'href="{url}"' in page, name
        else:                     # 還沒有手寫說明頁、還沒發佈（例：google-sheets）：卡片連到 GitHub 上的 README
            assert f'href="{build_site.readme_url(name)}"' in page, name
            assert not build_site.is_hand_written(os.path.join(ROOT, "docs", "site", f"{name}.html")), name
    assert f"所有工具（{len(PACK_NAMES)} 個）" in page


def test_hand_written_tool_pages_are_left_alone():
    """產生器只產生入口頁，和還沒有手寫說明頁的工具的簡單頁；手寫頁它不碰。
    產生的頁發佈後也會登記網址（made_by＝產生），所以「有沒有網址」不等於「是不是手寫」，要看 docs/artifacts.json 的 made_by。"""
    made_by = {p["local"]: p.get("made_by", "") for p in build_site.registry()}
    generated = set()
    for name in PACK_NAMES:
        local = f"docs/site/{name}.html"
        hand_written = build_site.is_hand_written(os.path.join(ROOT, local))
        if local in made_by:
            assert hand_written == (made_by[local] == "手寫"), name
        else:
            assert not hand_written, name   # 沒登記的一定是產生的（還沒發佈）
        if not hand_written:
            generated.add(local)
    index_generated = not build_site.is_hand_written(os.path.join(ROOT, build_site.INDEX_PAGE))
    assert set(build_site.outputs()) == ({build_site.INDEX_PAGE} if index_generated else set()) | generated


def test_template_typos_are_caught():
    with pytest.raises(KeyError):
        build_site.fill("<b>{{no_such_thing}}</b>", {"title": "x"})
    assert build_site.fill("{{a}}|{{{a}}}", {"a": "<i>"}) == "&lt;i&gt;|<i>"


def test_list_republish_names_every_page_with_its_url():
    rows = dict(build_site.republish_list())
    assert rows["docs/site/index.html"] == "https://claude.ai/artifact/M8zGBGy9kRtGTjNS24wBVL"
    assert set(rows) == {f"docs/site/{n}" for n in os.listdir(os.path.join(ROOT, "docs", "site")) if n.endswith(".html")}
    # 沒有網址的只能是產生的、還沒第一次發佈的頁
    for rel, url in rows.items():
        assert url or build_site.GENERATED in _read(os.path.join(ROOT, rel)), rel


# ── 假的新工具 ────────────────────────────────────────────────────────

FAKE = "fake-tool"


@pytest.fixture
def lib(tmp_path):
    """一份小工具庫：notes（有手寫頁）＋假的新工具 fake-tool（只有 pack.json 等原始檔，沒寫任何 HTML）。"""
    root = tmp_path / "libs"
    (root / "packs").mkdir(parents=True)
    (root / "docs" / "site").mkdir(parents=True)
    shutil.copy(os.path.join(ROOT, "VERSION"), root / "VERSION")
    (root / "catalog.json").write_text(json.dumps({"bundles": {"starter": {"title": "入門：每天用得到", "summary": "x",
                                                                        "packs": ["notes", FAKE]}}}), encoding="utf-8")
    shutil.copy(os.path.join(ROOT, "docs", "artifacts.json"), root / "docs" / "artifacts.json")
    shutil.copy(os.path.join(ROOT, "docs", "site-tools.json"), root / "docs" / "site-tools.json")
    shutil.copy(os.path.join(ROOT, "docs", "site", "notes.html"), root / "docs" / "site" / "notes.html")
    shutil.copytree(os.path.join(ROOT, "packs", "notes"), root / "packs" / "notes",
                    ignore=shutil.ignore_patterns("__pycache__"))
    fake = root / "packs" / FAKE
    shutil.copytree(os.path.join(ROOT, "packs", "notes"), fake, ignore=shutil.ignore_patterns("__pycache__"))
    raw = json.loads((fake / "pack.json").read_text(encoding="utf-8"))
    raw.update({"name": FAKE, "title": "🧪 假工具", "summary": "測試用的新工具：產生器要自己把它列出來",
                "version": "0.0.1", "stage": "test", "group": "fake", "access": "owner",
                "help": {"featured": ["add"],
                         "commands": {"add": {"plain": "記一筆", "examples": [{"text": "買牛奶", "note": "記下來"}]}}},
                "site": {"line": "一句話的說明"}})
    (fake / "pack.json").write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(root)


def test_new_pack_appears_in_overview_with_a_generated_page(lib):
    changed = build_site.write(lib)
    assert set(changed) == {"docs/site/index.html", f"docs/site/{FAKE}.html"}      # notes.html 是手寫的，不動
    page = _read(os.path.join(lib, "docs", "site", "index.html"))
    assert f"{FAKE} · v0.0.1" in page and "假工具" in page and "一句話的說明" in page
    assert "<code class=\"t-ex\">/fake 買牛奶</code>" in page                          # 從 help 區塊來的範例
    assert f'href="{build_site.readme_url(FAKE)}"' in page                              # 還沒有線上頁 → README
    assert build_site.NO_PAGE in page and "🔧 test" in page and "👤 單人用" in page
    assert "所有工具（2 個）" in page
    assert links.tools_zip(lib) in page and links.problems_in("index", page, root=lib) == []

    tool = _read(os.path.join(lib, "docs", "site", f"{FAKE}.html"))
    assert links.pack_url(FAKE, root=lib) in tool                                       # 下載連結＝links.py
    assert links.pack_file(FAKE, "0.0.1") in tool
    assert "/fake 買牛奶" in tool and "記一筆" in tool and build_site.NO_PAGE in tool
    assert 'data-online=""' in tool and build_site.GENERATED in tool
    assert links.problems_in("tool", tool, root=lib) == []
    assert _stamp_ok(page) and _stamp_ok(tool)
    assert build_site.check(lib) == []
    assert build_site.write(lib) == []                                                  # 第二次沒有變
    assert dict(build_site.republish_list(lib))[f"docs/site/{FAKE}.html"] == ""        # 還沒有網址


def test_new_pack_links_its_artifact_once_registered(lib):
    build_site.write(lib)
    reg_path = os.path.join(lib, "docs", "artifacts.json")
    reg = json.loads(_read(reg_path))
    url = "https://claude.ai/artifact/FakeToolPage123"
    reg["pages"].append({"title": "假工具", "url": url, "local": f"docs/site/{FAKE}.html", "tool": FAKE, "made_by": "產生"})
    with open(reg_path, "w", encoding="utf-8") as f:
        json.dump(reg, f, ensure_ascii=False)
    assert set(build_site.check(lib)) and set(build_site.write(lib)) == {"docs/site/index.html", f"docs/site/{FAKE}.html"}
    assert f'href="{url}"' in _read(os.path.join(lib, "docs", "site", "index.html"))
    tool = _read(os.path.join(lib, "docs", "site", f"{FAKE}.html"))
    assert f'data-online="{url}"' in tool and _stamp_ok(tool)
    assert dict(build_site.republish_list(lib))[f"docs/site/{FAKE}.html"] == url


def test_new_pack_is_in_index_json(lib, tmp_path):
    out = str(tmp_path / "dist")
    result = build_script.build(out_dir=out, root=lib)
    assert result["problems"] == [], result["problems"]
    by_name = {e["name"]: e for e in result["index"]["packs"]}
    assert set(by_name) == {"notes", FAKE}
    entry = by_name[FAKE]
    assert entry["version"] == "0.0.1" and entry["stage"] == "test" and entry["line"] == "一句話的說明"
    assert entry["file"] == links.pack_file(FAKE, "0.0.1") and os.path.isfile(os.path.join(out, entry["file"]))
    assert links.pack_url(FAKE, root=lib).endswith("/" + entry["file"])
    assert by_name["notes"]["line"].startswith("隨手記一筆，也能當子彈筆記")


def test_removed_pack_drops_its_generated_page(lib):
    build_site.write(lib)
    shutil.rmtree(os.path.join(lib, "packs", FAKE))
    assert any(FAKE in p for p in build_site.check(lib))
    build_site.write(lib)
    assert not os.path.exists(os.path.join(lib, "docs", "site", f"{FAKE}.html"))
    assert FAKE not in _read(os.path.join(lib, "docs", "site", "index.html"))


def test_bad_site_block_is_refused(lib):
    path = os.path.join(lib, "packs", FAKE, "pack.json")
    raw = json.loads(_read(path))
    raw["site"]["colour"] = "red"
    with open(path, "w", encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False)
    with pytest.raises(ValueError):
        build_site.tools(lib)
    assert any("colour" in p for p in build_script.build(check_only=True, root=lib)["problems"])


def test_stamp_module_is_the_one_the_generator_uses():
    assert build_site.site_stamp.STAMP.pattern == site_stamp.STAMP.pattern


# ── 產生的工具頁的說明欄位（docs/site-tools.json 的 about、needs、facts、notes、disclaimer、effects…）──────────

CMD_ROW = re.compile(r'<li><code>(.*?)</code><span>.*?</span>(?:<i class="fx (\w+)"[^>]*>)?', re.S)


def _cmd_rows(page):
    block = page.split('<ul class="cmds">', 1)[1].split("</ul>", 1)[0] if '<ul class="cmds">' in page else ""
    return [(html_lib.unescape(m.group(1)), m.group(2)) for m in CMD_ROW.finditer(block)]


def test_generated_pages_show_commands_synox_really_has(synox_bot):
    """產生的頁上每一個指令，第一個字都是真的 SYNOX 裡打得到的指令（例：預設指令是 /road，不是 /road_now）；
    標了唯讀／會寫入／危險的，跟工具向 SYNOX 宣告的 effect 一樣。"""
    bot = synox_bot()
    for t in build_site.tools():
        if t["hand_written"]:
            continue
        group = bot.app.registry.node(t["group"])
        assert group is not None, t["name"]
        effect = {name: n.effect for n in group.walk() if not n.is_group for name in n.names}
        page = _read(os.path.join(ROOT, t["local"]))
        rows = _cmd_rows(page)
        assert rows or not (t["help"].get("commands") or t["site"].get("commands")), t["name"]
        for typed, fx in rows:
            word = typed.split()[0]
            assert word in effect, f"{t['name']}: 頁上的 {word} 不是 SYNOX 裡的指令（site.default 寫對了嗎？）"
            if fx:
                assert fx == effect[word], f"{t['name']}: {word} 標 {fx}，SYNOX 宣告的是 {effect[word]}"


def test_tools_with_page_text_are_real_pages():
    """寫了 about 的工具：產生的頁有「這是什麼」「資料與安全」，不再標「說明頁還沒寫」（頁上與入口頁卡片都是）；
    capabilities 有 subprocess、沒有 network 的工具不能只說「不連網」。"""
    index = _read(os.path.join(ROOT, "docs", "site", "index.html"))
    index_generated = build_site.GENERATED in index
    for t in build_site.tools():
        if t["hand_written"]:
            continue
        page = _read(os.path.join(ROOT, t["local"]))
        assert "<h2>資料與安全</h2>" in page, t["name"]
        card = ""
        if index_generated:       # 手寫的入口頁卡片是 JS 組的，不逐張比
            card = index[index.rindex("<article", 0, index.index(f"{t['name']} · v")):]
            card = card[:card.index("</article>")]
        if t["site"].get("about"):
            assert "<h2>這是什麼</h2>" in page and build_site.NO_PAGE not in page, t["name"]
            assert build_site.NO_PAGE not in card, t["name"]
        else:
            assert build_site.NO_PAGE in page and (build_site.NO_PAGE in card or not index_generated), t["name"]
        if build_site.runs_programs(t) and not t["network"]:
            assert build_site.NET_SUBPROCESS in page and (build_site.NET_SUBPROCESS in card or not index_generated), t["name"]
            assert ">不連網<" not in page and ">不用上網<" not in card, t["name"]


def _write_fake(lib, **site):
    path = os.path.join(lib, "packs", FAKE, "pack.json")
    raw = json.loads(_read(path))
    raw["site"] = {"line": "一句話的說明", **site}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False)
    return raw


def test_page_fields_render_escaped(lib):
    _write_fake(lib, default="add", examples={"add": "買雞蛋"}, effects={"add": "write"},
                disclaimer="這不是 <b>X</b> 的官方工具。",
                about=["第一段 **重點** 與 `/fake 買雞蛋`。", "看 [說明](https://example.com/a?b=1&c=2)，[壞連結](javascript:alert(1))。"],
                needs=["一把 <script>alert(1)</script> 金鑰"],
                facts=[["💰", "會花錢嗎", "不用錢"]], net="只連 `example.com`。", notes=["**🧪 test**：只用假資料試過。"])
    build_site.write(lib)
    tool = _read(os.path.join(lib, "docs", "site", f"{FAKE}.html"))
    assert '<p class="brand" role="note">這不是 &lt;b&gt;X&lt;/b&gt; 的官方工具。</p>' in tool
    assert "<p>第一段 <b>重點</b> 與 <code>/fake 買雞蛋</code>。</p>" in tool
    assert '<a href="https://example.com/a?b=1&amp;c=2" target="_blank" rel="noopener">說明</a>' in tool
    assert "[壞連結](javascript:alert(1))" in tool                                     # 不是 https 的連結原樣留字、不變成 <a>
    assert '<a href="javascript' not in tool and "<script>" not in tool and "&lt;script&gt;" in tool
    assert "<b>會花錢嗎</b>：不用錢" in tool and "不連網、不開別的程式。只連 <code>example.com</code>。" in tool
    assert "<li><b>🧪 test</b>：只用假資料試過。</li>" in tool and build_site.readme_url(FAKE) in tool
    assert '<li><code>/fake 買雞蛋</code><span>記一筆</span><i class="fx write">會寫入</i></li>' in tool
    assert build_site.NO_PAGE not in tool
    order = [tool.index(x) for x in ('<p class="brand"', "<h2>這是什麼</h2>", "<h2>要先準備</h2>", "<h2>指令</h2>",
                                     "<h2>怎麼裝</h2>", "<h2>資料與安全</h2>", "<h2>現在的狀態</h2>")]
    assert order == sorted(order)
    index = _read(os.path.join(lib, "docs", "site", "index.html"))
    card = index[index.rindex("<article", 0, index.index(f"{FAKE} · v")):]
    card = card[:card.index("</article>")]
    assert build_site.NO_PAGE not in card and "/fake 買雞蛋" in card                       # 卡片的範例也照 site.examples
    assert build_site.check(lib) == []


def test_default_command_is_typed_as_the_group(lib):
    raw = _write_fake(lib)
    raw["help"]["commands"]["now"] = {"plain": "現在", "examples": ["國1"]}
    raw["help"]["featured"] = ["now", "add"]
    raw["site"]["default"] = "now"
    with open(os.path.join(lib, "packs", FAKE, "pack.json"), "w", encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False)
    build_site.write(lib)
    rows = _cmd_rows(_read(os.path.join(lib, "docs", "site", f"{FAKE}.html")))
    assert [r[0] for r in rows] == ["/fake 國1", "/fake_add 買牛奶"]


@pytest.mark.parametrize("site", [{"default": "nope"}, {"effects": {"add": "delete"}}, {"effects": {"nope": "read"}},
                                  {"examples": {"nope": "x"}}, {"about": "一段字不是清單"}, {"facts": [["💰", "少一格"]]},
                                  {"commands": [["fake 少了斜線", "x", "read"]]}, {"disclaimer": ""}])
def test_bad_page_fields_are_refused(lib, site):
    _write_fake(lib, **site)
    with pytest.raises(ValueError):
        build_site.tools(lib)
    assert build_script.build(check_only=True, root=lib)["problems"]


def test_subprocess_tool_is_not_called_offline(lib):
    path = os.path.join(lib, "packs", FAKE, "pack.json")
    raw = json.loads(_read(path))
    raw["capabilities"] = ["subprocess"]
    with open(path, "w", encoding="utf-8") as f:
        json.dump(raw, f, ensure_ascii=False)
    build_site.write(lib)
    tool = _read(os.path.join(lib, "docs", "site", f"{FAKE}.html"))
    card = _read(os.path.join(lib, "docs", "site", "index.html"))
    card = card[card.rindex("<article", 0, card.index(f"{FAKE} · v")):]
    card = card[:card.index("</article>")]
    assert build_site.NET_SUBPROCESS in tool and ">不連網<" not in tool and "可能連網、可能收費" in tool
    assert build_site.NET_SUBPROCESS in card and "不用上網" not in card
