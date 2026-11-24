# -*- coding: utf-8 -*-
"""🎸 吉他和弦：樂理（解析、拼寫、猜調、移調保留欄位）、按法資料（逐弦驗算、跟調查資料集一致、每個和弦都畫得出圖）、
指令跑一輪、面板資料、伺服器版每人一份。"""

import itertools
import json
import os

import pytest

from conftest import load_module

SHEET = """前奏： G  D/F#  Em  C
G              D/F#
我想你 我想你
Em              C
都是你的影子 (x2)
[Chorus]
Am7    D7sus4  G
這是[G]一首[D]簡單的[Em]歌"""


@pytest.fixture(scope="module")
def g():
    return load_module("guitar")


def test_parse_chord(g):
    c = g.parse_chord("Bbmaj7/D")
    assert (c["root"], c["quality"], c["bass"], c["suffix"]) == (10, "maj7", 2, "maj7")
    assert g.parse_chord("C#m7b5")["quality"] == "m7b5" and g.parse_chord("F#ø")["quality"] == "m7b5"
    assert g.parse_chord("Gsus")["quality"] == "sus4" and g.parse_chord("Am(maj7)")["quality"] == "mmaj7"
    # 0.4 起 13、11、7b9… 是自己的種類（以前一律近似成 7）；收不到的延伸和弦才近似
    assert g.parse_chord("G7b13")["approx"] and g.parse_chord("G7b13")["quality"] == "7"
    for word in ("我", "Hello", "Go", "Be", "H7", "Cx"):
        assert g.parse_chord(word) is None, word


def test_every_voicing_plays_the_right_notes(g):
    """資料裡的、自動找的：每條弦的音都在和弦裡、該有的音都在、最低音對（一般和弦＝根音，斜線和弦＝低音）。"""
    for r in range(12):
        for q in g.QUAL_ORDER + g.EXTENDED_ORDER:
            vs = g.voicings(r, q)
            assert vs, (g.SHARP[r], q)
            for v in vs:
                assert g.analyze(r, q, v["frets"]), (g.SHARP[r], q, v)
                assert len(v["fingers"]) == 6
    for (r, q, bass), (_, vs) in g.all_chords():
        for v in vs:
            assert g.analyze(r, q, v["frets"], bass), (r, q, bass, v)
    for name in ("Ab/C", "F#m/E", "Bb/D", "G/A", "C/F#", "Cm7/A", "C9sus4/D"):
        c = g.parse_chord(name)
        v = g.voicings(c["root"], c["quality"], c["bass"])[0]
        assert g.analyze(c["root"], c["quality"], v["frets"], c["bass"]), name


def test_spelling_follows_the_key(g):
    c = g.parse_chord("D/F#")
    assert g.chord_name(c, 3, (10, False)) == "F/A"                   # G → Bb：降記號調
    assert g.chord_name(g.parse_chord("Em"), -1, (6, False)) == "D#m"  # G → F#：升記號調
    assert g.chord_name(g.parse_chord("Cmaj7"), 1) == "C#maj7"         # 尾巴照原譜


def test_detect_key(g):
    chords = g.chords_in(SHEET)
    assert g.detect_key(chords) == (7, False)
    assert g.detect_key([g.parse_chord(x) for x in "Am F C G Am".split()]) == (9, True)


def test_transpose_keeps_columns_and_inline(g):
    out = g.rewrite("G      Em  C\n我想你\n[G]你好[D/F#]", lambda ch: g.chord_name(ch, 2, (9, False)))
    lines = out.split("\n")
    assert lines[0] == "A      F#m D" and lines[1] == "我想你" and lines[2] == "[A]你好[E/G#]"
    assert g.chord_line("我想你 我想你") is None and g.chord_line("I love you") is None
    assert g.chord_line("| C  G | Am (x2)") is not None


def test_parse_shift(g):
    src = (7, False)
    assert g.parse_shift("+2", src) == (2, None) and g.parse_shift("降1", src) == (11, None)
    assert g.parse_shift("G→Bb", src) == (3, (10, False)) and g.parse_shift("到 A", src) == (2, (9, False))
    assert g.parse_shift("hello", src) is None
    assert g.split_spec("+2 C G Am F") == ("+2", "C G Am F")


