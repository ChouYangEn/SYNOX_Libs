#!/usr/bin/env python
"""Guitar chord voicing dataset: generator + independent verifier + audit of packs/guitar/pack.py data.

Research tool only (not part of any published pack).  Pure standard library; does NOT import or modify pack.py
(it reads the data tables out of pack.py with ast.literal_eval).

Usage (from repo root):
    py docs/research/20261125-guitar-chord-build.py build    # writes the voicings JSON + prints summary
    py docs/research/20261125-guitar-chord-build.py audit    # audits pack.py data, prints findings
    py docs/research/20261125-guitar-chord-build.py verify   # re-verifies the JSON from scratch
Everything is derived from one rule: pitch class of a string = open string pc (E A D G B E = 4 9 2 7 11 4) + fret.
"""
import ast
import itertools
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
OUT_JSON = os.path.join(HERE, "20261125-guitar-chord-voicings.json")
PACK = os.path.join(REPO, "packs", "guitar", "pack.py")

OPEN_PC = (4, 9, 2, 7, 11, 4)          # string 6 .. string 1
ROOTS = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
ROOT_PC = {r: i for i, r in enumerate(("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"))}
ROOT_ALIAS = {"C#": "Db", "Eb": "D#", "F#": "Gb", "Ab": "G#", "Bb": "A#"}
SHARP_NAMES = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLAT_NAMES = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
FLAT_ROOTS = {"F", "Bb", "Eb", "Ab", "C"}   # spell tones with flats (C has Bb/Eb in its extensions)


def pc_name(pc, root):
    return (FLAT_NAMES if root in FLAT_ROOTS else SHARP_NAMES)[pc % 12]


# ---------------------------------------------------------------------------------------------------------
# chord qualities.  iv = all chord tones (semitones from root); must = tones that have to be sounding;
# any_of = list of groups, at least one tone of each group must sound; the rest of iv is optional.
# tier: basic = the 21 qualities the pack already knows, extended = extra guitar-practical qualities.
# ---------------------------------------------------------------------------------------------------------
Q = {
    "major":   dict(sfx="",      iv=(0, 4, 7),            must=(0, 4),          tier="basic",    alias=("maj", "M")),
    "minor":   dict(sfx="m",     iv=(0, 3, 7),            must=(0, 3),          tier="basic",    alias=("min", "-")),
    "7":       dict(sfx="7",     iv=(0, 4, 7, 10),        must=(0, 4, 10),      tier="basic",    alias=("dom7",)),
    "m7":      dict(sfx="m7",    iv=(0, 3, 7, 10),        must=(0, 3, 10),      tier="basic",    alias=("min7", "-7")),
    "maj7":    dict(sfx="maj7",  iv=(0, 4, 7, 11),        must=(0, 4, 11),      tier="basic",    alias=("M7", "Maj7", "ma7", "Δ")),
    "6":       dict(sfx="6",     iv=(0, 4, 7, 9),         must=(0, 4, 9),       tier="basic",    alias=("maj6",)),
    "m6":      dict(sfx="m6",    iv=(0, 3, 7, 9),         must=(0, 3, 9),       tier="basic",    alias=("min6",)),
    "9":       dict(sfx="9",     iv=(0, 4, 7, 10, 2),     must=(0, 4, 10, 2),   tier="basic",    alias=()),
    "m9":      dict(sfx="m9",    iv=(0, 3, 7, 10, 2),     must=(0, 3, 10, 2),   tier="basic",    alias=("min9", "-9")),
    "maj9":    dict(sfx="maj9",  iv=(0, 4, 7, 11, 2),     must=(0, 4, 11, 2),   tier="basic",    alias=("M9",)),
    "add9":    dict(sfx="add9",  iv=(0, 4, 7, 2),         must=(0, 4, 2),       tier="basic",    alias=("add2",)),
    "madd9":   dict(sfx="madd9", iv=(0, 3, 7, 2),         must=(0, 3, 2),       tier="basic",    alias=("m(add9)", "madd2")),
    "sus2":    dict(sfx="sus2",  iv=(0, 2, 7),            must=(0, 2),          tier="basic",    alias=()),
    "sus4":    dict(sfx="sus4",  iv=(0, 5, 7),            must=(0, 5),          tier="basic",    alias=("sus",)),
    "7sus4":   dict(sfx="7sus4", iv=(0, 5, 7, 10),        must=(0, 5, 10),      tier="basic",    alias=("7sus",)),
    "dim":     dict(sfx="dim",   iv=(0, 3, 6),            must=(0, 3, 6),       tier="basic",    alias=("°",)),
    "dim7":    dict(sfx="dim7",  iv=(0, 3, 6, 9),         must=(0, 3, 6, 9),    tier="basic",    alias=("°7",)),
    "m7b5":    dict(sfx="m7b5",  iv=(0, 3, 6, 10),        must=(0, 3, 6, 10),   tier="basic",    alias=("ø", "min7b5", "m7-5")),
    "aug":     dict(sfx="aug",   iv=(0, 4, 8),            must=(0, 4, 8),       tier="basic",    alias=("+", "#5")),
    "mmaj7":   dict(sfx="mM7",   iv=(0, 3, 7, 11),        must=(0, 3, 11),      tier="basic",    alias=("m(maj7)", "mmaj7", "minMaj7")),
    "5":       dict(sfx="5",     iv=(0, 7),               must=(0, 7),          tier="basic",    alias=("power",)),
    # extended
    "11":      dict(sfx="11",    iv=(0, 4, 7, 10, 2, 5),  must=(0, 10, 5),      tier="extended", alias=(), any_of=((4, 2),)),
    "m11":     dict(sfx="m11",   iv=(0, 3, 7, 10, 2, 5),  must=(0, 3, 10, 5),   tier="extended", alias=()),
    "13":      dict(sfx="13",    iv=(0, 4, 7, 10, 2, 9),  must=(0, 4, 10, 9),   tier="extended", alias=()),
    "7b9":     dict(sfx="7b9",   iv=(0, 4, 7, 10, 1),     must=(0, 4, 10, 1),   tier="extended", alias=()),
    "7#9":     dict(sfx="7#9",   iv=(0, 4, 7, 10, 3),     must=(0, 4, 10, 3),   tier="extended", alias=()),
    "7b5":     dict(sfx="7b5",   iv=(0, 4, 6, 10),        must=(0, 4, 6, 10),   tier="extended", alias=("7-5", "7#11")),
    "7#5":     dict(sfx="7#5",   iv=(0, 4, 8, 10),        must=(0, 4, 8, 10),   tier="extended", alias=("7+", "aug7")),
    "69":      dict(sfx="6/9",   iv=(0, 4, 7, 9, 2),      must=(0, 4, 9, 2),    tier="extended", alias=("69", "6add9")),
    "maj7#11": dict(sfx="maj7#11", iv=(0, 4, 7, 11, 6),   must=(0, 4, 11, 6),   tier="extended", alias=("maj7+11", "M7#11")),
    "maj13":   dict(sfx="maj13", iv=(0, 4, 7, 11, 2, 9),  must=(0, 4, 11, 9),   tier="extended", alias=("M13",)),
}
BASIC = [k for k, v in Q.items() if v["tier"] == "basic"]
EXTENDED = [k for k, v in Q.items() if v["tier"] == "extended"]

