"""中英混排斷行與卡片 SVG（原 backend/render/textlayout.py、card_svg.py，逐行搬）。只用標準函式庫。"""
from __future__ import annotations

from xml.sax.saxutils import escape as xml_escape
from dataclasses import dataclass

from .richtext import Run
from .document import RenderedDoc, Theme, get_theme

# ══════════════════════════════════════════════════════════════════════════
# 中英混排斷行（原 backend/render/textlayout.py）
# ══════════════════════════════════════════════════════════════════════════

CLOSING_PUNCT = frozenset("、。，．：；！？）】》〉」』〞”’%,.!?;:)]}…〜～ー–—")
OPENING_PUNCT = frozenset("（【《〈「『〝“‘([{#$@")
_NARROW = frozenset("iljtfIr.,;:'\"!|()[]{}`")
_WIDE_LATIN = frozenset("mwMW@%&")


def char_width(ch: str) -> float:
    o = ord(ch)
    if ch == "\t":
        return 2.0
    if ch == " ":
        return 0.30
    if (0x1100 <= o <= 0x115F or 0x2E80 <= o <= 0xA4CF or 0xA960 <= o <= 0xA97F or 0xAC00 <= o <= 0xD7A3
            or 0xF900 <= o <= 0xFAFF or 0xFE10 <= o <= 0xFE19 or 0xFE30 <= o <= 0xFE6F
            or 0xFF00 <= o <= 0xFF60 or 0xFFE0 <= o <= 0xFFE6 or 0x20000 <= o <= 0x3FFFD):
        return 1.0
    if ch in _NARROW:
        return 0.30
    if ch in _WIDE_LATIN:
        return 0.72
    if ch.isupper():
        return 0.66
    if ch.isdigit():
        return 0.55
    return 0.52


def text_width(text: str) -> float:
    return sum(char_width(c) for c in text)


def is_wide(ch: str) -> bool:
    return char_width(ch) >= 0.95


@dataclass
class Piece:
    text: str
    color: str | None = None
    bold: bool = False
    italic: bool = False


@dataclass
class _Unit:
    text: str
    width: float
    color: str | None
    bold: bool
    italic: bool
    is_space: bool = False
    is_break: bool = False


def _tokenize(runs: list) -> list:
    units: list = []
    for run in runs:
        buf = ""
        for ch in run.text:
            if ch == "\n":
                if buf:
                    units.append(_Unit(buf, text_width(buf), run.color, run.bold, run.italic))
                    buf = ""
                units.append(_Unit("", 0.0, run.color, run.bold, run.italic, is_break=True))
                continue
            if ch == " " or is_wide(ch):
                if buf:
                    units.append(_Unit(buf, text_width(buf), run.color, run.bold, run.italic))
                    buf = ""
                units.append(_Unit(ch, char_width(ch), run.color, run.bold, run.italic, is_space=(ch == " ")))
                continue
            buf += ch
        if buf:
            units.append(_Unit(buf, text_width(buf), run.color, run.bold, run.italic))
    return units


def _to_pieces(units: list) -> list:
    pieces: list = []
    for u in units:
        if pieces and pieces[-1].color == u.color and pieces[-1].bold == u.bold and pieces[-1].italic == u.italic:
            pieces[-1].text += u.text
        else:
            pieces.append(Piece(u.text, u.color, u.bold, u.italic))
    return [p for p in pieces if p.text]


def wrap_runs(runs: list, max_width_em: float) -> list:
    if max_width_em <= 0:
        return []
    units = _tokenize(runs)
    lines: list = [[]]
    width = 0.0
    for i, unit in enumerate(units):
        if unit.is_break:
            lines.append([])
            width = 0.0
            continue
        if unit.is_space and not lines[-1]:
            continue
        overflow = width + unit.width > max_width_em + 1e-9
        hangs = len(unit.text) == 1 and unit.text in CLOSING_PUNCT
        if overflow and lines[-1] and not hangs:
            lines.append([])
            width = 0.0
            if unit.is_space:
                continue
        if (len(unit.text) == 1 and unit.text in OPENING_PUNCT and i + 1 < len(units)
                and width + unit.width + units[i + 1].width > max_width_em + 1e-9 and lines[-1]):
            lines.append([])
            width = 0.0
        lines[-1].append(unit)
        width += unit.width
    return [_to_pieces(line) for line in lines if line] or [[]]


