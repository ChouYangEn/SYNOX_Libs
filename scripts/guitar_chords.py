"""重新產生 packs/guitar/pack.py 裡的和弦按法資料（CHORD_ROWS），來源是調查資料集＋舊版收錄的按法。

    python3 scripts/guitar_chords.py           重新產生（只換 pack.py 裡 >>> 按法資料 … <<< 之間那段）
    python3 scripts/guitar_chords.py --check   只檢查有沒有跟上（沒跟上回 1）
    python3 scripts/guitar_chords.py --untested 列出圖片不給看的按法（【待實測】）；--dropped 列出不收的按法

來源：
- docs/research/20261125-guitar-chord-voicings.json（schema guitar-chords/1；780 個和弦、每條按法都逐弦驗算過）；
- EXTRA_QUALITIES：資料集沒收的 9sus4，用同一支產生器（pick_voicings）排、同一支驗算器驗；
- LEGACY：工具 0.3 版手抄的常用按法（開放、簡易、常用斜線和弦）。每一條都用調查的驗算器
  （docs/research/20261125-guitar-chord-build.py 的 check_voicing）重新驗算，最低音不是根音的歸到斜線和弦
  （例如四弦 Bm＝Bm/F#、一指 G＝G/D），手指排不過的重新排；資料集已經有的同一個按法不重複收
  （資料集那條原本是「搜尋排出來的」就改標 legacy：教科書也這樣按，不算【待實測】）。
手指：課本的排法（natural_fingers：四個音以內一音一指；更多音＝食指橫按）過得了同一支驗算器的 fingers_ok 就用它，
不然留資料集原本排的（資料集的排法偏好少橫按，大橫按和弦會排成很少人用的手指）。
橫按壓過一條不彈的弦（調查的 fingers_ok 放行，但手指壓下去那條弦會響）的按法不收（--dropped 列出來）。
排序：開放把位的在前；同一類裡教科書（curated-seed、legacy）的在前；其他照資料集原本的順序。

pack 不能讀檔、不能 import json（tests/test_gates.py），所以資料寫成 pack.py 裡的一串字：
一列一個和弦「根音|種類|低音|層|按法 按法 …」，一個按法 14 個字：6 個格數＋6 個手指＋種類＋來源。
格數：x＝不彈、0～9、a＝10、b＝11、c＝12…；手指：x＝不彈、0＝空弦、1～4。
種類：o 開放、b 橫按、e 簡易、s 斜線。來源：c 教科書開放按法、t 可移動手型、s 搜尋排出來的、l 舊版收錄。
層：b 基本、e 延伸、s 斜線、o 省略音。
"""

import argparse
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PACK = os.path.join(ROOT, "packs", "guitar", "pack.py")
DATA = os.path.join(ROOT, "docs", "research", "20261125-guitar-chord-voicings.json")
BUILD = os.path.join(ROOT, "docs", "research", "20261125-guitar-chord-build.py")
BEGIN = "# >>> 按法資料（scripts/guitar_chords.py 產生；不要手改）\n"
END = "# <<< 按法資料\n"

NAMES = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
LETTER = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
# 資料集的 (種類, 省略的半音) → pack 的種類名稱（＝和弦名稱的尾巴）
OMIT_QUALITY = {("major", 4): "(omit3)", ("7", 7): "7(omit5)", ("7", 4): "7(omit3)", ("m7", 7): "m7(omit5)",
                ("maj7", 7): "maj7(omit5)", ("maj7", 4): "maj7(omit3)", ("add9", 4): "add9(omit3)",
                ("6", 7): "6(omit5)", ("9", 7): "9(omit5)", ("m9", 7): "m9(omit5)", ("maj9", 7): "maj9(omit5)",
                ("13", 2): "13(omit9)", ("13", 7): "13(omit5)", ("11", 4): "11(omit3)"}
TIER = {"basic": "b", "extended": "e", "slash": "s", "omit": "o"}
KIND = {"open": "o", "barre": "b", "easy": "e", "slash": "s"}
SOURCE = {"curated-seed": "c", "shape-template": "t", "search": "s", "legacy": "l"}

