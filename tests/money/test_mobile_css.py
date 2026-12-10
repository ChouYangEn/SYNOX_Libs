"""記帳畫面的手機版靜態檢查（計畫 F100：單機版的手機 CSS 檢查搬過來）。

不能開網頁、不能截圖，所以這裡只讀 app/style.css、app/css/*.css 與 app/js 的原始碼：
- 沒有寫死寬度的容器（px 寬度只給小圖示用；例外寫進白名單、要寫理由）；
- 窄螢幕（max-width）的規則涵蓋主要畫面用到的 class；
- 手機上的按鈕至少 44px 高、字不小於 14px（例外寫進白名單、要寫理由）；
- 輸金額的欄位有 inputmode（手機才跳數字鍵盤）。
「每個狀態都有白話字」由 js/state_text_check.mjs 檢查（test_app_home.py 跑）。真的要用眼睛看的列在交接單「請擁有者用手機看」。
"""
import re
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[2] / "packs" / "money" / "app"
CSS = "\n".join(p.read_text(encoding="utf-8") for p in [APP / "style.css", *sorted((APP / "css").glob("*.css"))])
JS_FILES = sorted(APP.glob("js/**/*.js"))

# 寫死 px 寬度：小圖示（點、圓球、按鈕）可以，超過這個就算「容器」
MAX_ICON_PX = 60
# 例外：選擇器 → 理由。新加的要寫為什麼這個寬度在 360px 的手機上不會撐出橫向捲動。
FIXED_WIDTH_OK: dict[str, str] = {
    ".setting-list": "minmax(220px, 1fr) 配 auto-fit：220px 比 360px 的手機窄，放不下兩欄就自動變一欄",
}

# 手機上字可以小於 14px 的地方：選擇器 → 理由
SMALL_FONT_OK = {
    ".cal-week span": "日曆一週七格，360px 寬每格約 40px；星期幾只有一個字",
    ".cal .d .n": "日曆格子裡的日期；點一下那天會用提示把完整的字講出來",
    ".cal .d .v": "日曆格子裡的金額（等寬字）；點一下那天會講完整的數字",
    ".cal .d .m": "日曆格子裡的早／午／晚；點一下那天會講記了哪幾餐",
    ".cal .d .q": "日曆格子裡的 ？／📦 記號；意思在圖例",
    ".cal .d .lv": "日曆格子裡的 省／超／爆；意思在圖例，點一下那天會講",
    ".years text": "SVG 的字，跟著圖的 viewBox 縮放，不是 CSS 像素",
    ".chart text": "SVG 的字，跟著圖的 viewBox 縮放（撲滿的線圖會照螢幕寬度重畫）",
    ".dot": "燈號點裡的形狀（✓ ! ✕）；旁邊一定有一行字",
    ".lock-mark": "🔒 圖示；意思寫在 aria-label、title 和圖例",
}

# 新畫面與主要畫面用到的 class：窄螢幕一定要有自己的排法
MOBILE_CLASSES = ["modal", "trio", "cc", "conflicts", "moves", "iou", "env", "env-item", "fi", "cmp-row",
                  "form-grid", "legend-list", "month-end", "toast"]

# 手機上一定要 ≥44px 高的按鈕
TOUCH_SELECTORS = [".btn", ".btn.small", ".seg button", ".tab", ".info", ".x", ".cat-chip", ".fi", ".pick"]


# ---------------------------------------------------------------- 讀 CSS（很小的解析器：規則、@media、宣告）

def _rules(css: str) -> list[tuple[str | None, list[str], dict[str, str]]]:
    """回 [(media 或 None, [選擇器…], {屬性: 值})]。只處理這個專案用到的寫法（巢狀只有 @media）。"""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    out, stack, buf = [], [], ""
    for ch in css:
        if ch == "{":
            stack.append(buf.strip())
            buf = ""
        elif ch == "}":
            head = stack.pop() if stack else ""
            if head and not head.startswith("@"):
                media = next((s for s in reversed(stack) if s.startswith("@media")), None)
                decls = {}
                for part in buf.split(";"):
                    if ":" in part:
                        k, v = part.split(":", 1)
                        decls[k.strip()] = v.strip()
                out.append((media, [" ".join(s.split()) for s in head.split(",")], decls))
            buf = ""
        else:
            buf += ch
    return out


