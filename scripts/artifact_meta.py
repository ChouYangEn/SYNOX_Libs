"""公開頁的「artifact 同步標頭」：每一頁 <head> 最上面的三個 meta（網址、版次、鎖），正本在 docs/artifacts.json。

每一頁（docs/site/*.html）的 <meta charset> 下面都有這一段（docs/ARTIFACTS.md「同步標頭」）：

    <meta name="artifact-url"  content="https://claude.ai/artifact/XXXX">     還沒第一次發佈＝「尚無」
    <meta name="artifact-rev"  content="2026-12-02.3">                        YYYY-MM-DD.N（UTC+8），每次發佈 +1，每天從 1 起算
    <meta name="artifact-lock" content="">                                    空＝沒人在改；有人在改＝session=…; since=…; note=…
    <!-- artifact-lock format when taken:  session=<session-id>; since=<ISO time>; note=<what is being changed> -->

三個值只寫在 docs/artifacts.json（每頁的 url、rev、lock；還沒發佈的頁在 "unpublished"），頁面上的是產生出來的：
產生的頁由產生器的樣板放進去（scripts/build_site.py、scripts/build_costumes.py page），手寫頁由 scripts/build_site.py 換掉那一段。
`.0`（例 2026-12-02.0）＝標頭是在本機加的、還沒帶著標頭發佈過；第一次發佈前 rev +1 變成 .1 以上。

發佈時（有 Artifact 工具的 session）用的命令：

    python scripts/artifact_meta.py show [頁]                       每一頁（或一頁）登記的 url／rev／lock 與頁面上的
    python scripts/artifact_meta.py compare <頁> <線上版存下來的檔>  比對線上版與本機（一致／本機領先／本機落後／鎖被占用…）
    python scripts/artifact_meta.py lock <頁> --session <id> --note <改什麼>   上鎖：rev +1、寫進頁面、重新蓋頁面版本
    python scripts/artifact_meta.py release <頁> --session <id>     解鎖：rev +1、lock 清空、寫進頁面、重新蓋頁面版本
    python scripts/artifact_meta.py bump <頁>                       只把 rev +1（鎖不變），例：第一次發佈前 .0 → .1
    python scripts/artifact_meta.py set-url <頁> <網址>             第一次發佈後登記網址：rev +1、頁尾與入口頁卡片改連線上頁

<頁> 寫 notes、notes.html 或 docs/site/notes.html 都可以。每個會改頁面的命令都會重新蓋那一頁的頁面版本（scripts/site_stamp.py），
所以「線上版＝本機版」連頁尾的頁面版本都一樣。只用標準函式庫，不連網。
"""
from __future__ import annotations

import argparse
import datetime
import html
import json
import os
import re
import sys

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPTS)
REGISTRY = os.path.join("docs", "artifacts.json")
SITE_DIR = "docs/site"

NO_URL = "尚無"                                           # 還沒第一次發佈
TZ = datetime.timezone(datetime.timedelta(hours=8))       # 擁有者的時區（rev 的日期照這個）
REV = re.compile(r"^(\d{4}-\d{2}-\d{2})\.(\d+)$")
ARTIFACT_URL = re.compile(r"^https://claude\.ai/artifact/[A-Za-z0-9]+$")
SESSION = re.compile(r"^[^\s;=]+$")
LOCK_HINT = ("<!-- artifact-lock format when taken:  "
             "session=<session-id>; since=<ISO time>; note=<what is being changed> -->")
BLOCK = re.compile(r'<meta name="artifact-url"[^>\n]*>\n<meta name="artifact-rev"[^>\n]*>\n'
                   r'<meta name="artifact-lock"[^>\n]*>\n<!-- artifact-lock format when taken:[^\n]*-->')
ONE_META = re.compile(r'<meta\s+name="artifact-(url|rev|lock)"\s+content="([^"]*)"\s*/?>')
CHARSET = re.compile(r"<meta charset=[^>]*>\n")
HEAD = re.compile(r"<head[^>]*>\n?")
FOOTER = re.compile(r'(<p class="stamp" data-online=")([^"]*)(">線上版 )(.*?)( · 本機版 )', re.S)
KEY_ORDER = ("title", "url", "local", "tool", "made_by", "rev", "lock")
HAND = "手寫"
GENERATED_BY = "scripts/build_site.py（產生）"