# Slash (on-bass) chords: quality -> semitone offsets of the bass note above the root.
SLASH_BASS = {
    "major": (4, 7, 10, 11, 2),     # /3 /5 /b7 /7 /9
    "minor": (3, 7, 10, 11, 9),     # /b3 /5 /b7 /7 /6
    "7": (4, 7, 10),                # /3 /5 /b7 (b7 is already a chord tone: kept because it is the common bass line)
    "m7": (3, 7, 10, 5),            # /b3 /5 /b7 /4
    "maj7": (4, 7, 2),              # /3 /5 /9
}

# Omit chords: (base quality, omitted semitone, must-set after omission, written name template)
OMITS = (
    ("major", 4, (0, 7), "{r}(omit3)"),
    ("7", 7, (0, 4, 10), "{r}7(omit5)"),
    ("7", 4, (0, 7, 10), "{r}7(omit3)"),
    ("m7", 7, (0, 3, 10), "{r}m7(omit5)"),
    ("maj7", 7, (0, 4, 11), "{r}maj7(omit5)"),
    ("maj7", 4, (0, 7, 11), "{r}maj7(omit3)"),
    ("add9", 4, (0, 2, 7), "{r}add9(omit3)"),
    ("6", 7, (0, 4, 9), "{r}6(omit5)"),
    ("9", 7, (0, 4, 10, 2), "{r}9(omit5)"),
    ("m9", 7, (0, 3, 10, 2), "{r}m9(omit5)"),
    ("maj9", 7, (0, 4, 11, 2), "{r}maj9(omit5)"),
    ("13", 2, (0, 4, 10, 9), "{r}13(omit9)"),
    ("13", 7, (0, 4, 10, 9), "{r}13(omit5)"),
    ("11", 4, (0, 10, 5), "{r}11(omit3)"),
)


# ---------------------------------------------------------------------------------------------------------
# fingering model
# ---------------------------------------------------------------------------------------------------------
def pressed_notes(frets):
    return [(i, f) for i, f in enumerate(frets) if f]


def fret_pcs(frets):
    return [(OPEN_PC[i] + f) % 12 for i, f in enumerate(frets) if f is not None]


def span_of(frets):
    p = [f for f in frets if f]
    return (max(p) - min(p) + 1) if p else 0