def test_capo_prefers_open_shapes(g):
    chords = [c for _, c in g.key_chords((10, False))[:6]]           # Bb 調
    best = g.capo_options(chords, (10, False))[0]
    assert best[0] == 3 and g.key_name(best[1]) == "G"


def test_commands(make_bot, owner):
    bot = make_bot("guitar")
    bot.say(owner, "/chord Am7")
    reply = bot.last(owner)
    assert reply.startswith("🎸 Am7 · 開放") and "x 0 2 0 1 0" not in reply      # 只有圖：名稱＋短標籤，沒有按法文字
    bot.say(owner, "/chord_info Am7")
    assert "Am7：3 種按法" in bot.api.files[-1][3]                          # 圖（照片）的圖說
    bot.say(owner, "/chord_tp +2\n" + SHEET)
    reply = bot.last(owner)
    assert "G → A" in reply and "F#m" in reply and "E/G#" in reply
    bot.say(owner, "/chord_tp -1")                                       # 用上次的譜
    assert "G → F#" in bot.last(owner)
    bot.say(owner, "/chord_capo Bb")
    assert "Capo 3" in bot.last(owner)
    bot.say(owner, "/chord_arp Am F C G")
    assert "e(1)|" in bot.last(owner)
    bot.say(owner, "/chord_key Am")
    assert "Am G F E" in bot.api.files[-1][3]                             # 圖（照片）的圖說
    data = bot.route("guitar", "data")
    assert data["last"].startswith("前奏") and "C_major" in data["lib"] and data["patterns"]
    assert "C_13" in data["lib"] and "C_7(omit5)" in data["lib"] and any(s["name"] == "D/F#" for s in data["slash"])


def test_flattened_sheet_from_chat(g):
    # 聊天指令照空白切參數，換行到 pack 時已經變成空白：移法和譜在同一行、整份譜一行
    assert g.split_spec("到 Eb {\"a\": 1}") == ("到 Eb", "{\"a\": 1}")
    assert g.split_spec("G 到 A C G") == ("G 到 A", "C G")
    assert g.split_spec("+2 C G Am F") == ("+2", "C G Am F")
    assert g.split_spec("C G Am F") == (None, "C G Am F")
    flat = " ".join(SHEET.split())
    assert g.flattened(flat) and not g.flattened(SHEET) and not g.flattened("C G Am F")
    out = g.rewrite(flat, lambda ch: g.chord_name(ch, 2, (9, False)))
    assert "E/G#" in out and "這是[A]一首[E]簡單的[F#m]歌" in out and "我想你" in out
    assert [g.chord_name(c, 0, (7, False)) for c in g.chords_in(flat)][:4] == ["G", "D/F#", "Em", "C"]


def test_server_mode_keeps_sheets_apart(make_bot):
    bot = make_bot("guitar", per_user=True)
    bot.say(100, "/chord_tp +1\nC G Am F")
    assert "C G Am F" in bot.route("guitar", "data", user=100)["last"]
    assert bot.route("guitar", "data", user=555)["last"] == ""


# ── 小節譜 ──────────────────────────────────────────────────────────────────

def test_progression_bar_lines_and_plain(g):
    chart, unknown = g.parse_progression("| C | G D/F# | Am | F |")
    assert chart["sections"][0]["bars"] == [["C"], ["G", "D/F#"], ["Am"], ["F"]] and unknown == []
    chart, _ = g.parse_progression("C G Am F")                       # 沒有小節線＝一個和弦一小節
    assert chart["sections"][0]["bars"] == [["C"], ["G"], ["Am"], ["F"]]
    chart, _ = g.parse_progression("C / / / G / / / Am / G /")      # 照拍子排
    assert chart["sections"][0]["bars"] == [["C"], ["G"], ["Am", "G"]]


def test_progression_sections_specials_and_beats(g):
    text = "Key: G  Capo 2  3/4\n[主歌]\n| G . . | D/F# . G | % | N.C. |\n前奏： Em:2 C:1\n【副歌】×2\n| C | G |\n| Am | F | (x3)"
    chart, unknown = g.parse_progression(text)
    assert (chart["key"], chart["capo"], chart["time"]) == ("G", 2, "3/4") and unknown == []
    secs = chart["sections"]
    assert secs[0]["name"] == "主歌" and secs[0]["bars"] == [["G"], ["D/F#:2", "G:1"], ["%"], ["N.C."]]
    assert secs[1]["name"] == "前奏" and secs[1]["bars"] == [["Em:2", "C:1"]]      # 沒有小節線但寫了拍數：照拍子排
    assert secs[2]["name"] == "副歌" and secs[2]["repeat"] == 2 and secs[2]["bars"] == [["C"], ["G"]]
    assert secs[3]["repeat"] == 3 and secs[3]["bars"] == [["Am"], ["F"]]       # 只有這一行重複：拆成自己一段
    _, unknown = g.parse_progression("| C | 我 | G |")
    assert unknown == ["我"]