def wrap_plain(text: str, max_width_em: float, color: str | None = None) -> list:
    return wrap_runs([Run(text, color)], max_width_em)


# ══════════════════════════════════════════════════════════════════════════
# 卡片 SVG（原 backend/render/card_svg.py）
# ══════════════════════════════════════════════════════════════════════════

def _fonts(stack: str) -> str:
    return stack.replace('"', "'")


@dataclass
class _Geom:
    s: float
    width: float
    margin: float
    pad_x: float
    rule_top: float
    lh: float

    @property
    def paper_x(self) -> float:
        return self.margin

    @property
    def paper_w(self) -> float:
        return self.width - 2 * self.margin

    @property
    def content_x(self) -> float:
        return self.paper_x + self.pad_x

    @property
    def content_w(self) -> float:
        return self.paper_w - 2 * self.pad_x


class _Builder:
    def __init__(self, g: _Geom, theme: Theme) -> None:
        self.g = g
        self.t = theme
        self.body: list = []
        self.row = 0.0

    def baseline(self, row=None) -> float:
        r = self.row if row is None else row
        return self.g.margin + self.g.rule_top + r * self.g.lh - 11 * self.g.s

    def rule_y(self, row: float) -> float:
        return self.g.margin + self.g.rule_top + row * self.g.lh

    def advance(self, rows: float = 1.0) -> None:
        self.row += rows

    def line(self, pieces, *, x, size, family, color, weight="400", letter_spacing=0.0, opacity=1.0,
             anchor="start", row=None) -> None:
        if not pieces:
            return
        spans = []
        for p in pieces:
            attrs = ""
            if p.color and p.color != color:
                attrs += f' fill="{p.color}"'
            if p.bold:
                attrs += ' font-weight="600"'
            if p.italic:
                attrs += ' font-style="italic"'
            spans.append(f"<tspan{attrs}>{xml_escape(p.text)}</tspan>")
        ls = f' letter-spacing="{letter_spacing:.2f}"' if letter_spacing else ""
        op = f' opacity="{opacity}"' if opacity != 1.0 else ""
        anc = f' text-anchor="{anchor}"' if anchor != "start" else ""
        self.body.append(
            f'<text x="{x:.1f}" y="{self.baseline(row):.1f}" fill="{color}" '
            f'font-family="{family}" font-size="{size:.1f}" '
            f'font-weight="{weight}"{ls}{op}{anc}>{"".join(spans)}</text>')

    def plain(self, text: str, **kw) -> None:
        if not text:
            return
        self.line([Piece(text)], **kw)

    def hairline(self, row: float, *, color: str, width: float = 1.0) -> None:
        y = self.rule_y(row) - self.g.lh * 0.55
        self.body.append(
            f'<line x1="{self.g.content_x:.1f}" y1="{y:.1f}" '
            f'x2="{self.g.content_x + self.g.content_w:.1f}" y2="{y:.1f}" '
            f'stroke="{color}" stroke-width="{width * self.g.s:.2f}"/>')

    def rect(self, x, y, w, h, *, fill, rx=0.0, opacity=1.0) -> None:
        op = f' opacity="{opacity}"' if opacity != 1.0 else ""
        self.body.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
                         f'rx="{rx:.1f}" fill="{fill}"{op}/>')

    def circle(self, cx, cy, r, *, fill, opacity=1.0) -> None:
        op = f' opacity="{opacity}"' if opacity != 1.0 else ""
        self.body.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{fill}"{op}/>')