def fingers_ok(frets, fingers):
    """Check a fingering is something a human hand can do.  Returns list of problem strings (empty = fine).
    Rules: 0 for open, None for muted, 1-4 for pressed; one finger = one fret; a finger on several strings is a
    barre: strings it covers (min..max) must all be fretted at >= that fret or muted (no open string under it);
    fingers are ordered with frets (higher finger -> same or higher fret); finger a<b: fret_b - fret_a <= (b-a)+1;
    whole hand span <= 4 frets; at most 4 fingers."""
    errs = []
    if len(frets) != 6 or len(fingers) != 6:
        return ["length"]
    at = {}
    for i, (f, k) in enumerate(zip(frets, fingers)):
        if f is None:
            if k is not None:
                errs.append(f"s{6-i}:muted-but-finger")
        elif f == 0:
            if k != 0:
                errs.append(f"s{6-i}:open-needs-0")
        else:
            if k not in (1, 2, 3, 4):
                errs.append(f"s{6-i}:pressed-needs-finger")
            else:
                at.setdefault(k, []).append(i)
    if errs:
        return errs
    spans = {}
    for k, strs in at.items():
        fs = {frets[i] for i in strs}
        if len(fs) > 1:
            errs.append(f"finger{k}-on-multiple-frets")
            continue
        fr = fs.pop()
        spans[k] = fr
        lo, hi = min(strs), max(strs)
        for j in range(lo, hi + 1):
            if frets[j] is not None and frets[j] < fr:
                errs.append(f"finger{k}-barre-blocked-by-lower-note-s{6-j}")
    ks = sorted(spans)
    for a, b in itertools.combinations(ks, 2):
        if spans[b] < spans[a]:
            errs.append(f"finger{a}/{b}-order")
        elif spans[b] - spans[a] > (b - a) + 1:
            errs.append(f"finger{a}/{b}-stretch")
    if span_of(frets) > 4:
        errs.append("span>4")
    return errs


def assign_fingers(frets):
    """Best valid fingering for frets, or None.  Prefers one finger per note, then barres; cost = barres, finger sum."""
    notes = sorted(pressed_notes(frets), key=lambda t: (t[1], t[0]))
    base = [None if f is None else 0 for f in frets]
    if not notes:
        return tuple(base)
    by_fret = {}
    for i, f in notes:
        by_fret.setdefault(f, []).append(i)
    # grouping options per fret: each note alone, or whole fret in one barre (strings contiguous-range rule checked later)
    opts = []
    for f in sorted(by_fret):
        strs = by_fret[f]
        o = [[(s,) for s in strs]]
        if len(strs) >= 2:
            o.append([tuple(strs)])
            if len(strs) >= 3:
                o.append([tuple(strs[:1]), tuple(strs[1:])])
                o.append([tuple(strs[:-1]), tuple(strs[-1:])])
        opts.append(o)
    best = None
    for combo in itertools.product(*opts):
        groups = [g for part in combo for g in part]
        if len(groups) > 4:
            continue
        groups.sort(key=lambda g: (frets[g[0]], g[0]))
        # fingers assigned in increasing order 1..4 along groups sorted by fret (choose any increasing subset)
        for pick in itertools.combinations((1, 2, 3, 4), len(groups)):
            fing = list(base)
            for g, k in zip(groups, pick):
                for i in g:
                    fing[i] = k
            if fingers_ok(frets, tuple(fing)):
                continue
            barres = sum(1 for g in groups if len(g) > 1)
            cost = barres * 3 + sum(pick) * 0.01 + (pick[0] - 1) * 0.5
            if best is None or cost < best[0]:
                best = (cost, tuple(fing))
    return best[1] if best else None


# ---------------------------------------------------------------------------------------------------------
# verifier (the single source of truth for "is this voicing really that chord")
# ---------------------------------------------------------------------------------------------------------
def spec_for(root_pc, quality, bass_off=None, omit=None):
    """Return dict(allowed, must, any_of, bass_pc, min_strings) for a chord request."""
    q = Q[quality]
    allowed = {(root_pc + x) % 12 for x in q["iv"]}
    must = {(root_pc + x) % 12 for x in q["must"]}
    any_of = [{(root_pc + x) % 12 for x in g} for g in q.get("any_of", ())]
    bass_pc = root_pc
    if omit is not None:
        off, mset = omit
        allowed.discard((root_pc + off) % 12)
        must = {(root_pc + x) % 12 for x in mset}
        any_of = []
    if bass_off is not None:
        bass_pc = (root_pc + bass_off) % 12
        allowed.add(bass_pc)
        must = must | {bass_pc}
    n_must = len(must)
    return dict(allowed=allowed, must=must, any_of=any_of, bass_pc=bass_pc, min_strings=max(3, n_must) if quality != "5" else 2)


def check_voicing(frets, fingers, root_pc, quality, bass_off=None, omit=None):
    """List of problems ([] = verified).  Checks: notes subset of chord, required tones, lowest note, fingering."""
    sp = spec_for(root_pc, quality, bass_off, omit)
    errs = []
    snd = [(i, f) for i, f in enumerate(frets) if f is not None]
    if len(snd) < sp["min_strings"]:
        errs.append("too-few-strings")
    if not snd:
        return errs + ["silent"]
    pcs = [(OPEN_PC[i] + f) % 12 for i, f in snd]
    bad = sorted({p for p in pcs if p not in sp["allowed"]})
    if bad:
        errs.append("foreign-notes:" + ",".join(map(str, bad)))
    miss = sorted(sp["must"] - set(pcs))
    if miss:
        errs.append("missing-tones:" + ",".join(map(str, miss)))
    for g in sp["any_of"]:
        if not (g & set(pcs)):
            errs.append("missing-any-of")
    if pcs[0] != sp["bass_pc"]:
        errs.append("lowest-note-wrong")
    # strings: no muted string in the middle more than one
    idx = [i for i, _ in snd]
    inner_mutes = (max(idx) - min(idx) + 1) - len(idx)
    if inner_mutes > 1:
        errs.append("too-many-inner-mutes")
    if fingers is not None:
        errs += fingers_ok(frets, fingers)
    return errs