# 0.3 版收錄的按法：(和弦, 格數（第6弦→第1弦）, 手指, 種類)。種類 auto＝照格數判斷。
LEGACY = (
    ("C", (None, 3, 2, 0, 1, 0), (None, 3, 2, 0, 1, 0), "auto"),
    ("C", (None, 3, 2, 0, 1, 3), (None, 3, 2, 0, 1, 4), "auto"),
    ("D", (None, None, 0, 2, 3, 2), (None, None, 0, 1, 3, 2), "auto"),
    ("E", (0, 2, 2, 1, 0, 0), (0, 2, 3, 1, 0, 0), "auto"),
    ("G", (3, 2, 0, 0, 0, 3), (2, 1, 0, 0, 0, 3), "auto"),
    ("G", (3, 2, 0, 0, 3, 3), (2, 1, 0, 0, 3, 4), "auto"),
    ("G", (None, None, 0, 0, 0, 3), (None, None, 0, 0, 0, 3), "easy"),          # 一指 G：低音 D＝G/D
    ("A", (None, 0, 2, 2, 2, 0), (None, 0, 1, 2, 3, 0), "auto"),
    ("F", (1, 3, 3, 2, 1, 1), (1, 3, 4, 2, 1, 1), "auto"),
    ("F", (None, None, 3, 2, 1, 1), (None, None, 3, 2, 1, 1), "easy"),
    ("B", (None, None, 4, 4, 4, 2), (None, None, 2, 3, 4, 1), "easy"),          # 低音 F#＝B/F#
    ("Bb", (None, None, 3, 3, 3, 1), (None, None, 2, 3, 4, 1), "easy"),         # 低音 F＝Bb/F
    ("Em", (0, 2, 2, 0, 0, 0), (0, 2, 3, 0, 0, 0), "auto"),
    ("Am", (None, 0, 2, 2, 1, 0), (None, 0, 2, 3, 1, 0), "auto"),
    ("Dm", (None, None, 0, 2, 3, 1), (None, None, 0, 2, 3, 1), "auto"),
    ("Bm", (None, 2, 4, 4, 3, 2), (None, 1, 3, 4, 2, 1), "auto"),
    ("Bm", (None, None, 4, 4, 3, 2), (None, None, 4, 3, 2, 1), "easy"),         # 低音 F#＝Bm/F#
    ("Bm", (None, None, 0, 4, 3, 2), (None, None, 0, 3, 2, 1), "easy"),         # 低音 D＝Bm/D
    ("F#m", (None, None, 4, 2, 2, 2), (None, None, 3, 1, 1, 1), "easy"),
    ("Fm", (None, None, 3, 1, 1, 1), (None, None, 3, 1, 1, 1), "easy"),
    ("Gm", (None, None, 5, 3, 3, 3), (None, None, 3, 1, 1, 1), "easy"),
    ("Cm", (None, None, 5, 5, 4, 3), (None, None, 4, 3, 2, 1), "easy"),         # 低音 G＝Cm/G
    ("A7", (None, 0, 2, 0, 2, 0), (None, 0, 1, 0, 2, 0), "auto"),
    ("B7", (None, 2, 1, 2, 0, 2), (None, 2, 1, 3, 0, 4), "auto"),
    ("C7", (None, 3, 2, 3, 1, 0), (None, 3, 2, 4, 1, 0), "auto"),
    ("D7", (None, None, 0, 2, 1, 2), (None, None, 0, 2, 1, 3), "auto"),
    ("E7", (0, 2, 0, 1, 0, 0), (0, 2, 0, 1, 0, 0), "auto"),
    ("E7", (0, 2, 2, 1, 3, 0), (0, 2, 3, 1, 4, 0), "auto"),
    ("G7", (3, 2, 0, 0, 0, 1), (3, 2, 0, 0, 0, 1), "auto"),
    ("Am7", (None, 0, 2, 0, 1, 0), (None, 0, 2, 0, 1, 0), "auto"),
    ("Em7", (0, 2, 0, 0, 0, 0), (0, 2, 0, 0, 0, 0), "auto"),
    ("Dm7", (None, None, 0, 2, 1, 1), (None, None, 0, 2, 1, 1), "auto"),
    ("Bm7", (None, 2, 0, 2, 0, 2), (None, 1, 0, 2, 0, 3), "auto"),
    ("Cmaj7", (None, 3, 2, 0, 0, 0), (None, 3, 2, 0, 0, 0), "auto"),
    ("Fmaj7", (None, None, 3, 2, 1, 0), (None, None, 3, 2, 1, 0), "auto"),
    ("Dmaj7", (None, None, 0, 2, 2, 2), (None, None, 0, 1, 1, 1), "auto"),
    ("Emaj7", (0, 2, 1, 1, 0, 0), (0, 2, 1, 1, 0, 0), "auto"),
    ("Gmaj7", (3, 2, 0, 0, 0, 2), (3, 1, 0, 0, 0, 2), "auto"),
    ("Amaj7", (None, 0, 2, 1, 2, 0), (None, 0, 2, 1, 3, 0), "auto"),
    ("Csus2", (None, 3, 0, 0, 3, 3), (None, 2, 0, 0, 3, 4), "auto"),
    ("Csus4", (None, 3, 3, 0, 1, 1), (None, 2, 3, 0, 1, 1), "auto"),
    ("Cadd9", (None, 3, 2, 0, 3, 0), (None, 3, 2, 0, 4, 0), "auto"),
    ("Dsus2", (None, None, 0, 2, 3, 0), (None, None, 0, 1, 2, 0), "auto"),
    ("Dsus4", (None, None, 0, 2, 3, 3), (None, None, 0, 1, 3, 3), "auto"),
    ("Dadd9", (None, 5, 4, 2, 3, 0), (None, 4, 3, 1, 2, 0), "auto"),
    ("Esus4", (0, 2, 2, 2, 0, 0), (0, 3, 3, 3, 0, 0), "auto"),
    ("Gsus4", (3, 3, 0, 0, 1, 3), (3, 3, 0, 0, 1, 4), "auto"),
    ("Gadd9", (3, 0, 0, 2, 0, 3), (2, 0, 0, 1, 0, 3), "auto"),
    ("Asus2", (None, 0, 2, 2, 0, 0), (None, 0, 1, 1, 0, 0), "auto"),
    ("Asus4", (None, 0, 2, 2, 3, 0), (None, 0, 1, 1, 3, 0), "auto"),
    ("Aadd9", (None, 0, 2, 4, 2, 0), (None, 0, 1, 4, 2, 0), "auto"),
    ("A6", (None, 0, 2, 2, 2, 2), (None, 0, 1, 1, 1, 1), "auto"),
    ("E9", (0, 2, 0, 1, 0, 2), (0, 2, 0, 1, 0, 3), "auto"),
    ("C9", (None, 3, 2, 3, 3, 3), (None, 2, 1, 3, 3, 3), "auto"),
    ("Em9", (0, 2, 0, 0, 0, 2), (0, 2, 0, 0, 0, 3), "auto"),
    ("A7sus4", (None, 0, 2, 0, 3, 0), (None, 0, 2, 0, 3, 0), "auto"),
    ("D7sus4", (None, None, 0, 2, 1, 3), (None, None, 0, 2, 1, 4), "auto"),
    ("E7sus4", (0, 2, 0, 2, 0, 0), (0, 2, 0, 3, 0, 0), "auto"),
    # 常用斜線和弦
    ("C/E", (0, 3, 2, 0, 1, 0), (0, 3, 2, 0, 1, 0), "slash"),
    ("C/G", (3, 3, 2, 0, 1, 0), (3, 4, 2, 0, 1, 0), "slash"),
    ("G/B", (None, 2, 0, 0, 0, 3), (None, 1, 0, 0, 0, 3), "slash"),
    ("D/F#", (2, None, 0, 2, 3, 2), (1, None, 0, 2, 4, 3), "slash"),
    ("F/A", (None, 0, 3, 2, 1, 1), (None, 0, 3, 2, 1, 1), "slash"),
    ("Am/G", (3, None, 2, 2, 1, 0), (4, None, 2, 3, 1, 0), "slash"),
    ("Em/B", (None, 2, 2, 0, 0, 0), (None, 1, 1, 0, 0, 0), "slash"),
    ("Em/G", (3, None, 2, 0, 0, 0), (3, None, 2, 0, 0, 0), "slash"),
    ("Dm7/G", (3, None, 0, 2, 1, 1), (3, None, 0, 2, 1, 1), "slash"),
    ("F/G", (3, None, 3, 2, 1, 1), (3, None, 4, 2, 1, 1), "slash"),
    ("Fmaj7/G", (3, None, 3, 2, 1, 0), (3, None, 4, 2, 1, 0), "slash"),
    ("Am/F#", (2, None, 2, 2, 1, 0), (2, None, 3, 4, 1, 0), "slash"),
    ("E/G#", (4, None, 2, 1, 0, 0), (4, None, 2, 1, 0, 0), "slash"),
    ("A/C#", (None, 4, 2, 2, 2, None), (None, 4, 1, 1, 1, None), "slash"),
    ("D/C", (None, 3, 0, 2, 3, 2), (None, 4, 0, 1, 3, 2), "slash"),
    ("G/F#", (2, None, 0, 0, 0, 3), (2, None, 0, 0, 0, 3), "slash"),
    ("G/F", (1, None, 0, 0, 0, 3), (1, None, 0, 0, 0, 3), "slash"),
    ("C/B", (None, 2, 2, 0, 1, 0), (None, 2, 3, 0, 1, 0), "slash"),
    ("Dm/C", (None, 3, 0, 2, 3, 1), (None, 4, 0, 2, 3, 1), "slash"),
    ("F/C", (None, 3, 3, 2, 1, 1), (None, 3, 4, 2, 1, 1), "slash"),
    ("D/A", (None, 0, 0, 2, 3, 2), (None, 0, 0, 1, 3, 2), "slash"),
    ("Em/D", (None, None, 0, 0, 0, 0), (None, None, 0, 0, 0, 0), "slash"),
    ("A/E", (0, 0, 2, 2, 2, 0), (0, 0, 1, 2, 3, 0), "slash"),
)
# 調查之後補的種類（9sus4＝1 4 5 b7 9；以前被當成 7sus4，少了九音）
EXTRA_QUALITIES = {"9sus4": dict(sfx="9sus4", iv=(0, 5, 7, 10, 2), must=(0, 5, 10, 2), tier="extended", alias=("9sus",))}
LEGACY_SUFFIX = {"": "major", "m": "minor", "7": "7", "m7": "m7", "maj7": "maj7", "sus2": "sus2", "sus4": "sus4",
                 "add9": "add9", "6": "6", "9": "9", "m9": "m9", "7sus4": "7sus4"}


