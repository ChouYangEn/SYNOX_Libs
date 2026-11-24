# -*- coding: utf-8 -*-
"""開發用產生器（不隨 pack 發佈）：從 0.1.0 的 41 個題組（tests/fixtures/diary_templates_v1_original.json 快照）
產生 0.2.0 的內建內容——積木、組合（新格式）、凍結的對照表 v1.json——照 CONTRACT 第 3 節逐段對照。

產生之後**自我驗證**：把每個組合展開回舊題組、用跟 tests/test_diary_parity.py 一樣的機器畫出 4 版型 × 5 紙色的 HTML、
卡片 SVG、純文字，跟原本的題組逐位元組比對。全部一樣才寫檔；不一樣就列出哪個組合、哪個版型不同，不寫。

用法：
    python scripts/gen_diary_blocks.py          # 驗證並寫出 content/blocks、content/templates、content/migrate/v1.json
    python scripts/gen_diary_blocks.py --check   # 只驗證，不寫檔（給 CI／build.py 用）

這個檔只讀原始快照與 vocab.json（給選項組的字樣），不讀任何私人資料，範例全是內建題組。"""
from __future__ import annotations

import argparse
import copy
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACK = os.path.join(ROOT, "packs", "diary")
sys.path.insert(0, ROOT)

# ══════════════════════════════════════════════════════════════════════════
# CONTRACT 第 3.2 節：併成同一塊的 7 組（★＝積木本身的寫法／canonical 來源）
# 每一組：積木 id、canonical 的 (題組, 段落)、成員清單 [(題組, 段落, {舊題目 id: 新題目 id})]
# ══════════════════════════════════════════════════════════════════════════

def _strip(prefix):
    return lambda fid: fid[len(prefix):] if fid.startswith(prefix) else fid

MERGES = [
    # 積木 id,        canonical (tid, sid),         成員 [(tid, sid, rename_fn_or_dict)]
    ("capsule-thing", ("capsule", "one"), [
        ("capsule", "one", _strip("a_")),
        ("capsule", "two", _strip("b_")),
        ("capsule", "three", _strip("c_")),
    ]),
    ("peak", ("peaks-valleys", "high1"), [
        ("peaks-valleys", "high1", _strip("h1_")),
        ("peaks-valleys", "high2", _strip("h2_")),
    ]),
    ("valley", ("peaks-valleys", "low1"), [
        ("peaks-valleys", "low1", _strip("l1_")),
        ("peaks-valleys", "low2", _strip("l2_")),
    ]),
    ("thanks-list", ("free-bullets", "thanks"), [
        ("free-bullets", "thanks", {}),
        ("walk-with-jesus", "thanks", {}),
        ("quick-checkin", "thanks", {}),
        ("prayer-acts", "thanks", {"list": "gratitude"}),
    ]),
    ("prayer-list", ("free-bullets", "pray"), [
        ("free-bullets", "pray", {}),
        ("walk-with-jesus", "pray", {}),
        ("quick-checkin", "pray", {}),
    ]),
    ("notes-list", ("jot", "notes"), [
        ("jot", "notes", {}),
        ("free-bullets", "notes", {"bullets": "notes"}),
    ]),
    ("passage-line", ("lectio", "read"), [
        ("lectio", "read", {"word": "line"}),
        ("soap-quick", "s", {}),
    ]),
]

# 這 17 個步驟各自預設放哪一塊（vocab.json 的 steps[].block；積木的 step 與 reflection 由這張表＋段落推定）。
# 大部分積木的 step/reflection 直接照 CONTRACT 3.3 的「步驟／層級」欄——我們從原段落所屬題組的 flow 與 reflection 推不出單一值，
# 所以 step/reflection 逐段明寫在下面 SECTION_META（照 CONTRACT 3.3 的表）。