# ---------------------------------------------------------------------------------------------------------
# search
# ---------------------------------------------------------------------------------------------------------
def enumerate_voicings(root_pc, quality, bass_off=None, omit=None):
    sp = spec_for(root_pc, quality, bass_off, omit)
    allowed, bass_pc = sp["allowed"], sp["bass_pc"]
    results = {}
    for lo in range(0, 10):
        lo_f, hi_f = max(1, lo), max(1, lo) + 3
        opens_ok = lo <= 3
        for s in range(0, 4):                      # bass string 6,5,4 (and 3 for tiny voicings)
            cands = [f for f in ([0] if opens_ok else []) + list(range(lo_f, hi_f + 1)) if (OPEN_PC[s] + f) % 12 == bass_pc]
            for bf in cands:
                opts = []
                for i in range(s + 1, 6):
                    o = [f for f in ([0] if opens_ok else []) + list(range(lo_f, hi_f + 1)) if (OPEN_PC[i] + f) % 12 in allowed]
                    opts.append(o + [None])
                for tail in itertools.product(*opts):
                    frets = tuple([None] * s + [bf] + list(tail))
                    if check_voicing(frets, None, root_pc, quality, bass_off, omit):
                        continue
                    results[frets] = True
    return list(results)


def score(frets, fingers, root_pc, quality, bass_off=None, omit=None):
    sp = spec_for(root_pc, quality, bass_off, omit)
    snd = [i for i, f in enumerate(frets) if f is not None]
    bs = min(snd)
    pcs = [(OPEN_PC[i] + f) % 12 for i, f in enumerate(frets) if f is not None]
    sc = 0.0
    sc += {0: 0.0, 1: 0.3, 2: 1.2, 3: 2.5}.get(bs, 3)
    potential = 6 - bs
    sc += (potential - len(snd)) * 1.2                      # muted strings above the bass string
    nfing = len({k for k in fingers if k})
    barres = sum(1 for k in set(fingers) if k and sum(1 for x in fingers if x == k) > 1)
    sc += nfing * 0.35 + barres * 1.4
    pressed = [f for f in frets if f]
    mn = min(pressed) if pressed else 0
    if mn > 3:
        sc += 0.3 * (mn - 3)
    if span_of(frets) >= 4:
        sc += 3.0
    sc -= frets.count(0) * 0.15
    pidx = [i for i, f in enumerate(frets) if f]
    if pidx:
        sc += 0.4 * sum(1 for i, f in enumerate(frets) if f == 0 and min(pidx) < i < max(pidx))
    fifth = (root_pc + 7) % 12
    if fifth in sp["allowed"] and fifth not in pcs:
        sc += 0.6
    if quality in ("major", "minor", "sus2", "sus4", "add9", "madd9", "dim", "aug") and len(snd) < 4 and bass_off is None:
        sc += 0.5
    return sc


def classify(frets, fingers):
    pressed = [f for f in frets if f]
    barre = any(sum(1 for x in fingers if x == k) > 1 and k for k in set(fingers) if k)
    if 0 in frets and (not pressed or max(pressed) <= 5):
        return "open"
    if barre:
        return "barre"
    return "open" if 0 in frets else "easy"


def base_fret_of(frets):
    pressed = [f for f in frets if f]
    if not pressed or max(pressed) <= 4:
        return 1
    return min(pressed)


def voicing_record(frets, fingers, kind, source, root, quality, bass_off=None, omit=None):
    rp = ROOT_PC[root]
    errs = check_voicing(frets, fingers, rp, quality, bass_off, omit)
    low_pc = (OPEN_PC[next(i for i, f in enumerate(frets) if f is not None)] + next(f for f in frets if f is not None)) % 12
    return {
        "frets": list(frets), "fingers": list(fingers), "base_fret": base_fret_of(frets), "kind": kind,
        "bass_note": pc_name(low_pc, root), "source": source, "verified": not errs,
    }


# Movable-shape templates: (family string index, relative frets from the root fret, string 6 -> 1).  Instances are
# re-verified and re-fingered from scratch; a template that cannot be fingered or is not the right chord is dropped.
def _t(s):
    return tuple(None if t == "x" else int(t) for t in s.split())


