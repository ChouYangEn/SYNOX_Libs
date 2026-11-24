"""設定（原 backend/preferences.py）：檢查、正規化、預設值。只用標準函式庫，不認識 SYNOX。"""
from __future__ import annotations

from .richtext import normalize_color

# ══════════════════════════════════════════════════════════════════════════
# 設定（原 backend/preferences.py）
# ══════════════════════════════════════════════════════════════════════════

DEFAULT_PALETTE = [{"hex": "#22252a", "name": "墨黑"}, {"hex": "#c8322c", "name": "硃紅"},
                   {"hex": "#1f7a4d", "name": "松綠"}, {"hex": "#2456b8", "name": "靛藍"},
                   {"hex": "#8a5fbf", "name": "紫"}, {"hex": "#c98a1e", "name": "赭黃"}]
MAX_PALETTE = 24
PREF_DEFAULTS = {"palette": [], "template_id": None, "layout": None, "theme": None, "card_paper": None,
                 "card_width": 1080, "image_style": "watercolor", "use_as_default": True, "day_start_hour": 0,
                 "preset": "", "suggest_faith": "auto"}


def pref_defaults() -> dict:
    """PREF_DEFAULTS 的新複本（palette 是新的 list）：伺服器版每個人的設定不會共用到同一個 list。"""
    return {key: list(value) if isinstance(value, list) else value for key, value in PREF_DEFAULTS.items()}


#: {key: (是什麼, 怎麼寫)}。原本還有 export_dir（匯出到哪個資料夾）：SYNOX 版的檔案直接傳給你、傳完就刪，所以沒有這一項。
PREF_FIELDS: dict = {
    "palette": ("編輯器上方那一排墨水色（也是匯出時可以用的顏色）",
                "JSON 清單：[{\"hex\": \"#22252a\", \"name\": \"墨黑\"}, …]；default＝內建六色"),
    "template_id": ("預設題組：新的一天先用哪一個", "題組 id（/diary_templates 看全部），空字串＝不指定"),
    "layout": ("預設輸出版型", "版型 id（/diary_layouts 看全部），空字串＝不指定"),
    "theme": ("預設紙張顏色", "letterpress、notebook、linen、dawn、midnight，空字串＝不指定"),
    "card_paper": ("卡片的紙", "ruled、grid、plain、dotted，空字串＝跟版型"),
    "card_width": ("卡片寬度（px）", "480–2400 的整數"),
    "image_style": ("繪圖 prompt 的風格", "一個英文字，例 watercolor"),
    "use_as_default": ("新日記要不要套用上面的預設", "true／false"),
    "day_start_hour": ("幾點以前「今天」還算昨天（熬夜寫的人用）", "0–23 的整數，0＝午夜換日"),
    "preset": ("這份安裝用的起始題組（/diary_setup_init 寫的）", "generic、devotional，空字串＝沒跑過"),
    "suggest_faith": ("挑題組（/diary_suggest）怎麼對待信仰類題組",
                      "auto（字裡沒提信仰就放後面）、prefer（一視同仁）、never（不列）"),
}
_UNSET = ("", None, "null", "none")


def _check_prefs(data: dict) -> dict:
    """照原本 Preferences 模型的規則檢查；不合丟 ValueError（鍵名：原因）。"""
    out = pref_defaults()
    for key in PREF_DEFAULTS:
        if key not in data:
            continue
        value = data[key]
        if key == "palette":
            if not isinstance(value, list):
                raise ValueError("palette: 要是清單")
            pens = []
            for p in value:
                if not isinstance(p, dict) or not isinstance(p.get("hex"), str):
                    raise ValueError("palette: 每一色要有 hex")
                pens.append({"hex": p["hex"], "name": str(p.get("name", ""))})
            value = pens
        elif key in ("template_id", "layout", "theme", "card_paper"):
            if value is not None and not isinstance(value, str):
                raise ValueError(f"{key}: 要是文字")
        elif key in ("card_width", "day_start_hour"):
            if isinstance(value, str) and value.strip().isdigit():
                value = int(value)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"{key}: 要是整數")
            if key == "day_start_hour" and not 0 <= value <= 23:
                raise ValueError("day_start_hour 要在 0 到 23 之間")
        elif key == "use_as_default":
            if isinstance(value, str) and value.lower() in ("true", "yes", "1", "on", "false", "no", "0", "off"):
                value = value.lower() in ("true", "yes", "1", "on")
            if not isinstance(value, bool):
                raise ValueError("use_as_default: 要是 true 或 false")
        elif key == "image_style":
            if not isinstance(value, str):
                raise ValueError("image_style: 要是文字")
        elif key == "preset":
            if value not in ("", "generic", "devotional"):
                raise ValueError("preset 只能是 generic 或 devotional")
        elif key == "suggest_faith":
            if value not in ("auto", "prefer", "never"):
                raise ValueError("suggest_faith: 只能是 auto、prefer、never")
        out[key] = value
    return out


def clean_prefs(data: dict) -> dict:
    """存之前（原 preferences.save）：顏色正規化、去重、最多 24 色，空的放回內建六色。"""
    prefs = _check_prefs(data)
    clean, seen = [], set()
    for pen in prefs["palette"][:MAX_PALETTE]:
        hex_value = normalize_color(pen["hex"])
        if not hex_value or hex_value in seen:
            continue
        seen.add(hex_value)
        clean.append({"hex": hex_value, "name": pen["name"].strip()[:24]})
    prefs["palette"] = clean or [dict(p) for p in DEFAULT_PALETTE]
    return prefs