def test_progression_from_a_lyric_sheet(g):
    chart, _ = g.parse_progression(SHEET)
    intro, again, chorus = chart["sections"]
    assert intro["name"] == "前奏" and [b[0] for b in intro["bars"]] == ["G", "D/F#", "Em", "C", "G", "D/F#"]
    assert intro["lyrics"][4] == "我想你 我想你"                      # 和弦下面那行歌詞分到小節
    assert again["bars"] == [["Em"], ["C"]] and again["repeat"] == 2 and again["lyrics"][0] == "都是你的影子"   # 歌詞行尾的 (x2)
    assert chorus["name"] == "Chorus" and [b[0] for b in chorus["bars"]][-3:] == ["G", "D", "Em"]
    assert chorus["lyrics"][-1] == "歌"


def test_chart_json_normalize_and_transpose(g):
    text = """```json
{"title": "練習", "key": "C", "time": "4/4", "bars_per_line": 5,
 "sections": [{"name": "A", "repeat": 2, "bars": [["C"], ["G", "D/F#"], "Am . . G", ["%"], ["Xyz"]]},],
 "image": {"marks": [{"x": 0.1, "y": 0.2, "chord": "Am"}, {"x": 3, "y": 0.2, "chord": "C"}]}}
```"""
    chart, problems = g.chart_input(text)
    assert chart["sections"][0]["bars"] == [["C"], ["G", "D/F#"], ["Am:3", "G:1"], ["%"], ["?"]]
    assert chart["bars_per_line"] == 5 and chart["image"]["marks"] == [{"x": 0.1, "y": 0.2, "chord": "Am"}]
    assert any("Xyz" in p for p in problems)
    up = g.transpose_chart(chart, 3, (3, False))                     # C → Eb：降記號調
    assert up["key"] == "Eb" and up["sections"][0]["bars"][1] == ["Bb", "F/A"] and up["sections"][0]["bars"][2] == ["Cm:3", "Bb:1"]
    assert up["image"]["marks"][0]["chord"] == "Cm" and chart["sections"][0]["bars"][0] == ["C"]   # 原本的不動
    assert g.read_json('{"a": [1, 2.5, true, null, "\\u00e9"],}') == {"a": [1, 2.5, True, None, "é"]}
    assert g.read_json('{"a": 1') is None and g.chart_input("{oops")[0] is None


def test_chart_text_grid(g):
    chart, _ = g.chart_input("[主歌]\n| C | G D/F# | Am . . G | % | F |")
    text = g.chart_text(chart)
    assert text.split("\n") == ["【主歌】", "| C        | G  D/F#  | Am . . G | %        |", "| F        |"]


def test_chart_command_and_data(make_bot, owner):
    bot = make_bot("guitar")
    bot.say(owner, "/chord_chart [主歌]\n| C | G D/F# | Am | F |")
    reply = bot.last(owner)
    assert "【主歌】" in reply and "| C " in reply and "G  D/F#" in reply and "小節譜" in reply
    bot.say(owner, "/chord_chart +2")                                  # 用上次的譜
    reply = bot.last(owner)
    assert "C → D" in reply and "A  E/G#" in reply
    chart = bot.route("guitar", "data")["chart"]
    assert chart["key"] == "D" and chart["sections"][0]["bars"][1] == ["A", "E/G#"]
    bot.say(owner, "/chord_chart 到 Eb\n{\"sections\": [{\"bars\": [[\"C\"], [\"G\"]]}]}")
    assert "| Eb" in bot.last(owner)
    bot.say(owner, "/chord_chart hello")
    assert "用法" in bot.last(owner)


def test_server_mode_keeps_charts_apart(make_bot):
    bot = make_bot("guitar", per_user=True)
    bot.say(100, "/chord_chart C G Am F")
    assert bot.route("guitar", "data", user=100)["chart"]["sections"][0]["bars"][0] == ["C"]
    assert bot.route("guitar", "data", user=555)["chart"] is None