def _render_chips(b: _Builder, labels: list, color: str) -> None:
    g, t = b.g, b.t
    body_font = _fonts(t.body_font)
    size = 25 * g.s
    pad = 20 * g.s
    gap = 11 * g.s
    h = 40 * g.s
    x = g.content_x
    top = b.rule_y(b.row) - g.lh + (g.lh - h) / 2 + 4 * g.s
    for label, selected in labels:
        w = text_width(label) * size + pad * 2
        if x + w > g.content_x + g.content_w and x > g.content_x:
            b.advance()
            x = g.content_x
            top = b.rule_y(b.row) - g.lh + (g.lh - h) / 2 + 4 * g.s
        if selected:
            b.rect(x, top, w, h, fill=color, rx=h / 2)
        else:
            b.rect(x, top, w, h, fill=t.ink, rx=h / 2, opacity=0.05)
        b.body.append(
            f'<text x="{x + w / 2:.1f}" y="{top + h / 2 + size * 0.36:.1f}" '
            f'text-anchor="middle" font-family="{body_font}" '
            f'font-size="{size:.1f}" font-weight="{"600" if selected else "400"}" '
            f'fill="{"#ffffff" if selected else t.ink_muted}">'
            f"{xml_escape(label)}</text>")
        x += w + gap
    b.advance()


def _card_field(b: _Builder, f, section_color: str) -> None:
    g, t = b.g, b.t
    body_font = _fonts(t.body_font)
    indent = 26 * g.s
    x = g.content_x + indent
    avail_em = (g.content_w - indent) / (30 * g.s)
    b.plain(f.label, x=x, size=21 * g.s, family=body_font, color=t.ink_muted, letter_spacing=1.2 * g.s)
    b.advance()
    if f.chips:
        _render_chips(b, [(c.label, c.selected) for c in f.chips], section_color)
        b.advance(0.35)
        return
    size = 30 * g.s
    if f.numbered:
        num_indent = 46 * g.s
        for i, runs in enumerate(f.lines, start=1):
            lines = wrap_runs(runs, avail_em - num_indent / size)
            cy = b.rule_y(b.row) - g.lh * 0.5 - 4 * g.s
            r = 15 * g.s
            b.circle(x + r, cy, r, fill=section_color, opacity=0.14)
            b.body.append(
                f'<text x="{x + r:.1f}" y="{cy + 7 * g.s:.1f}" text-anchor="middle" '
                f'font-family="{body_font}" font-size="{19 * g.s:.1f}" '
                f'font-weight="600" fill="{section_color}">{i}</text>')
            for j, pieces in enumerate(lines):
                b.line(pieces, x=x + num_indent, size=size, family=body_font, color=section_color,
                       row=b.row if j == 0 else b.row + j)
            b.advance(len(lines))
    else:
        for runs in f.lines:
            for pieces in wrap_runs(runs, avail_em):
                b.line(pieces, x=x, size=size, family=body_font, color=section_color)
                b.advance()
    b.advance(0.4)