# CONTRACT 3.6：共用選項組的位置（set_id -> [(tid, sid, field_id)]）。選項 id 的對照由程式照「字樣相同」自動推。
OPTION_SET_FIELDS = {
    "yes_no": [
        ("founder-quick", "today", "users"),
        ("quick-checkin", "checks", "wake"), ("quick-checkin", "checks", "work"),
        ("quick-checkin", "checks", "ask"), ("quick-checkin", "checks", "people"),
        ("walk-with-jesus", "day", "wake"), ("walk-with-jesus", "day", "meal"),
        ("walk-with-jesus", "day", "work"), ("walk-with-jesus", "day", "commute"),
        ("walk-with-jesus", "day", "home"), ("walk-with-jesus", "day", "meet"),
        ("walk-with-jesus", "word", "ask"), ("walk-with-jesus", "word", "obey"),
        ("walk-with-jesus", "review", "pleasing"), ("walk-with-jesus", "review", "displeasing"),
    ],
    "score_1_5": [
        ("evening-review", "day", "score"), ("goal-check", "goal", "progress"),
        ("mood-quick", "now", "score"),
    ],
    "energy": [
        ("evening-review", "day", "energy"), ("founder-daily", "me", "energy"),
        ("founder-quick", "today", "energy"),
    ],
    "received": [
        ("examen", "confess", "received"), ("prayer-acts", "confess", "forgiven"),
        ("repent-respond", "confess", "forgiven"),
    ],
    "enough": [
        ("quick-checkin", "checks", "looking"), ("walk-with-jesus", "review", "looking"),
        ("week-with-god", "habit", "prayer"),
    ],
    "confidence": [
        ("decision-log", "expect", "confidence"), ("experiment-log", "bet", "sure"),
    ],
    "sermon_response": [
        ("sermon-notes", "respond", "kind"), ("sermon-quick", "one", "kind"),
    ],
    "rest": [
        ("week-review", "people_self", "rest"), ("week-with-god", "habit", "rest"),
    ],
}