RULES = _rules(CSS)


def _is_mobile(media: str | None) -> bool:
    m = re.search(r"max-width:\s*(\d+)px", media or "")
    return bool(m) and int(m.group(1)) <= 600


def _px(value: str) -> float | None:
    m = re.match(r"([\d.]+)px$", value.strip())
    return float(m.group(1)) if m else None


def test_css_parser_sees_the_mobile_block():
    assert any(_is_mobile(m) for m, _, _ in RULES), "找不到 @media (max-width: …) 的規則"
    assert len(RULES) > 200


# ---------------------------------------------------------------- 1. 沒有寫死寬度的容器

def test_no_fixed_px_width_containers():
    bad = []
    for media, sels, decls in RULES:
        for prop in ("width", "min-width", "flex-basis"):
            v = decls.get(prop, "")
            if "min(" in v or "calc(" in v:                       # min(520px, 100%) 這種會跟著螢幕縮
                continue
            for n in re.findall(r"([\d.]+)px", v):
                if float(n) > MAX_ICON_PX and not any(s in FIXED_WIDTH_OK for s in sels):
                    bad.append(f"{', '.join(sels)} {{ {prop}: {v} }}")
        cols = decls.get("grid-template-columns", "")
        for n in re.findall(r"([\d.]+)px", cols):
            if float(n) > MAX_ICON_PX and not any(s in FIXED_WIDTH_OK for s in sels):
                bad.append(f"{', '.join(sels)} {{ grid-template-columns: {cols} }}")
    assert not bad, "寫死 px 寬度的容器（手機會撐出橫向捲動；真的需要就加進 FIXED_WIDTH_OK 並寫理由）：\n" + "\n".join(bad)


@pytest.mark.parametrize("path", JS_FILES, ids=lambda p: p.name)
def test_js_does_not_set_fixed_px_widths(path):
    text = path.read_text(encoding="utf-8")
    found = re.findall(r"(?:width|minWidth)\s*[:=]\s*[`\"']?\d{3,}px", text)
    assert not found, f"{path.name} 用程式寫死寬度：{found}"


def test_page_has_viewport_meta():
    html = (APP / "index.html").read_text(encoding="utf-8")
    assert 'name="viewport"' in html and "width=device-width" in html


# ---------------------------------------------------------------- 2. 窄螢幕的規則涵蓋新畫面

@pytest.mark.parametrize("cls", MOBILE_CLASSES)
def test_mobile_rules_cover(cls):
    pat = re.compile(r"\." + re.escape(cls) + r"(?![\w-])")
    hits = [s for media, sels, _ in RULES if _is_mobile(media) for s in sels if pat.search(s)]
    assert hits, f".{cls} 在 @media (max-width: …) 裡沒有任何規則：手機上會照桌機的排法擠在一起"


def test_modal_keeps_confirm_button_visible():
    """視窗只有中間捲，標題和按鈕不捲走（手機很矮時「確認」也看得到）。"""
    body = next(d for m, sels, d in RULES if m is None and ".modal-body" in sels)
    foot = next(d for m, sels, d in RULES if m is None and ".modal-foot" in sels)
    modal = next(d for m, sels, d in RULES if m is None and ".modal" in sels)
    assert body.get("overflow-y") == "auto" and body.get("min-height") == "0"
    assert foot.get("flex") == "none"
    assert modal.get("overflow") == "hidden"


# ---------------------------------------------------------------- 3. 按得到、看得清楚