TEMPLATES = {
    "major": [(0, "0 2 2 1 0 0"), (1, "x 0 2 2 2 0"), (2, "x x 0 2 3 2")],
    "minor": [(0, "0 2 2 0 0 0"), (1, "x 0 2 2 1 0"), (2, "x x 0 2 3 1")],
    "7": [(0, "0 2 0 1 0 0"), (1, "x 0 2 0 2 0"), (2, "x x 0 2 1 2")],
    "m7": [(0, "0 2 0 0 0 0"), (1, "x 0 2 0 1 0"), (2, "x x 0 2 1 1")],
    "maj7": [(0, "0 2 1 1 0 0"), (1, "x 0 2 1 2 0"), (2, "x x 0 2 2 2")],
    "6": [(0, "0 2 2 1 2 0"), (1, "x 0 2 2 2 2"), (2, "x x 0 2 0 2")],
    "m6": [(0, "0 2 2 0 2 0"), (1, "x 0 2 2 1 2"), (2, "x x 0 2 0 1")],
    "9": [(0, "0 2 0 1 0 2"), (1, "x 0 -1 0 0 0"), (1, "x 0 2 4 2 3")],
    "m9": [(0, "0 2 0 0 0 2"), (1, "x 0 -2 0 0 0")],
    "maj9": [(0, "0 2 1 1 0 2"), (1, "x 0 -1 1 0 x")],
    "add9": [(1, "x 0 -1 -3 0 x")],
    "madd9": [(0, "0 2 2 0 0 2")],
    "sus2": [(1, "x 0 2 2 0 0"), (2, "x x 0 2 3 0")],
    "sus4": [(0, "0 2 2 2 0 0"), (1, "x 0 2 2 3 0"), (2, "x x 0 2 3 3")],
    "7sus4": [(0, "0 2 0 2 0 0"), (1, "x 0 2 0 3 0"), (2, "x x 0 2 1 3")],
    "dim": [(1, "x 0 1 2 1 x"), (2, "x x 0 1 3 1")],
    "dim7": [(1, "x 0 1 -1 1 x"), (2, "x x 0 1 -1 1")],
    "m7b5": [(1, "x 0 1 0 1 x"), (2, "x x 0 1 1 1")],
    "aug": [(0, "0 3 2 1 1 0"), (1, "x 0 3 2 2 1")],
    "mmaj7": [(0, "0 2 1 0 0 0"), (1, "x 0 2 1 1 0")],
    "5": [(0, "0 2 2 x x x"), (1, "x 0 2 2 x x"), (2, "x x 0 2 3 x")],
    "13": [(0, "0 2 0 1 2 0")],
    "7b9": [(0, "0 2 0 1 0 1")],
    "7#9": [(0, "0 2 2 1 3 3")],
    "7#5": [(0, "0 3 0 1 1 0")],
}


def template_instances(root_pc, quality):
    out = []
    for fam, rel in TEMPLATES.get(quality, ()):
        rel = _t(rel)
        base = (root_pc - OPEN_PC[fam]) % 12
        lo = min(x for x in rel if x is not None)
        hi = max(x for x in rel if x is not None)
        for r in (base, base + 12):
            if r + lo < 0 or r + hi > 15 or r + lo > 9:
                continue
            frets = tuple(None if x is None else x + r for x in rel)
            if check_voicing(frets, None, root_pc, quality):
                continue
            if assign_fingers(frets) is None:
                continue
            out.append((fam, frets))
            break
    return out


def _bs(fr):
    return next(i for i, f in enumerate(fr) if f is not None)


def _minf(fr):
    p = [f for f in fr if f]
    return min(p) if p else 0


OPEN_FRIENDLY = {"C", "D", "E", "G", "A"}   # roots whose real-world open shapes reach fret 4


def _isopen(fr, root=None):
    p = [f for f in fr if f]
    if 0 not in fr:
        return False
    if not p:
        return True
    return max(p) <= (4 if root in OPEN_FRIENDLY or root is None else 3)


def pick_voicings(root, quality, bass_off=None, omit=None, seeds=(), limit=3):
    rp = ROOT_PC[root]
    plain = bass_off is None and omit is None
    pool, seen = [], set()

    def add(fr, src, bonus=0.0):
        if fr in seen:
            return
        fg = assign_fingers(fr)
        if fg is None or check_voicing(fr, fg, rp, quality, bass_off, omit):
            return
        seen.add(fr)
        pool.append((score(fr, fg, rp, quality, bass_off, omit) + bonus, fr, fg, src))

    if plain:
        for fr in seeds:
            add(tuple(fr), "curated-seed")
        for fam, fr in template_instances(rp, quality):
            add(fr, "shape-template")
    chosen = []
    # --- pass 1: one per (bass string, open/closed) family, open first then lowest position
    if pool:
        ordered = sorted(pool, key=lambda t: (0 if _isopen(t[1]) else 1, _minf(t[1]), _bs(t[1])))
        fams = set()
        for t in ordered:
            key = (_bs(t[1]), _isopen(t[1]))
            if key in fams or (_minf(t[1]) > 9) or len(chosen) >= limit:
                continue
            if sum(f is not None for f in t[1]) < 4 and quality != "5" and len(ordered) > 3:
                continue
            fams.add(key)
            chosen.append(t)
        for t in ordered:
            if len(chosen) >= limit:
                break
            if t not in chosen and _minf(t[1]) <= 9 and sum(f is not None for f in t[1]) >= 4:
                chosen.append(t)
    # --- search fills whatever the shapes could not (extended / slash / omit / gaps)
    if len(chosen) < (limit if not plain else 2):
        cand = enumerate_voicings(rp, quality, bass_off, omit)
        cand = [fr for fr in cand if (0 not in fr or _isopen(fr, root)) and fr not in seen]
        pre = sorted(((score(fr, tuple(0 if f is not None else None for f in fr), rp, quality, bass_off, omit), fr) for fr in cand),
                     key=lambda t: (t[0], str(t[1])))
        spool = []
        for p, fr in pre[:150]:
            fg = assign_fingers(fr)
            if fg is not None:
                spool.append((score(fr, fg, rp, quality, bass_off, omit), fr, fg, "search"))
        spool.sort(key=lambda t: (t[0], str(t[1])))
        have = list(chosen)

        def far(fr):
            return all(not (_bs(fr) == _bs(c[1]) and abs(_minf(fr) - _minf(c[1])) < 3 and _isopen(fr) == _isopen(c[1])) for c in have)

        def take(pred):
            for t in spool:
                if t[1] in {c[1] for c in chosen}:
                    continue
                if pred(t[1]):
                    chosen.append(t)
                    have.append(t)
                    return True
            return False

        if not chosen or not any(_isopen(c[1]) for c in chosen):
            take(lambda fr: _isopen(fr) and far(fr) and sum(f is not None for f in fr) >= 4)
        take(lambda fr: not _isopen(fr) and _bs(fr) <= 1 and far(fr))
        if len(chosen) < limit:
            take(lambda fr: _bs(fr) <= 2 and far(fr) and sum(f is not None for f in fr) >= 4)
        if not chosen:
            take(lambda fr: True)
    chosen = sorted(chosen, key=lambda t: (0 if _isopen(t[1]) else 1, _minf(t[1])))[:limit]
    out = []
    for sc, fr, fg, src in chosen:
        kind = "slash" if bass_off is not None else classify(fr, fg)
        out.append(voicing_record(fr, fg, kind, src, root, quality, bass_off, omit))
    return out