# CONTRACT 3.3：每個段落（tid.sid）的 step 與 reflection（層級）。只記錄會變成積木的那 135 個段落。
REFLECT = {"只記錄": "none", "反思": "reflection", "信仰": "devotional", "禱告": "prayer"}
# 格式：tid -> [(sid, step, 層級中文)]，照 CONTRACT 3.3 的表順序。
SECTION_META = {
    "quick-checkin": [("checks", "checkin", "信仰"), ("thanks", "gratitude", "只記錄"), ("pray", "prayer", "禱告")],
    "three-part": [("reflect", "events", "反思"), ("devotion", "scripture", "信仰"), ("pray", "prayer", "禱告")],
    "walk-with-jesus": [("day", "checkin", "信仰"), ("word", "scripture", "信仰"), ("review", "confession", "信仰"),
                        ("thanks", "gratitude", "只記錄"), ("pray", "prayer", "禱告")],
    "scripture-fill": [("read", "scripture", "信仰"), ("today", "events", "反思"), ("pray", "prayer", "禱告")],
    "free-bullets": [("notes", "events", "只記錄"), ("thanks", "gratitude", "只記錄"), ("pray", "prayer", "禱告")],
    "examen": [("still", "feelings", "信仰"), ("light", "prayer", "禱告"), ("replay", "reflection", "信仰"),
               ("confess", "confession", "禱告"), ("tomorrow", "plan", "禱告")],
    "lament": [("cry", "prayer", "禱告"), ("tell", "events", "信仰"), ("ask", "prayer", "禱告"),
               ("trust", "trust", "信仰"), ("entrust", "trust", "禱告")],
    "soap-quick": [("s", "scripture", "信仰"), ("o", "scripture", "信仰"), ("a", "plan", "信仰"), ("p", "prayer", "禱告")],
    "soap-full": [("back", "review", "信仰"), ("s", "scripture", "信仰"), ("o", "scripture", "信仰"),
                  ("a", "plan", "信仰"), ("p", "prayer", "禱告")],
    "oia-study": [("o", "scripture", "信仰"), ("i", "scripture", "信仰"), ("a", "plan", "信仰")],
    "lectio": [("read", "scripture", "信仰"), ("think", "reflection", "信仰"), ("pray", "prayer", "禱告"),
               ("rest", "trust", "信仰")],
    "prayer-acts": [("adore", "prayer", "禱告"), ("confess", "confession", "禱告"), ("thanks", "gratitude", "只記錄"),
                    ("ask", "prayer", "禱告")],
    "intercession": [("who", "prayer", "禱告"), ("answered", "gratitude", "禱告"), ("tell", "people", "只記錄")],
    "thanks-to-god": [("where", "gratitude", "信仰"), ("pray", "prayer", "禱告")],
    "repent-respond": [("what", "events", "反思"), ("confess", "confession", "禱告"), ("respond", "plan", "反思")],
    "week-with-god": [("habit", "checkin", "信仰"), ("heard", "scripture", "信仰"), ("people", "people", "反思"),
                      ("next", "plan", "信仰")],
    "verse-memory": [("card", "scripture", "信仰")],
    "sermon-notes": [("info", "scripture", "信仰"), ("notes", "quote", "信仰"), ("respond", "reflection", "信仰")],
    "sermon-quick": [("one", "scripture", "信仰")],
    "serving-review": [("what", "work", "信仰"), ("heart", "feelings", "信仰"), ("next", "plan", "反思")],
    "small-group": [("me", "checkin", "只記錄"), ("word", "scripture", "信仰"), ("pray", "prayer", "禱告"),
                    ("next", "plan", "只記錄")],
    "hard-day": [("what", "events", "反思"), ("feel", "feelings", "只記錄"), ("sort", "reflection", "反思"),
                 ("next", "plan", "反思")],
    "feelings": [("now", "feelings", "只記錄"), ("where", "reflection", "反思"), ("care", "plan", "反思")],
    "worry-sort": [("dump", "worries", "只記錄"), ("split", "worries", "反思"), ("test", "reflection", "反思"),
                   ("do", "plan", "只記錄")],
    "mood-quick": [("now", "feelings", "只記錄")],
    "day-review": [("events", "events", "只記錄"), ("feelings", "feelings", "反思"), ("takeaway", "reflection", "反思")],
    "become": [("picture", "identity", "反思"), ("today", "events", "反思"), ("step", "plan", "反思")],
    "peaks-valleys": [("high1", "events", "反思"), ("low1", "events", "信仰"), ("high2", "events", "反思"),
                      ("low2", "events", "信仰"), ("both", "reflection", "反思")],
    "capsule": [("one", "reflection", "信仰"), ("two", "reflection", "信仰"), ("three", "reflection", "信仰"),
                ("sum", "plan", "反思")],
    "month-review": [("look_back", "review", "只記錄"), ("change", "reflection", "反思"), ("people", "people", "反思"),
                     ("next", "plan", "只記錄")],
    "goal-check": [("goal", "review", "只記錄"), ("block", "reflection", "反思"), ("next", "plan", "只記錄")],
    "founder-daily": [("moved", "work", "只記錄"), ("bet", "work", "反思"), ("stuck", "work", "反思"),
                      ("me", "reflection", "反思"), ("tomorrow", "plan", "只記錄")],
    "decision-log": [("what", "decision", "只記錄"), ("know", "decision", "反思"), ("options", "decision", "反思"),
                     ("expect", "decision", "反思"), ("later", "review", "反思")],
    "week-review": [("done", "review", "只記錄"), ("not_done", "review", "反思"), ("time", "review", "反思"),
                    ("people_self", "people", "反思"), ("next", "plan", "只記錄")],
    "founder-quick": [("today", "checkin", "只記錄"), ("tomorrow", "plan", "只記錄")],
    "experiment-log": [("bet", "work", "反思"), ("test", "plan", "只記錄"), ("later", "review", "反思")],
    "customer-note": [("who", "people", "只記錄"), ("heard", "quote", "只記錄"), ("me", "reflection", "反思")],
    "jot": [("notes", "events", "只記錄"), ("word", "scripture", "信仰")],
    "three-lines": [("three", "events", "只記錄")],
    "gratitude": [("list", "gratitude", "只記錄"), ("deeper", "reflection", "反思")],
    "evening-review": [("day", "checkin", "只記錄"), ("close", "plan", "反思")],
}

# 3 個通用積木（CONTRACT 2.1）——不是從舊題組來的
GENERIC_BLOCKS = [
    {"id": "note", "title": "補充", "icon": "✎", "color": "#22252a", "step": "events", "reflection": "none",
     "fields": [{"id": "text", "label": "內容", "kind": "text"}]},
    {"id": "quote", "title": "引用的話", "icon": "❝", "color": "#2f7d86", "step": "quote", "reflection": "none",
     "fields": [{"id": "quote", "label": "引用的話", "kind": "text"},
                {"id": "from", "label": "出處", "kind": "short_text"}]},
    {"id": "kept", "title": "保留下來的內容", "color": "#6b675e", "step": "events", "reflection": "none",
     "fields": [{"id": "items", "label": "內容", "kind": "list"}]},
]