def _card_body(b: _Builder, doc: RenderedDoc) -> None:
    g, t = b.g, b.t
    display = _fonts(t.display_font)
    body_font = _fonts(t.body_font)
    b.plain(doc.template_name, x=g.content_x, size=20 * g.s, family=body_font, color=t.ink_muted,
            letter_spacing=3.4 * g.s)
    b.advance(1.4)
    b.plain(doc.date_display, x=g.content_x, size=62 * g.s, family=display, color=t.ink, weight="600",
            letter_spacing=1.5 * g.s)
    b.advance(1.5)
    meta = f"週{doc.weekday}　·　{doc.word_count} 字"
    b.plain(meta, x=g.content_x, size=22 * g.s, family=body_font, color=t.ink_muted, letter_spacing=1.4 * g.s)
    b.advance()
    if doc.title:
        for pieces in wrap_plain(doc.title, g.content_w / (32 * g.s)):
            b.line(pieces, x=g.content_x, size=32 * g.s, family=display, color=t.ink, weight="500")
            b.advance()
    b.advance(0.35)
    b.hairline(b.row, color=t.hairline, width=1.2)
    b.advance(0.9)
    for section in doc.sections:
        icon_size = 34 * g.s
        top = b.rule_y(b.row) - g.lh + (g.lh - icon_size) / 2 + 4 * g.s
        if section.icon:
            b.rect(g.content_x, top, icon_size, icon_size, fill=section.color, rx=9 * g.s)
            b.body.append(
                f'<text x="{g.content_x + icon_size / 2:.1f}" '
                f'y="{top + icon_size / 2 + 8 * g.s:.1f}" text-anchor="middle" '
                f'font-family="{body_font}" font-size="{20 * g.s:.1f}" '
                f'fill="#ffffff">{xml_escape(section.icon)}</text>')
        title_x = g.content_x + (icon_size + 14 * g.s if section.icon else 0)
        b.plain(section.title, x=title_x, size=31 * g.s, family=display, color=t.ink, weight="600")
        b.advance(1.15)
        bar_top = b.rule_y(b.row) - g.lh
        for f in section.fields:
            _card_field(b, f, section.color)
        bar_bottom = b.rule_y(b.row) - g.lh * 0.9
        b.body.insert(
            0,
            f'<rect x="{g.content_x + 4 * g.s:.1f}" y="{bar_top:.1f}" '
            f'width="{2.5 * g.s:.1f}" height="{max(0.0, bar_bottom - bar_top):.1f}" '
            f'rx="{1.5 * g.s:.1f}" fill="{section.color}" opacity="0.35"/>')
        b.advance(0.6)
    if doc.has_closing:
        b.advance(0.4)
        start = b.rule_y(b.row) - g.lh
        b.plain(doc.closing_label, x=g.content_x + 26 * g.s, size=21 * g.s, family=body_font, color=t.accent,
                letter_spacing=1.2 * g.s)
        b.advance()
        size = 30 * g.s
        avail = (g.content_w - 26 * g.s) / size
        for runs in doc.closing_lines:
            for pieces in wrap_runs(runs, avail):
                b.line(pieces, x=g.content_x + 26 * g.s, size=size, family=display, color=t.ink)
                b.advance()
        end = b.rule_y(b.row) - g.lh * 0.9
        b.body.append(
            f'<rect x="{g.content_x:.1f}" y="{start:.1f}" width="{3.5 * g.s:.1f}" '
            f'height="{max(0.0, end - start):.1f}" rx="{2 * g.s:.1f}" '
            f'fill="{t.accent}"/>')
    b.advance(0.8)


def _paper_pattern(paper: str, g: _Geom, t: Theme, height: float) -> str:
    if paper == "plain":
        return ""
    out: list = []
    x1 = g.paper_x + g.pad_x * 0.45
    x2 = g.paper_x + g.paper_w - g.pad_x * 0.45
    sw = 1.1 * g.s
    if paper in ("ruled", "grid"):
        row = 0
        while True:
            y = g.margin + g.rule_top + row * g.lh
            if y > height - g.margin - g.lh * 0.4:
                break
            out.append(f'<line x1="{x1:.1f}" y1="{y:.1f}" x2="{x2:.1f}" y2="{y:.1f}" '
                       f'stroke="{t.rule}" stroke-width="{sw:.2f}"/>')
            row += 1
    if paper == "grid":
        x = x1
        while x <= x2:
            out.append(f'<line x1="{x:.1f}" y1="{g.margin + g.rule_top - g.lh:.1f}" '
                       f'x2="{x:.1f}" y2="{height - g.margin - g.lh * 0.4:.1f}" '
                       f'stroke="{t.rule}" stroke-width="{sw:.2f}"/>')
            x += g.lh
    if paper == "dotted":
        row = 0
        while True:
            y = g.margin + g.rule_top + row * g.lh
            if y > height - g.margin - g.lh * 0.4:
                break
            x = x1
            while x <= x2:
                out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{1.6 * g.s:.2f}" fill="{t.rule}"/>')
                x += g.lh
            row += 1
    if paper in ("ruled", "grid"):
        mx = g.content_x - 24 * g.s
        out.append(f'<line x1="{mx:.1f}" y1="{g.margin + g.lh * 0.5:.1f}" x2="{mx:.1f}" '
                   f'y2="{height - g.margin - g.lh * 0.5:.1f}" '
                   f'stroke="{t.margin_rule}" stroke-width="{1.6 * g.s:.2f}"/>')
        for k in range(3):
            cy = g.margin + g.lh * (2.6 + k * 4.2)
            if cy < height - g.margin - g.lh:
                out.append(f'<circle cx="{g.paper_x + g.pad_x * 0.28:.1f}" cy="{cy:.1f}" '
                           f'r="{8 * g.s:.1f}" fill="{t.backdrop}" opacity="0.9"/>')
    return "".join(out)


