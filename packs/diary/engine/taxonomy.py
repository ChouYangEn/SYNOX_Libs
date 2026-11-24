"""挑題組、分類、畫圖用的 prompt（原 backend/taxonomy.py、ai/image_prompt.py 沒有 API key 的那一套）。逐行搬。"""
from __future__ import annotations

import re
from dataclasses import field

from .templates import FLOW_TOKENS, REFLECTIONS, STRUCTURES, Template
from .document import RenderedDoc

# ══════════════════════════════════════════════════════════════════════════
# 挑題組、分類（原 backend/taxonomy.py）
# ══════════════════════════════════════════════════════════════════════════

FAITH_LEVELS = ("devotional", "prayer")


def categories(templates: list) -> dict:
    def bucket(vocab, pick):
        return [{"id": tid, "label": label, "templates": [t.id for t in templates if pick(t, tid)]}
                for tid, label in vocab.items()]

    tags: dict = {}
    groups: dict = {}
    for t in templates:
        for tag in t.tags:
            tags.setdefault(tag, []).append(t.id)
        groups.setdefault(t.group or "其他", []).append(t.id)
    return {
        "structure": bucket(STRUCTURES, lambda t, v: t.structure == v),
        "reflection": bucket(REFLECTIONS, lambda t, v: t.reflection == v),
        "flow": bucket(FLOW_TOKENS, lambda t, v: v in t.flow),
        "tags": [{"id": k, "label": k, "templates": v} for k, v in sorted(tags.items(), key=lambda kv: -len(kv[1]))],
        "groups": [{"id": k, "label": k, "templates": v} for k, v in groups.items()],
    }


def filter_templates(templates: list, *, structure="", reflection="", flow="", tag="") -> list:
    def wanted(raw):
        return {v.strip() for v in raw.split(",") if v.strip()}

    out = templates
    if structure:
        out = [t for t in out if t.structure in wanted(structure)]
    if reflection:
        out = [t for t in out if t.reflection in wanted(reflection)]
    if flow:
        out = [t for t in out if wanted(flow) <= set(t.flow)]
    if tag:
        out = [t for t in out if wanted(tag) & set(t.tags)]
    return out


def check_filter_values(*, structure="", reflection="", flow="") -> str | None:
    for raw, vocab, name in ((structure, STRUCTURES, "structure"), (reflection, REFLECTIONS, "reflection"),
                             (flow, FLOW_TOKENS, "flow")):
        for v in (x.strip() for x in raw.split(",") if x.strip()):
            if v not in vocab:
                return f"沒有這種 {name}：{v}（有：{'、'.join(vocab)}）"
    return None


def _writing_length(text: str) -> int:
    return len([c for c in text if not c.isspace()])


def _has_text_field(t: Template) -> bool:
    return any(f.kind in ("text", "list") for s in t.sections for f in s.fields)


def detect_signals(text: str, rules: dict) -> list:
    found = []
    for sid, rule in rules.get("signals", {}).items():
        if not isinstance(rule, dict):
            continue
        hits = [w for w in rule.get("words", []) if isinstance(w, str) and w and w in text]
        if hits:
            found.append({"id": sid, "label": rule.get("label", sid), "words": hits[:5], "rule": rule})
    return found