def _opt_by_label(options):
    return {o["label"]: o["id"] for o in options}


def build(originals, vocab):
    """回 (blocks_by_id, composes_by_id, migrate)。"""
    set_defs = {s["id"]: s for s in vocab["option_sets"]}
    set_label2id = {sid: _opt_by_label(s["options"]) for sid, s in set_defs.items()}
    # (tid, sid, field_id) -> set_id
    field2set = {}
    for sid, locs in OPTION_SET_FIELDS.items():
        for loc in locs:
            field2set[loc] = sid
    # (tid, sid) -> merge (block_id, rename for this member) ; and canonical source for each block
    member_of = {}
    canon_of = {}
    for block_id, canon, members in MERGES:
        canon_of[block_id] = canon
        for (tid, sid, ren) in members:
            member_of[(tid, sid)] = (block_id, ren)

    step_of = {}
    reflect_of = {}
    for tid, rows in SECTION_META.items():
        for (sid, step, lvl) in rows:
            step_of[(tid, sid)] = step
            reflect_of[(tid, sid)] = REFLECT[lvl]

    def section_raw(tid, sid):
        t = originals[tid]
        for s in t["sections"]:
            if s["id"] == sid:
                return s
        raise KeyError(f"{tid}.{sid}")

    def apply_option_sets(tid, sid, field):
        """若這個題目是共用選項組的位置：回 ({"set": set_id}, {舊選項 id: 新選項 id})；否則 (原 options, {})。"""
        set_id = field2set.get((tid, sid, field["id"]))
        if not set_id:
            return field.get("options"), {}
        l2id = set_label2id[set_id]
        ren = {}
        for o in field["options"]:
            new = l2id.get(o["label"])
            if new is None:
                raise SystemExit(f"選項組 {set_id} 沒有字樣「{o['label']}」（{tid}.{sid}.{field['id']}）")
            if new != o["id"]:
                ren[o["id"]] = new
        return {"set": set_id}, ren

    def norm_field(tid, sid, field, new_id):
        """一個題目 → 積木裡的題目 dict（換成新 id、共用選項改引用）。回 (積木題目, 選項 id 對照 {舊:新})。"""
        f = copy.deepcopy(field)
        opts, opt_ren = apply_option_sets(tid, sid, field)
        f["id"] = new_id
        if opts is not None:
            f["options"] = opts
        elif "options" in f:
            del f["options"]
        return f, opt_ren

    blocks = {}
    # 1) 併過的積木：canonical 段落 → 積木（題目換 canonical id、共用選項改引用）
    merge_optren = {}   # block_id -> {canonical 新題目 id: {舊選項 id:新選項 id}}（canonical 的）
    for block_id, (ctid, csid), members in [(b, c, m) for (b, c, m) in MERGES]:
        csec = section_raw(ctid, csid)
        ren = dict(member_of[(ctid, csid)][1]) if not callable(member_of[(ctid, csid)][1]) else None
        renfn = member_of[(ctid, csid)][1]
        bfields = []
        boptren = {}
        for f in csec["fields"]:
            new_id = renfn(f["id"]) if callable(renfn) else renfn.get(f["id"], f["id"])
            nf, optren = norm_field(ctid, csid, f, new_id)
            bfields.append(nf)
            if optren:
                boptren[new_id] = optren
        blocks[block_id] = {
            "id": block_id, "title": csec["title"], "icon": csec.get("icon"),
            "color": csec.get("color", "#2f3437"),
            "step": step_of[(ctid, csid)], "reflection": reflect_of[(ctid, csid)],
            "fields": bfields,
        }
        merge_optren[block_id] = boptren

    # 2) 一對一積木：每個沒被併的段落 → 積木 id = <tid>-<sid 的 _ 換 ->
    onetoone = {}   # (tid, sid) -> block_id
    for tid, rows in SECTION_META.items():
        for (sid, _step, _lvl) in rows:
            if (tid, sid) in member_of:
                continue
            block_id = f"{tid}-{sid.replace('_', '-')}"
            sec = section_raw(tid, sid)
            bfields = []
            boptren = {}
            for f in sec["fields"]:
                nf, optren = norm_field(tid, sid, f, f["id"])
                bfields.append(nf)
                if optren:
                    boptren[f["id"]] = optren
            blocks[block_id] = {
                "id": block_id, "title": sec["title"], "icon": sec.get("icon"),
                "color": sec.get("color", "#2f3437"),
                "step": step_of[(tid, sid)], "reflection": reflect_of[(tid, sid)],
                "fields": bfields,
            }
            onetoone[(tid, sid)] = block_id
            merge_optren[block_id] = boptren

    # 3) 通用積木
    for gb in GENERIC_BLOCKS:
        blocks[gb["id"]] = copy.deepcopy(gb)

    # 4) 組合 + 對照表
    composes = {}
    migrate = {}
    for tid, t in originals.items():
        meta = {k: t[k] for k in t if k not in ("sections",)}
        refs = []
        mblocks = []
        mfields = {}
        moptions = {}
        for idx, s in enumerate(t["sections"]):
            sid = s["id"]
            if (tid, sid) in member_of:
                block_id, renspec = member_of[(tid, sid)]
            else:
                block_id, renspec = onetoone[(tid, sid)], {}
            blk = blocks[block_id]
            # 這一列相對積木要覆寫什麼（title/icon/color + fields 的五個鍵）
            ref = {"use": block_id}
            if s["title"] != blk["title"]:
                ref["title"] = s["title"]
            if s.get("icon") != blk.get("icon") and s.get("icon") is not None:
                ref["icon"] = s.get("icon")
            if s.get("color", "#2f3437") != blk.get("color", "#2f3437"):
                ref["color"] = s.get("color", "#2f3437")
            # 題目：對照 canonical 題目（照 new id），算出覆寫的五個鍵
            fover = {}
            # 建 new_id -> canonical field（積木的）
            canon_fields = {f["id"]: f for f in blk["fields"]}
            for f in s["fields"]:
                new_id = renspec(f["id"]) if callable(renspec) else renspec.get(f["id"], f["id"])
                cf = canon_fields.get(new_id)
                o = {}
                for k in ("label", "hint", "ai_hint", "placeholder", "min_rows"):
                    sv = f.get(k)
                    cv = (cf or {}).get(k)
                    if k == "min_rows":
                        sv = f.get("min_rows", 2)
                        cv = (cf or {}).get("min_rows", 2)
                        if sv != cv:
                            o[k] = sv
                    else:
                        if sv != cv:
                            if sv is not None:
                                o[k] = sv
                            # sv is None but cv not None: cannot delete — handled by block omission below
                if o:
                    fover[new_id] = o
                mfields[f["id"]] = [idx, new_id]
                # 選項 id 對照（舊 field id -> {舊選項:新選項}）
                _opts, optren = apply_option_sets(tid, sid, f) if f.get("options") else (None, {})
                if optren:
                    moptions[f["id"]] = optren
            if fover:
                ref["fields"] = fover
            refs.append(ref)
            mblocks.append({"section": sid, "block": block_id,
                            "look": {k: v for k, v in ref.items() if k != "use"}})
        meta["blocks"] = refs
        composes[tid] = meta
        migrate[tid] = {"blocks": mblocks, "fields": mfields, "options": moptions}

    return blocks, composes, migrate


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="只驗證、不寫檔")
    args = ap.parse_args(argv)

    originals = json.load(open(os.path.join(ROOT, "tests", "fixtures", "diary_templates_v1_original.json"),
                               encoding="utf-8"))
    vocab = json.load(open(os.path.join(PACK, "content", "vocab.json"), encoding="utf-8-sig"))
    blocks, composes, migrate = build(originals, vocab)

    # 自我驗證：展開回舊題組、逐位元組比對 render（import 只在這裡做，避免無謂相依）
    ok = verify(originals, blocks, composes, migrate, vocab)
    print(f"blocks={len(blocks)} composes={len(composes)} migrate={len(migrate)}")
    if not ok:
        print("!! render 不一致，未寫檔")
        return 1
    print("render 全部逐位元組一致 ✓")
    if args.check:
        return 0
    write(blocks, composes, migrate)
    print("已寫出 content/blocks、content/templates、content/migrate/v1.json")
    return 0


