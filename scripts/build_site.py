"""公開頁產生器：入口頁 docs/site/index.html（＋還沒有手寫說明頁的工具的簡單頁）從資料產生，新工具自動出現。

    python scripts/build_site.py                          產生（有變才寫，寫了就重新蓋頁面版本）
    python scripts/build_site.py --check                  只檢查：頁面是不是產生器現在的輸出（不是＝回 2）
    python scripts/build_site.py --list-republish         列出每一頁「本機檔 → 線上網址」（發佈後要重新發佈的）
    python scripts/build_site.py --list-republish --since origin/main   只列跟那個 git 版本比有改的頁

資料（版本只在 pack.json，這裡不寫任何版本）：
- packs/<名字>/pack.json：name、title（「emoji 名字」）、summary、version、stage、access、capabilities、group、help；
  選填的 `site` 區塊：{"emoji", "name", "line", "example", "status", "network"}（說明見 docs/CONTRIBUTING-TOOLS.md）；
- docs/site-tools.json：同樣的欄位，優先於 pack.json 的 site（不打包進 .synoxpack，改它不用升版）＋卡片順序 order；
  產生的工具頁還收 PAGE_KEYS（default、examples、effects、commands、disclaimer、about、needs、install（裝在哪，id="install"）、setup（第一次設定，id="first-setup"）、ai（用哪個 AI，id="ai"）、facts、net、notes，
  見 docs/CONTRIBUTING-TOOLS.md 2b；字經 md() 跳脫，只認 `程式碼`、**粗體**、[字](https://…)）；
  capabilities 有 subprocess、沒有 network 的工具標「本身不連網 · 會執行別的程式」，不標「不用上網」；
- docs/artifacts.json：每一頁的線上網址（Artifact）；工具卡片連到它，沒有就連到 GitHub 上的 README；
  也是每一頁同步標頭（artifact-url／rev／lock，scripts/artifact_meta.py）的正本：產生的頁由樣板的 {{{artifact_meta}}} 放進去，
  手寫頁（與衣櫃頁）由這支換掉頁面上那一段；沒登記的頁這支會自動登記成還沒發佈（unpublished，rev＝今天.0）；
- catalog.json（建議群組）、VERSION（發佈 tag）、costumes/（衣櫃幾套）。
pack.json 寫了 `warnings`（作者標的警告，SYNOX ADR 0041；整理規則在 scripts/pack_warnings.py）：入口頁卡片、產生的工具頁
在標題下面用紅色框列出每一條（字＋建議）；這種工具的標題、徽章不准有「官方」兩個字（不能看起來像官方背書；有就不產生、報錯）。
手寫的工具頁要自己把每一條警告的字寫進頁面，--check 會查。沒有工具帶警告時，頁面跟以前逐位元組相同（警告的 CSS 也只在有警告時才印）。
樣板（給設計的人改）：scripts/site_index_template.html、scripts/site_tool_template.html。
  {{名字}}＝跳脫過的字，{{{名字}}}＝組好的 HTML；<!-- BEGIN:x -->…<!-- END:x --> 是重複用的片段；<!--# … --> 是只在樣板裡的註解。
docs/site/<名字>.html 已經有手寫的（沒有 GENERATED 那行註解）就不動內容（只換 <head> 的同步標頭那一段）；只有沒有頁、或頁是這支產生的，才（重新）產生。
下載連結都走 scripts/links.py（LINK_MODE），頁尾的線上網址與頁面版本照 scripts/site_stamp.py。只用標準函式庫，不連網。
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import subprocess
import sys

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
import artifact_meta  # noqa: E402
import links  # noqa: E402
import pack_warnings  # noqa: E402
import site_stamp  # noqa: E402

ROOT = links.ROOT
INDEX_TEMPLATE = os.path.join(SCRIPTS, "site_index_template.html")
TOOL_TEMPLATE = os.path.join(SCRIPTS, "site_tool_template.html")
GENERATED = "generated: scripts/build_site.py"
CARD_KEYS = ("emoji", "name", "line", "example", "status", "network", "verified")  # 入口頁卡片（pack.json 的 site 也收）
# 產生的工具頁才用的欄位（建議只寫在 docs/site-tools.json：不打包，改字不用升版）。說明見 docs/CONTRIBUTING-TOOLS.md 2b。
PAGE_KEYS = ("default", "examples", "effects", "commands", "disclaimer", "about", "needs", "install", "setup", "ai", "facts",
             "net", "notes")
SITE_KEYS = CARD_KEYS + PAGE_KEYS
EFFECTS = {   # 指令右邊的標籤（跟手寫頁同一套 .fx 樣式）；值＝SYNOX registry 的 effect（tests/test_build_site.py 對真的 SYNOX 比）
    "read": ("read", "唯讀", ""),
    "write": ("write", "會寫入", ""),
    "danger": ("danger", "危險", "AI 要做這件事時，SYNOX 會先送確認卡給你按"),
}
NET_SUBPROCESS = "本身不連網 · 會執行別的程式"   # capabilities 有 subprocess、沒有 network 的工具（卡片與工具頁的徽章）
NET_SUBPROCESS_HINT = "這個工具自己不連網，但會執行別的程式（例如你另外裝的工具）；那個程式可能連網、可能收費，看工具頁的說明"
INDEX_PAGE = "docs/site/index.html"
WARDROBE_PAGE = "docs/site/wardrobe.html"

STAGES = ("test", "alpha", "beta", "stable")
STAGE_LABEL = {"test": "🔧 test", "alpha": "🧪 alpha", "beta": "🚧 beta", "stable": "⭐ stable"}
STAGE_WORD = {"test": "測試中", "alpha": "早期版", "beta": "公測版", "stable": "穩定版"}
ACCESS = {   # (標籤, 滑過去的說明) —— 跟 SYNOX 網頁「工具庫（官方）」卡片同一份字（synox/packs/catalog.py 的 TEXT）
    "owner": ("👤 單人用", "只有安裝 SYNOX 的那個人能用；伺服器版的其他人看不到"),
    "member": ("👥 伺服器版也能用", "伺服器版裡每個人都能用，各自一份資料"),
}
SECTIONS = (("local", "存在你電腦裡的"), ("online", "要連到別的網站的"))
NET_WORD = {False: "不用上網", True: "要上網"}                     # 入口頁卡片「上網」那一格
TESTED = {   # 入口頁卡片「測過嗎」那一格；工具自己寫了 status 就用它的
    "test": "還在試做，隨時會改", "alpha": "能用，但還沒有人長期用過",
    "beta": "有人實際用過一陣子", "stable": "長期實際用過",
}
VERIFIED_LABEL = "✓ 實測通過"     # site.verified 列的版本＝現在的版本才標（docs/CONTRIBUTING-TOOLS.md）
VERIFIED_TEXT = "擁有者在真的 SYNOX 上試過這一版"
NO_PAGE = "說明頁還沒寫"          # 沒有手寫說明頁（只有產生的簡單頁）
NOT_ONLINE = "說明頁還沒上線"     # 有手寫頁，但 docs/artifacts.json 還沒有它的網址


# ── 樣板 ──────────────────────────────────────────────────────────────

TEMPLATE_COMMENT = re.compile(r"<!--#.*?-->\n?", re.S)
BLOCK = re.compile(r"<!-- BEGIN:(\w+) -->\n?(.*?)<!-- END:\1 -->\n?", re.S)
PLACE = re.compile(r"\{\{\{(\w+)\}\}\}|\{\{(\w+)\}\}")


def load_template(path: str):
    """樣板 → (頁面本體, {片段名: 片段})。<!--# --> 註解拿掉、片段從本體拿掉。"""
    with open(path, encoding="utf-8") as f:
        text = TEMPLATE_COMMENT.sub("", f.read())
    blocks = {m.group(1): m.group(2) for m in BLOCK.finditer(text)}
    return BLOCK.sub("", text), blocks