# ── rev（YYYY-MM-DD.N）─────────────────────────────────────────────────

def today(now: datetime.datetime = None) -> str:
    """擁有者時區（UTC+8）的今天。"""
    now = now or datetime.datetime.now(TZ)
    if now.tzinfo is None:
        now = now.replace(tzinfo=TZ)
    return now.astimezone(TZ).date().isoformat()


def parse_rev(rev: str):
    """"2026-12-02.3" → ("2026-12-02", 3)；格式不對 → None。"""
    m = REV.match(rev or "")
    return (m.group(1), int(m.group(2))) if m else None


def next_rev(rev: str, day: str) -> str:
    """下一個 rev：同一天 N+1；之前的日子（或沒有 rev）→ 今天.1；登記的日期比今天還新（時鐘不準）→ 那天 N+1，永遠往上加。"""
    cur = parse_rev(rev)
    if cur and cur[0] >= day:
        return f"{cur[0]}.{cur[1] + 1}"
    return f"{day}.1"


def unpublished_rev(day: str) -> str:
    """標頭在本機加上、還沒帶著標頭發佈過的版次：今天.0。"""
    return f"{day}.0"


def now_iso(now: datetime.datetime = None) -> str:
    now = now or datetime.datetime.now(TZ)
    if now.tzinfo is None:
        now = now.replace(tzinfo=TZ)
    return now.astimezone(TZ).isoformat(timespec="seconds")


def lock_holder(lock: str) -> str:
    m = re.match(r"\s*session=([^;]*)", lock or "")
    return m.group(1).strip() if m else ""


# ── 登記（docs/artifacts.json）──────────────────────────────────────────

def load(root: str = ROOT) -> dict:
    path = os.path.join(root, REGISTRY)
    if not os.path.isfile(path):
        return {"pages": []}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _ordered(entry: dict) -> dict:
    out = {k: entry[k] for k in KEY_ORDER if k in entry}
    out.update((k, v) for k, v in entry.items() if k not in out)
    return out


def dumps(data: dict) -> str:
    """跟手寫的一樣：最外層一個欄位一行，pages／unpublished 每一頁一行。"""
    parts = []
    for key, value in data.items():
        name = json.dumps(key, ensure_ascii=False)
        if isinstance(value, list):
            rows = ",\n".join("    " + json.dumps(_ordered(e), ensure_ascii=False) for e in value)
            parts.append(f"  {name}: [\n{rows}\n  ]" if value else f"  {name}: []")
        else:
            parts.append(f"  {name}: {json.dumps(value, ensure_ascii=False)}")
    return "{\n" + ",\n".join(parts) + "\n}\n"


def save(data: dict, root: str = ROOT) -> bool:
    """寫回 docs/artifacts.json；內容沒變就不寫。回有沒有寫。"""
    path = os.path.join(root, REGISTRY)
    text = dumps(data)
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return True


def find(data: dict, local: str):
    """(區塊名, 那一筆)；pages 優先，再找 unpublished；都沒有 → (None, None)。"""
    for section in ("pages", "unpublished"):
        for entry in data.get(section) or []:
            if entry.get("local") == local:
                return section, entry
    return None, None


def meta_for(local: str, root: str = ROOT, data: dict = None) -> dict:
    """一頁的三個值（頁面上要寫的）：{"url", "rev", "lock"}。沒登記 → 尚無／今天.0／空（scripts/build_site.py 會登記它）。"""
    data = load(root) if data is None else data
    _, entry = find(data, local)
    entry = entry or {}
    return {"url": entry.get("url") or NO_URL,
            "rev": entry.get("rev") or unpublished_rev(today()),
            "lock": entry.get("lock") or ""}