def load_build():
    spec = importlib.util.spec_from_file_location("guitar_chord_build", BUILD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pc(name):
    p = LETTER[name[0]]
    for ch in name[1:]:
        p += 1 if ch == "#" else -1
    return p % 12


def split_name(name):
    body, _, bass = name.partition("/")
    n = 2 if len(body) > 1 and body[1] in "#b" else 1
    return pc(body[:n]), LEGACY_SUFFIX[body[n:]], (pc(bass) if bass else None)


def lowest_pc(build, frets):
    i = next(i for i, f in enumerate(frets) if f is not None)
    return (build.OPEN_PC[i] + frets[i]) % 12


def _spread(order, low, first):
    """照格數由低到高給手指（從 first 號開始）：一根手指管一格；排不下時容許相鄰手指差 2 格；還排不下回 None。"""
    for relax in (0, 1):
        out, prev = [], first - 1
        for f in order:
            k = max(prev + 1, f - low + 1 - relax)
            out.append(k)
            prev = k
        if out and out[-1] <= 4:
            return out
    return None


def natural_fingers(frets):
    """吉他課本的排法：四個音以內一音一指（手指跟著格數走）；更多音、或最低那格有三條弦＝食指橫按最低那格，
    其他同一格的音用同一根手指壓
    （A 型大三和弦 x13331＝食指橫按、無名指壓三條弦）。排不出來回 None；排出來的還要過 fingers_ok。"""
    notes = sorted((f, i) for i, f in enumerate(frets) if f)
    out = [None if f is None else 0 for f in frets]
    if not notes:
        return tuple(out)
    low = notes[0][0]
    if len(notes) <= 4 and sum(1 for f, _ in notes if f == low) < 3:      # 最低那格壓三條以上＝食指小橫按
        got = _spread([f for f, _ in notes], low, 1)
        if got is not None:
            for k, (_, i) in zip(got, notes):
                out[i] = k
            return tuple(out)
    lows = [i for f, i in notes if f == low]
    rest = [(f, i) for f, i in notes if f > low]
    if len(lows) < 2:
        return None
    groups = {}
    for f, i in rest:
        groups.setdefault(f, []).append(i)
    if len(rest) <= 3:
        units = [(f, [i]) for f, i in sorted(rest)]
    else:
        units = sorted(groups.items())
    got = _spread([f for f, _ in units], low, 2) if units else []
    if got is None:
        return None
    for i in lows:
        out[i] = 1
    for k, (_, strs) in zip(got, units):
        for i in strs:
            out[i] = k
    return tuple(out)


def barre_over_mute(frets, fingers):
    """一根手指壓好幾條弦（橫按），中間卻有一條不彈的弦：手指壓下去那條弦就會響，實際按不出來。"""
    for k in (1, 2, 3, 4):
        idx = [i for i in range(6) if fingers[i] == k and frets[i]]
        if len(idx) > 1 and any(frets[j] is None for j in range(min(idx), max(idx) + 1)):
            return True
    return False


def replacement(build, root_pc, quality, bass_off, omit, limit=2):
    """資料集的按法全部不收時：用調查的 enumerate_voicings 重找（同一個 check_voicing），手指照課本排、
    不准橫按壓過不彈的弦，照調查的 score 取前 limit 條。"""
    picked = []
    for fr in build.enumerate_voicings(root_pc, quality, bass_off, omit):
        pressed = [f for f in fr if f]
        if pressed and min(pressed) > 9:
            continue
        for fg in (natural_fingers(fr), build.assign_fingers(fr)):
            if fg is None or barre_over_mute(fr, fg) or build.check_voicing(fr, fg, root_pc, quality, bass_off, omit):
                continue
            picked.append((build.score(fr, fg, root_pc, quality, bass_off, omit), fr, fg))
            break
    picked.sort(key=lambda t: (t[0], str(t[1])))
    return [{"frets": fr, "fingers": fg, "source": "search",
             "kind": "slash" if bass_off is not None else build.classify(fr, fg)} for _, fr, fg in picked[:limit]]


def refinger(build, v):
    """課本的排法過得了驗算器就用它（手指編號畫在圖上，要是一般人真的這樣按的）；不然留原本的。"""
    nf = natural_fingers(v["frets"])
    if nf is not None and nf != v["fingers"] and not build.fingers_ok(v["frets"], nf)             and not barre_over_mute(v["frets"], nf):
        return dict(v, fingers=nf)
    return v


def openish(frets):
    """有空弦、而且都在第 5 格以內＝開放把位的按法。"""
    pressed = [f for f in frets if f]
    return 0 in frets and (not pressed or max(pressed) <= 5)


def code_fret(f):
    return "x" if f is None else "0123456789abcdefghij"[f]


def code(v):
    return ("".join(code_fret(f) for f in v["frets"]) + "".join("x" if k is None else str(k) for k in v["fingers"])
            + KIND[v["kind"]] + SOURCE[v["source"]])


def rows():
    """[(root pc, pack 種類, 低音 pc 或 None, 層, [按法…])]，照資料集的順序；舊版的按法併進去。"""
    build = load_build()
    with open(DATA, encoding="utf-8") as f:
        doc = json.load(f)
    assert doc["schema"] == "guitar-chords/1", doc["schema"]
    table, order, meta = {}, [], {}
    for c in doc["chords"]:
        r = pc(c["root"])
        q = c["quality"]
        if c["omit"]:
            q = OMIT_QUALITY[(c["quality"], c["omit"]["interval"])]
        bass = pc(c["bass"]) if c["bass"] else None
        key = (r, q, bass)
        assert key not in table, key
        vs = [{"frets": tuple(v["frets"]), "fingers": tuple(v["fingers"]), "kind": v["kind"], "source": v["source"]}
              for v in c["voicings"]]
        assert all(v["verified"] for v in c["voicings"]), c["id"]
        table[key] = (TIER[c["tier"]], vs)
        order.append(key)
        om = None
        if c["omit"]:
            om = next((o, m) for bq, o, m, _ in build.OMITS if bq == c["quality"] and o == c["omit"]["interval"])
        meta[key] = (c["quality"], c.get("bass_interval"), om)
    # 資料集沒收、但譜上常見的種類：用同一支產生器（pick_voicings：手型＋搜尋，逐條 check_voicing）補上
    for q, spec in EXTRA_QUALITIES.items():
        build.Q[q] = dict(spec)
        for root in build.ROOTS:
            key = (pc(root), q, None)
            vs = [{"frets": tuple(v["frets"]), "fingers": tuple(v["fingers"]), "kind": v["kind"], "source": v["source"]}
                  for v in build.pick_voicings(root, q)]
            assert vs and all(not build.check_voicing(v["frets"], v["fingers"], pc(root), q) for v in vs), key
            table[key] = ("e", vs)
            order.append(key)
            meta[key] = (q, None, None)
    for name, frets, fingers, kind in LEGACY:
        r, q, bass = split_name(name)
        low = lowest_pc(build, frets)
        if low != r:
            bass = low                                      # 最低音不是根音＝斜線和弦
        boff = None if bass is None else (bass - r) % 12
        if build.fingers_ok(frets, fingers):
            fingers = build.assign_fingers(frets)
        errs = build.check_voicing(frets, fingers, r, q, boff)
        assert not errs, (name, frets, errs)
        key = (r, q, bass)
        if key not in table:
            table[key] = ("s", [])
            order.append(key)
            meta[key] = (q, boff, None)
        _, vs = table[key]
        same = next((v for v in vs if v["frets"] == frets), None)
        if same is not None:                                # 資料集也排到同一個按法：教科書也這樣按，不算【待實測】
            if same["source"] == "search":
                same["source"] = "legacy"
            continue
        if bass is not None:
            kind = "slash"
        elif kind == "auto":
            kind = build.classify(frets, fingers)
        vs.append({"frets": frets, "fingers": tuple(fingers), "kind": kind, "source": "legacy"})
    out = []
    dropped = []
    for key in order:
        tier, vs = table[key]
        vs = [refinger(build, v) for v in vs]
        keep = [v for v in vs if not barre_over_mute(v["frets"], v["fingers"])]
        dropped += [(key, v["frets"]) for v in vs if v not in keep]
        if not keep:                                        # 全部都不收：照同一套規則在指板上重找
            keep = replacement(build, key[0], *meta[key])
        assert keep, key
        vs = keep
        vs = sorted(vs, key=lambda v: (0 if openish(v["frets"]) else 1,          # 開放按法在前
                                       0 if v["source"] in ("curated-seed", "legacy") else 1))   # 教科書的在前
        out.append(key + (tier, vs))
    return out, dropped


def render_block():
    lines = [BEGIN, "CHORD_ROWS = (\n"]
    for r, q, bass, tier, vs in rows()[0]:
        row = f"{NAMES[r]}|{q}|{'' if bass is None else NAMES[bass]}|{tier}|" + " ".join(code(v) for v in vs)
        lines.append(f"    {row!r},\n")
    lines += [")\n", END]
    return "".join(lines)


def render(text):
    a = text.index(BEGIN)
    b = text.index(END, a) + len(END)
    return text[:a] + render_block() + text[b:]


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="只檢查，不寫檔")
    ap.add_argument("--dropped", action="store_true", help="列出不收的按法（橫按壓過不彈的弦）")
    ap.add_argument("--untested", action="store_true",
                    help="列出圖片不給看的按法（搜尋排出來的第 3 條以後，【待實測】；HumanTestList 抽測用）")
    args = ap.parse_args()
    if args.untested:
        for r, q, bass, tier, vs in rows()[0]:
            n = 0
            for v in vs:
                n += v["source"] == "search"
                if v["source"] == "search" and n > 2:
                    print(NAMES[r] + "|" + q + ("/" + NAMES[bass] if bass is not None else ""),
                          " ".join("x" if f is None else str(f) for f in v["frets"]),
                          "fingers", " ".join("x" if k is None else str(k) for k in v["fingers"]))
        return 0
    if args.dropped:
        for (r, q, bass), frets in rows()[1]:
            print(NAMES[r], q, "" if bass is None else "/" + NAMES[bass],
                  " ".join("x" if f is None else str(f) for f in frets))
        return 0
    with open(PACK, encoding="utf-8") as f:
        now = f.read()
    new = render(now)
    if args.check:
        if new != now:
            print("packs/guitar/pack.py 的按法資料沒跟上：跑 python3 scripts/guitar_chords.py")
            return 1
        print("packs/guitar/pack.py 的按法資料是最新的")
        return 0
    if new != now:
        with open(PACK, "w", encoding="utf-8", newline="\n") as f:
            f.write(new)
        print("寫好 packs/guitar/pack.py 的按法資料")
    else:
        print("packs/guitar/pack.py 的按法資料本來就是最新的")
    return 0


if __name__ == "__main__":
    sys.exit(main())