# ── 按法資料（docs/research/20261125-guitar-chord-*：調查資料集＋驗算器） ──────────────────────

RESEARCH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs", "research",
                        "20261125-guitar-chord-voicings.json")
OPEN_PC = (4, 9, 2, 7, 11, 4)


def fingers_problems(frets, fingers):
    """手指排不排得出來（跟調查的 fingers_ok 同一套規則，這裡另外寫一份，不靠 pack 的程式）。"""
    errs = []
    at = {}
    for i, (f, k) in enumerate(zip(frets, fingers)):
        if f is None:
            errs += [] if k is None else [f"s{6 - i}:muted-but-finger"]
        elif f == 0:
            errs += [] if k == 0 else [f"s{6 - i}:open-needs-0"]
        elif k not in (1, 2, 3, 4):
            errs.append(f"s{6 - i}:pressed-needs-finger")
        else:
            at.setdefault(k, []).append(i)
    if errs:
        return errs
    fret_of = {}
    for k, strs in at.items():
        fs = {frets[i] for i in strs}
        if len(fs) > 1:
            errs.append(f"finger{k}-on-two-frets")
            continue
        fret_of[k] = fs.pop()
        for j in range(min(strs), max(strs) + 1):
            if frets[j] is not None and frets[j] < fret_of[k]:
                errs.append(f"finger{k}-barre-over-lower-note")
    for a, b in itertools.combinations(sorted(fret_of), 2):
        if fret_of[b] < fret_of[a] or fret_of[b] - fret_of[a] > (b - a) + 1:
            errs.append(f"finger{a}/{b}")
    pressed = [f for f in frets if f]
    if pressed and max(pressed) - min(pressed) + 1 > 4:
        errs.append("span>4")
    return errs


def check(g, r, q, bass, frets, fingers):
    """一條按法的問題（[]＝對）：音都在和弦裡、必要音都在、最低音對、弦數夠、中間最多悶一條、手指排得出來。"""
    ivs = g.QUAL[q][2]
    allowed = {(r + iv) % 12 for iv in ivs}
    must = {(r + iv) % 12 for iv in g.MUST.get(q, [iv for iv in ivs if iv != 7 or len(ivs) <= 2])}
    low = r if bass is None else bass
    if bass is not None:
        allowed.add(bass)
        must.add(bass)
    snd = [(i, f) for i, f in enumerate(frets) if f is not None]
    pcs = [(OPEN_PC[i] + f) % 12 for i, f in snd]
    errs = []
    if len(snd) < (2 if q == "5" else max(3, len(must))):
        errs.append("too-few-strings")
    if set(pcs) - allowed:
        errs.append("foreign-notes")
    if must - set(pcs):
        errs.append("missing-tones")
    for group in g.ANY_OF.get(q, ()):
        if not {(r + iv) % 12 for iv in group} & set(pcs):
            errs.append("missing-any-of")
    if not pcs or pcs[0] != low:
        errs.append("lowest-note")
    idx = [i for i, _ in snd]
    if idx and (max(idx) - min(idx) + 1) - len(idx) > 1:
        errs.append("inner-mutes")
    return errs + fingers_problems(frets, fingers)


def test_dataset_every_voicing_is_verified_string_by_string(g):
    """資料裡的每一條按法（連【待實測】的）逐弦重算一次。"""
    n = 0
    for (r, q, bass), (_, vs) in g.all_chords():
        assert vs, (r, q, bass)
        for v in vs:
            n += 1
            assert check(g, r, q, bass, v["frets"], v["fingers"]) == [], (g.SHARP[r], q, bass, v)
            assert v["kind"] in ("open", "barre", "easy", "slash") and v["source"] in g.SOURCE_CODE.values()
    assert n >= 1990          # 調查 2019 條－橫按壓過不彈的弦（不收）＋舊版收錄＋9sus4


def barre_over_mute(frets, fingers):
    for k in (1, 2, 3, 4):
        idx = [i for i in range(6) if fingers[i] == k and frets[i]]
        if len(idx) > 1 and any(frets[j] is None for j in range(min(idx), max(idx) + 1)):
            return True
    return False


