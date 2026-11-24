"""題組（Template）、題型、分類詞彙：JSON ↔ dataclass，只用標準函式庫，不認識 SYNOX。

照 0.1.0 逐行搬（原 backend/models.py）；資料模型不變（積木模型是之後的 Phase 2）。"""
from __future__ import annotations

from typing import Any
import html
import re
from dataclasses import asdict, dataclass, field

# ══════════════════════════════════════════════════════════════════════════
# 分類（原 backend/models.py）
# ══════════════════════════════════════════════════════════════════════════

STRUCTURES: dict[str, str] = {
    "one-part": "一段式",
    "three-part": "三段式",
    "n-part": "多段式",
}
REFLECTIONS: dict[str, str] = {
    "none": "只記錄",
    "reflection": "有反思（不談信仰）",
    "devotional": "有信仰的反思",
    "prayer": "有禱告／代禱",
}
FLOW_TOKENS: dict[str, str] = {
    "checkin": "與主同行的打卡",
    "events": "發生的事",
    "feelings": "感受",
    "worries": "擔心的事",
    "work": "工作與專案",
    "decision": "一個決定",
    "identity": "想成為的人",
    "review": "一段時間的回顧",
    "scripture": "經文",
    "reflection": "反思／學到什麼",
    "confession": "認罪／對不起",
    "gratitude": "感恩",
    "prayer": "禱告／代禱",
    "trust": "信靠",
    "people": "人",
    "quote": "別人說過的話",
    "plan": "下一步／明天",
}
#: 題型（原 FieldKind）：choice／multi_choice／scale 是「勾了就好」的；fill 是填空句（{} 是空格）。
KINDS = ("choice", "multi_choice", "scale", "short_text", "fill", "text", "list")
TICK_KINDS = ("choice", "scale", "multi_choice")
PAPERS = ("ruled", "grid", "plain", "dotted")
MERGES = ("fields", "append", "fill")
FORMATS = ("plain", "html")
EXPORTS = ("both", "html", "card")
AUTHORS = ("user", "ai")
PRESETS = ("generic", "devotional")
DAY_WORDS = {"today": 0, "今天": 0, "yesterday": 1, "昨天": 1}
_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


@dataclass
class Option:
    id: str
    label: str


@dataclass
class TField:
    id: str
    label: str
    kind: str = "text"
    options: list = field(default_factory=list)
    pattern: str | None = None
    placeholder: str | None = None
    min_rows: int = 2
    color: str | None = None
    hint: str | None = None
    ai_hint: str | None = None


@dataclass
class Section:
    id: str
    title: str
    color: str = "#2f3437"
    icon: str | None = None
    fields: list = field(default_factory=list)


@dataclass
class Template:
    id: str
    name: str
    description: str = ""
    default_theme: str = "letterpress"
    default_layout: str = "letter"
    group: str = ""
    order: int = 1000
    when: str = ""
    minutes: int = 0
    moods: list = field(default_factory=list)
    tags: list = field(default_factory=list)
    structure: str = ""
    reflection: str = "none"
    flow: list = field(default_factory=list)
    closing_label: str = "給主的話"
    closing_hint: str = "今天想對主說的一段話。也可以換色。"
    closing_placeholder: str = "親愛的主耶穌，今天…"
    sections: list = field(default_factory=list)
    #: 內建、但沒跑 setup init 時預設不出現（使用者用 /diary_tpl_restore 拿出來）。只影響第一次裝哪些題組。
    default_hidden: bool = False

    def field_map(self) -> dict:
        return {f.id: f for s in self.sections for f in s.fields}


def _s(raw: dict, key: str, default, what: str, optional: bool = False):
    value = raw.get(key, default)
    if value is None and optional:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{what} 的 {key} 要是文字")
    return value


def _i(raw: dict, key: str, default: int, what: str) -> int:
    value = raw.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or int(value) != value:
        if isinstance(value, str) and value.strip().lstrip("-").isdigit():
            return int(value)
        raise ValueError(f"{what} 的 {key} 要是整數")
    return int(value)


def _strs(raw: dict, key: str, what: str) -> list:
    value = raw.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{what} 的 {key} 要是文字的清單")
    return list(value)