def fill(text: str, data: dict, where: str = "樣板") -> str:
    """{{x}}＝html 跳脫、{{{x}}}＝原樣。樣板用了資料裡沒有的名字＝錯（打錯字馬上知道）。"""
    def sub(m):
        key = m.group(1) or m.group(2)
        if key not in data:
            raise KeyError(f"{where} 用了 {{{{{key}}}}}，但產生器沒有這個資料（可用：{'、'.join(sorted(data))}）")
        value = "" if data[key] is None else str(data[key])
        return value if m.group(1) else html.escape(value, quote=True)
    return PLACE.sub(sub, text)


# ── 資料 ──────────────────────────────────────────────────────────────

def _load_json(path: str, default):
    if not os.path.isfile(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def registry(root: str = ROOT) -> list:
    """docs/artifacts.json 的 pages（每一頁：title、url、local、tool、made_by）。"""
    return list(_load_json(os.path.join(root, "docs", "artifacts.json"), {}).get("pages") or [])


def online_urls(root: str = ROOT) -> dict:
    """{本機檔（docs/site/x.html）: 線上網址}。"""
    return {p["local"]: p["url"] for p in registry(root) if p.get("local") and p.get("url")}


def site_overrides(root: str = ROOT) -> dict:
    return _load_json(os.path.join(root, "docs", "site-tools.json"), {})


def split_title(title: str):
    """「📒 隨手記」→ ("📒", "隨手記")；開頭不是符號就沒有 emoji。"""
    head, _, rest = (title or "").strip().partition(" ")
    if rest and head and not any(ch.isalnum() for ch in head):
        return head, rest.strip()
    return "", (title or "").strip()


def is_hand_written(path: str) -> bool:
    if not os.path.isfile(path):
        return False
    with open(path, encoding="utf-8") as f:
        return GENERATED not in f.read()


def _first_example(raw: dict, cmd: str, site: dict = None) -> str:
    """一個指令頁面上要顯示的範例參數：site.examples 有寫就用它（不用改 pack.json 就能換掉範例），否則 help 的第一個範例。"""
    override = (site or {}).get("examples") or {}
    if cmd in override:
        return override[cmd]
    examples = (((raw.get("help") or {}).get("commands") or {}).get(cmd) or {}).get("examples") or []
    if not examples:
        return ""
    return examples[0]["text"] if isinstance(examples[0], dict) else str(examples[0])


def help_order(raw: dict) -> list:
    """help 的指令：featured 在前（照它的順序），其他照 pack.json 的順序。"""
    block = raw.get("help") or {}
    commands = block.get("commands") or {}
    featured = list(block.get("featured") or [])
    return featured + [c for c in commands if c not in featured]


def help_example(raw: dict, site: dict = None) -> str:
    """help 區塊的第一個範例 → 「/群組 參數」（指令名照 slash()；不對就寫 site.example 或 site.default）。"""
    for cmd in help_order(raw):
        text = _first_example(raw, cmd, site)
        if text:
            return f"{slash(raw, cmd, site)} {text}".strip()
    return ""


def slash(raw: dict, cmd: str, site: dict = None) -> str:
    """help 的指令名 → 使用者打的字。site.default 寫了＝那一個是群組的預設指令（SYNOX 的 default=True，打 /群組）；
    沒寫就猜：add、或跟群組同名的＝/群組，其他＝/群組_指令。"""
    group = raw.get("group") or raw["name"]
    default = (site or {}).get("default")
    if default:
        return f"/{group}" if cmd == default else f"/{group}_{cmd}"
    return f"/{group}" if cmd in ("add", group) else f"/{group}_{cmd}"


def page_field_problems(name: str, raw: dict, site: dict) -> list:
    """產生頁用的欄位寫錯（型別、指令名不在 help 裡）→ 問題；tools() 遇到就報錯，build.py --check 也會擋。"""
    commands = set(((raw.get("help") or {}).get("commands") or {}))
    out = []

    def check(cond, msg):
        if not cond:
            out.append(f"{name}：site.{msg}")
    if "default" in site:
        check(isinstance(site["default"], str) and site["default"] in commands,
              f"default 要是 help 裡的一個指令名（{site['default']!r}）")
    for key in ("examples", "effects"):
        if key in site:
            value = site[key]
            check(isinstance(value, dict) and all(isinstance(v, str) for v in value.values()), f"{key} 要是 {{指令名: 字}}")
            if isinstance(value, dict):
                unknown = sorted(set(value) - commands)
                check(not unknown, f"{key} 有 help 裡沒有的指令：{'、'.join(unknown)}")
    if isinstance(site.get("effects"), dict):
        bad = sorted(k for k, v in site["effects"].items() if v not in EFFECTS)
        check(not bad, f"effects 只能寫 {'／'.join(EFFECTS)}（{'、'.join(bad)}）")
    for key in ("disclaimer", "net"):
        if key in site:
            check(isinstance(site[key], str) and site[key].strip() != "", f"{key} 要是一段不是空的字")
    for key in ("about", "needs", "install", "setup", "ai", "notes"):
        if key in site:
            value = site[key]
            check(isinstance(value, list) and value and all(isinstance(v, str) and v.strip() for v in value),
                  f"{key} 要是一串（list）不是空的字")
    if "commands" in site:
        ok = isinstance(site["commands"], list) and site["commands"] and all(
            isinstance(c, list) and len(c) == 3 and all(isinstance(x, str) for x in c) and c[0].startswith("/")
            and c[2] in EFFECTS for c in site["commands"])
        check(ok, f"commands 要是一串 [打的字（/開頭）, 做什麼, {'／'.join(EFFECTS)}]")
    if "facts" in site:
        ok = isinstance(site["facts"], list) and all(
            isinstance(f, list) and len(f) == 3 and all(isinstance(x, str) and x.strip() for x in f) for f in site["facts"])
        check(ok, "facts 要是一串 [圖示, 標題, 內容]")
    return out


# 頁面上的字（site 的 about、needs、facts、notes、disclaimer、net）：先整段 html 跳脫，再認三種寫法：
# `程式碼`、**粗體**、[字](https://網址)（只收 https）。
_MD_CODE = re.compile(r"`([^`]+)`")
_MD_BOLD = re.compile(r"\*\*(.+?)\*\*")
_MD_LINK = re.compile(r"\[([^\]]+)\]\((https://[^\s)\"<>]+)\)")


def md(text: str) -> str:
    out = html.escape(text, quote=True)
    out = _MD_LINK.sub(lambda m: f'<a href="{m.group(2)}" target="_blank" rel="noopener">{m.group(1)}</a>', out)
    out = _MD_CODE.sub(r"<code>\1</code>", out)
    return _MD_BOLD.sub(r"<b>\1</b>", out)


def runs_programs(t: dict) -> bool:
    """capabilities 有 subprocess：會執行別的程式（例如另外裝的工具），那個程式可能自己連網。"""
    return "subprocess" in ((t.get("raw") or {}).get("capabilities") or [])


def net_line(t: dict) -> str:
    """「資料與安全」第一條：連不連網（照 capabilities 說實話），後面接 site.net 的細節。"""
    if t["network"]:
        base = "要連網" + ("，也會執行別的程式" if runs_programs(t) else "") + "。"
    elif runs_programs(t):
        base = "這個工具本身不連網，但會執行別的程式（例如你另外裝的工具）；**那個程式可能連網、可能收費**。"
    else:
        base = "不連網、不開別的程式。"
    detail = (t.get("site") or {}).get("net")
    return md(base) + (md(detail) if detail else "")


def verified_versions(site: dict) -> list:
    """site.verified：擁有者實機試過的版本（字串或字串清單）；工具升版後不在清單裡，卡片就不再標「實測通過」。"""
    v = site.get("verified") or []
    return [v] if isinstance(v, str) else list(v)


def tools(root: str = ROOT) -> list:
    """每個工具給頁面用的資料（照 docs/site-tools.json 的 order，再照 pack.json 的 order、名字）。"""
    over = site_overrides(root)
    urls = online_urls(root)
    catalog = _load_json(os.path.join(root, "catalog.json"), {}).get("bundles") or {}
    out = []
    for name in links.tool_names(root):
        with open(os.path.join(root, "packs", name, "pack.json"), encoding="utf-8") as f:
            raw = json.load(f)
        site = dict(raw.get("site") or {})
        site.update((over.get("tools") or {}).get(name) or {})
        unknown = sorted(set(site) - set(SITE_KEYS))
        if unknown:
            raise ValueError(f"{name}：site 不認得 {'、'.join(unknown)}（只能是 {'、'.join(SITE_KEYS)}）")
        bad = page_field_problems(name, raw, site)
        if bad:
            raise ValueError("；".join(bad))
        emoji, title = split_title(raw.get("title", ""))
        warnings, warning_problems = pack_warnings.of_pack(raw)
        if warnings:
            shown = {"pack.json 的 title": raw.get("title"), "site.name": site.get("name"), "site.status": site.get("status")}
            official = [k for k, v in shown.items() if isinstance(v, str) and pack_warnings.OFFICIAL_WORD in v]
            if official:
                raise ValueError(f"{name}：帶警告（warnings）的工具，{'、'.join(official)} 不能有「{pack_warnings.OFFICIAL_WORD}」"
                                 "（標題、徽章不能看起來像官方背書；ADR 0041）")
        caps = raw.get("capabilities") or []
        network = bool(site["network"]) if "network" in site else "network" in caps
        local = f"docs/site/{name}.html"
        hand = is_hand_written(os.path.join(root, local))
        out.append({
            "name": name, "version": raw["version"], "stage": raw.get("stage") or "alpha",
            "access": "owner" if raw.get("access", "owner") == "owner" else "member",
            "emoji": site.get("emoji") or emoji or "🧩", "title": site.get("name") or title or name,
            "full_title": raw.get("title") or name, "summary": raw.get("summary") or "",
            "line": site.get("line") or raw.get("summary") or "",
            "example": site["example"] if "example" in site else help_example(raw, site),
            "site": site,
            "status": site.get("status") or "", "network": network,
            "verified": raw["version"] in verified_versions(site),
            "bundles": [b.get("title", k).split("：")[0] for k, b in catalog.items() if name in (b.get("packs") or [])],
            "help": raw.get("help") or {}, "group": raw.get("group") or name, "raw": raw,
            "local": local, "hand_written": hand, "online_url": urls.get(local, ""),
            "order": raw.get("order", 1000),
            "warnings": warnings, "warning_problems": warning_problems,
        })
    order = list(over.get("order") or [])
    out.sort(key=lambda t: (order.index(t["name"]) if t["name"] in order else len(order), t["order"], t["name"]))
    return out


def readme_url(name: str) -> str:
    return f"{links.REPO_URL}/blob/main/packs/{name}/README.md"


def has_page_text(t: dict) -> bool:
    """產生的頁有沒有寫說明（site.about）：有＝是一頁真的說明頁，不再標「說明頁還沒寫」。"""
    return bool((t.get("site") or {}).get("about"))


def page_note(t: dict) -> str:
    if not t["hand_written"]:
        return "" if has_page_text(t) else NO_PAGE
    return "" if t["online_url"] else NOT_ONLINE


# ── 作者標的警告（pack.json 的 warnings）────────────────────────────────

def warnings_html(t: dict, blocks: dict) -> str:
    """有警告 → 樣板的 warn 片段（每條一個 warn_item：字＋建議＋代號）；沒有 → ""（頁面不多任何字）。"""
    if not t.get("warnings"):
        return ""
    items = []
    for w in t["warnings"]:
        advice = fill(blocks["warn_advice"], {"advice": w["advice"]}, "warn_advice") if w.get("advice") else ""
        items.append(fill(blocks["warn_item"], {"text": w["text"], "advice": advice, "code": w["code"]}, "warn_item"))
    return fill(blocks["warn"], {"items": "".join(items).rstrip("\n"), "count": len(t["warnings"])}, "warn")


def warn_css(all_tools: list, blocks: dict) -> str:
    return blocks["warn_css"] if any(t.get("warnings") for t in all_tools) else ""


def hand_written_warning_problems(t: dict, root: str = ROOT) -> list:
    """手寫的工具頁沒有把每一條警告的字寫進去 → 問題（產生的頁一定有；手寫的要作者自己加）。"""
    if not t.get("warnings") or not t["hand_written"]:
        return []
    with open(os.path.join(root, t["local"]), encoding="utf-8") as f:
        page = html.unescape(f.read())
    return [f"{t['local']}: 手寫頁沒有寫出作者標的警告「{w['text']}」（pack.json 的 warnings；用紅色、放在標題附近）"
            for w in t["warnings"] if w["text"] not in page]


# ── 入口頁 ────────────────────────────────────────────────────────────

def _pill(blocks, text, tone="", hint=""):
    return fill(blocks["pill"], {"text": text, "tone": f" {tone}" if tone else "",
                                 "title_attr": f' title="{html.escape(hint, quote=True)}"' if hint else ""}, "pill")


def card_data(t: dict, blocks: dict, root: str = ROOT) -> dict:
    """卡片固定的順序：做什麼 → 例子 → 誰能用 → 上網 → 測過嗎 → 版本＋下載。"""
    label, hint = ACCESS[t["access"]]
    stage = f"{STAGE_WORD.get(t['stage'], '')} {t['stage']}".strip()
    note = page_note(t)
    return {"href": t["online_url"] or readme_url(t["name"]), "emoji": t["emoji"], "title": t["title"],
            "name": t["name"], "version": t["version"], "line": t["line"], "warnings": warnings_html(t, blocks),
            "example": fill(blocks["example"], {"text": t["example"]}, "example") if t["example"] else "",
            "who": _pill(blocks, label, "", hint),
            "net": (_pill(blocks, NET_SUBPROCESS, "", NET_SUBPROCESS_HINT) if not t["network"] and runs_programs(t)
                    else _pill(blocks, NET_WORD[t["network"]], "" if t["network"] else "ok")),
            "stage": _pill(blocks, stage, "stage"),
            "verified": _pill(blocks, VERIFIED_LABEL, "ok", f"v{t['version']}：{VERIFIED_TEXT}") + " " if t["verified"] else "",
            "card_class": " verified" if t["verified"] else "",
            "tested": VERIFIED_TEXT if t["verified"] else (t["status"] or TESTED.get(t["stage"], "")),
            "page_note": _pill(blocks, note) if note else "",
            "pack_url": links.pack_url(t["name"], root=root)}


def generated_note(template: str) -> str:
    return (f"<!-- {GENERATED}（樣板 {template}；資料 packs/*/pack.json、docs/site-tools.json、docs/artifacts.json）。"
            "不要手改這一頁：改樣板或資料，再跑 python scripts/build_site.py。 -->")


def index_data(all_tools: list, blocks: dict, root: str = ROOT) -> dict:
    urls = online_urls(root)
    sections = []
    for key, title in SECTIONS:
        group = [t for t in all_tools if ("online" if t["network"] else "local") == key]
        if group:
            cards = "".join(fill(blocks["card"], card_data(t, blocks, root), "card") for t in group).rstrip("\n")
            sections.append(fill(blocks["section"], {"title": title, "cards": cards}, "section"))
    present = {t["stage"] for t in all_tools}
    data = {
        "generated_note": generated_note("scripts/site_index_template.html"),
        "sections": "".join(sections).rstrip("\n"),
        "tool_count": len(all_tools),
        "online_count": sum(1 for t in all_tools if t["network"]),
        "online_names": "、".join(t["title"] for t in all_tools if t["network"]),
        "local_count": sum(1 for t in all_tools if not t["network"]),
        "costume_count": len(links._folders(os.path.join(root, "costumes"))),
        "tools_url": links.tools_url(root=root), "tools_zip": links.tools_zip(root),
        "release_url": links.release_page_url(root=root), "tag": links.release_tag(root),
        "wardrobe_url": urls.get(WARDROBE_PAGE, "wardrobe.html"),
        "online_url": urls.get(INDEX_PAGE, ""),
        "warn_css": warn_css(all_tools, blocks),
        "artifact_meta": artifact_meta.block(artifact_meta.meta_for(INDEX_PAGE, root)),
    }
    for stage in STAGES:
        data[f"now_{stage}"] = ' class="now"' if stage in present else ""
        data[f"all_here_{stage}"] = blocks["all_here"] if present == {stage} else ""
    return data


def index_html(root: str = ROOT) -> str:
    body, blocks = load_template(INDEX_TEMPLATE)
    return links.render(fill(body, index_data(tools(root), blocks, root), "site_index_template.html"), root=root)


# ── 工具的簡單頁（沒有手寫頁時）─────────────────────────────────────────

def tool_page_data(t: dict, blocks: dict, root: str = ROOT) -> dict:
    def badge(text, tone="", hint=""):
        return fill(blocks["badge"], {"text": text, "tone": f" {tone}" if tone else "",
                                      "title_attr": f' title="{html.escape(hint, quote=True)}"' if hint else ""}, "badge")
    badges = [badge(f"{STAGE_LABEL.get(t['stage'], t['stage'])} {STAGE_WORD.get(t['stage'], '')}".strip(), "stage")]
    if t["status"]:
        badges.append(badge(t["status"]))
    if t["network"]:
        badges.append(badge("要連網"))
    elif runs_programs(t):
        badges.append(badge(NET_SUBPROCESS, "", NET_SUBPROCESS_HINT))
    else:
        badges.append(badge("不連網", "good"))
    label, hint = ACCESS[t["access"]]
    badges.append(badge(label, "", hint))
    site = t.get("site") or {}
    commands = t["help"].get("commands") or {}
    effects = site.get("effects") or {}
    items = []
    for typed, plain, effect in site.get("commands") or []:     # 工具的 help 沒寫（或要換掉）時，頁面上的指令清單
        tone, word, fx_hint = EFFECTS[effect]
        fx = fill(blocks["fx"], {"tone": tone, "text": word,
                                 "title_attr": f' title="{html.escape(fx_hint, quote=True)}"' if fx_hint else ""}, "fx")
        items.append(fill(blocks["cmd"], {"example": typed, "plain": plain, "fx": fx}, "cmd"))
    for cmd in ([] if site.get("commands") else help_order(t["raw"])):
        entry = commands.get(cmd) or {}
        fx = ""
        if cmd in effects:
            tone, word, fx_hint = EFFECTS[effects[cmd]]
            fx = fill(blocks["fx"], {"tone": tone, "text": word,
                                     "title_attr": f' title="{html.escape(fx_hint, quote=True)}"' if fx_hint else ""}, "fx")
        items.append(fill(blocks["cmd"], {"example": f"{slash(t['raw'], cmd, site)} {_first_example(t['raw'], cmd, site)}".strip(),
                                          "plain": entry.get("plain", ""), "fx": fx}, "cmd"))

    def paragraphs(key, block):
        return fill(blocks[block], {"items": "".join(fill(blocks[block + "_item"], {"text": md(x)}, block + "_item")
                                                     for x in site[key]).rstrip("\n")}, block) if site.get(key) else ""
    facts = [fill(blocks["fact"], {"icon": "🌐", "label": "連不連網", "text": net_line(t)}, "fact")]
    facts += [fill(blocks["fact"], {"icon": icon, "label": label_, "text": md(text)}, "fact")
              for icon, label_, text in site.get("facts") or []]
    if site.get("notes"):
        status = "".join(fill(blocks["note_item"], {"text": md(x)}, "note_item") for x in site["notes"])
        status += fill(blocks["note_readme"], {"readme_url": readme_url(t["name"])}, "note_readme")
    else:
        status = fill(blocks["note_nopage"], {"readme_url": readme_url(t["name"]), "no_page": NO_PAGE}, "note_nopage")
    urls = online_urls(root)
    online = t["online_url"]
    version = t["version"]
    download = links.download_versions(root).get(t["name"], version)      # 發佈頁上有的那一版（docs/released.json）
    dev_note = (f"這一版 v{version} 還在開發、還沒放上發佈頁，現在下載到的是 v{download}。" if download != version else "")
    return {
        "generated_note": generated_note("scripts/site_tool_template.html"),
        "title": t["title"], "full_title": t["full_title"], "emoji": t["emoji"], "name": t["name"], "version": version,
        "bundle_meta": f" · 群組：{'、'.join(t['bundles'])}" if t["bundles"] else "",
        "summary": t["summary"], "badges": "\n      ".join(badges),
        "warnings": warnings_html(t, blocks), "warn_css": warn_css([t], blocks),
        "commands": fill(blocks["cmds"], {"items": "".join(items).rstrip("\n")}, "cmds") if items else "",
        "disclaimer": fill(blocks["disclaimer"], {"text": md(site["disclaimer"])}, "disclaimer") if site.get("disclaimer") else "",
        "about": paragraphs("about", "about"), "needs": paragraphs("needs", "needs"), "setup": paragraphs("setup", "setup"),
        "install": paragraphs("install", "install"), "ai": paragraphs("ai", "ai"),
        "facts": "".join(facts).rstrip("\n"), "status_items": status.rstrip("\n"),
        "pack_file": links.pack_file(t["name"], download), "pack_url": links.pack_url(t["name"], root=root),
        "dev_note": dev_note,
        "tools_url": links.tools_url(root=root), "tools_zip": links.tools_zip(root), "tag": links.release_tag(root),
        "readme_url": readme_url(t["name"]), "source_url": f"{links.REPO_URL}/tree/main/packs/{t['name']}",
        "overview_url": urls.get(INDEX_PAGE, "index.html"), "online_url": online,
        "artifact_meta": artifact_meta.block(artifact_meta.meta_for(t["local"], root)),
        "online_link": (f'<a href="{html.escape(online, quote=True)}">{html.escape(online)}</a>' if online
                        else f"還沒發佈（第一次發佈後：python scripts/artifact_meta.py set-url {t['name']} &lt;網址&gt;）"),
    }


def tool_html(t: dict, root: str = ROOT) -> str:
    body, blocks = load_template(TOOL_TEMPLATE)
    return links.render(fill(body, tool_page_data(t, blocks, root), "site_tool_template.html"), root=root)


# ── 寫檔與檢查 ────────────────────────────────────────────────────────

def _blank(text: str) -> str:
    return site_stamp.STAMP.sub(r"\1\3", text)


def outputs(root: str = ROOT) -> dict:
    """{本機檔（相對 root）: 產生器現在的輸出（頁面版本留空）}。"""
    out = {}
    if not is_hand_written(os.path.join(root, INDEX_PAGE)):   # 入口頁線上版改版後是手寫頁（沒有 GENERATED 那行）：不再覆蓋
        out[INDEX_PAGE] = index_html(root)
    for t in tools(root):
        if not t["hand_written"]:
            out[t["local"]] = tool_html(t, root)
    return out


def orphans(root: str = ROOT) -> list:
    """產生過、但工具已經不在了的頁（docs/site/<名字>.html 有 GENERATED、不是入口頁、packs/ 沒有這個工具）。"""
    site = os.path.join(root, "docs", "site")
    names = set(links.tool_names(root))
    out = []
    for n in sorted(os.listdir(site)) if os.path.isdir(site) else []:
        rel = f"docs/site/{n}"
        if n.endswith(".html") and rel != INDEX_PAGE and n[:-5] not in names and not is_hand_written(os.path.join(site, n)):
            out.append(rel)
    return out


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def _page_title(path: str) -> str:
    m = re.search(r"<title>(.*?)</title>", _read(path), re.S) if os.path.isfile(path) else None
    return html.unescape(m.group(1)).strip() if m else ""


def page_infos(root: str = ROOT, all_tools: list = None) -> dict:
    """{本機檔: {"title", "tool", "made_by"}}：產生之後 docs/site/ 會有的每一頁（給 docs/artifacts.json 登記用）。"""
    all_tools = tools(root) if all_tools is None else all_tools
    names = {t["name"] for t in all_tools}
    gone = set(orphans(root))
    infos = {}
    for rel in artifact_meta.site_pages(root):
        if rel in gone:
            continue
        path = os.path.join(root, rel)
        name = os.path.basename(rel)[:-5]
        infos[rel] = {"title": _page_title(path), "tool": name if name in names else None,
                      "made_by": artifact_meta.HAND if is_hand_written(path) else artifact_meta.GENERATED_BY}
    for t in all_tools:
        if not t["hand_written"]:
            infos[t["local"]] = {"title": t["title"], "tool": t["name"], "made_by": artifact_meta.GENERATED_BY}
    infos.setdefault(INDEX_PAGE, {"title": "SYNOX 工具庫（入口）", "tool": None, "made_by": artifact_meta.GENERATED_BY})
    return infos


def register(root: str = ROOT) -> bool:
    """docs/artifacts.json 跟 docs/site/ 對齊：沒登記的頁登記成還沒發佈（rev＝今天.0）、拿掉已經不在的還沒發佈的頁
    （scripts/artifact_meta.py 的 normalize）。回有沒有改。"""
    data = artifact_meta.load(root)
    if artifact_meta.normalize(data, page_infos(root)):
        return artifact_meta.save(data, root)
    return False


def meta_problems(root: str = ROOT, generated=None) -> list:
    """同步標頭（docs/ARTIFACTS.md）：每一頁都有登記；不是這支產生的頁（手寫頁、衣櫃頁）頁面上剛好一段、值＝docs/artifacts.json。
    這支產生的頁，標頭在樣板裡，跟著「是不是產生器現在的輸出」一起比。"""
    generated = set(outputs(root)) if generated is None else set(generated)
    data = artifact_meta.load(root)
    infos = page_infos(root)
    problems = []
    if artifact_meta.normalize(json.loads(json.dumps(data)), infos):
        problems.append("docs/artifacts.json: 跟 docs/site/ 對不上（有頁沒登記、重複登記或缺 rev；跑 python scripts/build_site.py）")
    for rel in artifact_meta.site_pages(root):
        if rel in generated or rel not in infos:
            continue
        text = _read(os.path.join(root, rel))
        if artifact_meta.count_blocks(text) != 1:
            problems.append(f"{rel}: 同步標頭（artifact-url／rev／lock）要剛好一段（跑 python scripts/build_site.py）")
        elif artifact_meta.read(text) != artifact_meta.meta_for(rel, root, data):
            problems.append(f"{rel}: 同步標頭跟 docs/artifacts.json 不一樣（值只改 docs/artifacts.json 或用 scripts/artifact_meta.py，"
                            "再跑 python scripts/build_site.py）")
    return problems


def check(root: str = ROOT) -> list:
    problems = []
    outs = outputs(root)
    for rel, want in outs.items():
        path = os.path.join(root, rel)
        if not os.path.isfile(path):
            problems.append(f"{rel}: 還沒產生（跑 python scripts/build_site.py）")
            continue
        with open(path, encoding="utf-8") as f:
            if _blank(f.read()) != _blank(want):
                problems.append(f"{rel}: 不是產生器現在的輸出（跑 python scripts/build_site.py；要改版面就改樣板，不要改這一頁）")
    problems += [f"{rel}: 工具已經不在了，這一頁是產生的（跑 python scripts/build_site.py 會刪掉）" for rel in orphans(root)]
    problems += [p for t in tools(root) for p in hand_written_warning_problems(t, root)]
    problems += meta_problems(root, outs)
    return problems


def write(root: str = ROOT) -> list:
    """產生每一頁；有變才寫、寫了重新蓋頁面版本。回有改到的頁（相對 root）。
    先把 docs/artifacts.json 對齊 docs/site/（register）；不是這支產生的頁只換同步標頭那一段（有變才寫、重新蓋頁面版本）。"""
    register(root)
    changed = []
    outs = outputs(root)
    for rel, want in outs.items():
        path = os.path.join(root, rel)
        old = ""
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                old = f.read()
        if _blank(old) == _blank(want):
            continue
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(want)
        site_stamp.stamp(path)
        changed.append(rel)
    for rel in orphans(root):
        os.remove(os.path.join(root, rel))
        changed.append(rel + "（刪掉）")
    data = artifact_meta.load(root)
    for rel in artifact_meta.site_pages(root):
        if rel in outs:
            continue
        path = os.path.join(root, rel)
        old = _read(path)
        new = artifact_meta.apply(old, artifact_meta.meta_for(rel, root, data))
        if new != old:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(new)
            site_stamp.stamp(path)
            changed.append(rel)
    return changed


def changed_since(ref: str, root: str = ROOT) -> set:
    """跟 git 的 ref 比有改的檔（含還沒 commit 的）；git 不能用就回 None（＝全部列）。"""
    try:
        diff = subprocess.run(["git", "diff", "--name-only", ref, "--", "docs/site"], cwd=root,
                              capture_output=True, text=True, check=True).stdout
        new = subprocess.run(["git", "ls-files", "--others", "--exclude-standard", "--", "docs/site"], cwd=root,
                             capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return {line.strip() for line in (diff + new).splitlines() if line.strip()}


def republish_list(root: str = ROOT, since: str = None) -> list:
    """[(本機檔, 線上網址或 "")]：docs/site/ 的每一頁（since＝只列跟那個 git 版本比有改的）。"""
    urls = online_urls(root)
    site = os.path.join(root, "docs", "site")
    pages = [f"docs/site/{n}" for n in sorted(os.listdir(site)) if n.endswith(".html")] if os.path.isdir(site) else []
    only = changed_since(since, root) if since else None
    return [(rel, urls.get(rel, "")) for rel in pages if only is None or rel in only]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="產生公開頁（入口頁＋沒有手寫頁的工具頁）")
    parser.add_argument("--check", action="store_true", help="只檢查，不寫檔（過期回 2）")
    parser.add_argument("--list-republish", action="store_true", help="列出每一頁：本機檔 → 線上網址")
    parser.add_argument("--since", metavar="GIT_REF", help="跟 --list-republish 一起用：只列跟這個 git 版本比有改的頁")
    args = parser.parse_args(argv)
    if args.list_republish:
        rows = republish_list(since=args.since)
        for rel, url in rows:
            print(f"{rel} → {url or '（還沒有網址：第一次發佈見 docs/ARTIFACTS.md「新增一頁」，發佈後 python scripts/artifact_meta.py set-url）'}")
        if not rows:
            print("沒有要重新發佈的頁")
        return 0
    if args.check:
        problems = check()
        for p in problems:
            print("  - " + p)
        print("❌ 公開頁不是最新的" if problems else "✅ 公開頁是產生器現在的輸出")
        return 2 if problems else 0
    if register():
        print("登記：docs/artifacts.json（還沒登記的頁登記成還沒發佈）")
    changed = write()
    for rel in changed:
        print("產生：" + rel)
    if not changed:
        print("公開頁沒有變")
    return 0


if __name__ == "__main__":
    sys.exit(main())