def test_dataset_matches_the_research_file(g):
    """調查資料集的 780 個和弦都在、每條按法都在（同一組格數）——只有「橫按壓過不彈的弦」的不收（手指壓下去那條弦會響）；
    層的數量對得上；資料裡沒有任何一條是橫按壓過不彈的弦。"""
    with open(RESEARCH, encoding="utf-8") as f:
        doc = json.load(f)
    assert doc["schema"] == "guitar-chords/1" and len(doc["chords"]) == 780
    omit_q = {("major", 4): "(omit3)", ("add9", 4): "add9(omit3)"}
    for c in doc["chords"]:
        r = g.note_pc(c["root"])
        q = c["quality"]
        if c["omit"]:
            q = omit_q.get((q, c["omit"]["interval"])) or next(
                o for o in g.OMIT_ORDER if o.startswith(q + "(omit") and g.QUAL[o][2] == tuple(
                    iv for iv in g.QUAL[q][2] if iv != c["omit"]["interval"]))
        row = g.chord_row(r, q, g.note_pc(c["bass"]) if c["bass"] else None)
        assert row, c["id"]
        have = {v["frets"] for v in row[1]}
        for v in c["voicings"]:
            assert tuple(v["frets"]) in have or barre_over_mute(v["frets"], v["fingers"]), (c["id"], v["frets"])
        assert not any(barre_over_mute(v["frets"], v["fingers"]) for v in row[1]), c["id"]
    tiers = {}
    for (_, q, _), (tier, _) in g.all_chords():
        tiers[tier] = tiers.get(tier, 0) + 1
    assert tiers["basic"] == 12 * 21 and tiers["extended"] == 12 * 11 and tiers["omit"] == 12 * 14
    assert tiers["slash"] >= 240


def drawn(g, shapes):
    """從圖元倒推每條弦按第幾格（None＝×、0＝○）。"""
    base = next((int(s[3][:-2]) for s in shapes if s[0] == "text" and str(s[3]).endswith("fr")), 0)
    sx = [g.GRID_X + i * g.STRING_GAP for i in range(6)]
    mark_y = g.GRID_Y - 13
    out = [None] * 6
    for i, x in enumerate(sx):
        if any(s[0] == "circle" and abs(s[1] - x) < .01 and abs(s[2] - mark_y) < .01 for s in shapes):
            out[i] = 0
        ys = [s[2] for s in shapes if s[0] == "circle" and abs(s[1] - x) < .01 and s[2] > g.GRID_Y]
        ys += [s[2] for s in shapes if s[0] == "seg" and s[5] == 14 and s[1] - .01 <= x <= s[3] + .01]
        if ys:
            r = round((max(ys) - g.GRID_Y) / g.FRET_GAP + 0.5)
            out[i] = r if base == 0 else r + base - 1
    return tuple(out)


def test_every_chord_has_a_picture_that_matches_the_data(g):
    """每個和弦（780＋）都畫得出圖：圖上的點／×／○ 倒推回來＝資料的格數；名稱寫在圖上；不寫按法文字。"""
    for (r, q, bass), (_, vs) in g.all_chords():
        shown = g.voicings(r, q, bass)
        assert shown, (r, q, bass)
        ch = {"root": r, "quality": q, "bass": bass, "suffix": g.QUAL[q][0], "approx": False}
        name = g.std_name(r, q, bass)
        for v in shown:
            shapes = g.diagram_shapes(name, v["frets"], v["fingers"], r)
            texts = [s[3] for s in shapes if s[0] == "text"]
            assert texts[0] == name and g.frets_text(v["frets"]) not in texts
            assert drawn(g, shapes) == tuple(v["frets"]), (name, v)
            assert g.diagram_cell(ch, v)["name"] == name


def test_general_chords_have_the_root_in_the_bass_and_old_easy_shapes_became_slash_chords(g):
    """一般和弦的最低音一定是根音；以前「簡易」裡最低音不是根音的，改收在斜線和弦。"""
    for (r, q, bass), (_, vs) in g.all_chords():
        if bass is None:
            assert all(g.tones_of(v["frets"])[0] == r for v in vs), (r, q)
    moved = {"Bm/F#": (None, None, 4, 4, 3, 2), "B/F#": (None, None, 4, 4, 4, 2), "Bb/F": (None, None, 3, 3, 3, 1),
             "Cm/G": (None, None, 5, 5, 4, 3), "Bm/D": (None, None, 0, 4, 3, 2), "G/D": (None, None, 0, 0, 0, 3)}
    for name, frets in moved.items():
        c = g.parse_chord(name)
        assert frets in [v["frets"] for v in g.voicings(c["root"], c["quality"], c["bass"])], name
        assert frets not in [v["frets"] for v in g.voicings(c["root"], c["quality"], everything=True)], name