def suggest(text: str, templates: list, *, rules: dict, faith: str = "auto", default_id: str = "",
            limit: int = 5) -> dict:
    """照規則替一段文字排題組（不叫模型），每一分都寫成一句 why。"""
    text = text or ""
    length = _writing_length(text)
    bounds = rules.get("length", {}) if isinstance(rules.get("length"), dict) else {}
    short_max, long_min = int(bounds.get("short", 40)), int(bounds.get("long", 300))
    penalty = int(rules.get("faith_penalty", 4))
    signals = detect_signals(text, rules)
    faith_seen = any(s["id"] == "faith" for s in signals)
    scored: list = []
    for t in templates:
        score, why = 0.0, []
        if t.reflection in FAITH_LEVELS and not faith_seen:
            if faith == "never":
                continue
            if faith == "auto":
                score -= penalty
                why.append("沒提到信仰，先放後面")
        for s in signals:
            rule, word = s["rule"], "「" + s["words"][0] + "」"
            weight = float(rule.get("weight", 1))
            matched = []
            if set(rule.get("flow", [])) & set(t.flow):
                matched.append("、".join(FLOW_TOKENS.get(f, f) for f in rule.get("flow", []) if f in t.flow))
            if set(rule.get("moods", [])) & set(t.moods):
                matched.append("心情：" + "、".join(m for m in rule.get("moods", []) if m in t.moods))
            if set(rule.get("tags", [])) & set(t.tags):
                matched.append("標籤：" + "、".join(g for g in rule.get("tags", []) if g in t.tags))
            if t.id in rule.get("templates", []):
                score += weight * 1.5
                matched.append("這個題組就是為這種時候做的")
            if matched:
                score += weight * min(len(s["words"]), 3) + (len(matched) - 1)
                why.append(f"提到{word}→ {'；'.join(matched)}")
        if length and length <= short_max:
            if t.minutes and t.minutes <= 3:
                score += 2
                why.append(f"寫得很短（{length} 字）→ 快速的題組")
            elif t.minutes >= 15:
                score -= 2
        elif length >= long_min:
            if _has_text_field(t) and t.minutes >= 10:
                score += 2
                why.append(f"寫得很長（{length} 字）→ 有空間書寫的題組")
        if score > 0:
            scored.append((score, t.order, t, why))
    scored.sort(key=lambda row: (-row[0], row[1], row[2].id))
    out = [{"id": t.id, "name": t.name, "group": t.group or "其他", "minutes": t.minutes, "structure": t.structure,
            "reflection": t.reflection, "flow": t.flow, "score": round(score, 1), "why": why}
           for score, _, t, why in scored[:max(1, limit)]]
    if not out:
        by_id = {t.id: t for t in templates}
        for tid in dict.fromkeys([default_id, "jot", "three-lines"]):
            t = by_id.get(tid)
            if t is not None:
                out.append({"id": t.id, "name": t.name, "group": t.group or "其他", "minutes": t.minutes,
                            "structure": t.structure, "reflection": t.reflection, "flow": t.flow, "score": 0,
                            "why": ["沒有特別的線索：照原文記下來最穩"]})
    flows = list(dict.fromkeys(f for s in signals for f in s["rule"].get("flow", []) if f in FLOW_TOKENS))
    level = "prayer" if faith_seen and any("prayer" in s["rule"].get("flow", []) for s in signals) else \
        "devotional" if faith_seen else "reflection" if any(s["id"] in ("learn", "identity") for s in signals) else ""
    return {"suggestions": out, "signals": [{"id": s["id"], "label": s["label"], "words": s["words"]} for s in signals],
            "length": length, "categories": {"reflection": level, "flow": flows}}


# ══════════════════════════════════════════════════════════════════════════
# 畫圖用的 prompt（原 backend/ai/image_prompt.py 沒有 API key 的那一套；SYNOX 的 AI 可以自己寫得更好）
# ══════════════════════════════════════════════════════════════════════════

STYLES: dict = {
    "watercolor": ("水彩", "loose watercolour on cold-press paper, soft bleeds, visible paper grain"),
    "ink": ("水墨", "east-asian ink wash, restrained palette, generous negative space"),
    "gouache": ("不透明水彩", "matte gouache, flat shapes, muted mid-tones"),
    "pencil": ("色鉛筆", "coloured pencil on toned paper, gentle hatching"),
    "oil": ("油畫", "oil on canvas, visible brushwork, warm layered colour"),
    "risograph": ("孔版印刷", "two-colour risograph print, slight misregistration, grainy texture"),
    "storybook": ("繪本", "children's picture-book illustration, warm and simple shapes"),
    "photo": ("寫實", "natural-light photography, shallow depth of field, honest and unstyled"),
}


def image_prompt(doc: RenderedDoc, style: str) -> dict:
    style_zh, style_en = STYLES.get(style, STYLES["watercolor"])
    body_lines = [re.sub(r"^-\s*[^：]{0,12}：", "", line).strip()
                  for line in doc.to_plain_text().splitlines()[1:]
                  if line.strip() and not line.lstrip().startswith("#")]
    chunks = [c.strip(" 　·-–—") for c in re.split(r"[。！？；\n，、,.!?;]", "\n".join(body_lines))
              if 3 <= len(c.strip()) <= 18]
    keywords = chunks[:5] or ["這一天"]
    subject = "、".join(keywords[:4])
    return {
        "prompt_en": (f"A single scene from one ordinary day, drawn from what happened: {subject}. Keep the mood "
                      f"honest and unembellished — natural light, everyday surroundings, nothing staged. {style_en}."),
        "prompt_zh": f"畫出這一天真實的樣子，畫面裡有：{subject}。自然的光線、日常的環境，不用美化，忠實就好。{style_zh}風格。",
        "mood": "如實", "keywords": keywords,
        "negative_prompt": "garbled text, distorted hands, watermark, signature", "source": "fallback",
    }