def parse_template(raw: Any) -> Template:
    """一個題組檔（JSON 物件）→ Template；不合就丟 ValueError（一句人話）。規則照原本的 pydantic 模型。"""
    if not isinstance(raw, dict):
        raise ValueError("題組要是一個 JSON 物件")
    if not isinstance(raw.get("id"), str) or not raw.get("id"):
        raise ValueError("題組要有 id")
    if not isinstance(raw.get("name"), str):
        raise ValueError("題組要有 name")
    t = Template(
        id=raw["id"], name=raw["name"],
        description=_s(raw, "description", "", "題組"),
        default_theme=_s(raw, "default_theme", "letterpress", "題組"),
        default_layout=_s(raw, "default_layout", "letter", "題組"),
        group=_s(raw, "group", "", "題組"),
        order=_i(raw, "order", 1000, "題組"),
        when=_s(raw, "when", "", "題組"),
        minutes=_i(raw, "minutes", 0, "題組"),
        moods=_strs(raw, "moods", "題組"), tags=_strs(raw, "tags", "題組"),
        structure=_s(raw, "structure", "", "題組"),
        reflection=_s(raw, "reflection", "none", "題組", optional=True) or "none",
        flow=_strs(raw, "flow", "題組"),
        closing_label=_s(raw, "closing_label", "給主的話", "題組"),
        closing_hint=_s(raw, "closing_hint", "今天想對主說的一段話。也可以換色。", "題組"),
        closing_placeholder=_s(raw, "closing_placeholder", "親愛的主耶穌，今天…", "題組"),
        default_hidden=bool(raw.get("default_hidden", False)),
    )
    if t.structure and t.structure not in STRUCTURES:
        raise ValueError(f"structure 只能是 {'、'.join(STRUCTURES)}（收到：{t.structure}）")
    if t.reflection not in REFLECTIONS:
        raise ValueError(f"reflection 只能是 {'、'.join(REFLECTIONS)}（收到：{t.reflection}）")
    unknown = [x for x in t.flow if x not in FLOW_TOKENS]
    if unknown:
        raise ValueError(f"flow 裡有不認識的步驟：{'、'.join(unknown)}（可用：{'、'.join(FLOW_TOKENS)}）")
    t.flow = list(dict.fromkeys(t.flow))
    sections = raw.get("sections", [])
    if not isinstance(sections, list):
        raise ValueError("sections 要是清單")
    for rs in sections:
        if not isinstance(rs, dict) or not isinstance(rs.get("id"), str) or not isinstance(rs.get("title"), str):
            raise ValueError("每個段落要有 id 和 title")
        sec = Section(id=rs["id"], title=rs["title"], color=_s(rs, "color", "#2f3437", "段落"),
                      icon=_s(rs, "icon", None, "段落", optional=True))
        rfields = rs.get("fields", [])
        if not isinstance(rfields, list):
            raise ValueError(f"段落 {sec.id} 的 fields 要是清單")
        for rf in rfields:
            if not isinstance(rf, dict) or not isinstance(rf.get("id"), str) or not isinstance(rf.get("label"), str):
                raise ValueError(f"段落 {sec.id} 的每一題要有 id 和 label")
            kind = rf.get("kind", "text")
            if kind not in KINDS:
                raise ValueError(f"題目 {rf['id']} 的 kind 只能是 {'、'.join(KINDS)}（收到：{kind}）")
            options = []
            for o in rf.get("options", []) or []:
                if not isinstance(o, dict) or not isinstance(o.get("id"), str) or not isinstance(o.get("label"), str):
                    raise ValueError(f"題目 {rf['id']} 的選項要有 id 和 label")
                options.append(Option(o["id"], o["label"]))
            sec.fields.append(TField(
                id=rf["id"], label=rf["label"], kind=kind, options=options,
                pattern=_s(rf, "pattern", None, "題目", optional=True),
                placeholder=_s(rf, "placeholder", None, "題目", optional=True),
                min_rows=_i(rf, "min_rows", 2, "題目"),
                color=_s(rf, "color", None, "題目", optional=True),
                hint=_s(rf, "hint", None, "題目", optional=True),
                ai_hint=_s(rf, "ai_hint", None, "題目", optional=True)))
        t.sections.append(sec)
    if not t.structure:
        n = len(t.sections)
        t.structure = "one-part" if n == 1 else "three-part" if n == 3 else "n-part"
    return t


def template_dump(t: Template) -> dict:
    """Template → 存檔用的 JSON（原本的 model_dump）。"""
    out = asdict(t)
    if not out.get("default_hidden"):
        out.pop("default_hidden", None)
    return out
