"""紙張顏色、一篇日記（Entry）、兩種輸出共用的 RenderedDoc（原 backend/render/themes.py、Entry、document.py）。

逐行搬，不認識 SYNOX。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from .templates import TField, Template
from .richtext import Run, to_plain, to_runs

# ══════════════════════════════════════════════════════════════════════════
# 紙張顏色（原 backend/render/themes.py）
# ══════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    backdrop: str
    paper: str
    paper_edge: str
    ink: str
    ink_muted: str
    hairline: str
    accent: str
    rule: str
    margin_rule: str
    display_font: str
    body_font: str
    dark_backdrop: str = "#14161a"
    dark_paper: str = "#1c1f24"
    dark_ink: str = "#e9e6df"
    dark_ink_muted: str = "#9aa0a8"
    dark_hairline: str = "#2f343b"
    tags: tuple = ()


_SERIF = '"Noto Serif TC", "Songti TC", "Source Han Serif TC", "PingFang TC", Georgia, "Times New Roman", serif'
_SANS = '"Noto Sans TC", "PingFang TC", "Microsoft JhengHei", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif'
_HAND = '"LXGW WenKai TC", "Kaiti TC", "DFKai-SB", STKaiti, "Noto Serif TC", serif'

THEMES: dict = {
    "letterpress": Theme(id="letterpress", name="信箋 Letterpress", backdrop="#efeae1", paper="#fdfbf6",
                         paper_edge="#e6dfd2", ink="#23262b", ink_muted="#7b7468", hairline="#e2dacb",
                         accent="#b5623c", rule="#e8e0d0", margin_rule="#e2b9ab", display_font=_SERIF,
                         body_font=_SERIF, tags=("溫暖", "書信感")),
    "notebook": Theme(id="notebook", name="筆記本 Notebook", backdrop="#e8ebee", paper="#ffffff",
                      paper_edge="#dfe3e8", ink="#22252a", ink_muted="#767d86", hairline="#e3e7ec",
                      accent="#2456b8", rule="#d9e4f2", margin_rule="#efb1ac", display_font=_HAND,
                      body_font=_HAND, tags=("手寫", "橫線稿")),
    "linen": Theme(id="linen", name="亞麻 Linen", backdrop="#e7e3da", paper="#f7f4ec", paper_edge="#ddd7c9",
                   ink="#2b2b28", ink_muted="#7d7869", hairline="#e0dacb", accent="#5d7a5a", rule="#e4dfd0",
                   margin_rule="#c8bba0", display_font=_SERIF, body_font=_SANS, tags=("素雅", "自然")),
    "dawn": Theme(id="dawn", name="晨光 Dawn", backdrop="#f3ecec", paper="#fffaf7", paper_edge="#f0dfd8",
                  ink="#2a2124", ink_muted="#8a7076", hairline="#f0dfd8", accent="#c9705f", rule="#f4e2dc",
                  margin_rule="#e9b7a8", display_font=_SERIF, body_font=_SANS, tags=("柔和", "清晨")),
    "midnight": Theme(id="midnight", name="夜禱 Midnight", backdrop="#14161c", paper="#1e222b",
                      paper_edge="#2b3140", ink="#e8e6e1", ink_muted="#98a0ad", hairline="#2e3540",
                      accent="#c8a86b", rule="#2a313c", margin_rule="#3d4756", display_font=_SERIF,
                      body_font=_SANS, dark_backdrop="#0f1116", dark_paper="#1a1e26", dark_ink="#e8e6e1",
                      dark_ink_muted="#98a0ad", dark_hairline="#2a313c", tags=("深色", "安靜")),
}
DEFAULT_THEME = "letterpress"


def get_theme(theme_id: str | None) -> Theme:
    return THEMES.get(theme_id or DEFAULT_THEME, THEMES[DEFAULT_THEME])


# ══════════════════════════════════════════════════════════════════════════
# 日記（原 Entry）
# ══════════════════════════════════════════════════════════════════════════

ENTRY_KEYS = ("id", "entry_date", "title", "template_id", "theme", "layout", "answers", "closing",
              "field_colors", "provenance", "created_at", "updated_at")


@dataclass
class Entry:
    id: int
    entry_date: date
    template_id: str
    title: str = ""
    theme: str = "letterpress"
    layout: str = "letter"
    answers: dict = field(default_factory=dict)
    closing: str = ""
    field_colors: dict = field(default_factory=dict)
    provenance: dict = field(default_factory=dict)
    created_at: datetime = None
    updated_at: datetime = None

    @classmethod
    def from_row(cls, row: dict) -> "Entry":
        theme = row.get("theme") or "letterpress"
        return cls(id=int(row["id"]), entry_date=date.fromisoformat(row["entry_date"]),
                   template_id=row["template_id"], title=row.get("title") or "",
                   theme=theme if theme in THEMES else "letterpress", layout=row.get("layout") or "letter",
                   answers=dict(row.get("answers") or {}), closing=row.get("closing") or "",
                   field_colors=dict(row.get("field_colors") or {}), provenance=dict(row.get("provenance") or {}),
                   created_at=datetime.fromisoformat(row["created_at"]),
                   updated_at=datetime.fromisoformat(row["updated_at"]))

    def to_row(self) -> dict:
        return {"id": self.id, "entry_date": self.entry_date.isoformat(), "title": self.title,
                "template_id": self.template_id, "theme": self.theme, "layout": self.layout,
                "answers": self.answers, "closing": self.closing, "field_colors": self.field_colors,
                "provenance": self.provenance, "created_at": self.created_at.isoformat(timespec="seconds"),
                "updated_at": self.updated_at.isoformat(timespec="seconds")}

    def copy(self, **updates) -> "Entry":
        row = self.to_row()
        e = Entry.from_row(row)
        for k, v in updates.items():
            if k == "theme":
                e.theme = v if v in THEMES else "letterpress"
            elif k == "layout":
                e.layout = v
        return e


# ══════════════════════════════════════════════════════════════════════════
# 一篇日記 → 兩種輸出共用的結構（原 backend/render/document.py）
# ══════════════════════════════════════════════════════════════════════════

WEEKDAYS_ZH = ["一", "二", "三", "四", "五", "六", "日"]
AI_LABEL = "（AI 整理）"
SOURCE_LABEL = "作者原文"
SOURCE_COLOR = "#6b675e"


@dataclass
class Chip:
    label: str
    selected: bool


@dataclass
class RenderedField:
    id: str
    label: str
    kind: str
    color: str
    chips: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    numbered: bool = False
    plain: str = ""
    author: str = "user"

    @property
    def is_empty(self) -> bool:
        if self.chips:
            return not any(c.selected for c in self.chips)
        return not any(any(r.text.strip() for r in line) for line in self.lines)


@dataclass
class RenderedSection:
    id: str
    title: str
    color: str
    icon: str | None
    fields: list = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        return all(f.is_empty for f in self.fields)


@dataclass
class RenderedDoc:
    entry_id: int
    title: str
    entry_date: date
    date_display: str
    weekday: str
    template_name: str
    theme: str
    layout: str
    sections: list
    closing_lines: list
    word_count: int
    palette: list
    closing_label: str = "給主的話"

    @property
    def has_closing(self) -> bool:
        return any(any(r.text.strip() for r in line) for line in self.closing_lines)

    def to_plain_text(self) -> str:
        parts = [f"{self.date_display}（週{self.weekday}）"]
        if self.title:
            parts.append(self.title)
        for section in self.sections:
            if section.is_empty:
                continue
            parts.append(f"\n## {section.title}")
            for f in section.fields:
                if f.is_empty:
                    continue
                if f.chips:
                    picked = "、".join(c.label for c in f.chips if c.selected)
                    parts.append(f"- {f.label}：{picked}")
                else:
                    parts.append(f"- {f.label}：")
                    for line in f.lines:
                        text = "".join(r.text for r in line).strip()
                        if text:
                            parts.append(f"    {text}")
        if self.has_closing:
            parts.append(f"\n## {self.closing_label}")
            for line in self.closing_lines:
                text = "".join(r.text for r in line).strip()
                if text:
                    parts.append(text)
        return "\n".join(parts)


def _split_lines(runs: list) -> list:
    lines: list = [[]]
    for run in runs:
        if "\n" not in run.text:
            lines[-1].append(run)
            continue
        chunks = run.text.split("\n")
        for i, chunk in enumerate(chunks):
            if i:
                lines.append([])
            if chunk:
                lines[-1].append(Run(chunk, run.color, run.bold, run.italic))
    return [ln for ln in lines if ln] or [[]]


def _fill_runs(pattern: str, values: list, color: str) -> list:
    runs: list = []
    parts = pattern.split("{}")
    for i, part in enumerate(parts):
        if part:
            runs.append(Run(part))
        if i < len(parts) - 1:
            value = values[i] if i < len(values) else ""
            runs.append(Run(value or "＿＿＿＿", color, bold=bool(value)))
    return runs


def _render_field(tf: TField, raw_value: object, color: str) -> RenderedField:
    rendered = RenderedField(id=tf.id, label=tf.label, kind=tf.kind, color=color)
    if tf.kind in ("choice", "scale"):
        picked = raw_value if isinstance(raw_value, str) else ""
        rendered.chips = [Chip(label=o.label, selected=o.id == picked) for o in tf.options]
        rendered.plain = next((o.label for o in tf.options if o.id == picked), "")
    elif tf.kind == "multi_choice":
        picked_ids = set(raw_value) if isinstance(raw_value, list) else set()
        rendered.chips = [Chip(label=o.label, selected=o.id in picked_ids) for o in tf.options]
        rendered.plain = "、".join(o.label for o in tf.options if o.id in picked_ids)
    elif tf.kind == "short_text":
        text = raw_value if isinstance(raw_value, str) else ""
        rendered.lines = [[Run(text, color)]] if text else []
        rendered.plain = text
    elif tf.kind == "fill":
        values = [str(v) for v in raw_value] if isinstance(raw_value, list) else []
        runs = _fill_runs(tf.pattern or "{}", values, color)
        rendered.lines = _split_lines(runs) if any(values) else []
        rendered.plain = "".join(r.text for r in runs) if any(values) else ""
    elif tf.kind == "list":
        items = raw_value if isinstance(raw_value, list) else []
        rendered.numbered = True
        for item in items:
            runs = to_runs(str(item), color)
            if any(r.text.strip() for r in runs):
                rendered.lines.append(runs)
        rendered.plain = "\n".join("".join(r.text for r in line) for line in rendered.lines)
    else:
        runs = to_runs(str(raw_value or ""), color)
        rendered.lines = [ln for ln in _split_lines(runs) if any(r.text.strip() for r in ln)]
        rendered.plain = to_plain(str(raw_value or ""))
    return rendered


def _source_field(field_id: str, text: str) -> RenderedField:
    rendered = RenderedField(id=f"{field_id}__source", label=SOURCE_LABEL, kind="text", color=SOURCE_COLOR)
    runs = [Run(text, SOURCE_COLOR)]
    rendered.lines = [ln for ln in _split_lines(runs) if any(r.text.strip() for r in ln)]
    rendered.plain = text
    return rendered


def build_document(entry: Entry, template: Template, *, drop_empty: bool = True) -> RenderedDoc:
    sections: list = []
    palette: list = []
    marks = entry.provenance.get("fields", {}) if isinstance(entry.provenance, dict) else {}
    marks = marks if isinstance(marks, dict) else {}
    ai_written = False
    for ts in template.sections:
        rs = RenderedSection(id=ts.id, title=ts.title, color=ts.color, icon=ts.icon)
        for tf in ts.fields:
            color = entry.field_colors.get(tf.id) or tf.color or ts.color
            rf = _render_field(tf, entry.answers.get(tf.id), color)
            if drop_empty and rf.is_empty:
                continue
            mark = marks.get(tf.id)
            if isinstance(mark, dict) and mark.get("author") == "ai":
                rf.label, rf.author, ai_written = rf.label + AI_LABEL, "ai", True
                rs.fields.append(rf)
                if str(mark.get("source") or "").strip():
                    rs.fields.append(_source_field(tf.id, str(mark["source"]).strip()))
            else:
                rs.fields.append(rf)
            if color not in palette:
                palette.append(color)
        if not (drop_empty and rs.is_empty):
            sections.append(rs)
        if ts.color not in palette:
            palette.append(ts.color)
    source_text = str(entry.provenance.get("source_text") or "").strip() if isinstance(entry.provenance, dict) else ""
    closing_mark = marks.get("closing")
    closing_ai = isinstance(closing_mark, dict) and closing_mark.get("author") == "ai"
    if source_text and (ai_written or closing_ai):
        sections.append(RenderedSection(id="source", title=SOURCE_LABEL, color=SOURCE_COLOR, icon="✎",
                                        fields=[_source_field("entry", source_text)]))
    closing_runs = to_runs(entry.closing, "#22252a")
    closing_lines = [ln for ln in _split_lines(closing_runs) if any(r.text.strip() for r in ln)]
    body = "\n".join(f.plain for s in sections for f in s.fields) + "\n" + \
        "\n".join("".join(r.text for r in ln) for ln in closing_lines)
    d = entry.entry_date
    return RenderedDoc(
        entry_id=entry.id, title=entry.title.strip(), entry_date=d,
        date_display=f"{d.year}．{d.month:02d}．{d.day:02d}", weekday=WEEKDAYS_ZH[d.weekday()],
        template_name=template.name, theme=entry.theme, layout=entry.layout, sections=sections,
        closing_lines=closing_lines, word_count=len([c for c in body if not c.isspace()]), palette=palette,
        closing_label=(template.closing_label or "給主的話") + (AI_LABEL if closing_ai else ""))