def test_ui_shows_at_most_two_search_voicings(g):
    """搜尋排出來的按法：圖片只給前 2 條；其他的資料裡有（everything）、面板拿得到但標 shown=false。"""
    hidden = 0
    for (r, q, bass), (_, vs) in g.all_chords():
        shown = g.voicings(r, q, bass)
        assert sum(1 for v in shown if v["source"] == "search") <= g.SHOWN_SEARCH
        assert len(g.voicings(r, q, bass, everything=True)) == len(vs)
        hidden += len(vs) - len(shown)
    assert hidden > 0
    lib = g.library()
    assert any(not v["shown"] for vs in lib["lib"].values() for v in vs)
    assert all("tip" not in v for vs in lib["lib"].values() for v in vs)


@pytest.mark.parametrize("text,quality,bass", [
    ("C7(omit5)", "7(omit5)", None), ("C7omit5", "7(omit5)", None), ("C7no5", "7(omit5)", None),
    ("Cm7(omit5)", "m7(omit5)", None), ("Cmaj7(omit3)", "maj7(omit3)", None), ("C13(omit9)", "13(omit9)", None),
    ("C11(omit3)", "11(omit3)", None), ("C6(omit5)", "6(omit5)", None),
    ("C(omit3)", "5", None), ("Cno3", "5", None), ("Cadd9(omit3)", "sus2", None),            # 別名：同一組音
    ("C11", "11", None), ("Cm11", "m11", None), ("C13", "13", None), ("C7b9", "7b9", None), ("C7#9", "7#9", None),
    ("C7b5", "7b5", None), ("C7#11", "7b5", None), ("C7#5", "7#5", None), ("Caug7", "7#5", None),
    ("C6/9", "69", None), ("C69", "69", None), ("Cmaj7#11", "maj7#11", None), ("Cmaj13", "maj13", None),
    ("C9sus4", "9sus4", None), ("C9sus", "9sus4", None),
    ("C2", "sus2", None), ("C4", "sus4", None),                                               # 2＝sus2、4＝sus4（README 寫明）
    ("C6/9/E", "69", 4), ("Bb/F", "major", 5), ("Cm7/F", "m7", 5), ("Fmaj7/G", "maj7", 7),
])
def test_extended_omit_and_slash_names(g, text, quality, bass):
    c = g.parse_chord_loose(text)
    assert c and c["quality"] == quality and c["bass"] == bass and not c["approx"], text
    assert g.voicings(c["root"], c["quality"], c["bass"]), text


def test_9sus4_is_not_7sus4_any_more(g):
    c = g.parse_chord("G9sus4")
    for v in g.voicings(c["root"], c["quality"]):
        assert 9 in g.tones_of(v["frets"])                                # 九音（A）一定要響
    assert "9sus4" not in g.ALL_QUALITIES and "7(omit5)" not in g.ALL_QUALITIES   # 省略音不進 /chord_all


def test_library_lists_tiers_and_common_slash_chords(g):
    lib = g.library()
    tiers = {q["id"]: q["tier"] for q in lib["qualities"]}
    assert tiers["major"] == "basic" and tiers["13"] == "extended" and tiers["7(omit5)"] == "omit"
    common = {s["name"] for s in lib["slash"] if s["common"]}
    assert {"C/E", "C/G", "C/Bb", "Am/C", "Am/G"} <= common and "C/D" not in common and "C/B" not in common
    assert all(lib["suffix_map"][k] == v for k, v in (("6/9", "69"), ("7(omit5)", "7(omit5)"), ("9sus4", "9sus4")))


def test_generated_data_is_up_to_date():
    """pack.py 的 CHORD_ROWS 跟 scripts/guitar_chords.py 產生的一樣（改了資料集或 LEGACY 要重跑）。"""
    import guitar_chords
    with open(guitar_chords.PACK, encoding="utf-8") as f:
        text = f.read()
    assert guitar_chords.render(text) == text