@pytest.mark.parametrize("sel", TOUCH_SELECTORS)
def test_touch_targets_at_least_44px(sel):
    sizes = [_px(d.get("min-height", "")) or _px(d.get("height", "")) for m, sels, d in RULES if _is_mobile(m) and sel in sels]
    assert any(s and s >= 44 for s in sizes), f"手機上 {sel} 沒有設 min-height ≥ 44px（手指按不準）"


def test_month_arrows_big_enough_on_phone():
    sizes = [_px(d.get("height", "")) for m, sels, d in RULES if _is_mobile(m) and ".month button" in sels]
    assert any(s and s >= 44 for s in sizes)


def test_font_size_at_least_14px_on_phone():
    """字小於 14px 的規則：手機上要有同一個選擇器把它放大到 ≥14px，或寫進 SMALL_FONT_OK（要寫理由）。"""
    phone = {}
    for media, sels, decls in RULES:
        if _is_mobile(media) and _px(decls.get("font-size", "")):
            for s in sels:
                phone[s] = _px(decls["font-size"])
    bad = []
    for media, sels, decls in RULES:
        size = _px(decls.get("font-size", ""))
        if size is None or size >= 14:
            continue
        for s in sels:
            if s in SMALL_FONT_OK:
                continue
            if _is_mobile(media) or (phone.get(s) or 0) < 14:
                bad.append(f"{s} {{ font-size: {decls['font-size']} }}" + ("（在手機的規則裡）" if _is_mobile(media) else ""))
    assert not bad, "手機上小於 14px 的字：\n" + "\n".join(sorted(set(bad)))


def test_phone_inputs_do_not_zoom():
    """iPhone 上輸入欄的字小於 16px，點進去整頁會放大。"""
    sizes = [_px(d.get("font-size", "")) for m, sels, d in RULES if _is_mobile(m) and "input" in sels]
    assert any(s and s >= 16 for s in sizes)


def test_lights_have_a_shape_not_only_a_color():
    """色盲分不出紅綠：燈號的點除了顏色還有形狀（✓ ! ✕）。"""
    glyphs = {sels[0]: d.get("content", "") for m, sels, d in RULES if m is None and len(sels) == 1 and sels[0].startswith(".dot")}
    assert glyphs.get(".dot::before") and glyphs.get(".dot.warn::before") and glyphs.get(".dot.bad::before")
    assert len({glyphs[".dot::before"], glyphs[".dot.warn::before"], glyphs[".dot.bad::before"]}) == 3


# ---------------------------------------------------------------- 4. 金額欄位跳數字鍵盤

AMOUNT_HINT = re.compile(r'class:\s*"amt"|aria-label":\s*"[^"]*(金額|多少|上限|比例)|placeholder:\s*"(股數|單價|停損價|0)"')


@pytest.mark.parametrize("path", JS_FILES, ids=lambda p: p.name)
def test_amount_inputs_have_numeric_keyboard(path):
    text = path.read_text(encoding="utf-8")
    bad = []
    for m in re.finditer(r'h\("input",\s*\{([^}]*)\}', text):
        attrs = m.group(1)
        if 'type: "' in attrs:                                      # 日期、時間、勾選、檔案：有自己的鍵盤
            continue
        if AMOUNT_HINT.search(attrs) and not re.search(r'inputmode:\s*(decimals\(\) \? )?"(numeric|decimal)"', attrs):
            bad.append(attrs.strip()[:80])
    assert not bad, f"{path.name} 輸金額的欄位沒有 inputmode（手機不會跳數字鍵盤）：{bad}"


def test_shared_money_inputs_use_numeric_keyboard():
    forms = (APP / "js" / "forms.js").read_text(encoding="utf-8")
    for fn in ("numInput", "money"):
        line = next(ln for ln in forms.splitlines() if f"export const {fn} " in ln)
        assert re.search(r'inputmode: "(numeric|decimal)"', line), fn     # 帳本可以有小數位數：金額欄用 decimal 鍵盤