def normalize(data: dict, present: dict, day: str = None) -> bool:
    """讓登記跟 docs/site/ 對得上；回有沒有改。

    present＝{本機檔: {"title", "tool", "made_by"}}：現在（或產生之後）docs/site/ 會有的每一頁。
    - 沒登記的頁 → 加進 "unpublished"（rev＝今天.0、lock 空）；
    - 同一頁同時在 pages 與 unpublished（照舊步驟手動把網址加進 pages）→ 只留 pages 那筆，rev／lock 從 unpublished 補；
    - pages 裡沒有 rev 的 → 今天.0；沒有 lock 欄 → 空；
    - unpublished 裡的頁已經不在了（工具拿掉、產生的頁刪了）→ 拿掉。已發佈的（pages）不自動拿掉。
    """
    day = day or today()
    before = dumps(data)
    pages = data.setdefault("pages", [])
    unpublished = list(data.get("unpublished") or [])
    published = {e.get("local"): e for e in pages}
    keep = []
    for entry in unpublished:
        local = entry.get("local")
        if local in published:
            target = published[local]
            for key in ("rev", "lock"):
                if not target.get(key) and entry.get(key):
                    target[key] = entry[key]
        elif local in present and local not in {e.get("local") for e in keep}:
            keep.append(entry)
    unpublished = keep
    known = set(published) | {e.get("local") for e in unpublished}
    for local in sorted(present):
        if local not in known:
            info = present[local]
            unpublished.append({"title": info.get("title") or os.path.basename(local), "local": local,
                                "tool": info.get("tool"), "made_by": info.get("made_by") or HAND,
                                "rev": unpublished_rev(day), "lock": ""})
    for entry in pages + unpublished:
        if not parse_rev(entry.get("rev")):
            entry["rev"] = unpublished_rev(day)
        entry.setdefault("lock", "")
    for entry in unpublished:
        if "url" in entry and not entry["url"]:
            del entry["url"]                     # 還沒發佈的不寫 url（頁面上寫「尚無」）
    unpublished.sort(key=lambda e: e.get("local") or "")
    data["unpublished"] = unpublished
    return dumps(data) != before


# ── 頁面上的那一段 ────────────────────────────────────────────────────

def block(meta: dict) -> str:
    """頁面上的四行（沒有最後的換行）。值都跳脫過。"""
    def esc(v):
        return html.escape(v or "", quote=True)
    return (f'<meta name="artifact-url"  content="{esc(meta.get("url") or NO_URL)}">\n'
            f'<meta name="artifact-rev"  content="{esc(meta.get("rev"))}">\n'
            f'<meta name="artifact-lock" content="{esc(meta.get("lock"))}">\n'
            + LOCK_HINT)


def read(text: str) -> dict:
    """從一頁（本機或線上存下來的）讀出三個值；沒有的欄位不在結果裡（全部沒有＝{}）。"""
    out = {}
    for m in ONE_META.finditer(text or ""):
        out.setdefault(m.group(1), html.unescape(m.group(2)))
    return out


def count_blocks(text: str) -> int:
    return len(BLOCK.findall(text))


def apply(text: str, meta: dict) -> str:
    """把頁面上的那一段換成 meta；沒有的話放在 <meta charset> 下面（沒有 charset 就放 <head> 下面）。"""
    new = block(meta)
    if BLOCK.search(text):
        return BLOCK.sub(lambda m: new, text, count=1)
    anchor = CHARSET.search(text) or HEAD.search(text)
    if not anchor:
        raise ValueError("頁面沒有 <head>：不知道標頭要放哪裡")
    cut = anchor.end()
    if not text[:cut].endswith("\n"):
        new = "\n" + new
    return text[:cut] + new + "\n" + text[cut:]


def set_footer_url(text: str, url: str) -> str:
    """手寫頁的頁尾：data-online 與「線上版」後面的連結換成 url。"""
    if not FOOTER.search(text):
        raise ValueError('頁尾找不到 <p class="stamp" data-online="…">線上版 … · 本機版 …（docs/ARTIFACTS.md 頁尾規則）')
    link = f'<a href="{html.escape(url, quote=True)}">{html.escape(url)}</a>'
    return FOOTER.sub(lambda m: m.group(1) + html.escape(url, quote=True) + m.group(3) + link + m.group(5), text, count=1)


# ── 頁面 ──────────────────────────────────────────────────────────────

def site_pages(root: str = ROOT) -> list:
    site = os.path.join(root, *SITE_DIR.split("/"))
    return [f"{SITE_DIR}/{n}" for n in sorted(os.listdir(site)) if n.endswith(".html")] if os.path.isdir(site) else []


def resolve(page: str, root: str = ROOT) -> str:
    """notes／notes.html／docs/site/notes.html／路徑 → docs/site/notes.html。"""
    name = os.path.basename(page.replace("\\", "/"))
    if not name.endswith(".html"):
        name += ".html"
    local = f"{SITE_DIR}/{name}"
    if not os.path.isfile(os.path.join(root, local)):
        raise SystemExit(f"沒有這一頁：{local}")
    return local