# a few universally-taught open shapes (verified again by check_voicing before use). x = muted.
def S(txt):
    return tuple(None if t == "x" else int(t) for t in txt.split("-"))


SEEDS = {
    ("C", "major"): ["x-3-2-0-1-0"], ("D", "major"): ["x-x-0-2-3-2"], ("E", "major"): ["0-2-2-1-0-0"],
    ("G", "major"): ["3-2-0-0-0-3", "3-2-0-0-3-3"], ("A", "major"): ["x-0-2-2-2-0"], ("F", "major"): ["1-3-3-2-1-1", "x-x-3-2-1-1"],
    ("B", "major"): ["x-2-4-4-4-2"],
    ("A", "minor"): ["x-0-2-2-1-0"], ("D", "minor"): ["x-x-0-2-3-1"], ("E", "minor"): ["0-2-2-0-0-0"],
    ("B", "minor"): ["x-2-4-4-3-2"], ("F#", "minor"): ["2-4-4-2-2-2"], ("C", "minor"): ["x-3-5-5-4-3"],
    ("G", "minor"): ["3-5-5-3-3-3"], ("F", "minor"): ["1-3-3-1-1-1"],
    ("C", "7"): ["x-3-2-3-1-0"], ("D", "7"): ["x-x-0-2-1-2"], ("E", "7"): ["0-2-0-1-0-0", "0-2-2-1-3-0"],
    ("G", "7"): ["3-2-0-0-0-1"], ("A", "7"): ["x-0-2-0-2-0"], ("B", "7"): ["x-2-1-2-0-2"], ("F", "7"): ["1-3-1-2-1-1"],
    ("A", "m7"): ["x-0-2-0-1-0"], ("D", "m7"): ["x-x-0-2-1-1"], ("E", "m7"): ["0-2-0-0-0-0", "0-2-2-0-3-0"], ("B", "m7"): ["x-2-0-2-0-2"],
    ("C", "maj7"): ["x-3-2-0-0-0"], ("D", "maj7"): ["x-x-0-2-2-2"], ("E", "maj7"): ["0-2-1-1-0-0"], ("F", "maj7"): ["x-x-3-2-1-0"],
    ("G", "maj7"): ["3-2-0-0-0-2"], ("A", "maj7"): ["x-0-2-1-2-0"],
    ("E", "9"): ["0-2-0-1-0-2"], ("C", "9"): ["x-3-2-3-3-3"], ("E", "m9"): ["0-2-0-0-0-2"],
    ("A", "6"): ["x-0-2-2-2-2"], ("A", "sus2"): ["x-0-2-2-0-0"], ("A", "sus4"): ["x-0-2-2-3-0"], ("D", "sus2"): ["x-x-0-2-3-0"],
    ("D", "sus4"): ["x-x-0-2-3-3"], ("E", "sus4"): ["0-2-2-2-0-0"], ("C", "sus2"): ["x-3-0-0-3-3"], ("C", "sus4"): ["x-3-3-0-1-1"],
    ("G", "sus4"): ["3-3-0-0-1-3"], ("C", "add9"): ["x-3-2-0-3-0"], ("G", "add9"): ["3-0-0-2-0-3"], ("A", "add9"): ["x-0-2-4-2-0"],
    ("D", "add9"): ["x-5-4-2-3-0"],
    ("A", "7sus4"): ["x-0-2-0-3-0"], ("D", "7sus4"): ["x-x-0-2-1-3"], ("E", "7sus4"): ["0-2-0-2-0-0"],
}