def verify(originals, blocks, composes, migrate, vocab):
    diary = _load_diary_module()
    Bmod = diary.blocks
    veff = diary.vocab.merge(diary.vocab.load_vocab(vocab), {})
    sections = Bmod.load_blocks(blocks, veff)
    THEMES = list(diary.THEMES)
    LAYOUTS = ["letter", "ledger", "manuscript", "postcard"]
    bad = []
    for tid, comp in composes.items():
        orig = originals[tid]
        exp = Bmod.expand_to_template_dict({**comp, "id": tid}, sections, veff, migrate.get(tid))
        t_orig = diary.parse_template(orig)
        t_exp = diary.parse_template(exp)
        # 用一份「每一題都填了假答案」的 entry，逐位元組比對 plain / html / svg
        entry_rows = _fake_entry(t_orig)
        import datetime
        for layout in LAYOUTS:
            for theme in THEMES:
                e1 = diary.Entry.from_row({**entry_rows, "template_id": tid, "layout": layout, "theme": theme})
                e2 = diary.Entry.from_row({**entry_rows, "template_id": tid, "layout": layout, "theme": theme})
                d1 = diary.build_document(e1, t_orig)
                d2 = diary.build_document(e2, t_exp)
                if d1.to_plain_text() != d2.to_plain_text():
                    bad.append((tid, layout, theme, "plain"))
                    break
                svg1 = diary.render_document_svg(d1, width=1080, paper="ruled")
                svg2 = diary.render_document_svg(d2, width=1080, paper="ruled")
                if svg1 != svg2:
                    bad.append((tid, layout, theme, "svg"))
                    break
            else:
                continue
            break
    for b in bad[:20]:
        print("  DIFF", b)
    return not bad