def _read_file(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def _write_file(path: str, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def render_page(local: str, root: str = ROOT) -> bool:
    """照登記把一頁重寫（產生的頁用產生器；其他頁只換標頭那一段），有變就重新蓋頁面版本。回有沒有寫。"""
    sys.path.insert(0, SCRIPTS)
    import build_site
    import site_stamp
    path = os.path.join(root, local)
    old = _read_file(path)
    outs = build_site.outputs(root)
    want = outs[local] if local in outs else apply(old, meta_for(local, root))
    blank = site_stamp.STAMP
    if blank.sub(r"\1\3", old) == blank.sub(r"\1\3", want):
        return False
    _write_file(path, want)
    site_stamp.stamp(path)
    return True


# ── 命令 ──────────────────────────────────────────────────────────────

class MetaError(Exception):
    """命令做不下去（鎖被別人占用、網址不對…）：說明給人看，什麼都沒改。"""


def _entry(data: dict, local: str) -> dict:
    _, entry = find(data, local)
    if entry is None:
        raise MetaError(f"{local} 還沒登記在 docs/artifacts.json（先跑 python scripts/build_site.py，會自動登記成還沒發佈）")
    return entry


def lock(page: str, session: str, note: str, root: str = ROOT, now: datetime.datetime = None) -> dict:
    """上鎖：rev +1、lock＝session=…; since=…; note=…；鎖在別的 session 手上 → MetaError。"""
    session, note = (session or "").strip(), " ".join((note or "").split())
    if not SESSION.match(session):
        raise MetaError("--session 要給這個 session 的 id（從環境拿，不能有空白、; 或 =）")
    if not note:
        raise MetaError("--note 要寫這次改什麼")
    local = resolve(page, root)
    data = load(root)
    entry = _entry(data, local)
    holder = lock_holder(entry.get("lock"))
    if entry.get("lock") and holder != session:
        raise MetaError(f"{local} 的鎖在別的 session 手上（{entry['lock']}）：等它解鎖，不要移除別人的鎖")
    entry["rev"] = next_rev(entry.get("rev"), today(now))
    entry["lock"] = f"session={session}; since={now_iso(now)}; note={note}"
    save(data, root)
    render_page(local, root)
    return {"page": local, **meta_for(local, root)}


def release(page: str, session: str = None, root: str = ROOT, now: datetime.datetime = None, force: bool = False) -> dict:
    """解鎖：rev +1、lock 清空。鎖在別的 session 手上 → MetaError（除非 force：擁有者明確說要清）。"""
    local = resolve(page, root)
    data = load(root)
    entry = _entry(data, local)
    holder = lock_holder(entry.get("lock"))
    if entry.get("lock") and not force and holder != (session or "").strip():
        raise MetaError(f"{local} 的鎖是 {entry['lock']}：--session 要給同一個 session id"
                        "（別人的鎖不要清；擁有者明確說要清才加 --force）")
    entry["rev"] = next_rev(entry.get("rev"), today(now))
    entry["lock"] = ""
    save(data, root)
    render_page(local, root)
    return {"page": local, **meta_for(local, root)}


def bump(page: str, root: str = ROOT, now: datetime.datetime = None) -> dict:
    """只把 rev +1（鎖不變）：一般發佈、第一次發佈前 .0 → .1。"""
    local = resolve(page, root)
    data = load(root)
    entry = _entry(data, local)
    entry["rev"] = next_rev(entry.get("rev"), today(now))
    save(data, root)
    render_page(local, root)
    return {"page": local, **meta_for(local, root)}


def set_url(page: str, url: str, root: str = ROOT, now: datetime.datetime = None) -> dict:
    """第一次發佈後登記網址：從 unpublished 搬到 pages、rev +1；頁尾（data-online、連結）與入口頁卡片改連線上頁。"""
    url = (url or "").strip()
    if not ARTIFACT_URL.match(url):
        raise MetaError(f"網址要是 https://claude.ai/artifact/<id>：{url}")
    local = resolve(page, root)
    data = load(root)
    section, entry = find(data, local)
    if entry is None:
        raise MetaError(f"{local} 還沒登記在 docs/artifacts.json（先跑 python scripts/build_site.py）")
    if section == "pages" and entry.get("url"):
        raise MetaError(f"{local} 已經有網址 {entry['url']}：已發佈的頁更新要帶這個網址發佈，不要另開一個"
                        "（真的要換網址，手動改 docs/artifacts.json，SYNOX 那邊也要一起改）")
    others = [e for e in data.get("pages") or [] if e.get("url") == url and e.get("local") != local]
    if others:
        raise MetaError(f"這個網址已經登記給 {others[0].get('local')}")
    if section == "unpublished":
        data["unpublished"].remove(entry)
        data.setdefault("pages", []).append(entry)
    entry["url"] = url
    entry["rev"] = next_rev(entry.get("rev"), today(now))
    entry.setdefault("lock", "")
    save(data, root)
    sys.path.insert(0, SCRIPTS)
    import build_site
    path = os.path.join(root, local)
    if local not in build_site.outputs(root):          # 手寫頁（與衣櫃頁）：頁尾自己改；產生的頁由產生器改
        _write_file(path, set_footer_url(_read_file(path), url))
    render_page(local, root)
    index_changed = local != build_site.INDEX_PAGE and render_page(build_site.INDEX_PAGE, root)
    return {"page": local, **meta_for(local, root), "index_changed": bool(index_changed)}


#: Artifact 的 read 讀回來的頁，外面多包了一層平台的殼（開頭到 <body> 換行、結尾換行 </body></html>）；
#: 拆掉之後才跟本機逐位元組比。沒有殼（例如自己存的檔）就原樣比。
_PLATFORM_HEAD = re.compile(r"\A<!doctype html><html><head><meta charset=utf8>.*?</style></head><body>\n", re.S)
_PLATFORM_TAIL = "\n</body></html>"


def unwrap_online(text: str) -> str:
    """拆掉 Artifact 平台包在讀回頁外面的殼；不是這個形狀就原樣回傳。"""
    m = _PLATFORM_HEAD.match(text)
    if not m:
        return text
    text = text[m.end():]
    return text[:-len(_PLATFORM_TAIL)] if text.endswith(_PLATFORM_TAIL) else text


def compare(page: str, online_file: str, root: str = ROOT, session: str = None) -> dict:
    """線上版（Artifact read 存下來的檔）跟本機那一頁比：回 {"verdict", "ok", "online", "local", "next"}。"""
    local = resolve(page, root)
    mine = _read_file(os.path.join(root, local))
    theirs = unwrap_online(_read_file(online_file))
    on, lo = read(theirs), read(mine)
    out = {"page": local, "online": on, "local": lo}
    holder = lock_holder(on.get("lock"))

    def done(verdict, ok, nxt):
        out.update(verdict=verdict, ok=ok, next=nxt)
        return out

    if not on:
        return done("線上沒有標頭（舊版頁）", True, "照常上鎖（lock）：標頭跟著這次發佈一起上去")
    if not parse_rev(on.get("rev")) or not parse_rev(lo.get("rev")):
        return done("衝突（有一邊缺 rev 或格式不對）", False, "停下來問擁有者要保留哪一邊")
    if on.get("lock") and holder != (session or lock_holder(lo.get("lock"))):
        return done(f"鎖被占用（{on['lock']}）", False, "等它解鎖（過幾分鐘再讀線上版）；不要移除別人的鎖")
    r_on, r_lo = parse_rev(on["rev"]), parse_rev(lo["rev"])
    if theirs == mine:
        return done("一致（內容也一樣）", True, "可以上鎖或不用發佈")
    if r_on > r_lo:
        return done("本機落後（線上 rev 比較新）", False, "先把線上版存回本機、更新登記；本機也有改的話＝衝突，問擁有者")
    if r_on == r_lo:
        return done("本機領先（同一個 rev，本機有還沒發佈的修改）", True, "上鎖（lock）後一起發佈")
    return done("本機領先（本機 rev 比較新、還沒發佈）", True, "把本機這一版發佈上去")


# ── 命令列 ────────────────────────────────────────────────────────────

def _show(root: str, page: str = None) -> int:
    data = load(root)
    locals_ = [resolve(page, root)] if page else sorted(set(site_pages(root)) | {e.get("local") for s in ("pages", "unpublished")
                                                                                for e in data.get(s) or []})
    bad = 0
    for local in locals_:
        section, entry = find(data, local)
        path = os.path.join(root, local)
        disk = read(_read_file(path)) if os.path.isfile(path) else None
        want = meta_for(local, root, data) if entry else None
        state = ("沒登記" if entry is None else "檔案不在" if disk is None
                 else "一致" if all(disk.get(k) == want[k] for k in ("url", "rev", "lock")) else "頁面跟登記不一樣")
        bad += state != "一致"
        print(f"{local}  [{state}]{'（還沒發佈）' if section == 'unpublished' else ''}")
        if want:
            print(f"  登記  url={want['url']}  rev={want['rev']}  lock={want['lock'] or '（空）'}")
        if disk is not None and state != "一致":
            print(f"  頁面  url={disk.get('url', '（沒有）')}  rev={disk.get('rev', '（沒有）')}  lock={disk.get('lock') or '（空）'}")
    if bad:
        print(f"⚠️ {bad} 頁對不上（跑 python scripts/build_site.py）")
    return 0


def _print_result(r: dict, after: str) -> None:
    print(f"{r['page']}：rev {r['rev']} · lock {r['lock'] or '（空）'} · url {r['url']}")
    print(after)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="公開頁的 artifact 同步標頭（docs/ARTIFACTS.md）")
    parser.add_argument("--root", default=ROOT, help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("show", help="登記的 url／rev／lock 與頁面上的")
    p.add_argument("page", nargs="?")
    p = sub.add_parser("compare", help="線上版（存下來的檔）跟本機比")
    p.add_argument("page")
    p.add_argument("online_file")
    p.add_argument("--session", help="這個 session 的 id（線上的鎖是自己的就不算占用）")
    p = sub.add_parser("lock", help="上鎖：rev +1、寫鎖、重新蓋頁面版本")
    p.add_argument("page")
    p.add_argument("--session", required=True)
    p.add_argument("--note", required=True)
    p = sub.add_parser("release", help="解鎖：rev +1、清鎖、重新蓋頁面版本")
    p.add_argument("page")
    p.add_argument("--session")
    p.add_argument("--force", action="store_true", help="清掉別的 session 的鎖（只有擁有者明確說才用）")
    p = sub.add_parser("bump", help="rev +1（鎖不變）")
    p.add_argument("page")
    p = sub.add_parser("set-url", help="第一次發佈後登記網址")
    p.add_argument("page")
    p.add_argument("url")
    args = parser.parse_args(argv)
    root = args.root
    try:
        if args.cmd == "show":
            return _show(root, args.page)
        if args.cmd == "compare":
            r = compare(args.page, args.online_file, root, args.session)
            on, lo = r["online"], r["local"]
            print(f"{r['page']}")
            print(f"  線上 rev／lock：{on.get('rev', '（沒有）')} ／ {on.get('lock') or '（空）'}  url {on.get('url', '（沒有）')}")
            print(f"  本機 rev／lock：{lo.get('rev', '（沒有）')} ／ {lo.get('lock') or '（空）'}  url {lo.get('url', '（沒有）')}")
            print(f"  判定：{r['verdict']} → 下一步：{r['next']}")
            return 0 if r["ok"] else 3
        if args.cmd == "lock":
            _print_result(lock(args.page, args.session, args.note, root),
                          "下一步：把這一頁發佈到同一個網址（帶 url）→ 讀回來確認鎖是自己的 → 改內容 → release")
        elif args.cmd == "release":
            _print_result(release(args.page, args.session, root, force=args.force),
                          "下一步：發佈到同一個網址 → 讀回來確認 rev 一樣、lock 是空的 → commit 這一頁與 docs/artifacts.json")
        elif args.cmd == "bump":
            _print_result(bump(args.page, root), "下一步：發佈這一頁（第一次發佈＝不帶 url；之後帶 url）")
        elif args.cmd == "set-url":
            r = set_url(args.page, args.url, root)
            _print_result(r, "下一步：帶這個網址再發佈一次 → 讀回來確認三個值與本機一樣 → commit")
            if r["index_changed"]:
                print("入口頁（docs/site/index.html）的卡片也改了：它也要照 lock → 發佈 → release → 發佈 重新發佈")
        return 0
    except MetaError as e:
        print("❌ " + str(e))
        return 2


if __name__ == "__main__":
    sys.exit(main())