def render_document_svg(doc: RenderedDoc, *, width: int = 1080, min_height: int | None = None,
                        paper: str = "ruled") -> str:
    theme = get_theme(doc.theme)
    s = width / 1080
    g = _Geom(s=s, width=float(width), margin=30 * s, pad_x=66 * s, rule_top=100 * s, lh=54 * s)
    b = _Builder(g, theme)
    _card_body(b, doc)
    height = g.margin * 2 + g.rule_top + b.row * g.lh + 30 * s
    if min_height:
        height = max(height, float(min_height))
    footer_y = height - g.margin - 26 * s
    footer = (
        f'<line x1="{g.content_x:.1f}" y1="{footer_y - 26 * s:.1f}" '
        f'x2="{g.content_x + g.content_w:.1f}" y2="{footer_y - 26 * s:.1f}" '
        f'stroke="{theme.hairline}" stroke-width="{1 * s:.2f}"/>'
        f'<text x="{g.content_x:.1f}" y="{footer_y:.1f}" '
        f'font-family="{_fonts(theme.body_font)}" font-size="{18 * s:.1f}" '
        f'fill="{theme.ink_muted}" letter-spacing="{2 * s:.2f}">'
        f"{xml_escape(doc.date_display)}</text>"
        f'<text x="{g.content_x + g.content_w:.1f}" y="{footer_y:.1f}" '
        f'text-anchor="end" font-family="{_fonts(theme.body_font)}" '
        f'font-size="{18 * s:.1f}" fill="{theme.ink_muted}" '
        f'letter-spacing="{2 * s:.2f}">'
        f"{xml_escape(doc.template_name)}</text>")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height:.0f}" viewBox="0 0 {width} {height:.0f}" '
        f'role="img" aria-label="{xml_escape(doc.date_display)} 日記卡片">'
        "<defs>"
        '<filter id="cardShadow" x="-20%" y="-20%" width="140%" height="140%">'
        f'<feDropShadow dx="0" dy="{12 * s:.1f}" stdDeviation="{16 * s:.1f}" '
        'flood-color="#000000" flood-opacity="0.18"/>'
        "</filter>"
        '<linearGradient id="sheen" x1="0" y1="0" x2="0" y2="1">'
        '<stop offset="0%" stop-color="#ffffff" stop-opacity="0.55"/>'
        '<stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>'
        "</linearGradient>"
        "</defs>"
        f'<rect width="{width}" height="{height:.0f}" fill="{theme.backdrop}"/>'
        f'<rect x="{g.paper_x:.1f}" y="{g.margin:.1f}" width="{g.paper_w:.1f}" '
        f'height="{height - 2 * g.margin:.1f}" rx="{20 * s:.1f}" '
        f'fill="{theme.paper}" stroke="{theme.paper_edge}" '
        f'stroke-width="{1 * s:.2f}" filter="url(#cardShadow)"/>'
        f'<rect x="{g.paper_x:.1f}" y="{g.margin:.1f}" width="{g.paper_w:.1f}" '
        f'height="{min(160 * s, height / 3):.1f}" rx="{20 * s:.1f}" '
        'fill="url(#sheen)" opacity="0.5"/>'
        + _paper_pattern(paper, g, theme, height)
        + "".join(b.body)
        + footer
        + "</svg>")