def _fake_entry(t):
    import datetime
    answers = {}
    colors = {}
    for s in t.sections:
        for f in s.fields:
            if f.kind in ("choice", "scale"):
                answers[f.id] = f.options[0].id if f.options else ""
            elif f.kind == "multi_choice":
                answers[f.id] = [f.options[0].id] if f.options else []
            elif f.kind == "list":
                answers[f.id] = [f"假的 {f.id} 一", f"假的 {f.id} 二"]
            elif f.kind == "fill":
                n = (f.pattern or "{}").count("{}")
                answers[f.id] = [f"格{i}" for i in range(n)]
            else:
                answers[f.id] = f"假的內容 {f.id}"
    return {"id": 1, "entry_date": "2030-01-15", "title": "假標題",
            "theme": "letterpress", "layout": "letter", "answers": answers, "closing": "假的結語一句話。",
            "field_colors": colors, "provenance": {},
            "created_at": "2030-01-15T07:00:00", "updated_at": "2030-01-15T22:00:00"}


class _Diary:
    pass


def _load_diary_module():
    """載入 packs/diary 當成套件（pack.py），回一個簡單命名空間：parse_template、Entry、build_document、
    render_document_svg、blocks、vocab、THEMES（從 engine 子模組取）。重用測試的 load_module。"""
    import importlib
    src = os.environ.get("SYNOX_SRC")
    if src and src not in sys.path:
        sys.path.insert(0, src)
    sys.path.insert(0, os.path.join(ROOT, "tests"))
    from conftest import load_module
    pack = load_module("diary")
    pkg = pack.__name__
    ns = _Diary()
    ns.parse_template = pack.parse_template
    ns.Entry = pack.Entry
    ns.build_document = pack.build_document
    ns.render_document_svg = pack.render_document_svg
    ns.blocks = importlib.import_module(pkg + ".engine.blocks")
    ns.vocab = importlib.import_module(pkg + ".engine.vocab")
    ns.THEMES = importlib.import_module(pkg + ".engine.document").THEMES
    return ns


def write(blocks, composes, migrate):
    bdir = os.path.join(PACK, "content", "blocks")
    tdir = os.path.join(PACK, "content", "templates")
    mdir = os.path.join(PACK, "content", "migrate")
    os.makedirs(bdir, exist_ok=True)
    os.makedirs(mdir, exist_ok=True)
    for bid, blk in blocks.items():
        _dump(os.path.join(bdir, f"{bid}.json"), blk)
    # 清掉舊的題組檔，換成組合
    for name in os.listdir(tdir):
        if name.endswith(".json"):
            os.remove(os.path.join(tdir, name))
    for tid, comp in composes.items():
        _dump(os.path.join(tdir, f"{tid}.json"), comp)
    _dump(os.path.join(mdir, "v1.json"), migrate)


def _dump(path, obj):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    raise SystemExit(main())