# ---------------------------------------------------------------------------------------------------------
# dataset
# ---------------------------------------------------------------------------------------------------------
def display_name(root, quality, bass=None):
    n = root + Q[quality]["sfx"]
    return n + ("/" + bass if bass else "")


def pcs_set(root_pc, quality):
    return {(root_pc + x) % 12 for x in Q[quality]["iv"]}


def omit_equivalents(root, quality, off, mset):
    rp = ROOT_PC[root]
    target = {(rp + x) % 12 for x in mset}
    # the notes actually present when everything optional is dropped beyond omission: compare against full sets
    full = {(rp + x) % 12 for x in Q[quality]["iv"]} - {(rp + off) % 12}
    eq = []
    for r2 in ROOTS:
        for q2 in BASIC + EXTENDED:
            if (r2, q2) == (root, quality):
                continue
            if pcs_set(ROOT_PC[r2], q2) in (full, target) and len(full) >= 3:
                eq.append(display_name(r2, q2) + ("" if r2 == root else f" (bass {root} => {r2}{Q[q2]['sfx']}/{root})"))
    return eq


def build():
    chords = []
    for root in ROOTS:
        rp = ROOT_PC[root]
        for quality in BASIC + EXTENDED:
            seeds = [S(s) for s in SEEDS.get((root, quality), ())]
            v = pick_voicings(root, quality, seeds=seeds)
            al = [root + Q[quality]["sfx"]] if False else []
            names = {display_name(root, quality)}
            for a in Q[quality]["alias"]:
                names.add(root + a)
            if root in ROOT_ALIAS:
                for a in [""] + list(Q[quality]["alias"]):
                    names.add(ROOT_ALIAS[root] + (a if a else Q[quality]["sfx"]))
            names.discard(display_name(root, quality))
            chords.append({
                "id": f"{root}_{quality}", "root": root, "quality": quality, "name": display_name(root, quality),
                "tier": Q[quality]["tier"], "bass": None, "omit": None, "aliases": sorted(names),
                "tones": [pc_name((rp + x) % 12, root) for x in Q[quality]["iv"]], "voicings": v,
            })
        for quality, offs in SLASH_BASS.items():
            for off in offs:
                bass_pc = (rp + off) % 12
                bass = pc_name(bass_pc, root)
                v = pick_voicings(root, quality, bass_off=off)
                chords.append({
                    "id": f"{root}_{quality}_on_{bass}", "root": root, "quality": quality, "name": display_name(root, quality, bass),
                    "tier": "slash", "bass": bass, "omit": None, "aliases": [], "bass_interval": off,
                    "bass_is_chord_tone": off in Q[quality]["iv"],
                    "tones": [pc_name((rp + x) % 12, root) for x in Q[quality]["iv"]], "voicings": v,
                })
        for base_q, off, mset, tmpl in OMITS:
            v = pick_voicings(root, base_q, omit=(off, mset))
            omitted = pc_name((rp + off) % 12, root)
            chords.append({
                "id": f"{root}_{base_q}_omit_{off}", "root": root, "quality": base_q, "name": tmpl.format(r=root),
                "tier": "omit", "bass": None, "omit": {"interval": off, "note": omitted},
                "aliases": [], "equivalents": omit_equivalents(root, base_q, off, mset),
                "tones": [pc_name((rp + x) % 12, root) for x in Q[base_q]["iv"] if x != off], "voicings": v,
            })
    return chords


def verify_dataset(chords):
    bad, n = [], 0
    for c in chords:
        rp = ROOT_PC[c["root"]]
        boff = c.get("bass_interval")
        om = None
        if c["omit"]:
            om = next((o, m) for bq, o, m, t in OMITS if bq == c["quality"] and o == c["omit"]["interval"])
        for v in c["voicings"]:
            n += 1
            e = check_voicing(tuple(v["frets"]), tuple(v["fingers"]), rp, c["quality"], boff, om)
            if e or not v["verified"]:
                bad.append((c["id"], v["frets"], e))
    return n, bad


# ---------------------------------------------------------------------------------------------------------
# audit of the existing pack data
# ---------------------------------------------------------------------------------------------------------
def load_pack_tables():
    tree = ast.parse(open(PACK, encoding="utf-8").read())
    want = {"OPEN", "ALT", "EASY", "EASY_MORE", "E_SHAPE", "A_SHAPE", "SLASH", "QUAL"}
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) and node.targets[0].id in want:
            out[node.targets[0].id] = ast.literal_eval(node.value)
    return out


PACK_Q_MAP = {"minor": "minor", "mmaj7": "mmaj7"}


def pack_pc(letter):
    return ROOT_PC.get(letter) if letter in ROOT_PC else {"C#": 1, "D#": 3, "F#": 6, "G#": 8, "A#": 10}.get(letter)


HIGH = []


def audit():
    T = load_pack_tables()
    findings = []     # (source, label, frets, fingers, [errs])
    seen = 0

    def run(source, label, root_pc, quality, frets, fingers, bass_off=None, note=None):
        nonlocal seen
        seen += 1
        e = check_voicing(tuple(frets), tuple(fingers), root_pc, quality, bass_off)
        if e:
            findings.append((source, label, tuple(frets), tuple(fingers), e))

    for key, (frets, fingers) in T["OPEN"].items():
        r, q = key.split("_", 1)
        run("OPEN", key, pack_pc(r), q, frets, fingers)
    for key, lst in T["ALT"].items():
        r, q = key.split("_", 1)
        for label, frets, fingers, tip in lst:
            run("ALT", f"{key}:{label}", pack_pc(r), q, frets, fingers)
    for key, (frets, fingers, tip) in T["EASY"].items():
        r, q = key.split("_", 1)
        run("EASY", key, pack_pc(r), q, frets, fingers)
    for key, (frets, fingers, label, tip) in T["EASY_MORE"].items():
        r, q = key.split("_", 1)
        run("EASY_MORE", key + ":" + label, pack_pc(r), q, frets, fingers)
    # movable shapes: instantiate on every root at the lowest position(s) pack.py would use
    for sname, table, string in (("E_SHAPE", T["E_SHAPE"], 0), ("A_SHAPE", T["A_SHAPE"], 1)):
        for q, (rel, fin) in table.items():
            for rp in range(12):
                base = (rp - OPEN_PC[string]) % 12
                for r in (base, base + 12):
                    lo = min(x for x in rel if x is not None)
                    hi = max(x for x in rel if x is not None)
                    if r + lo < 0 or r + hi > 15:
                        continue
                    frets = tuple(None if x is None else x + r for x in rel)
                    fing = fin if (r != 0 and 0 not in frets) else (assign_fingers(frets) or tuple(None if f is None else 0 for f in frets))
                    run(sname, f"{ROOTS[rp]}_{q}@r{r}", rp, q, frets, fing)
                    if min(f for f in frets if f is not None) >= 10:
                        HIGH.append(f"{ROOTS[rp]}{T['QUAL'][q][0]} via {sname} lands at fret {min(f for f in frets if f is not None)}")
                    break
    for name, frets, fingers, tip in T["SLASH"]:
        m = re.match(r"^([A-G][#b]?)(.*)/([A-G][#b]?)$", name)
        rn, sfx, bn = m.groups()
        rp = {"C": 0, "C#": 1, "Db": 1, "D": 2, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9, "Bb": 10, "B": 11}
        sq = {"": "major", "m": "minor", "m7": "m7", "maj7": "maj7", "7": "7"}[sfx]
        off = (rp[bn] - rp[rn]) % 12
        run("SLASH", name, rp[rn], sq, frets, fingers, off)
    return seen, findings, T


def pack_coverage(T):
    """which of the 12 x 21 pack chords have hand data (OPEN/ALT/EASY/shape) vs rely on auto-search"""
    have = set()
    for key in list(T["OPEN"]) + list(T["ALT"]) + list(T["EASY"]) + list(T["EASY_MORE"]):
        have.add(key)
    sharp = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
    shape_q = set(T["E_SHAPE"]) | set(T["A_SHAPE"])
    missing = []
    for rp in range(12):
        for q in T["QUAL"]:
            if f"{sharp[rp]}_{q}" in have or q in shape_q:
                continue
            missing.append(f"{ROOTS[rp]}{T['QUAL'][q][0]}")
    return missing, sorted(set(T["QUAL"]) - shape_q)


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "build"
    if cmd == "build":
        chords = build()
        n, bad = verify_dataset(chords)
        doc = {"schema": "guitar-chords/1",
               "note": "frets/fingers are listed string 6 -> string 1; null = not played, 0 = open (fingers: 0 open, 1-4, null muted). "
                       "Every voicing is checked by check_voicing() in the build script (pitch = open string pc + fret).",
               "chords": chords}
        json.dump(doc, open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("chords:", len(chords), "voicings:", n, "verify-failures:", len(bad))
        by = {}
        for c in chords:
            by.setdefault(c["tier"], [0, 0, 0])
            by[c["tier"]][0] += 1
            by[c["tier"]][1] += 1 if c["voicings"] else 0
            by[c["tier"]][2] += len(c["voicings"])
        for t, (a, b, cnt) in by.items():
            print(f"  {t}: chords={a} with-voicing={b} voicings={cnt}")
        for b in bad[:20]:
            print("BAD", b)
        print("no voicing:", [c["id"] for c in chords if not c["voicings"]][:60])
    elif cmd == "verify":
        doc = json.load(open(OUT_JSON, encoding="utf-8"))
        n, bad = verify_dataset(doc["chords"])
        print("voicings:", n, "failures:", len(bad))
        for b in bad[:20]:
            print(b)
        sys.exit(1 if bad else 0)
    elif cmd == "audit":
        seen, findings, T = audit()
        print("checked entries:", seen, "problems:", len(findings))
        for f in findings:
            print(f"{f[0]:9s} {f[1]:34s} {f[2]} fingers={f[3]} -> {','.join(f[4])}")
        missing, noshape = pack_coverage(T)
        print("chords without any hand-written/shape data (rely on auto-search):", len(missing))
        print("qualities without a movable shape:", noshape)
        print("SLASH entries:", len(T["SLASH"]))
        print("shape instances that land at fret >= 10:", len(HIGH))
        for h in HIGH:
            print("  ", h)
        print("chords lacking data:", ", ".join(missing))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
