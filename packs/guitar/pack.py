"""🎸 吉他和弦：查和弦、貼一份譜直接移調、Capo 建議、分散和弦 TAB、一個調裡有哪些和弦、一格一小節的小節譜。

指令（群組 chord）：會回和弦的指令都只給圖（和弦圖＋名稱＋短標籤「開放／橫按／簡易」），不附按法文字說明。
  /chord <和弦…> [組成音]  和弦圖（Am7、D/F#、Bb、C7(omit5)、C13，一次可以好幾個）；單一個可以翻其他按法
  /chord_info <和弦…>     一個和弦的全部按法排成一張圖，每條弦下面寫彈到的音
  /chord_alt <和弦> [N]   第 N 種按法的和弦圖
  /chord_easy <和弦…>     最好按（不用大橫按）的按法
  /chord_tones <和弦…>    組成音：每條弦下面寫彈到的音的和弦圖
  /chord_all <根音> [更多] 一個根音的常用和弦（C、Cm、C7…）排成一張圖；「更多」＝延伸和弦
  /chord_basic            入門先練的 8 個開放和弦
  /chord_change <A> <B>   從 A 換到 B：兩個和弦圖並排，附難度與不用動的手指
  /chord_strum [刷法]      節奏刷法
  /chord_prog <調> [進行]  一個調的常見和弦進行（附和弦圖）
  /chord_tp <移法> <譜>    整份譜移調（+2、-3、G→A、到 A）；譜可以是「和弦在上、歌詞在下」或 [C] 夾在歌詞裡
  /chord_capo [N] [譜或調] 夾 Capo 用哪一組手型最好彈；給 N＝直接把譜改成夾第 N 格的手型
  /chord_arp <和弦…> [型態] 分散和弦（指彈）的 TAB 譜
  /chord_key <調>          這個調裡的和弦與常見進行
  /chord_chart [移法] <進行> 整理成一格一小節的小節譜（| C | G D/F# |、C G Am F、AI 看照片填的 JSON）

按法資料（CHORD_ROWS）由 scripts/guitar_chords.py 從調查資料集（docs/research/20261125-guitar-chord-*）產生：
基本 21 種＋延伸 11 種＋斜線和弦＋省略音和弦，每條按法都逐弦驗算過（tests/test_guitar.py 再驗一次）。
只記兩樣東西：最後一次貼的譜、最後一份小節譜（pack.store.of(user)，保管箱），讓「/chord_tp +1」不用再貼一次、
面板的「小節譜」分頁看得到。不連網、不碰檔案。
"""

import re
import time

from isdtelekit.core.registry import WRITE, Field

from synox.packs import kit

# ── 音名 ──────────────────────────────────────────────────────────────────────

SHARP = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLAT = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
NEUTRAL = ("C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")       # C 調／A 小調：借來的和弦多半寫降記號
KEY_MAJOR = ("C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B")
KEY_MINOR = ("Cm", "C#m", "Dm", "D#m", "Em", "Fm", "F#m", "Gm", "G#m", "Am", "Bbm", "Bm")
FLAT_KEYS = frozenset((1, 3, 5, 8, 10))            # Db Eb F Ab Bb（大調主音；小調看關係大調）
SHARP_KEYS = frozenset((2, 4, 6, 7, 9, 11))        # D E F# G A B
LETTER_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
STRING_PC = (4, 9, 2, 7, 11, 4)                    # 第6弦 E … 第1弦 E
STRING_MIDI = (40, 45, 50, 55, 59, 64)
STRING_NAME = ("E", "A", "D", "G", "B", "e")
FINGER = ("空弦", "食指", "中指", "無名指", "小指")


def note_pc(text):
    """'C#'、'Bb'、'E♭' → 0..11；不是音名回 None。"""
    if not text or text[0] not in LETTER_PC:
        return None
    pc = LETTER_PC[text[0]]
    for ch in text[1:]:
        if ch in "#♯":
            pc += 1
        elif ch in "b♭":
            pc -= 1
        else:
            return None
    return pc % 12


def spell(pc, key=None):
    """依調號寫音名：降調用 Db Eb…、升調用 C# D#…；沒給調用 C 調的寫法。"""
    pc %= 12
    if key is None:
        return NEUTRAL[pc]
    tonic, minor = key
    major = (tonic + 3) % 12 if minor else tonic
    if major in FLAT_KEYS:
        return FLAT[pc]
    if major in SHARP_KEYS:
        if pc == 10 and major not in (6, 11):      # A# 只有 B、F# 調才這樣寫，其他寫 Bb
            return "Bb"
        return SHARP[pc]
    return NEUTRAL[pc]


def key_name(key):
    tonic, minor = key
    return (KEY_MINOR if minor else KEY_MAJOR)[tonic % 12]


def parse_key(text):
    """'G'、'Bb'、'F#m'、'Am'、'C 大調'、'A小調' → (主音, 是不是小調)；不是調回 None。"""
    t = (text or "").strip().replace("大調", "").replace("調", "").strip()
    minor = False
    for tail in ("小", "minor", "min", "m"):
        if t.endswith(tail) and len(t) > len(tail):
            t, minor = t[: -len(tail)].strip(), True
            break
    if t.endswith("major"):
        t = t[:-5].strip()
    pc = note_pc(t)
    return None if pc is None else (pc, minor)


# ── 和弦種類 ──────────────────────────────────────────────────────────────────
# 種類 → (標準寫法的尾巴, 中文, 組成音（半音）)
QUAL = {
    "major": ("", "大三和弦", (0, 4, 7)),
    "minor": ("m", "小三和弦", (0, 3, 7)),
    "7": ("7", "屬七和弦", (0, 4, 7, 10)),
    "m7": ("m7", "小七和弦", (0, 3, 7, 10)),
    "maj7": ("maj7", "大七和弦", (0, 4, 7, 11)),
    "6": ("6", "大六和弦", (0, 4, 7, 9)),
    "m6": ("m6", "小六和弦", (0, 3, 7, 9)),
    "9": ("9", "屬九和弦", (0, 4, 7, 10, 2)),
    "m9": ("m9", "小九和弦", (0, 3, 7, 10, 2)),
    "maj9": ("maj9", "大九和弦", (0, 4, 7, 11, 2)),
    "add9": ("add9", "加九和弦", (0, 4, 7, 2)),
    "madd9": ("madd9", "小加九和弦", (0, 3, 7, 2)),
    "sus2": ("sus2", "掛留二和弦", (0, 2, 7)),
    "sus4": ("sus4", "掛留四和弦", (0, 5, 7)),
    "7sus4": ("7sus4", "屬七掛四和弦", (0, 5, 7, 10)),
    "dim": ("dim", "減三和弦", (0, 3, 6)),
    "dim7": ("dim7", "減七和弦", (0, 3, 6, 9)),
    "m7b5": ("m7b5", "半減七和弦", (0, 3, 6, 10)),
    "aug": ("aug", "增三和弦", (0, 4, 8)),
    "mmaj7": ("mM7", "小大七和弦", (0, 3, 7, 11)),
    "5": ("5", "強力和弦", (0, 7)),
    # 延伸和弦（「更多」）
    "11": ("11", "屬十一和弦", (0, 4, 7, 10, 2, 5)),
    "m11": ("m11", "小十一和弦", (0, 3, 7, 10, 2, 5)),
    "13": ("13", "屬十三和弦", (0, 4, 7, 10, 2, 9)),
    "7b9": ("7b9", "屬七降九和弦", (0, 4, 7, 10, 1)),
    "7#9": ("7#9", "屬七升九和弦", (0, 4, 7, 10, 3)),
    "7b5": ("7b5", "屬七降五和弦", (0, 4, 6, 10)),
    "7#5": ("7#5", "屬七升五和弦", (0, 4, 8, 10)),
    "69": ("6/9", "六九和弦", (0, 4, 7, 9, 2)),
    "maj7#11": ("maj7#11", "大七升十一和弦", (0, 4, 7, 11, 6)),
    "maj13": ("maj13", "大十三和弦", (0, 4, 7, 11, 2, 9)),
    "9sus4": ("9sus4", "屬九掛四和弦", (0, 5, 7, 10, 2)),
    # 省略音和弦：只有查這個名稱時才出現（不進 /chord_all）
    "(omit3)": ("(omit3)", "省略三音（＝強力和弦）", (0, 7)),
    "7(omit5)": ("7(omit5)", "屬七和弦省略五音", (0, 4, 10)),
    "7(omit3)": ("7(omit3)", "屬七和弦省略三音", (0, 7, 10)),
    "m7(omit5)": ("m7(omit5)", "小七和弦省略五音", (0, 3, 10)),
    "maj7(omit5)": ("maj7(omit5)", "大七和弦省略五音", (0, 4, 11)),
    "maj7(omit3)": ("maj7(omit3)", "大七和弦省略三音", (0, 7, 11)),
    "add9(omit3)": ("add9(omit3)", "加九和弦省略三音（＝sus2）", (0, 2, 7)),
    "6(omit5)": ("6(omit5)", "大六和弦省略五音", (0, 4, 9)),
    "9(omit5)": ("9(omit5)", "屬九和弦省略五音", (0, 4, 10, 2)),
    "m9(omit5)": ("m9(omit5)", "小九和弦省略五音", (0, 3, 10, 2)),
    "maj9(omit5)": ("maj9(omit5)", "大九和弦省略五音", (0, 4, 11, 2)),
    "13(omit9)": ("13(omit9)", "屬十三和弦省略九音", (0, 4, 7, 10, 9)),
    "13(omit5)": ("13(omit5)", "屬十三和弦省略五音", (0, 4, 10, 2, 9)),
    "11(omit3)": ("11(omit3)", "屬十一和弦省略三音", (0, 7, 10, 2, 5)),
}
QUAL_ORDER = ("major", "minor", "7", "m7", "maj7", "sus2", "sus4", "add9", "6", "m6", "9", "m9", "maj9", "7sus4",
              "madd9", "dim", "dim7", "m7b5", "aug", "mmaj7", "5")
EXTENDED_ORDER = ("11", "m11", "13", "7b9", "7#9", "7b5", "7#5", "69", "maj7#11", "maj13", "9sus4")
OMIT_ORDER = ("7(omit5)", "7(omit3)", "m7(omit5)", "maj7(omit5)", "maj7(omit3)", "6(omit5)", "9(omit5)", "m9(omit5)",
              "maj9(omit5)", "13(omit9)", "13(omit5)", "11(omit3)", "(omit3)", "add9(omit3)")
# 一定要響的音（半音）；沒列的＝和弦的每個音，只有完全五度可以省（_must）。ANY_OF：每一組至少要有一個。
# 跟調查的驗算器（docs/research/20261125-guitar-chord-build.py）同一套規則。
MUST = {
    "11": (0, 10, 5), "m11": (0, 3, 10, 5), "13": (0, 4, 10, 9), "7b9": (0, 4, 10, 1), "7#9": (0, 4, 10, 3),
    "7b5": (0, 4, 6, 10), "7#5": (0, 4, 8, 10), "69": (0, 4, 9, 2), "maj7#11": (0, 4, 11, 6), "maj13": (0, 4, 11, 9),
    "9sus4": (0, 5, 10, 2),
    "(omit3)": (0, 7), "7(omit5)": (0, 4, 10), "7(omit3)": (0, 7, 10), "m7(omit5)": (0, 3, 10),
    "maj7(omit5)": (0, 4, 11), "maj7(omit3)": (0, 7, 11), "add9(omit3)": (0, 2, 7), "6(omit5)": (0, 4, 9),
    "9(omit5)": (0, 4, 10, 2), "m9(omit5)": (0, 3, 10, 2), "maj9(omit5)": (0, 4, 11, 2), "13(omit9)": (0, 4, 10, 9),
    "13(omit5)": (0, 4, 10, 9), "11(omit3)": (0, 10, 5),
}
ANY_OF = {"11": ((4, 2),)}
TONE_NAME = {0: "根音", 2: "九音", 3: "三音", 4: "三音", 5: "四音", 6: "降五音", 7: "五音", 8: "升五音", 9: "六音",
             10: "七音", 11: "大七音"}
MINORISH = frozenset(("minor", "m7", "m6", "m9", "madd9", "mmaj7"))
DIMISH = frozenset(("dim", "dim7", "m7b5"))

# 譜上的寫法 → 種類（先把括號拿掉、符號換成字）。沒列到的延伸和弦用 _approx() 找最接近的
SUFFIX_EXACT = {
    "": "major", "maj": "major", "M": "major", "m": "minor", "min": "minor", "mi": "minor", "-": "minor",
    "7": "7", "dom7": "7", "m7": "m7", "min7": "m7", "mi7": "m7", "-7": "m7",
    "maj7": "maj7", "M7": "maj7", "Maj7": "maj7", "ma7": "maj7", "Δ": "maj7", "Δ7": "maj7", "j7": "maj7",
    "6": "6", "m6": "m6", "min6": "m6", "-6": "m6",
    "9": "9", "m9": "m9", "min9": "m9", "-9": "m9", "maj9": "maj9", "M9": "maj9", "Δ9": "maj9",
    "add9": "add9", "add2": "add9", "2": "sus2", "madd9": "madd9", "madd2": "madd9", "m2": "madd9", "-add9": "madd9",
    # 「2」＝sus2、「4」＝sus4（譜上最常見的意思；add9 請寫 add9／add2）
    "sus2": "sus2", "sus4": "sus4", "sus": "sus4", "4": "sus4", "7sus4": "7sus4", "7sus": "7sus4",
    "9sus4": "9sus4", "9sus": "9sus4",
    "dim": "dim", "°": "dim", "dim7": "dim7", "°7": "dim7",
    "m7b5": "m7b5", "m7-5": "m7b5", "ø": "m7b5", "ø7": "m7b5", "min7b5": "m7b5", "-7b5": "m7b5",
    "aug": "aug", "+": "aug", "+5": "aug", "#5": "aug", "aug5": "aug",
    "mmaj7": "mmaj7", "mM7": "mmaj7", "m(maj7)": "mmaj7", "minmaj7": "mmaj7", "-maj7": "mmaj7", "mΔ7": "mmaj7",
    "5": "5",
    "11": "11", "dom11": "11", "m11": "m11", "min11": "m11", "-11": "m11", "13": "13", "dom13": "13",
    "7b9": "7b9", "7-9": "7b9", "7#9": "7#9", "7+9": "7#9",
    "7b5": "7b5", "7-5": "7b5", "7#11": "7b5", "7+11": "7b5",
    "7#5": "7#5", "7+5": "7#5", "7+": "7#5", "aug7": "7#5", "+7": "7#5",
    "69": "69", "6/9": "69", "6add9": "69",
    "maj7#11": "maj7#11", "M7#11": "maj7#11", "maj7+11": "maj7#11", "Δ7#11": "maj7#11", "Δ#11": "maj7#11",
    "maj13": "maj13", "M13": "maj13", "Δ13": "maj13",
    # 省略音：(omit3) 就是強力和弦、add9(omit3) 就是 sus2（同一組音），直接當別名
    "(omit3)": "5", "omit3": "5", "(no3)": "5", "no3": "5", "add9(omit3)": "sus2", "add9omit3": "sus2",
    # 省略音和弦：X(omitN)、XomitN、X(noN)、XnoN
    "7(omit5)": "7(omit5)", "7omit5": "7(omit5)", "7(no5)": "7(omit5)", "7no5": "7(omit5)",
    "7(omit3)": "7(omit3)", "7omit3": "7(omit3)", "7(no3)": "7(omit3)", "7no3": "7(omit3)",
    "m7(omit5)": "m7(omit5)", "m7omit5": "m7(omit5)", "m7(no5)": "m7(omit5)", "m7no5": "m7(omit5)",
    "maj7(omit5)": "maj7(omit5)", "maj7omit5": "maj7(omit5)", "maj7(no5)": "maj7(omit5)", "maj7no5": "maj7(omit5)",
    "maj7(omit3)": "maj7(omit3)", "maj7omit3": "maj7(omit3)", "maj7(no3)": "maj7(omit3)", "maj7no3": "maj7(omit3)",
    "6(omit5)": "6(omit5)", "6omit5": "6(omit5)", "6(no5)": "6(omit5)", "6no5": "6(omit5)",
    "9(omit5)": "9(omit5)", "9omit5": "9(omit5)", "9(no5)": "9(omit5)", "9no5": "9(omit5)",
    "m9(omit5)": "m9(omit5)", "m9omit5": "m9(omit5)", "m9(no5)": "m9(omit5)", "m9no5": "m9(omit5)",
    "maj9(omit5)": "maj9(omit5)", "maj9omit5": "maj9(omit5)", "maj9(no5)": "maj9(omit5)", "maj9no5": "maj9(omit5)",
    "13(omit9)": "13(omit9)", "13omit9": "13(omit9)", "13(no9)": "13(omit9)", "13no9": "13(omit9)",
    "13(omit5)": "13(omit5)", "13omit5": "13(omit5)", "13(no5)": "13(omit5)", "13no5": "13(omit5)",
    "11(omit3)": "11(omit3)", "11omit3": "11(omit3)", "11(no3)": "11(omit3)", "11no3": "11(omit3)",
}
SUFFIX_OK = re.compile(r"^(?:maj|Maj|ma|min|mi|dom|sus|add|alt|aug|dim|omit|no|m|M|j|Δ|°|ø|-|\+|[0-9]|b|#|♭|♯|\(|\)|,)*$")
CHORD_RE = re.compile(r"^([A-G])([#♯b♭]?)(.*?)(?:/([A-G][#♯b♭]?))?$")


def _approx(sfx):
    """延伸和弦（11、13、7b9、69…）→ 吉他上最接近、最常拿來代替的種類。"""
    s = sfx.replace("(", "").replace(")", "").replace(",", "")
    if s.startswith(("maj", "M", "Δ", "ma")):
        return "maj7"
    if s.startswith(("m", "min", "-")):
        return "m7" if re.search(r"\d", s) else "minor"
    if s.startswith(("6", "69")):
        return "6"
    if s.startswith(("dim", "°")):
        return "dim7"
    if s.startswith(("aug", "+")):
        return "aug"
    if s.startswith(("add", "sus")):
        return "major"
    if re.match(r"^(7|9|11|13)", s):
        return "7"
    return None


def parse_chord(text):
    """'Am7'、'D/F#'、'Bbmaj7'、'C(add9)' → dict；不是和弦回 None。
    回：root（0..11）、root_txt、suffix（原樣保留）、quality、approx（是不是用近似的種類）、bass（0..11 或 None）。"""
    m = CHORD_RE.match((text or "").strip())
    if not m:
        return None
    letter, acc, sfx, bass = m.groups()
    if not SUFFIX_OK.match(sfx.replace("6/9", "69")):          # 6/9 和弦的斜線不是低音
        return None
    norm = sfx.replace("♭", "b").replace("♯", "#").replace("6/9", "69")
    flat = norm.replace("(", "").replace(")", "")
    quality = SUFFIX_EXACT.get(norm) or SUFFIX_EXACT.get(flat)
    approx = False
    if quality is None:
        quality, approx = _approx(norm), True
        if quality is None:
            return None
    return {"root": note_pc(letter + acc), "root_txt": letter + acc, "suffix": sfx, "quality": quality,
            "approx": approx, "bass": note_pc(bass) if bass else None, "bass_txt": bass or ""}


# 拼出來的寫法（F major 7、Fmajor7、F minor、C dominant 7、B diminished、"Fmaj 7"、"F M7"）→ 譜上的寫法。
# 照順序換：長的先。只換在根音後面的尾巴，不碰根音。
SPELLED = (
    (r"half[\s-]*diminished\s*7?(?:th)?", "m7b5"), (r"diminished\s*7(?:th)?", "dim7"), (r"diminished", "dim"),
    (r"augmented", "aug"), (r"suspended\s*([24])", r"sus\1"), (r"suspended", "sus4"),
    (r"dominant\s*(7|9|11|13)(?:th)?", r"\1"), (r"dominant", "7"),
    (r"major\s*(7|9|11|13)(?:th)?", r"maj\1"), (r"major", ""),
    (r"minor\s*major\s*7(?:th)?", "mmaj7"), (r"minor\s*(\d+)(?:th)?", r"m\1"), (r"minor", "m"),
    (r"(\d+)th", r"\1"),
)
SUFFIX_WORD = re.compile(r"^(?:major|minor|maj|min|mi|dominant|diminished|half-?diminished|augmented|suspended|sus[24]?|"
                         r"add\d*|dim7?|aug|m|M|7th|9th|11th|13th|\d{1,2}|\(?[b#♭♯]?\d{1,2}\)?|M7|m7|maj7|m7b5|ø|°|Δ7?)$",
                         re.IGNORECASE)
ROOT_HEAD = re.compile(r"^[A-G](?:[#♯b♭])?")


def normalize_chord_text(text):
    """全形（Ｆ、＃、７）→ 半形；♯♭ → # b；拼出來的種類（major 7、minor、dominant…）→ 譜上的寫法；根音和尾巴中間的空白拿掉。
    'F major 7' → 'Fmaj7'、'Ｃ＃ｍ７' → 'C#m7'、'B♭ minor' → 'Bbm'、'D/F＃' → 'D/F#'。"""
    import unicodedata
    t = unicodedata.normalize("NFKC", str(text or "")).strip()
    t = t.replace("♯", "#").replace("♭", "b")
    m = ROOT_HEAD.match(t)
    if not m:
        return t
    root, rest = m.group(0), t[m.end():]
    bass = ""
    slash = re.search(r"\s*/\s*([A-G][#b]?)\s*$", rest)
    if slash:
        bass, rest = "/" + slash.group(1), rest[:slash.start()]
    tail = rest.strip()
    low = tail.lower()
    for pat, rep in SPELLED:
        low2 = re.sub(pat, rep, low)
        if low2 != low:
            low = low2
    if low != tail.lower():
        tail = low
    tail = re.sub(r"\s+", "", tail)
    return root + tail + bass


def parse_chord_loose(text):
    """parse_chord 再加上拼出來的寫法、全形字（normalize_chord_text）。不是和弦回 None（絕對不猜成別的和弦）。"""
    ch = parse_chord(text)
    if ch:
        return ch
    norm = normalize_chord_text(text)
    return parse_chord(norm) if norm and norm != (text or "").strip() else None


def group_chord_words(text):
    """一串字 → 一個一個和弦的寫法：'F major 7 Bb' → ['F major 7', 'Bb']；'D/F# Bb F' → 三個。
    根音開頭的字開一個新和弦，後面接的「尾巴字」（major、7、minor、sus4、dim…）併進去。"""
    import unicodedata
    raw = unicodedata.normalize("NFKC", str(text or "")).replace("♯", "#").replace("♭", "b")
    words = [w for w in re.split(r"[\s,，、]+", raw) if w]
    out = []
    for w in words:
        if out and not ROOT_HEAD.match(w):
            out[-1] += " " + w          # 尾巴字（major、7…）；看不懂的字也併進去，整個說看不懂（不會只剩根音被當成大三和弦）
        elif out and w.startswith("/") and re.fullmatch(r"/[A-G][#b]?", w):
            out[-1] += w
        else:
            out.append(w)
    return out


def suggest_names(text, limit=3):
    """看不懂的寫法 → 幾個接近的和弦名稱（給「你是不是要找…」）。"""
    import difflib
    norm = normalize_chord_text(text)
    m = ROOT_HEAD.match(norm)
    roots = [m.group(0)] if m else list(NEUTRAL)
    names = [r + QUAL[q][0] for r in roots for q in QUAL_ORDER]
    return difflib.get_close_matches(norm, names, n=limit, cutoff=0.3)


def chord_name(ch, shift=0, key=None):
    """把和弦平移 shift 個半音、照 key 的調號寫出來；尾巴照原譜的寫法。"""
    root = spell(ch["root"] + shift, key)
    name = root + ch["suffix"]
    if ch["bass"] is not None:
        name += "/" + spell(ch["bass"] + shift, key)
    return name


def own_name(ch):
    """使用者自己寫的樣子（查和弦時不換升降記號：打 Ab 就顯示 Ab）。"""
    if "root_txt" not in ch:
        return chord_name(ch)
    return ch["root_txt"] + ch["suffix"] + ("/" + ch["bass_txt"] if ch.get("bass_txt") else "")


def std_name(root, quality, bass=None, key=None):
    name = spell(root, key) + QUAL[quality][0]
    return name + ("/" + spell(bass, key) if bass is not None and bass != root else "")


# ── 按法資料（frets＝第6弦→第1弦，None＝不彈） ───────────────────────────────────────
# 來源：docs/research/20261125-guitar-chord-voicings.json（每條都逐弦驗算過）＋舊版收錄的常用按法（同樣重新驗算）。
# 一般和弦的最低音一定是根音；最低音不是根音的（四弦 Bm、一指 G…）收在斜線和弦（Bm/F#、G/D）。
# 格式見 scripts/guitar_chords.py；tests/test_guitar.py 逐條重新驗算。

# >>> 按法資料（scripts/guitar_chords.py 產生；不要手改）
CHORD_ROWS = (
    'C|major||b|x32010x32010oc x32013x32014ol x35553x12341bt 8aa988134211bt',
    'C|minor||b|x35543x13421bc 8aa888134111bt',
    'C|7||b|x32310x32410oc x35353x13141bt 8a8988131211bt',
    'C|m7||b|x35343x13121bt 8a8888131111bt',
    'C|maj7||b|x32000x21000oc x35453x13241bt 8a9988142311bt',
    'C|6||b|x35555x12222bt 8aa9a8133241bt',
    'C|m6||b|x35545x13324bt 8aa8a8123141bt',
    'C|9||b|x32333x21333bc 8a898a131214bt',
    'C|m9||b|x31333x21333bt 8a888a131114bt',
    'C|maj9||b|x3243xx2143xet 8a998a132214bt',
    'C|add9||b|x32030x21030oc x3203xx2103xot',
    'C|madd9||b|x30043x10032os x31x33x21x34es 8aa88a123114bt',
    'C|sus2||b|x30033x10023oc x35533x13411bt',
    'C|sus4||b|x33011x34012oc x35563x12341bt 8aaa88123411bt',
    'C|7sus4||b|x35363x13141bt 8a8a88131411bt',
    'C|dim||b|x3454xx1243xet 86x87x31x42xes xxa878xx4213es',
    'C|dim7||b|x3424xx2314xet 89a8a8123141bs xxababxx1324es',
    'C|m7b5||b|x3434xx1324xet 898878242213bs xxabbbxx1234es',
    'C|aug||b|x36554x14332bt 8ba998143221bt',
    'C|mmaj7||b|x35443x14231bt 8a9888132111bt',
    'C|5||b|x355xxx134xxet 8aaxxx134xxxet',
    'C|11||e|x33310x23410os x33333x11111bs 888988111211bs',
    'C|m11||e|x30341x20341os x33343x11121bs 888886222221bs',
    'C|13||e|x35355x12134bs 858555314111bs 8a89a8131241bt',
    'C|7b9||e|x32320x31420os x32323x21314bs 8a8989141213bt',
    'C|7#9||e|x31310x31420os x32343x21343bs 8aa9bb133244bt',
    'C|7b5||e|x343x0x132x0os x323x2x314x2es xxabbcxx1234es',
    'C|7#5||e|x323x4x213x4es 8x65564x2113bs 8b8998141231bt',
    'C|69||e|x30210x30210os x32233x21134bs 877788211134bs',
    'C|maj7#11||e|x34000x12000os x34453x12341bs 899987244431bs',
    'C|maj13||e|x30200x20100os x35455x13244bs 877787211131bs',
    'C|major|E|s|032010032010sl xx2010xx2010ss x7555xx3111xss',
    'C|major|G|s|332010342010sl 335553112341ss xx5553xx2341ss',
    'C|major|Bb|s|x12010x13020ss x12x13x13x24ss 675556241113ss',
    'C|major|B|s|x22010x23010sl x22x13x23x14ss 775557231114ss',
    'C|major|D|s|xx0010xx0010ss x55553x22221ss aaa98a333214ss',
    'C|minor|Eb|s|xx1013xx1023ss x6554xx4231xss baacxx3124xxss',
    'C|minor|G|s|33101x34102xss xx5543xx3421sl 335543113421ss',
    'C|minor|Bb|s|x11013x12034ss x11313x11314ss 668888113333ss',
    'C|minor|B|s|x21013x31024ss x21x13x31x24ss xx9888xx2111ss',
    'C|minor|A|s|x01013x01023ss 565545242213ss xx7888xx1234ss',
    'C|7|E|s|012010013020ss xx2313xx2314ss x75556x31112ss',
    'C|7|G|s|312010413020ss 335353113141ss xx5556xx1112ss',
    'C|7|Bb|s|x12010x13020ss x12x13x13x24ss 675556241113ss',
    'C|m7|Eb|s|xx1313xx1324ss x68888x12222ss',
    'C|m7|G|s|31101x41203xss 335343113121ss xx5546xx2314ss',
    'C|m7|Bb|s|x11013x12034ss x11313x11314ss 668888113333ss',
    'C|m7|F|s|111013111023ss 111313111314ss x88888x11111ss',
    'C|maj7|E|s|032000021000ss x75557x31114ss caaccc312444ss',
    'C|maj7|G|s|332000231000ss 335453113241ss xx5557xx1113ss',
    'C|maj7|D|s|xx0410xx0410ss x55557x11113ss aaaccc111234ss',
    'C|(omit3)||o|x3x013x3x014os x355x3x134x2es',
    'C|7(omit5)||o|x32310x32410os x3231xx3241xes 8789xx2134xxes',
    'C|7(omit3)||o|x353x3x142x3es',
    'C|m7(omit5)||o|x3131xx3142xes',
    'C|maj7(omit5)||o|x32400x21300os x324xxx213xxes 8799xx2134xxes',
    'C|maj7(omit3)||o|x3x003x1x002os x354x3x143x2es',
    'C|add9(omit3)||o|x30013x30014os x35533x13411bs 8aax8a133x24bs',
    'C|6(omit5)||o|x32210x42310os x3221xx4231xes xxa9a8xx3241es',
    'C|9(omit5)||o|x30310x30410os x3233xx2134xes xxa9baxx2143es',
    'C|m9(omit5)||o|x3034xx1023xos x3133xx2134xes 8687xx3142xxes',
    'C|maj9(omit5)||o|x30400x10200os x3243xx2143xes',
    'C|13(omit9)||o|x35355x12134bs 8a89a8131241bs',
    'C|13(omit5)||o|x3x355x1x234es 8777x63222x1bs',
    'C|11(omit3)||o|x30311x30412os x33333x11111bs 888a88111311bs',
    'C#|major||b|x46664x12341bt 9bba99134211bt',
    'C#|minor||b|x46654x13421bt 9bb999134111bt',
    'C#|7||b|x46464x13141bt 9b9a99131211bt',
    'C#|m7||b|x46454x13121bt 9b9999131111bt',
    'C#|maj7||b|x46564x13241bt 9baa99142311bt',
    'C#|6||b|x46666x12222bt 9bbab9133241bt',
    'C#|m6||b|x46656x13324bt 9bb9b9123141bt',
    'C#|9||b|x43444x21333bt 9b9a9b131214bt',
    'C#|m9||b|x42444x21333bt 9b999b131114bt',
    'C#|maj9||b|x4354xx2143xet 9baa9b132214bt',
    'C#|add9||b|x4314xx3214xet 98x89x31x24xes xxba9bxx3214es',
    'C#|madd9||b|x42x44x21x34es 9bb99b123114bt xxb99bxx3124es',
    'C#|sus2||b|x4112xx4123xes x46644x13411bt 9bbx9b133x24bs',
    'C#|sus4||b|x46674x12341bt 9bbb99123411bt',
    'C#|7sus4||b|x46474x13141bt 9b9b99131411bt',
    'C#|dim||b|x4565xx1243xet 97x98x31x42xes xxb989xx4213es',
    'C#|dim7||b|x4535xx2314xet 9ab9b9123141bs xxbcbcxx1324es',
    'C#|m7b5||b|x4545xx1324xet 9a9989242213bs xxbcccxx1234es',
    'C#|aug||b|x47665x14332bt 9cbaa9143221bt',
    'C#|mmaj7||b|x46554x14231bt 9ba999132111bt',
    'C#|5||b|x466xxx134xxet 9bbxxx134xxxet',
    'C#|11||e|x44444x11111bs 999a99111211bs',
    'C#|m11||e|x44454x11121bs 999997222221bs',
    'C#|13||e|x46466x12134bs 969666314111bs 9b9ab9131241bt',
    'C#|7b9||e|x43434x21314bs 9b9a9a141213bt xxbacaxx3142es',
    'C#|7#9||e|x43454x21343bs 9bbacc133244bt xxbaccxx2134es',
    'C#|7b5||e|x434x3x314x2es',
    'C#|7#5||e|x434x5x213x4es 9x76674x2113bs 9c9aa9141231bt',
    'C#|69||e|x43344x21134bs 988899211134bs',
    'C#|maj7#11||e|x45564x12341bs 9aaa98244431bs',
    'C#|maj13||e|x46566x13244bs 988898211131bs',
    'C#|major|F|s|xx3121xx4132ss',
    'C#|major|Ab|s|446664112341ss xx6664xx2341ss',
    'C#|major|B|s|x2312xx2413xss 786667241113ss',
    'C#|major|C|s|x3312xx3412xss 886668231114ss',
    'C#|major|Eb|s|xx1121xx1121ss x66664x22221ss',
    'C#|minor|E|s|0x21200x2130ss xx2120xx2130ss x7665xx4231xss',
    'C#|minor|Ab|s|446654113421ss xx6654xx3421ss',
    'C#|minor|B|s|x22120x23140ss x22424x11314ss 779999113333ss',
    'C#|minor|C|s|x32120x42130ss x3212xx4213xss xxa999xx2111ss',
    'C#|minor|Bb|s|x12120x13240ss x1212xx1324xss 676656242213ss',
    'C#|7|F|s|123121124131ss xx3424xx2314ss',
    'C#|7|Ab|s|446464113141ss xx6667xx1112ss',
    'C#|7|B|s|x2312xx2413xss 786667241113ss',
    'C#|m7|E|s|022120023140ss xx2424xx1324ss x79999x12222ss',
    'C#|m7|Ab|s|446454113121ss xx6657xx2314ss',
    'C#|m7|B|s|x22120x23140ss x22424x11314ss 779999113333ss',
    'C#|m7|F#|s|222120222130ss 222424111314ss x99999x11111ss',
    'C#|maj7|F|s|133121134121ss x86668x31114ss',
    'C#|maj7|Ab|s|446564113241ss xx6668xx1113ss',
    'C#|maj7|Eb|s|x66668x11113ss bbaax94423x1ss',
    'C#|(omit3)||o|x466x4x134x2es',
    'C#|7(omit5)||o|x4342xx3241xes 989axx2134xxes',
    'C#|7(omit3)||o|x4x424x2x314es',
    'C#|m7(omit5)||o|x4242xx3142xes',
    'C#|maj7(omit5)||o|x435xxx213xxes 98aaxx2134xxes',
    'C#|maj7(omit3)||o|x465x4x143x2es',
    'C#|add9(omit3)||o|x46644x13411bs 9bbx9b133x24bs',
    'C#|6(omit5)||o|x4332xx4231xes xxbab9xx3241es',
    'C#|9(omit5)||o|x4344xx2134xes xxbacbxx2143es',
    'C#|m9(omit5)||o|x4244xx2134xes 9798xx3142xxes',
    'C#|maj9(omit5)||o|x4354xx2143xes',
    'C#|13(omit9)||o|x46466x12134bs 9b9ab9131241bs',
    'C#|13(omit5)||o|x4x466x1x234es 9888x73222x1bs',
    'C#|11(omit3)||o|x44444x11111bs 999b99111311bs',
    'D|major||b|xx0232xx0132oc x57775x12341bt',
    'D|minor||b|xx0231xx0231oc x57765x13421bt',
    'D|7||b|xx0212xx0213oc x57575x13141bt',
    'D|m7||b|xx0211xx0312oc x57565x13121bt',
    'D|maj7||b|xx0222xx0111oc x57675x13241bt',
    'D|6||b|xx0202xx0102ot x57777x12222bt',
    'D|m6||b|xx0201xx0201ot x57767x13324bt',
    'D|9||b|x54555x21333bt a77778411112bs acabac131214bs',
    'D|m9||b|x53555x21333bt a7aaaa314444bs acaaac131114bs',
    'D|maj9||b|x5465xx2143xet a9b9a9214131bs',
    'D|add9||b|x54230x43120oc x5425xx3214xet',
    'D|madd9||b|x53x55x21x34es xxcaacxx3124es',
    'D|sus2||b|xx0230xx0120oc x57755x13411bt',
    'D|sus4||b|xx0233xx0123oc x57785x12341bt',
    'D|7sus4||b|xx0213xx0213oc x57585x13141bt',
    'D|dim||b|xx0131xx0132ot x5676xx1243xet',
    'D|dim7||b|xx0101xx0102os x5646xx2314xet abcaca123141bs',
    'D|m7b5||b|xx0111xx0111ot x5656xx1324xet',
    'D|aug||b|xx0332xx0231os x58776x14332bt a9xbbx21x34xes',
    'D|mmaj7||b|xx0221xx0231os x57665x14231bt acbaaa132111bs',
    'D|5||b|xx023xxx012xot x577xxx134xxet',
    'D|11||e|xx0010xx0010os x55555x11111bs aaabaa111211bs',
    'D|m11||e|xx0011xx0012os x55565x11121bs aaaaa8222221bs',
    'D|13||e|xx0412xx0412os x57577x12134bs a999a8322241bs',
    'D|7b9||e|x54545x21314bs acabab141213bs',
    'D|7#9||e|x54565x21343bs a9aaaa213333bs',
    'D|7b5||e|xx0112xx0123os x545x4x314x2es',
    'D|7#5||e|xx0312xx0312os x545x6x213x4es a9axbx213x4xes',
    'D|69||e|x54455x21134bs a999aa211134bs',
    'D|maj7#11||e|xx0122xx0123os x56675x12341bs abbba9244431bs',
    'D|maj13||e|xx0422xx0312os x57677x13244bs a999a9211131bs',
    'D|major|F#|s|2x02321x0243sl 200232100243ss xx4232xx4132ss',
    'D|major|A|s|x00232x00132sl 557775112341ss xx7775xx2341ss',
    'D|major|C|s|x30232x30142sl x30212x40213ss x3423xx2413xss 897778241113ss',
    'D|major|C#|s|x40222x30111ss x4423xx3412xss 997779231114ss',
    'D|major|E|s|000232000132ss xx2232xx1121ss x77775x22221ss',
    'D|minor|F|s|100231100342ss 1x323x1x324xss xx3231xx3241ss',
    'D|minor|A|s|x00231x00231ss 557765113421ss xx7765xx3421ss',
    'D|minor|C|s|x30231x30241sl x30211x40312ss x33535x11314ss 88aaaa113333ss',
    'D|minor|C#|s|x40221x40231ss x4323xx4213xss xxbaaaxx2111ss',
    'D|minor|B|s|x20201x20301ss x2323xx1324xss 787767242213ss',
    'D|7|F#|s|200212200314ss 234232124131ss xx4535xx2314ss',
    'D|7|A|s|x00212x00213ss 557575113141ss xx7778xx1112ss',
    'D|7|C|s|x30212x40213ss x3423xx2413xss 897778241113ss',
    'D|m7|F|s|100211100423ss 13x23x13x24xss xx3535xx1324ss',
    'D|m7|A|s|x00211x00312ss 533535211314ss xx7768xx2314ss',
    'D|m7|C|s|x30211x40312ss x33535x11314ss 88aaaa113333ss',
    'D|m7|G|s|3x02114x0312sl 300011300012ss 333535111314ss xaaaaax11111ss',
    'D|maj7|F#|s|200222100234ss 244232134121ss x97779x31114ss',
    'D|maj7|A|s|x00222x00111ss 557675113241ss xx7779xx1113ss',
    'D|maj7|E|s|000222000111ss x77779x11113ss ccbbxa4423x1ss',
    'D|(omit3)||o|x577x5x134x2es',
    'D|7(omit5)||o|x5453xx3241xes a9abxx2134xxes',
    'D|7(omit3)||o|x5x535x2x314es',
    'D|m7(omit5)||o|x5353xx3142xes',
    'D|maj7(omit5)||o|x546xxx213xxes a9bbxx2134xxes',
    'D|maj7(omit3)||o|x576x5x143x2es',
    'D|add9(omit3)||o|xx0230xx0120os x5223xx4123xes x57755x13411bs',
    'D|6(omit5)||o|xx0402xx0301os x5443xx4231xes xxcbcaxx3241es',
    'D|9(omit5)||o|x5455xx2134xes a9a9x83242x1bs',
    'D|m9(omit5)||o|x5355xx2134xes a8a9xx3142xxes',
    'D|maj9(omit5)||o|x5465xx2143xes',
    'D|13(omit9)||o|xx0412xx0412os x57577x12134bs acabca131241bs',
    'D|13(omit5)||o|xx0412xx0412os x5x577x1x234es a999x83222x1bs',
    'D|11(omit3)||o|xx0010xx0010os x55555x11111bs aaacaa111311bs',
    'Eb|major||b|xx1343xx1243et x68886x12341bt',
    'Eb|minor||b|xx1342xx1342et x68876x13421bt',
    'Eb|7||b|xx1323xx1324et x68686x13141bt',
    'Eb|m7||b|xx1322xx1423et x68676x13121bt',
    'Eb|maj7||b|xx1333xx1234et x68786x13241bt',
    'Eb|6||b|xx1313xx1324et x68888x12222bt',
    'Eb|m6||b|xx1312xx1423et x68878x13324bt',
    'Eb|9||b|xx1021xx1032os x65666x21333bt',
    'Eb|m9||b|x64666x21333bt',
    'Eb|maj9||b|xx1031xx1032os x6576xx2143xet bacaba214131bs',
    'Eb|add9||b|x6536xx3214xet baxabx31x24xes',
    'Eb|madd9||b|x64x66x21x34es b9xabx31x24xes',
    'Eb|sus2||b|xx1341xx1342et x68866x13411bt',
    'Eb|sus4||b|xx1344xx1234et x68896x12341bt',
    'Eb|7sus4||b|xx1324xx1324et x68696x13141bt',
    'Eb|dim||b|xx1242xx1243et x6787xx1243xet',
    'Eb|dim7||b|xx1212xx1324es x6757xx2314xet b9axax412x3xes',
    'Eb|m7b5||b|xx1222xx1234et x6767xx1324xet',
    'Eb|aug||b|xx1003xx1003os x69887x14332bt baxccx21x34xes',
    'Eb|mmaj7||b|xx1332xx1342es x68776x14231bt',
    'Eb|5||b|xx134xxx134xet x688xxx134xxet',
    'Eb|11||e|xx1121xx1121es x66666x11111bs',
    'Eb|m11||e|xx1122xx1234es x66676x11121bs',
    'Eb|13||e|x68688x12134bs baaab9322241bs',
    'Eb|7b9||e|xx1020xx1020os x65656x21314bs bax9b932x141bs',
    'Eb|7#9||e|xx1022xx1023os x65676x21343bs babbbb213333bs',
    'Eb|7b5||e|xx1223xx1234es x656x5x314x2es',
    'Eb|7#5||e|xx1423xx1423es x656x7x213x4es',
    'Eb|69||e|xx1011xx1023os x65566x21134bs baaabb211134bs',
    'Eb|maj7#11||e|xx1233xx1234es x67786x12341bs',
    'Eb|maj13||e|x68788x13244bs baaaba211131bs',
    'Eb|major|G|s|3110x33120x4ss xx5343xx4132ss',
    'Eb|major|Bb|s|x110x3x120x3ss x113x3x123x4ss xx8886xx2341ss',
    'Eb|major|C#|s|x4534xx2413xss 9a8889241113ss',
    'Eb|major|D|s|x5534xx3412xss aa888a231114ss',
    'Eb|major|F|s|1110x11230x4ss xx3343xx1121ss x88886x22221ss',
    'Eb|minor|F#|s|2113xx3124xxss xx4342xx3241ss',
    'Eb|minor|Bb|s|x113x2x124x3ss xx8876xx3421ss',
    'Eb|minor|C#|s|x4434xx2314xss 99bbbb113333ss',
    'Eb|minor|D|s|x5434xx4213xss xxcbbbxx2111ss',
    'Eb|minor|C|s|x313x2x314x2ss 898878242213ss',
    'Eb|7|G|s|31102x41203xss 345343124131ss xx5646xx2314ss',
    'Eb|7|Bb|s|x11023x12034ss x11x23x12x34ss 668686113141ss',
    'Eb|7|C#|s|x4534xx2413xss 9a8889241113ss',
    'Eb|m7|F#|s|211x2x312x4xss xx4646xx1324ss',
    'Eb|m7|Bb|s|x11x22x12x34ss 644646211314ss',
    'Eb|m7|C#|s|x4434xx2314xss 99bbbb113333ss',
    'Eb|m7|Ab|s|444646111314ss xbbbbbx11111ss',
    'Eb|maj7|G|s|31103x31204xss 311333312444ss xa888ax31114ss',
    'Eb|maj7|Bb|s|x11033x12034ss x11333x11234ss 668786113241ss',
    'Eb|maj7|F|s|111031111032ss 111333111234ss x8888ax11113ss',
    'Eb|(omit3)||o|x6x346x3x124es x688x6x134x2es',
    'Eb|7(omit5)||o|xx1023xx1023os x6564xx3241xes babcxx2134xxes',
    'Eb|7(omit3)||o|x6x646x2x314es',
    'Eb|m7(omit5)||o|x6464xx3142xes',
    'Eb|maj7(omit5)||o|xx1033xx1034os x657xxx213xxes baccxx2134xxes',
    'Eb|maj7(omit3)||o|x6x336x3x114bs x687x6x143x2es',
    'Eb|add9(omit3)||o|xx1341xx1342es x68866x13411bs',
    'Eb|6(omit5)||o|xx1013xx1023os x6554xx4231xes baacxx3124xxes',
    'Eb|9(omit5)||o|xx1021xx1032os x6566xx2134xes babax93242x1bs',
    'Eb|m9(omit5)||o|x6466xx2134xes b9baxx3142xxes',
    'Eb|maj9(omit5)||o|xx1031xx1032os x6576xx2143xes',
    'Eb|13(omit9)||o|x68688x12134bs baaxb9322x41bs',
    'Eb|13(omit5)||o|x6x688x1x234es baaax93222x1bs',
    'Eb|11(omit3)||o|xx1121xx1121es x66666x11111bs',
    'E|major||b|022100023100oc xx2454xx1243et x79997x12341bt',
    'E|minor||b|022000012000oc xx2453xx1342et x79987x13421bt',
    'E|7||b|020100020100oc 022130023140ol xx2434xx1324et x79797x13141bt',
    'E|m7||b|020000010000oc xx2433xx1423et x79787x13121bt',
    'E|maj7||b|021100031200oc xx2444xx1234et x79897x13241bt',
    'E|6||b|022120023140ot xx2424xx1324et x79999x12222bt',
    'E|m6||b|022020012030ot xx2423xx1423et x79989x13324bt',
    'E|9||b|020102020103oc x76777x21333bt',
    'E|m9||b|020002010002oc x75777x21333bt',
    'E|maj9||b|021102031204ot x7687xx2143xet',
    'E|add9||b|022102023104os x7647xx3214xet cbxbcx31x24xes',
    'E|madd9||b|022002012003ot xx2002xx1002os x75x77x21x34es',
    'E|sus2||b|xx2452xx1342et x79977x13411bt',
    'E|sus4||b|022200011100oc xx2455xx1234et x799a7x12341bt',
    'E|7sus4||b|020200010200oc xx2435xx1324et x797a7x13141bt',
    'E|dim||b|xx2353xx1243et x7898xx1243xet',
    'E|dim7||b|012020012030os x7868xx2314xet cabxbx412x3xes',
    'E|m7b5||b|xx2333xx1234et x7878xx1324xet',
    'E|aug||b|032110043120ot x7a998x14332bt',
    'E|mmaj7||b|021000021000ot x79887x14231bt',
    'E|5||b|022xxx012xxxot xx245xxx134xet x799xxx134xxet',
    'E|11||e|000100000100os 000404000102os x77777x11111bs',
    'E|m11||e|000000000000os 000003000001os x77787x11121bs',
    'E|13||e|020120020130ot 040404010203os x79799x12134bs',
    'E|7b9||e|020101030102ot xx2131xx3142es x76767x21314bs',
    'E|7#9||e|022133023144ot 0x00040x0001os x76787x21343bs',
    'E|7b5||e|010130010230os xx2334xx1234es x767x6x314x2es',
    'E|7#5||e|030110030120ot xx2534xx1423es x767x8x213x4es',
    'E|69||e|02x12202x134os 044404012304os x76677x21134bs',
    'E|maj7#11||e|011100011100os xx2344xx1234es x78897x12341bs',
    'E|maj13||e|021120031240os 044444011111os x79899x13244bs',
    'E|major|Ab|s|4x21004x2100sl 422400312400ss 4224xx3124xxss xx6454xx4132ss',
    'E|major|B|s|x22100x23100ss x224x4x123x4ss xx9997xx2341ss',
    'E|major|D|s|xx0100xx0100ss x5645xx2413xss ab999a241113ss',
    'E|major|Eb|s|xx1100xx1200ss x6645xx3412xss bb999b231114ss',
    'E|major|F#|s|222100234100ss xx4454xx1121ss x99997x22221ss',
    'E|minor|G|s|3x20002x1000sl 322000312000ss 3224xx3124xxss xx5453xx3241ss',
    'E|minor|B|s|x22000x12000sl x224x3x124x3ss xx9987xx3421ss',
    'E|minor|D|s|xx0000xx0000sl xx0030xx0010ss x5x453x3x241ss',
    'E|minor|Eb|s|xx1000xx1000ss x6545xx4213xss ba99xx4312xxss',
    'E|minor|C#|s|x42000x31000ss x424x3x314x2ss 9a9989242213ss',
    'E|7|Ab|s|420400310400ss 456454124131ss xx6757xx2314ss',
    'E|7|B|s|x20100x20100ss x2213xx2314xss 779797113141ss',
    'E|7|D|s|xx0100xx0100ss x5645xx2413xss ab999a241113ss',
    'E|m7|G|s|320000210000ss 322x3x312x4xss xx5757xx1324ss',
    'E|m7|B|s|x20000x10000ss x22x33x12x34ss 755757211314ss',
    'E|m7|D|s|xx0000xx0000ss xx0030xx0010ss x5x453x3x241ss',
    'E|m7|A|s|x00000x00000ss x00030x00010ss 555453333241ss',
    'E|maj7|Ab|s|422x40312x40ss 422444312444ss xb999bx31114ss',
    'E|maj7|B|s|x21100x31200ss x22444x11234ss 779897113241ss',
    'E|maj7|F#|s|221100341200ss 222444111234ss x9999bx11113ss',
    'E|(omit3)||o|022400012300os xx2400xx1300os x799x7x134x2es',
    'E|7(omit5)||o|0x01300x0130os xx2130xx2130os x7675xx3241xes',
    'E|7(omit3)||o|020400010300os xx2430xx1320os x7x757x2x314es',
    'E|m7(omit5)||o|xx2030xx1020os 0x00300x0010os x7575xx3142xes',
    'E|maj7(omit5)||o|0x11400x1240os xx2140xx2140os x768xxx213xxes',
    'E|maj7(omit3)||o|022440012340os xx2440xx1340os x798x7x143x2es',
    'E|add9(omit3)||o|024400013400os xx2402xx1302os x79977x13411bs',
    'E|6(omit5)||o|0x21200x2130os xx2120xx2130os x7665xx4231xes',
    'E|9(omit5)||o|0x01320x0132os xx2132xx2143es x7677xx2134xes',
    'E|m9(omit5)||o|0x00320x0021os xx2032xx1032os x7577xx2134xes',
    'E|maj9(omit5)||o|0x41400x3140os xx2142xx2143es x7687xx2143xes',
    'E|13(omit9)||o|020120020130os 040404010203os x79799x12134bs',
    'E|13(omit5)||o|0x01200x0120os x7x799x1x234es cbbbxa3222x1bs',
    'E|11(omit3)||o|000200000100os xx2230xx1230os x77777x11111bs',
    'F|major||b|133211134211bc xx3211xx4312ec x8aaa8x12341bt',
    'F|minor||b|133111134111bc xx3111xx3111el xx3564xx1342et x8aa98x13421bt',
    'F|7||b|131211131211bc xx3545xx1324et x8a8a8x13141bt',
    'F|m7||b|131111131111bt xx3544xx1423et x8a898x13121bt',
    'F|maj7||b|xx3210xx3210oc 132211142311bt xx3555xx1234et',
    'F|6||b|133231133241bt xx3535xx1324et x8aaaax12222bt',
    'F|m6||b|133131123141bt xx3534xx1423et x8aa9ax13324bt',
    'F|9||b|131213131214bt x87888x21333bt',
    'F|m9||b|131113131114bt x86888x21333bt',
    'F|maj9||b|132213132214bt x8798xx2143xet',
    'F|add9||b|103011104023os 1332x31332x4bs x8758xx3214xet',
    'F|madd9||b|133113123114bt xx3113xx3124es x86x88x21x34es',
    'F|sus2||b|xx3563xx1342et x8aa88x13411bt',
    'F|sus4||b|133311123411bt xx3566xx1234et x8aab8x12341bt',
    'F|7sus4||b|131311131411bt xx3546xx1324et x8a8b8x13141bt',
    'F|dim||b|xx3464xx1243et x89a9xx1243xet',
    'F|dim7||b|120101140203os 123131123141bs x8979xx2314xet',
    'F|m7b5||b|xx3444xx1234et x8989xx1324xet',
    'F|aug||b|143221143221bt x8baa9x14332bt',
    'F|mmaj7||b|132111132111bt x8a998x14231bt',
    'F|5||b|133xxx134xxxet xx356xxx134xet x8aaxxx134xxet',
    'F|11||e|101311102322os 111211111211bs xx3343xx1121es',
    'F|m11||e|111111111111bs xx3344xx1234es',
    'F|13||e|101031102043os 131231131241bt x8a8aax12134bs',
    'F|7b9||e|101x12102x34os 131212141213bt x87878x21314bs',
    'F|7#9||e|101111102222os 133244133244bt x87898x21343bs',
    'F|7b5||e|101201102403os xx3445xx1234es',
    'F|7#5||e|10122x10234xos 141221141231bt x878x9x213x4es',
    'F|69||e|100011100023os 13x23313x244bs xx3233xx2134es',
    'F|maj7#11||e|132200142300os xx3200xx2100os 122211123411bs',
    'F|maj13||e|100010100020os xx3230xx2130os 13223x13224xbs',
    'F|major|A|s|x03211x04312sl 5335xx3124xxss xx7565xx4132ss',
    'F|major|C|s|x33211x34211sl x3321xx3421xss xxaaa8xx2341ss',
    'F|major|Eb|s|xx1211xx1211ss x6756xx2413xss',
    'F|major|E|s|003210003210ss xx2211xx3412ss x7756xx3412xss',
    'F|major|G|s|303011304012ss 3x32113x4211sl 333211333211ss xx5565xx1121ss',
    'F|minor|Ab|s|4335xx3124xxss xx6564xx3241ss',
    'F|minor|C|s|x33111x34111ss xxaa98xx3421ss',
    'F|minor|Eb|s|xx1111xx1111ss x6x564x3x241ss',
    'F|minor|E|s|033110034120ss xx2111xx2111ss x7656xx4213xss',
    'F|minor|D|s|xx0111xx0111ss x535x4x314x2ss abaa9a242213ss',
    'F|7|A|s|x01211x01211ss 567565124131ss xx7868xx2314ss',
    'F|7|C|s|x31211x31211ss 88a8a8113141ss',
    'F|7|Eb|s|xx1211xx1211ss x6756xx2413xss',
    'F|m7|Ab|s|433x4x312x4xss xx6868xx1324ss',
    'F|m7|C|s|x31111x31111ss 866868211314ss',
    'F|m7|Eb|s|xx1111xx1111ss x6x564x3x241ss',
    'F|m7|Bb|s|x11111x11111ss 666564333241ss',
    'F|maj7|A|s|x03210x03210ss 533555312444ss xcaaacx31114ss',
    'F|maj7|C|s|x33210x34210ss x33555x11234ss 88a9a8113241ss',
    'F|maj7|G|s|3x32103x4210sl 303010304010ss 333555111234ss xaaaacx11113ss',
    'F|(omit3)||o|x8aax8x134x2es',
    'F|7(omit5)||o|1012x11024x3os xx3241xx3241es x8786xx3241xes',
    'F|7(omit3)||o|x8x868x2x314es',
    'F|m7(omit5)||o|xx3141xx3142es x8686xx3142xes',
    'F|maj7(omit5)||o|1022x01023x0os 1x22xx1x23xxes xx3255xx2134es',
    'F|maj7(omit3)||o|132x10143x20os x8a9x8x143x2es',
    'F|add9(omit3)||o|xx3011xx3012os 13301x13402xos 133x13133x24bs',
    'F|6(omit5)||o|100231100342os 1x323x1x324xes xx3231xx3241es',
    'F|9(omit5)||o|1010x11020x3os xx3243xx2143es x8788xx2134xes',
    'F|m9(omit5)||o|xx3143xx2143es x8688xx2134xes',
    'F|maj9(omit5)||o|1020x01020x0os xx3253xx2143es x8798xx2143xes',
    'F|13(omit9)||o|10123x10234xos 131231131241bs x8a8aax12134bs',
    'F|13(omit5)||o|101031102043os x8x8aax1x234es',
    'F|11(omit3)||o|111013111023os 111311111311bs xx3343xx1121es',
    'F#|major||b|244322134211bt xx4676xx1243et x9bbb9x12341bt',
    'F#|minor||b|244222134111bc xx4222xx3111el xx4675xx1342et x9bba9x13421bt',
    'F#|7||b|242322131211bt xx4656xx1324et x9b9b9x13141bt',
    'F#|m7||b|242222131111bt xx4655xx1423et x9b9a9x13121bt',
    'F#|maj7||b|243322142311bt xx4666xx1234et x9bab9x13241bt',
    'F#|6||b|244342133241bt xx4646xx1324et x9bbbbx12222bt',
    'F#|m6||b|244242123141bt xx4645xx1423et x9bbabx13324bt',
    'F#|9||b|242324131214bt x98999x21333bt',
    'F#|m9||b|242224131114bt x97999x21333bt',
    'F#|maj9||b|243324132214bt x98a9xx2143xet',
    'F#|add9||b|21x12x31x24xes xx4324xx3214es x9869xx3214xet',
    'F#|madd9||b|20x12220x134os 244224123114bt x97x99x21x34es',
    'F#|sus2||b|xx4674xx1342et x9bb99x13411bt',
    'F#|sus4||b|244422123411bt xx4677xx1234et x9bbc9x12341bt',
    'F#|7sus4||b|242422131411bt xx4657xx1324et x9b9c9x13141bt',
    'F#|dim||b|xx4575xx1243et x9abaxx1243xet',
    'F#|dim7||b|20121x30142xos 234242123141bs x9a8axx2314xet',
    'F#|m7b5||b|xx4555xx1234et x9a9axx1324xet',
    'F#|aug||b|254332143221bt x9cbbax14332bt',
    'F#|mmaj7||b|243222132111bt x9baa9x14231bt',
    'F#|5||b|244xxx134xxxet xx467xxx134xet x9bbxxx134xxet',
    'F#|11||e|212100314200os 222322111211bs xx4454xx1121es',
    'F#|m11||e|202100203100os 222222111111bs xx4455xx1234es',
    'F#|13||e|211120211130os 242342131241bt x9b9bbx12134bs',
    'F#|7b9||e|212020213040os 242323141213bt x98989x21314bs',
    'F#|7#9||e|202320102430os 244355133244bt x989a9x21343bs',
    'F#|7b5||e|212x10314x20os xx4556xx1234es',
    'F#|7#5||e|210330210340os 252332141231bt x989xax213x4es',
    'F#|69||e|211122211134bs xx4344xx2134es',
    'F#|maj7#11||e|233321244431bs xx4566xx1234es',
    'F#|maj13||e|211121211131bs x9babbx13244bs',
    'F#|major|Bb|s|x1x322x1x423ss xx8676xx4132ss',
    'F#|major|C#|s|x4432xx3421xss xxbbb9xx2341ss',
    'F#|major|E|s|012322012322ss xx2322xx1211ss x7867xx2413xss',
    'F#|major|F|s|xx3322xx3412ss x8867xx3412xss',
    'F#|major|Ab|s|444322333211ss xx6676xx1121ss',
    'F#|minor|A|s|x0x222x0x111ss 5446xx3124xxss xx7675xx3241ss',
    'F#|minor|C#|s|x44222x34111ss xxbba9xx3421ss',
    'F#|minor|E|s|002222001111ss xx2222xx1111ss x7x675x3x241ss',
    'F#|minor|F|s|103222103222ss 1x32221x3222ss xx3222xx2111ss',
    'F#|minor|Eb|s|xx1222xx1234ss x646x5x314x2ss',
    'F#|7|Bb|s|x12322x12322ss 678676124131ss',
    'F#|7|C#|s|x42322x31211ss 99b9b9113141ss',
    'F#|7|E|s|012322012322ss xx2322xx1211ss x7867xx2413xss',
    'F#|m7|A|s|x02222x01111ss 544x5x312x4xss xx7979xx1324ss',
    'F#|m7|C#|s|x42222x31111ss 977979211314ss',
    'F#|m7|E|s|002222001111ss xx2222xx1111ss x7x675x3x241ss',
    'F#|m7|B|s|x22202x12304ss x22222x11111ss 777675333241ss',
    'F#|maj7|Bb|s|x13x22x14x23ss 644666312444ss',
    'F#|maj7|C#|s|x433x2x423x1ss 99bab9113241ss',
    'F#|maj7|Ab|s|414121314121ss 444666111234ss',
    'F#|(omit3)||o|x9bbx9x134x2es',
    'F#|7(omit5)||o|2123x02134x0os 2123xx2134xxes x9897xx3241xes',
    'F#|7(omit3)||o|x9x979x2x314es',
    'F#|m7(omit5)||o|2022x01023x0os xx4252xx3142es x9797xx3142xes',
    'F#|maj7(omit5)||o|2133xx2134xxes xx4366xx2134es',
    'F#|maj7(omit3)||o|x9bax9x143x2es',
    'F#|add9(omit3)||o|244x24133x24bs x9bb99x13411bs',
    'F#|6(omit5)||o|2113xx3124xxes xx4342xx3241es',
    'F#|9(omit5)||o|2121x03142x0os 2121xx3142xxes xx4354xx2143es',
    'F#|m9(omit5)||o|2021x02031x0os xx4254xx2143es x9799xx2134xes',
    'F#|maj9(omit5)||o|x98a9xx2143xes',
    'F#|13(omit9)||o|211x20312x40os 242342131241bs x9b9bbx12134bs',
    'F#|13(omit5)||o|2111x02111x0os x9x9bbx1x234es',
    'F#|11(omit3)||o|222100234100os 222422111311bs xx4454xx1121es',
    'G|major||b|320003210003oc 320033210034ol 355433134211bt xx5787xx1243et',
    'G|minor||b|355333134111bc xx5333xx3111el xx5786xx1342et',
    'G|7||b|320001320001oc 353433131211bt xx5767xx1324et',
    'G|m7||b|353333131111bt xx5766xx1423et',
    'G|maj7||b|320002310002oc 354433142311bt xx5777xx1234et',
    'G|6||b|355453133241bt xx5757xx1324et',
    'G|m6||b|355353123141bt xx5756xx1423et',
    'G|9||b|353435131214bt xa9aaax21333bt',
    'G|m9||b|353335131114bt xa8aaax21333bt',
    'G|maj9||b|354435132214bt xa9baxx2143xet',
    'G|add9||b|300203200103oc xa97axx3214xet',
    'G|madd9||b|300333100234os 355335123114bt xa8xaax21x34es',
    'G|sus2||b|300033100023os 355x35133x24bs xx5785xx1342et',
    'G|sus4||b|330013230014oc 355533123411bt xx5788xx1234et',
    'G|7sus4||b|353533131411bt xx5768xx1324et',
    'G|dim||b|31x02331x024os xx5686xx1243et',
    'G|dim7||b|312020412030os 345353123141bs xab9bxx2314xet',
    'G|m7b5||b|31302x31402xos 343323242213bs xx5666xx1234et',
    'G|aug||b|321003321004os 365443143221bt xa988xx4312xes',
    'G|mmaj7||b|310032310042os 354333132111bt xacbbxx1423xes',
    'G|5||b|355xxx134xxxet xx578xxx134xet',
    'G|11||e|300011300012os 333433111211bs xx5565xx1121es',
    'G|m11||e|300311300412os 333333111111bs xx5566xx1234es',
    'G|13||e|303000102000os 353453131241bt xacaccx12134bs',
    'G|7b9||e|320101430102os 353434141213bt xa9a9ax21314bs',
    'G|7#9||e|310001310002os 355466133244bt xa9abax21343bs',
    'G|7b5||e|343003142003os xx5667xx1234es',
    'G|7#5||e|321001431002os 363443141231bt xa9axbx213x4es',
    'G|69||e|300000100000os 322233211134bs xx5455xx2134es',
    'G|maj7#11||e|340002230001os 344432244431bs xx5677xx1234es',
    'G|maj13||e|304000102000os 322232211131bs xacbccx13244bs',
    'G|major|B|s|x20003x10002sl x2000xx1000xss x2x433x1x423ss xx9787xx4132ss',
    'G|major|D|s|xx0003xx0001sl x5543xx3421xss xxcccaxx2341ss',
    'G|major|F|s|1x00031x0003sl 12000x12000xss xx3433xx1211ss',
    'G|major|F#|s|2x00031x0002sl 22000x12000xss 224x33114x23ss xx4433xx3412ss',
    'G|major|A|s|x0000xx0000xss x00003x00001ss 555433333211ss',
    'G|minor|Bb|s|x10033x10034ss x1x333x1x234ss xx8786xx3241ss',
    'G|minor|D|s|xx0333xx0111ss x55333x34111ss xxccbaxx3421ss',
    'G|minor|F|s|110031120043ss 113333113333ss xx3333xx1111ss',
    'G|minor|F#|s|210032210043ss 21x33321x333ss xx4333xx2111ss',
    'G|minor|E|s|010030010030ss xx2333xx1234ss x757x6x314x2ss',
    'G|7|B|s|x20001x20001ss x23433x12322ss 789787124131ss',
    'G|7|D|s|xx0001xx0001ss x53433x31211ss aacaca113141ss',
    'G|7|F|s|12000x12000xss xx3433xx1211ss',
    'G|m7|Bb|s|x10031x10032ss x13333x12222ss xx8a8axx1324ss',
    'G|m7|D|s|x53333x31111ss a88a8a211314ss',
    'G|m7|F|s|110031120043ss 113333113333ss xx3333xx1111ss',
    'G|m7|C|s|x33333x11111ss 888786333241ss',
    'G|maj7|B|s|x20002x10002ss x24x33x14x23ss 755777312444ss',
    'G|maj7|D|s|xx0002xx0001ss x544x3x423x1ss aacbca113241ss',
    'G|maj7|A|s|x00002x00001ss 525232314121ss 555777111234ss',
    'G|(omit3)||o|3x00331x0023os xaccxax134x2es',
    'G|7(omit5)||o|323001324001os 3234xx2134xxes xa9a8xx3241xes',
    'G|7(omit3)||o|3x00313x0041os xaxa8ax2x314es',
    'G|m7(omit5)||o|3130x13140x2os xa8a8xx3142xes',
    'G|maj7(omit5)||o|324002314002os 3244xx2134xxes xx5477xx2134es',
    'G|maj7(omit3)||o|3x00322x0031os xacbxax143x2es',
    'G|add9(omit3)||o|300033100023os 355x35133x24bs xaccaax13411bs',
    'G|6(omit5)||o|322000312000os 3224xx3124xxes xx5453xx3241es',
    'G|9(omit5)||o|303001304001os 3232xx3142xxes xx5465xx2143es',
    'G|m9(omit5)||o|3033x12034x1os 3132xx3142xxes xa8aaxx2134xes',
    'G|maj9(omit5)||o|304002203001os xa9baxx2143xes',
    'G|13(omit9)||o|323000213000os 353453131241bs xacaccx12134bs',
    'G|13(omit5)||o|303000102000os 3222x13222x1bs xaxaccx1x234es',
    'G|11(omit3)||o|300011300012os 333533111311bs xx5565xx1121es',
    'Ab|major||b|466544134211bt xx6898xx1243et',
    'Ab|minor||b|466444134111bt xx6897xx1342et',
    'Ab|7||b|464544131211bt xx6878xx1324et',
    'Ab|m7||b|464444131111bt xx6877xx1423et',
    'Ab|maj7||b|465544142311bt xx6888xx1234et',
    'Ab|6||b|466564133241bt xx6868xx1324et',
    'Ab|m6||b|466464123141bt xx6867xx1423et',
    'Ab|9||b|464546131214bt xx6576xx2143es xbabbbx21333bs',
    'Ab|m9||b|464446131114bt xb9bbbx21333bt',
    'Ab|maj9||b|411113411113bs 465546132214bt xbacbbx21433bs',
    'Ab|add9||b|43x34x31x24xes xx6546xx3214es xba8bxx3214xet',
    'Ab|madd9||b|466446123114bt xx6446xx3124es xb9xbbx21x34es',
    'Ab|sus2||b|xx6344xx4123es 466x46133x24bs xx6896xx1342et',
    'Ab|sus4||b|466644123411bt xx6899xx1234et',
    'Ab|7sus4||b|464644131411bt xx6879xx1324et',
    'Ab|dim||b|42x43x31x42xes xx6797xx1243et xb9x9ax41x23es',
    'Ab|dim7||b|456464123141bs xx6767xx1324es',
    'Ab|m7b5||b|454434242213bs xx6777xx1234et xb9bxax314x2es',
    'Ab|aug||b|476554143221bt xx6554xx4231es xba99xx4312xes',
    'Ab|mmaj7||b|465444132111bt xx6887xx1342es xbxccbx1x342es',
    'Ab|5||b|466xxx134xxxet xx689xxx134xet',
    'Ab|11||e|444544111211bs xx6676xx1121es',
    'Ab|m11||e|444444111111bs xx6677xx1234es',
    'Ab|13||e|414111314111bs 464564131241bt',
    'Ab|7b9||e|464545141213bt xx6575xx3142es xbababx21314bs',
    'Ab|7#9||e|466577133244bt xx6577xx2134es xbabcbx21343bs',
    'Ab|7b5||e|434x3x314x2xes xx6778xx1234es',
    'Ab|7#5||e|474554141231bt xx6978xx1423es xbabxcx213x4es',
    'Ab|69||e|433344211134bs xx6566xx2134es',
    'Ab|maj7#11||e|455543244431bs xx6788xx1234es',
    'Ab|maj13||e|433343211131bs xx6563xx3241es',
    'Ab|major|C|s|x3111xx3111xss xxa898xx4132ss',
    'Ab|major|Eb|s|x6654xx3421xss bbax9x342x1xss',
    'Ab|major|F#|s|231112241113ss xx4544xx1211ss',
    'Ab|major|G|s|331113231114ss xx5544xx3412ss',
    'Ab|major|Bb|s|x1111xx1111xss 666544333211ss',
    'Ab|minor|B|s|x2110xx3120xss x2x444x1x234ss xx9897xx3241ss',
    'Ab|minor|Eb|s|x66444x34111ss bb9x9x341x2xss',
    'Ab|minor|F#|s|22110x34120xss 224444113333ss xx4444xx1111ss',
    'Ab|minor|G|s|32110x43120xss 32x44421x333ss xx5444xx2111ss',
    'Ab|minor|F|s|12110x12110xss xx3444xx1234ss',
    'Ab|7|C|s|x31112x31112ss 89a898124131ss',
    'Ab|7|Eb|s|xx1112xx1112ss x64544x31211ss',
    'Ab|7|F#|s|231112241113ss xx4544xx1211ss',
    'Ab|m7|B|s|x21102x31204ss x24444x12222ss xx9b9bxx1324ss',
    'Ab|m7|Eb|s|xx1102xx1203ss x64444x31111ss b99b9b211314ss',
    'Ab|m7|F#|s|22110x34120xss 224444113333ss xx4444xx1111ss',
    'Ab|m7|C#|s|x44444x11111ss 999897333241ss',
    'Ab|maj7|C|s|x31113x31114ss 866888312444ss',
    'Ab|maj7|Eb|s|xx1113xx1113ss x655x4x423x1ss',
    'Ab|maj7|Bb|s|x11113x11113ss 666888111234ss',
    'Ab|(omit3)||o|xbx89bx3x124es',
    'Ab|7(omit5)||o|4345xx2134xxes xbab9xx3241xes',
    'Ab|7(omit3)||o|xbxb9bx2x314es',
    'Ab|m7(omit5)||o|xb9b9xx3142xes',
    'Ab|maj7(omit5)||o|4355xx2134xxes xx6588xx2134es',
    'Ab|maj7(omit3)||o|4x11433x1142bs',
    'Ab|add9(omit3)||o|xx6344xx4123es 466x46133x24bs',
    'Ab|6(omit5)||o|4335xx3124xxes xx6564xx3241es',
    'Ab|9(omit5)||o|4343xx3142xxes xx6576xx2143es',
    'Ab|m9(omit5)||o|4243xx3142xxes xb9bbxx2134xes',
    'Ab|maj9(omit5)||o|xbacbxx2143xes',
    'Ab|13(omit9)||o|434111324111bs 464564131241bs',
    'Ab|13(omit5)||o|4333x23222x1bs',
    'Ab|11(omit3)||o|444644111311bs xx6676xx1121es',
    'A|major||b|x02220x01110oc 577655134211bt xx79a9xx1243et',
    'A|minor||b|x02210x02310oc 577555134111bt xx79a8xx1342et',
    'A|7||b|x02020x01020oc 575655131211bt xx7989xx1324et',
    'A|m7||b|x02010x02010oc 575555131111bt xx7988xx1423et',
    'A|maj7||b|x02120x02130oc 576655142311bt xx7999xx1234et',
    'A|6||b|x02222x01111oc 577675133241bt xx7979xx1324et',
    'A|m6||b|x02212x02314ot 577575123141bt xx7978xx1423et',
    'A|9||b|x02423x01423ot 575657131214bt',
    'A|m9||b|x02413x02413os 575557131114bt xcacccx21333bs',
    'A|maj9||b|x02424x01324os 522224411113bs 576657132214bt',
    'A|add9||b|x02420x01320oc xcb9cxx3214xet',
    'A|madd9||b|x02410x02410os 577557123114bt xcaxccx21x34es',
    'A|sus2||b|x02200x01200oc xx79a7xx1342et',
    'A|sus4||b|x02230x01230oc 577755123411bt xx79aaxx1234et',
    'A|7sus4||b|x02030x01020oc 575755131411bt xx798axx1324et',
    'A|dim||b|x0121xx0132xot xx78a8xx1243et',
    'A|dim7||b|x01212x01324os 567575123141bs xx7878xx1324es',
    'A|m7b5||b|x0101xx0102xot xx7888xx1234et',
    'A|aug||b|x03221x04231ot 587665143221bt',
    'A|mmaj7||b|x02110x03120ot 576555132111bt',
    'A|5||b|x022xxx012xxot 577xxx134xxxet xx79axxx134xet',
    'A|11||e|x00000x00000os x00003x00001os 555655111211bs',
    'A|m11||e|x00010x00010os 555553222221bs xx7788xx1234es',
    'A|13||e|x04020x03010os 525222314111bs 575675131241bt',
    'A|7b9||e|x02323x01324os 575656141213bt xcbcbcx21314bs',
    'A|7#9||e|532223421113bs 577688133244bt xx7688xx2134es',
    'A|7b5||e|x01023x01023os xx7889xx1234es',
    'A|7#5||e|x03021x03021os 5x32234x2113bs 585665141231bt',
    'A|69||e|x04420x03410os 544455211134bs xx7677xx2134es',
    'A|maj7#11||e|x01120x01230os 566654244431bs xx7899xx1234es',
    'A|maj13||e|x02122x02134os 544454211131bs xx7674xx3241es',
    'A|major|C#|s|x42220x31110ss x4222xx3111xsl xxb9a9xx4132ss',
    'A|major|E|s|002220001110sl xx2220xx1110ss x7765xx3421xss',
    'A|major|G|s|302020301020ss 342223241113ss xx5655xx1211ss',
    'A|major|Ab|s|402220301110ss 442224231114ss xx6655xx3412ss',
    'A|major|B|s|x22220x11110ss x2222xx1111xss 777655333211ss',
    'A|minor|C|s|x32210x42310ss x3221xx4231xss xxa9a8xx3241ss',
    'A|minor|E|s|002210002310ss xx2210xx2310ss x77555x34111ss',
    'A|minor|G|s|3x22104x2310sl 302010302010ss 335555113333ss xx5555xx1111ss',
    'A|minor|Ab|s|4322x04312x0ss 43x55521x333ss xx6555xx2111ss',
    'A|minor|F#|s|2x22102x3410sl 202210203410ss 232212242213ss xx4555xx1234ss',
    'A|7|C#|s|x42223x31112ss 9ab9a9124131ss',
    'A|7|E|s|002020001020ss xx2223xx1112ss x75655x31211ss',
    'A|7|G|s|302020301020ss 342223241113ss xx5655xx1211ss',
    'A|m7|C|s|x35555x12222ss xxacacxx1324ss',
    'A|m7|E|s|002010002010ss xx2213xx2314ss x75555x31111ss',
    'A|m7|G|s|302010302010ss 335555113333ss xx5555xx1111ss',
    'A|m7|D|s|xx0213xx0213ss x55555x11111ss aaa9a8333241ss',
    'A|maj7|C#|s|x42224x31114ss 977999312444ss',
    'A|maj7|E|s|002120002130ss xx2224xx1113ss x766x5x423x1ss',
    'A|maj7|B|s|x22224x11113ss 777999111234ss',
    'A|(omit3)||o|x022x0x012x0os xcx9acx3x124es',
    'A|7(omit5)||o|x0x023x0x012os 5456xx2134xxes xcbcaxx3241xes',
    'A|7(omit3)||o|x020x0x010x0os xcxcacx2x314es',
    'A|m7(omit5)||o|x0x013x0x013os xcacaxx3142xes',
    'A|maj7(omit5)||o|x0x224x0x123os 5466xx2134xxes xx7699xx2134es',
    'A|maj7(omit3)||o|x021x0x021x0os 5x22543x1142bs',
    'A|add9(omit3)||o|x02200x01200os xx7455xx4123es 577x57133x24bs',
    'A|6(omit5)||o|x04222x03111os 5446xx3124xxes xx7675xx3241es',
    'A|9(omit5)||o|x0x423x0x312os 5454x33242x1bs xx7687xx2143es',
    'A|m9(omit5)||o|x0x413x0x413os 5354xx3142xxes xcaccxx2134xes',
    'A|maj9(omit5)||o|x0x424x0x314os xx7697xx2143es',
    'A|13(omit9)||o|x04020x03010os 545222324111bs 575675131241bs',
    'A|13(omit5)||o|x04022x03012os 5444x33222x1bs',
    'A|11(omit3)||o|x00000x00000os x00030x00010os 555755111311bs',
    'Bb|major||b|x13331x12341bt 688766134211bt xx8abaxx1243et',
    'Bb|minor||b|x13321x13421bt 688666134111bt xx8ab9xx1342et',
    'Bb|7||b|x13131x13141bt 686766131211bt xx8a9axx1324et',
    'Bb|m7||b|x13121x13121bt 686666131111bt xx8a99xx1423et',
    'Bb|maj7||b|x13231x13241bt 687766142311bt xx8aaaxx1234et',
    'Bb|6||b|x13333x12222bt 688786133241bt xx8a8axx1324et',
    'Bb|m6||b|x13323x13324bt 688686123141bt xx8a89xx1423et',
    'Bb|9||b|x10111x10234ot 686768131214bt',
    'Bb|m9||b|636666314444bs 686668131114bt xx8698xx2143es',
    'Bb|maj9||b|x1021xx1032xot 687768132214bt',
    'Bb|add9||b|x10311x10423os 65x56x31x24xes xx8768xx3214es',
    'Bb|madd9||b|63x66631x444bs 688668123114bt xx8668xx3124es',
    'Bb|sus2||b|x13311x13411bt xx8ab8xx1342et',
    'Bb|sus4||b|x13341x12341bt 688866123411bt xx8abbxx1234et',
    'Bb|7sus4||b|x13141x13141bt 686866131411bt xx8a9bxx1324et',
    'Bb|dim||b|x1232xx1243xet xx89b9xx1243et',
    'Bb|dim7||b|x1202xx1203xot x12x23x12x34es 678686123141bs',
    'Bb|m7b5||b|x1212xx1324xet xx8999xx1234et',
    'Bb|aug||b|x14332x14332bt 698776143221bt',
    'Bb|mmaj7||b|x13221x14231bt 687666132111bt',
    'Bb|5||b|x133xxx134xxet 688xxx134xxxet xx8abxxx134xet',
    'Bb|11||e|x11111x11111bs 666766111211bs',
    'Bb|m11||e|x11121x11121bs 666664222221bs',
    'Bb|13||e|x10113x10234os x13133x12134bs 686786131241bt',
    'Bb|7b9||e|x10101x10203os x13434x12324bs 686767141213bt',
    'Bb|7#9||e|x10121x10243os 643334421113bs 688799133244bt',
    'Bb|7b5||e|x10130x10230os x1213xx1324xes xx899axx1234es',
    'Bb|7#5||e|x10132x10243os x1x132x1x243es 696776141231bt',
    'Bb|69||e|x10011x10023os 655566211134bs xx8788xx2134es',
    'Bb|maj7#11||e|x13230x13240os x12231x12341bs 677765244431bs',
    'Bb|maj13||e|x10213x10324os x13233x13244bs 655565211131bs',
    'Bb|major|D|s|xx0331xx0341ss x5333xx3111xss xxcabaxx4132ss',
    'Bb|major|F|s|11033x12034xss xx3331xx2341sl 113331112341ss',
    'Bb|major|Ab|s|453334241113ss xx6766xx1211ss',
    'Bb|major|A|s|x00331x00341ss 553335231114ss xx7766xx3412ss',
    'Bb|major|C|s|x30311x30412ss x33331x22221ss 888766333211ss',
    'Bb|minor|C#|s|x4332xx4231xss xxbab9xx3241ss',
    'Bb|minor|F|s|113321113421ss xx3321xx3421ss',
    'Bb|minor|Ab|s|446666113333ss xx6666xx1111ss',
    'Bb|minor|A|s|x03321x03421ss 5433xx4312xxss xx7666xx2111ss',
    'Bb|minor|G|s|31302x31402xss 343323242213ss xx5666xx1234ss',
    'Bb|7|D|s|x53334x31112ss abcaba124131ss',
    'Bb|7|F|s|11013x12034xss 113131113141ss xx3334xx1112ss',
    'Bb|7|Ab|s|453334241113ss xx6766xx1211ss',
    'Bb|m7|C#|s|x46666x12222ss 988x9x312x4xss',
    'Bb|m7|F|s|113121113121ss xx3324xx2314ss',
    'Bb|m7|Ab|s|446666113333ss xx6666xx1111ss',
    'Bb|m7|Eb|s|x66666x11111ss bbbab9333241ss',
    'Bb|maj7|D|s|x53335x31114ss a88aaa312444ss',
    'Bb|maj7|F|s|100331100342ss 113231113241ss xx3335xx1113ss',
    'Bb|maj7|C|s|x33335x11113ss 888aaa111234ss',
    'Bb|(omit3)||o|x133x1x134x2es',
    'Bb|7(omit5)||o|x1013xx1023xos x1x13xx1x23xes 6567xx2134xxes',
    'Bb|7(omit3)||o|x131x1x142x3es',
    'Bb|m7(omit5)||o|x1x12xx1x23xes',
    'Bb|maj7(omit5)||o|x1023xx1023xos x1x23xx1x23xes 6577xx2134xxes',
    'Bb|maj7(omit3)||o|x132x1x143x2es',
    'Bb|add9(omit3)||o|x13311x13411bs 688x68133x24bs',
    'Bb|6(omit5)||o|x10033x10034os x1x333x1x234es xx8786xx3241es',
    'Bb|9(omit5)||o|x1011xx1023xos 6565x43242x1bs xx8798xx2143es',
    'Bb|m9(omit5)||o|6465xx3142xxes xx8698xx2143es',
    'Bb|maj9(omit5)||o|x1021xx1032xos xx87a8xx2143es',
    'Bb|13(omit9)||o|x10133x10234os x13133x12134bs 686786131241bs',
    'Bb|13(omit5)||o|x10113x10234os x1x133x1x234es 6555x43222x1bs',
    'Bb|11(omit3)||o|x11111x11111bs 666866111311bs',
    'B|major||b|x24442x12341bc 799877134211bt xx9bcbxx1243et',
    'B|minor||b|x24432x13421bc 799777134111bt xx9bcaxx1342et',
    'B|7||b|x21202x21304oc x24242x13141bt 797877131211bt',
    'B|m7||b|x20202x10203oc x24232x13121bt 797777131111bt',
    'B|maj7||b|x24342x13241bt 798877142311bt xx9bbbxx1234et',
    'B|6||b|x24444x12222bt 799897133241bt xx9b9bxx1324et',
    'B|m6||b|x24434x13324bt 799797123141bt xx9b9axx1423et',
    'B|9||b|x21222x21333bt 797879131214bt',
    'B|m9||b|x20222x10234ot 797779131114bt',
    'B|maj9||b|x2132xx2143xet 798879132214bt',
    'B|add9||b|x21x22x21x34es xx9879xx3214es',
    'B|madd9||b|x20x22x10x23os 74x77731x444bs 799779123114bt',
    'B|sus2||b|x24422x13411bt xx9bc9xx1342et',
    'B|sus4||b|x24452x12341bt 799977123411bt xx9bccxx1234et',
    'B|7sus4||b|x24252x13141bt 797977131411bt xx9bacxx1324et',
    'B|dim||b|x2343xx1243xet xx9acaxx1243et',
    'B|dim7||b|x20101x30102os x2313xx2314xet 789797123141bs',
    'B|m7b5||b|x2323xx1324xet xx9aaaxx1234et',
    'B|aug||b|x25443x14332bt 7a9887143221bt',
    'B|mmaj7||b|x24332x14231bt 798777132111bt',
    'B|5||b|x244xxx134xxet 799xxx134xxxet xx9bcxxx134xet',
    'B|11||e|x21200x21300os x22222x11111bs 777877111211bs',
    'B|m11||e|x20200x10200os x22232x11121bs 777775222221bs',
    'B|13||e|x24244x12134bs 747444314111bs 797897131241bt',
    'B|7b9||e|x21212x21314bs 797878141213bt xx98a8xx3142es',
    'B|7#9||e|x21232x21343bs 7998aa133244bt xx98aaxx2134es',
    'B|7b5||e|x21201x31402os x212x1x314x2es xx9aabxx1234es',
    'B|7#5||e|x21203x21304os x212x3x213x4es 7a7887141231bt',
    'B|69||e|x21122x21134bs 766677211134bs',
    'B|maj7#11||e|x21301x31402os x23342x12341bs 788876244431bs',
    'B|maj13||e|x24344x13244bs 766676211131bs',
    'B|major|Eb|s|x6444xx3111xss b99bxx3124xxss',
    'B|major|F#|s|221x02231x04ss xx4442xx2341sl 224442112341ss',
    'B|major|A|s|x01202x01203ss 564445241113ss xx7877xx1211ss',
    'B|major|Bb|s|x11302x12403ss 664446231114ss xx8877xx3412ss',
    'B|major|C#|s|x44442x22221ss 999877333211ss',
    'B|minor|D|s|xx0432xx0321sl x5443xx4231xss xxcbcaxx3241ss',
    'B|minor|F#|s|220x02120x03ss xx4432xx3421sl 224432113421ss',
    'B|minor|A|s|x00202x00102ss 557777113333ss xx7777xx1111ss',
    'B|minor|Bb|s|x10302x10302ss 6544xx4312xxss xx8777xx2111ss',
    'B|minor|Ab|s|454434242213ss xx6777xx1234ss',
    'B|7|Eb|s|xx1202xx1203ss x64445x31112ss b99xax412x3xss',
    'B|7|F#|s|201202201304ss 224242113141ss xx4445xx1112ss',
    'B|7|A|s|x01202x01203ss 564445241113ss xx7877xx1211ss',
    'B|m7|D|s|xx0202xx0102ss x57777x12222ss a99xax312x4xss',
    'B|m7|F#|s|200202100203ss 224232113121ss xx4435xx2314ss',
    'B|m7|A|s|x00202x00102ss 557777113333ss xx7777xx1111ss',
    'B|m7|E|s|000200000100ss x77777x11111ss cccbca333241ss',
    'B|maj7|Eb|s|xx1302xx1302ss x64446x31114ss b99bbb312444ss',
    'B|maj7|F#|s|21130x31240xss 224342113241ss xx4446xx1113ss',
    'B|maj7|C#|s|x44446x11113ss 999bbb111234ss',
    'B|(omit3)||o|x244x2x134x2es',
    'B|7(omit5)||o|x2120xx2130xos x212xxx213xxes 7678xx2134xxes',
    'B|7(omit3)||o|x2x202x1x203os x242x2x142x3es',
    'B|m7(omit5)||o|x2020xx1020xos x2x23xx1x23xes',
    'B|maj7(omit5)||o|x2130xx2130xos x213xxx213xxes 7688xx2134xxes',
    'B|maj7(omit3)||o|x2x302x1x302os x243x2x143x2es',
    'B|add9(omit3)||o|x24422x13411bs 799x79133x24bs',
    'B|6(omit5)||o|x2110xx3120xos x2x444x1x234es xx9897xx3241es',
    'B|9(omit5)||o|x2122xx2134xes xx98a9xx2143es',
    'B|m9(omit5)||o|x2022xx1023xos 7576xx3142xxes xx97a9xx2143es',
    'B|maj9(omit5)||o|x2132xx2143xes',
    'B|13(omit9)||o|x24244x12134bs 797897131241bs',
    'B|13(omit5)||o|x2x244x1x234es 7666x53222x1bs',
    'B|11(omit3)||o|x22200x11100os x22222x11111bs 777977111311bs',
    'C|9sus4||e|x30311x30412os x33333x11111bs 888786333241bs',
    'C#|9sus4||e|x44444x11111bs 999897333241bs',
    'D|9sus4||e|xx0010xx0010os x55555x11111bs aaa9a8333241bs',
    'Eb|9sus4||e|xx1121xx1121es x66666x11111bs',
    'E|9sus4||e|000202000102os xx2232xx1121es x77777x11111bs',
    'F|9sus4||e|111013111023os 111313111314bs xx3343xx1121es',
    'F#|9sus4||e|222100234100os 222424111314bs xx4454xx1121es',
    'G|9sus4||e|300011300012os 333535111314bs xx5565xx1121es',
    'Ab|9sus4||e|444646111314bs xx6676xx1121es',
    'A|9sus4||e|x00000x00000os x00003x00001os 555453333241bs',
    'Bb|9sus4||e|x11111x11111bs 666564333241bs',
    'B|9sus4||e|x22220x11110os x22222x11111bs 777675333241bs',
)
# <<< 按法資料

FRET_CODE = "0123456789abcdefghij"
KIND_CODE = {"o": "open", "b": "barre", "e": "easy", "s": "slash"}
SOURCE_CODE = {"c": "curated-seed", "t": "shape-template", "s": "search", "l": "legacy"}
TIER_CODE = {"b": "basic", "e": "extended", "s": "slash", "o": "omit"}
SHOWN_SEARCH = 2            # 搜尋排出來的按法：圖片只給前 2 條，其他的【待實測】（資料裡有、/data 也有）
KIND_LABEL = {"open": "開放", "barre": "橫按", "easy": "簡易"}


def _decode(tok):
    return {"frets": tuple(None if c == "x" else FRET_CODE.index(c) for c in tok[:6]),
            "fingers": tuple(None if c == "x" else int(c) for c in tok[6:12]),
            "kind": KIND_CODE[tok[12]], "source": SOURCE_CODE[tok[13]]}


def all_chords():
    """資料裡的每個和弦：((根音, 種類, 低音或 None), (層, (按法, …)))。每次都解出新的（模組層級不放會變的東西）。"""
    for row in CHORD_ROWS:
        root, quality, bass, tier, vs = row.split("|")
        yield (note_pc(root), quality, note_pc(bass) if bass else None), (TIER_CODE[tier],
                                                                           tuple(_decode(t) for t in vs.split()))


def tones_of(frets):
    """每條有彈的弦的音高（0..11），由低到高。"""
    return [(STRING_PC[i] + f) % 12 for i, f in enumerate(frets) if f is not None]


def _must(root, quality, bass=None):
    """一定要有的音：MUST 有寫的照寫的；其他＝和弦的每個音，只有完全五度可以省（吉他上常省）；強力和弦就是根音＋五度；
    斜線和弦再加低音。"""
    ivs = QUAL[quality][2]
    if quality in MUST:
        must = {(root + iv) % 12 for iv in MUST[quality]}
    else:
        must = {(root + iv) % 12 for iv in ivs if iv != 7 or len(ivs) <= 2}
    if bass is not None:
        must.add(bass % 12)
    return must


def _any_of_ok(root, quality, got):
    return all({(root + iv) % 12 for iv in group} & set(got) for group in ANY_OF.get(quality, ()))


def analyze(root, quality, frets, bass=None):
    """這個按法彈出來是不是這個和弦：每個音都在和弦裡、該有的音都在、最低音對（斜線和弦＝低音）。"""
    want = set((root + iv) % 12 for iv in QUAL[quality][2])
    got = tones_of(frets)
    if not got:
        return False
    must = _must(root, quality)
    lowest = got[0]
    low_ok = lowest == (bass if bass is not None else root) % 12
    if bass is not None:
        want.add(bass % 12)
    return set(got) <= want and must <= set(got) and low_ok and _any_of_ok(root, quality, got)


def _spread(order, low, first):
    """照格數由低到高給手指（從 first 號開始）：一根手指管一格（離最低那格 3 格＝小指）；排不下時容許相鄰手指差 2 格；
    還排不下（要五根手指、或兩指之間要撐 3 格以上）回 None。"""
    for relax in (0, 1):
        out, prev = [], first - 1
        for f in order:
            k = max(prev + 1, f - low + 1 - relax)
            out.append(k)
            prev = k
        if out and out[-1] <= 4:
            return out
    return None


def fresh_fingers(frets):
    """依格數由低到高給 1～4 指（手指跟著格數走：差 3 格的用小指，不用中指硬撐）；超過 4 個音時，最低那格用食指橫按。
    排不出來回 None。"""
    notes = sorted(((f, i) for i, f in enumerate(frets) if f is not None and f > 0))
    fingers = [None if f is None else 0 for f in frets]
    if not notes:
        return tuple(fingers)
    low = notes[0][0]
    if len(notes) <= 4:
        got = _spread([f for f, _ in notes], low, 1)
        plain = None
        if got is not None:
            plain = list(fingers)
            for k, (_, i) in zip(got, notes):
                plain[i] = k
            plain = tuple(plain)
            if not stretched(frets, plain):
                return plain
        barre = _barre_fingers(frets, notes, low, fingers)        # 撐太開：最低那格改食指橫按試試
        return barre if barre is not None and (plain is None or not stretched(frets, barre)) else plain
    return _barre_fingers(frets, notes, low, fingers)


def stretched(frets, fingers):
    """兩根手指之間要撐的格數比手指差多 2 以上（例如食指第 1 格、中指第 4 格）＝撐太開。"""
    at = {}
    for f, k in zip(frets, fingers):
        if f and k:
            at.setdefault(k, []).append(f)
    return any(max(at[b]) - min(at[a]) > (b - a) + 1 for a in at for b in at if a < b)


def _barre_fingers(frets, notes, low, fingers):
    fingers = list(fingers)
    lows = [i for f, i in notes if f == low]
    rest = sorted((i for f, i in notes if f > low), key=lambda i: (frets[i], i))
    if len(lows) < 2 or len(rest) > 3 or any(frets[i] in (0, None) or frets[i] < low
                                              for i in range(min(lows), max(lows) + 1)):
        return None
    got = _spread([frets[i] for i in rest], low, 2)
    if got is None:
        return None
    for i in lows:
        fingers[i] = 1
    for k, i in zip(got, rest):
        fingers[i] = k
    return tuple(fingers)


def span_of(frets):
    """按的格子從最低到最高跨幾格（1＝同一格）；沒按的回 0。"""
    pressed = [f for f in frets if f]
    return max(pressed) - min(pressed) + 1 if pressed else 0


def _is_barre(fingers):
    return any(k and sum(1 for x in fingers if x == k) > 1 for k in set(fingers))


def short_label(v):
    """圖說上的短標籤：開放／橫按／簡易（斜線和弦照手型判斷）。"""
    if v["kind"] in KIND_LABEL:
        return KIND_LABEL[v["kind"]]
    pressed = [f for f in v["frets"] if f]
    if 0 in v["frets"] and (not pressed or max(pressed) <= 5):
        return "開放"
    return "橫按" if _is_barre(v["fingers"]) else "簡易"


def _shown(vs):
    """圖片 UI 給看的：教科書／手型／舊版收錄的全部，搜尋排出來的只給前 SHOWN_SEARCH 條。"""
    out, n = [], 0
    for v in vs:
        if v["source"] == "search":
            n += 1
            if n > SHOWN_SEARCH:
                continue
        out.append(v)
    return out


def chord_row(root, quality, bass=None):
    """資料裡的一個和弦：(層, 按法) 或 None。"""
    root %= 12
    if bass is not None and bass % 12 == root:
        bass = None
    head = f"{NEUTRAL[root]}|{quality}|{'' if bass is None else NEUTRAL[bass % 12]}|"
    for row in CHORD_ROWS:
        if row.startswith(head):
            tier, vs = row[len(head):].split("|")
            return TIER_CODE[tier], tuple(_decode(t) for t in vs.split())
    return None


def voicings(root, quality, bass=None, everything=False):
    """這個和弦的按法，最推薦的在前。每個 {frets, fingers, kind, source, label}；
    kind：open／barre／easy／slash（資料裡的）、approx（斜線和弦找不到：先彈原本的和弦）。
    資料裡沒有的（例如 C/F#、C9sus4）照規則在指板上找（source＝auto，音一定對）。everything＝連【待實測】的也給。"""
    root %= 12
    if bass is not None and bass % 12 == root:
        bass = None
    row = chord_row(root, quality, bass)
    if row:
        vs = row[1] if everything else _shown(row[1])
        return [dict(v, label=short_label(v)) for v in vs]
    out = []
    for v in search(root, quality, bass, limit=2):
        kind = "slash" if bass is not None else ("barre" if _is_barre(v["fingers"]) else
                                                 "open" if 0 in v["frets"] else "easy")
        out.append(dict(v, kind=kind, source="auto", label="自動"))
    if not out and bass is not None:
        base = voicings(root, quality)
        if base:
            out.append(dict(base[0], kind="approx", source="approx", label=f"先彈 {std_name(root, quality)}"))
    return out


def search(root, quality, bass=None, windows=range(0, 10), limit=3):
    """在指板上找按法：最低的弦（第6、5、4弦）彈低音（沒給＝根音），其他弦只彈和弦裡的音、四格以內、
    最多一條中間的弦不彈、手指排得開。分數越低越好按（手指少、把位低、空弦多、響的弦多）。"""
    root %= 12
    allowed = {(root + iv) % 12 for iv in QUAL[quality][2]}
    low_pc = root if bass is None else bass % 12
    if bass is not None:
        allowed.add(low_pc)
    must = _must(root, quality, bass)
    small = len(QUAL[quality][2]) <= 3
    found = {}
    for w in windows:
        lo, hi = max(1, w), max(1, w) + 3
        for s in range(3):
            base_opts = [f for f in ([0] if w <= 2 else []) + list(range(lo, hi + 1))
                         if (STRING_PC[s] + f) % 12 == low_pc]
            for bf in base_opts:
                bass_midi = STRING_MIDI[s] + bf
                opts = []
                for i in range(s + 1, 6):
                    o = [f for f in ([0] if w <= 2 else []) + list(range(lo, hi + 1))
                         if (STRING_PC[i] + f) % 12 in allowed and STRING_MIDI[i] + f > bass_midi]
                    opts.append(o + [None])

                def walk(i, acc, muted):
                    if i == 6:
                        frets = tuple([None] * s + [bf] + acc)
                        sounding = [f for f in frets if f is not None]
                        got = tones_of(frets)
                        if len(sounding) < max(3 if small else 4, len(must)) or not must <= set(got) \
                                or not _any_of_ok(root, quality, got):
                            return
                        if acc and acc[-1] is None and muted > 1:
                            return
                        fingers = fresh_fingers(frets)
                        if fingers is None or stretched(frets, fingers):
                            return
                        pressed = [f for f in frets if f]
                        n_fing = len({k for k in fingers if k})
                        barre = sum(1 for k in fingers if k == 1) >= 2
                        sounding_idx = [k for k, f in enumerate(frets) if f is not None]
                        pressed_idx = [k for k, f in enumerate(frets) if f]
                        between = sum(1 for k in sounding_idx if frets[k] == 0 and pressed_idx
                                      and min(pressed_idx) < k < max(pressed_idx))
                        score = (1.5 if span_of(frets) >= 4 else 0) + between * 1.5 - frets.count(0) * 0.3 + n_fing \
                            + (2 if barre else 0) + (min(pressed) * 0.6 if pressed and min(pressed) > 3 else 0) \
                            + (6 - len(sounding)) * 0.8 + muted * 1.5 + (0.5 if (root + 7) % 12 not in got
                                                                        and 7 in QUAL[quality][2] else 0)
                        if frets not in found or score < found[frets][0]:
                            found[frets] = (score, fingers)
                        return
                    for f in opts[i - s - 1]:
                        inner = f is None and i < 5
                        if inner and muted >= 1:
                            continue
                        walk(i + 1, acc + [f], muted + (1 if f is None else 0))

                walk(s + 1, [], 0)
    best = sorted(found.items(), key=lambda kv: kv[1][0])[:limit]
    return [{"frets": frets, "fingers": fingers} for frets, (score, fingers) in best]


def difficulty(ch, shift=0):
    """這個和弦（平移後）好不好按：0 開放、1 簡易／斜線、3 要橫按、4 沒有好按法。capo 建議用。"""
    vs = voicings(ch["root"] + shift, ch["quality"], None if ch["bass"] is None else ch["bass"] + shift)
    if not vs:
        return 4
    kinds = {v["kind"] for v in vs}
    if "open" in kinds:
        return 0
    if vs[0]["kind"] == "slash" and 0 in vs[0]["frets"]:
        return 0.5
    if "easy" in kinds or "slash" in kinds:
        return 1.5
    return 3


def frets_text(frets):
    """'x 0 2 2 1 0'（第6弦→第1弦）：只給經 AI 呼叫、或 channel 不收圖時的備用文字。"""
    return " ".join("x" if f is None else str(f) for f in frets)


def short_line(ch, v):
    """備用文字的一行（AI 看不到圖、channel 不收圖時）：名稱、按法（第6弦→第1弦）、短標籤。"""
    return f"{cell_name(ch, v)}：{frets_text(v['frets'])}（{v['label']}；第6弦→第1弦）"


TAB_PER_BLOCK = 6       # 文字 TAB 一段最多幾個和弦（太寬手機會折行）


def chord_tab(cells):
    """和弦圖的格子 → 文字版的和弦 TAB（等寬）：第1弦（e）在最上面、第6弦（E）在最下面，跟 /chord_arp 的 TAB 同一個方向；
    每個和弦一欄，x＝不彈、0＝空弦。下面每個和弦一行手指（食指／中指…第幾弦第幾格）。
    給經 AI 呼叫、或 channel 不收圖時用：AI 不用（也不准）自己照一行數字重排弦序。"""
    blocks = []
    for part in _chunks_of(list(cells), TAB_PER_BLOCK):
        cols = []
        for c in part:
            marks = ["x" if f is None else str(f) for f in c["frets"]]
            w = max(3, len(c["name"]), max(len(m) for m in marks) + 2)
            cols.append((c["name"], marks, w))
        head = "    " + "".join(" " + n.ljust(w) for n, _, w in cols)
        body = [f"{STRING_NAME[s]}({6 - s})" + "".join("|" + marks[s].center(w, "-") for _, marks, w in cols) + "|"
                for s in range(5, -1, -1)]
        blocks.append("\n".join([head.rstrip()] + body))
    fingers = [f"{c['name']}：{finger_text(c['frets'], c['fingers'])}" for c in cells]
    return "\n\n".join(blocks), "\n".join(fingers)


def chord_tab_reply(cells, note=""):
    """文字 TAB 的回覆：(Html：TAB 放 <pre> 等寬區塊, 純文字)。"""
    from isdtelekit.core.richtext import Html, esc
    tab, fingers = chord_tab(cells)
    head = (note + "\n") if note else ""
    return (Html(esc(head) + f"<pre>{esc(tab)}</pre>\n" + esc(fingers)),
            head + "```\n" + tab + "\n```\n" + fingers)


def finger_text(frets, fingers):
    """'食指第2弦第1格、中指第4弦第2格、無名指第3弦第2格'；全是空弦＝'全部空弦'。"""
    fingers = tuple(fingers or ()) if any(fingers or ()) else fresh_fingers(frets)
    if not fingers:
        return "（手指照和弦圖）"
    pos = {}
    for s, f in enumerate(frets):
        if f and fingers[s]:
            pos.setdefault(fingers[s], []).append((s, f))
    if not pos:
        return "全部空弦，左手不用按"
    out = []
    for k in sorted(pos):
        lst = pos[k]
        if len(lst) > 1:
            ss = [6 - s for s, _ in lst]
            out.append(f"{FINGER[k]}第{min(ss)}～{max(ss)}弦第{lst[0][1]}格（橫按）")
        else:
            out.append(f"{FINGER[k]}第{6 - lst[0][0]}弦第{lst[0][1]}格")
    return "、".join(out)


AI_TAB_NOTE = ("（給 AI：和弦圖已直接傳給使用者，通常不用再給文字。使用者要文字版時，把下面的 TAB 和手指原封不動貼在等寬區塊；"
               "第1弦 e 在最上面。不要自己重排弦序、改格數或另外編指法。）")


def cell_name(ch, v=None):
    """圖上寫的名稱＝圖上畫的那個和弦：平常照使用者寫的；用近似的（C7b13 先用 C7、找不到斜線按法先彈原和弦）寫實際畫的。"""
    if v is not None and v.get("kind") == "approx":
        return std_name(ch["root"], ch["quality"])
    if ch.get("approx"):
        return std_name(ch["root"], ch["quality"], ch["bass"])
    return own_name(ch)


def chord_spell(ch, pc, key=None):
    """在這個和弦裡怎麼寫音名：有調號照調號；根音寫成升記號（C#m7）就用升記號、降記號（Bbm）就用降記號；
    其他照以根音為主音的調（D 用 F#、F 用 Bb）。"""
    if key is not None:
        return spell(pc, key)
    txt = ch.get("root_txt") or spell(ch["root"])
    if "#" in txt[1:] or "♯" in txt[1:]:
        return SHARP[pc % 12]
    if "b" in txt[1:] or "♭" in txt[1:]:
        return FLAT[pc % 12]
    return spell(pc, (ch["root"], ch["quality"] in MINORISH or ch["quality"] in DIMISH))


def tone_names(ch, key=None):
    """和弦的組成音：'C E G B'（C#m7＝'C# E G# B'）。"""
    return " ".join(chord_spell(ch, ch["root"] + iv, key) for iv in QUAL[ch["quality"]][2])


# ── 最好按的按法、一個根音的全部、入門和弦、和弦進行 ─────────────────────────

def easiest(ch):
    """最好按的那個按法：開放 → 低把位（第 5 格以內）的簡易 → 有空弦的斜線 → 第一個。"""
    vs = voicings(ch["root"], ch["quality"], ch["bass"])
    if not vs:
        return None
    got = next((v for v in vs if v["kind"] == "open"), None) or next(
        (v for v in vs if v["kind"] == "easy" and max(f or 0 for f in v["frets"]) <= 5), None)
    if got:
        return got
    return next((v for v in vs if v["kind"] == "slash" and 0 in v["frets"]), vs[0])


def no_barre_slash(ch):
    """要橫按的和弦，有沒有低音換成五音的斜線和弦（四弦 Bm＝Bm/F#）可以不用橫按：回那個和弦的名稱或 None。"""
    if ch["bass"] is not None:
        return None
    fifth = (ch["root"] + 7) % 12
    row = chord_row(ch["root"], ch["quality"], fifth)
    if row and any(not _is_barre(v["fingers"]) and max(f or 0 for f in v["frets"]) <= 5 for v in _shown(row[1])):
        return std_name(ch["root"], ch["quality"], fifth)
    return None


ALL_QUALITIES = ("major", "minor", "7", "m7", "maj7", "sus2", "sus4", "add9")
BASIC = ("C", "G", "Am", "Em", "D", "A", "E", "Dm")      # 入門先練的開放和弦（「吉他和弦全書」入門和弦）
SLASH_COMMON = (3, 4, 7, 10)                             # 圖片 UI 列出來的斜線和弦：低音是三音、五音、降七音


def find_progression(key, pick):
    """調＋（編號或名稱的一部分，空的＝第一個）→ (名稱, [和弦])；找不到回 None。"""
    tonic, minor = key
    progs = PROGS_MINOR if minor else PROGS_MAJOR
    pick = (pick or "").strip()
    i = 0
    if pick:
        if pick.isdigit() and 1 <= int(pick) <= len(progs):
            i = int(pick) - 1
        else:
            i = next((k for k, (name, _) in enumerate(progs) if pick.lower() in name.lower()), None)
            if i is None:
                return None
    name, seq = progs[i]
    chords = key_chords(key)
    out = []
    for d in seq:
        if d == 7:                                                   # 小調的 V：借和聲小調的大三和弦
            out.append({"root": (tonic + 7) % 12, "suffix": "", "quality": "major", "bass": None, "approx": False})
        else:
            out.append(chords[d][1])
    return name, out


def progression_list(key):
    progs = PROGS_MINOR if key[1] else PROGS_MAJOR
    return "\n".join(f"{i}. {name}" for i, (name, _) in enumerate(progs, 1))


# ── 和弦圖（SVG＋PNG，同一份圖元畫兩次） ───────────────────────────────────────
# 樣子照「吉他和弦全書」的 renderChordSVG：直的六條弦（左＝第6弦）、橫的格線、琴枕粗線或「5fr」、上面 × 不彈／○ 空弦、
# 圓點（裡面是手指編號）、橫按畫成一條圓頭的棒子、根音的點是綠色。資料一律來自 voicings()（跟文字的按法是同一份）。
# 不靠任何外部套件：SVG 是字串；PNG 用自己的小點陣字型＋zlib 壓縮（Telegram／Discord 不收 SVG 照片）。

FRETS_SHOWN = 5
CELL_W, CELL_H = 136, 200
GRID_X, GRID_Y, STRING_GAP, FRET_GAP = 33, 60, 17, 21
INK, INK_SOFT, LINE, DOT, ROOT_DOT, PAPER, CARD = "#26221B", "#736B5A", "#B7A98A", "#8A4A22", "#3C6358", "#FFFFFF", "#FBF8F1"
PNG_SCALE = 2
MAX_DIAGRAMS = 8


def find_barres(frets, fingers):
    """橫按：同一根手指（通常是食指）在同一格按了兩條以上的弦，而且中間的弦都有按、都不比那一格低。
    回 [(格, 從哪條弦 index, 到哪條弦 index, 手指)]（index：0＝第6弦）。沒給手指＝用 fresh_fingers 排。"""
    if not fingers or not any(fingers):
        fingers = fresh_fingers(frets) or [None] * 6
    out = []
    for k in (1, 2, 3, 4):
        idx = [i for i in range(6) if fingers[i] == k and frets[i]]
        if len(idx) < 2 or len({frets[i] for i in idx}) != 1:
            continue
        f, lo, hi = frets[idx[0]], min(idx), max(idx)
        if all(frets[j] is not None and frets[j] >= f for j in range(lo, hi + 1)):
            out.append((f, lo, hi, k))
    return out


def base_fret(frets):
    """0＝從琴枕開始畫；不然是圖上第一格的格數（標「5fr」）。按的最高那格在第 5 格以內就從琴枕開始。"""
    pressed = [f for f in frets if f]
    if not pressed or max(pressed) <= FRETS_SHOWN:
        return 0
    return min(pressed)


def name_size(name):
    """和弦名稱的字級：長的名稱（Cmaj7(omit5)）縮小，才不會超出這一格。"""
    return 18 if len(name) <= 8 else max(10, int(18 * 8 / len(name)))


def diagram_shapes(name, frets, fingers, root=None, x0=0.0, y0=0.0, footer=None, notes=None):
    """一張和弦圖的圖元（座標以 CELL_W×CELL_H 為一格，x0／y0 是這格的左上角）。
    ("rect", x, y, w, h, 顏色)、("seg", x1, y1, x2, y2, 線寬, 顏色)（圓頭線段）、("circle", cx, cy, r, 填色或 None, 邊色, 邊寬)、
    ("text", x, y（基線）, 字, 字級, 顏色, 對齊 start／middle／end, 粗體)。
    圖上只有圖：名稱、弦、格、點、手指編號。notes＝每條弦彈到的音（6 個，None＝不彈），寫在每條弦正下方；
    footer＝圖下面置中的一行（ASCII；沒給就不寫，有 notes 時不寫）。"""
    if not fingers or not any(fingers):
        fingers = fresh_fingers(frets) or [None] * 6
    base = base_fret(frets)
    gx, gy = x0 + GRID_X, y0 + GRID_Y
    sx = [gx + i * STRING_GAP for i in range(6)]
    bottom = gy + FRETS_SHOWN * FRET_GAP
    shapes = [("rect", x0 + 3, y0 + 3, CELL_W - 6, CELL_H - 6, CARD),
              ("text", x0 + CELL_W / 2, y0 + 27, name, name_size(name), INK, "middle", True)]
    for i in range(6):
        shapes.append(("rect", sx[i] - 0.6, gy, 1.2, bottom - gy, LINE))
    for k in range(FRETS_SHOWN + 1):
        shapes.append(("rect", gx, gy + k * FRET_GAP - 0.5, sx[5] - gx, 1.0, LINE))
    if base == 0:
        shapes.append(("rect", gx - 0.6, gy - 4, sx[5] - gx + 1.2, 4.5, INK))
    else:
        shapes.append(("text", gx - 7, gy + FRET_GAP * 0.5 + 4, f"{base}fr", 11, INK_SOFT, "end", False))

    def row_y(f):
        r = f if base == 0 else f - base + 1
        return gy + (r - 0.5) * FRET_GAP

    def is_root(i, f):
        return root is not None and f is not None and (STRING_PC[i] + f) % 12 == root % 12

    barres = find_barres(frets, fingers)
    covered, labels = set(), []
    for f, lo, hi, k in barres:
        y = row_y(f)
        shapes.append(("seg", sx[lo], y, sx[hi], y, 14, DOT))
        lx = (sx[lo] + sx[hi]) / 2
        if hi - lo == 1:                               # 只壓兩條弦：數字放在不是根音的那條上，才不會被根音的圈蓋住
            lx = next((sx[i] for i in (lo, hi) if not is_root(i, f)), lx)
        labels.append(("text", lx, y + 3.6, str(k), 10, "#FFFFFF", "middle", True))
        covered |= {i for i in range(lo, hi + 1) if frets[i] == f and fingers[i] == k}
    mark_y = gy - 13
    for i in range(6):
        f = frets[i]
        if f is None:
            d = 3.6
            shapes.append(("seg", sx[i] - d, mark_y - d, sx[i] + d, mark_y + d, 1.6, INK_SOFT))
            shapes.append(("seg", sx[i] - d, mark_y + d, sx[i] + d, mark_y - d, 1.6, INK_SOFT))
        elif f == 0:
            if is_root(i, 0):
                shapes.append(("circle", sx[i], mark_y, 4.2, ROOT_DOT, ROOT_DOT, 1.4))
            else:
                shapes.append(("circle", sx[i], mark_y, 4.2, None, INK_SOFT, 1.4))
        elif i in covered:
            if is_root(i, f):
                shapes.append(("circle", sx[i], row_y(f), 7.6, None, ROOT_DOT, 2.2))
        else:
            y = row_y(f)
            shapes.append(("circle", sx[i], y, 7.4, ROOT_DOT if is_root(i, f) else DOT, None, 0))
            if fingers[i]:
                shapes.append(("text", sx[i], y + 3.6, str(fingers[i]), 10, "#FFFFFF", "middle", True))
    shapes += labels                                   # 橫按的手指編號畫在根音的圈上面
    if notes:
        for i in range(6):
            if notes[i]:
                shapes.append(("text", sx[i], bottom + 18, notes[i], 9, ROOT_DOT if is_root(i, frets[i]) else INK,
                               "middle", True))
    elif footer:
        shapes.append(("text", x0 + CELL_W / 2, bottom + 22, footer, 12, INK_SOFT, "middle", False))
    return shapes


def sheet_shapes(cells, per_row=6):
    """好幾張圖排成一張（一列最多 per_row 張）。cells：[{"name", "frets", "fingers", "root", "footer", "notes"}]。
    回 (寬, 高, 圖元)。"""
    cells = list(cells)[:MAX_DIAGRAMS * 2]
    cols = max(1, min(per_row, len(cells)))
    rows = max(1, -(-len(cells) // cols))
    w, h = cols * CELL_W, rows * CELL_H
    shapes = [("rect", 0, 0, w, h, PAPER)]
    for n, c in enumerate(cells):
        shapes += diagram_shapes(c["name"], c["frets"], c.get("fingers"), c.get("root"),
                                 (n % cols) * CELL_W, (n // cols) * CELL_H, c.get("footer"), c.get("notes"))
    return w, h, shapes


def _xml(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def _n(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


def to_svg(w, h, shapes, title=""):
    """圖元 → SVG（只用 SYNOX 白名單裡的元素與屬性：svg、title、rect、line、circle、text）。"""
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w * 2}" height="{h * 2}" '
           f'role="img" aria-label="{_xml(title)}">', f"<title>{_xml(title)}</title>"]
    for s in shapes:
        kind = s[0]
        if kind == "rect":
            _, x, y, rw, rh, col = s
            out.append(f'<rect x="{_n(x)}" y="{_n(y)}" width="{_n(rw)}" height="{_n(rh)}" fill="{col}"/>')
        elif kind == "seg":
            _, x1, y1, x2, y2, lw, col = s
            out.append(f'<line x1="{_n(x1)}" y1="{_n(y1)}" x2="{_n(x2)}" y2="{_n(y2)}" stroke="{col}" '
                       f'stroke-width="{_n(lw)}" stroke-linecap="round"/>')
        elif kind == "circle":
            _, cx, cy, r, fill, stroke, sw = s
            out.append(f'<circle cx="{_n(cx)}" cy="{_n(cy)}" r="{_n(r)}" fill="{fill or "none"}"'
                       + (f' stroke="{stroke}" stroke-width="{_n(sw)}"' if stroke and sw else "") + "/>")
        elif kind == "text":
            _, x, y, text, size, col, anchor, bold = s
            out.append(f'<text x="{_n(x)}" y="{_n(y)}" font-size="{_n(size)}" fill="{col}" text-anchor="{anchor}"'
                       f' font-family="Segoe UI, Noto Sans TC, Arial, sans-serif"'
                       + (' font-weight="700"' if bold else "") + f">{_xml(text)}</text>")
    out.append("</svg>")
    return "".join(out)


# 5×7 點陣字（PNG 用；SVG 用瀏覽器的字型）。和弦名稱、格數、手指編號用得到的字就好，沒有的畫成「?」。
FONT = {
    '0': ".###.|#...#|#..##|#.#.#|##..#|#...#|.###.", '1': "..#..|.##..|..#..|..#..|..#..|..#..|.###.",
    '2': ".###.|#...#|....#|...#.|..#..|.#...|#####", '3': "#####|...#.|..#..|...#.|....#|#...#|.###.",
    '4': "...#.|..##.|.#.#.|#..#.|#####|...#.|...#.", '5': "#####|#....|####.|....#|....#|#...#|.###.",
    '6': "..##.|.#...|#....|####.|#...#|#...#|.###.", '7': "#####|....#|...#.|..#..|.#...|.#...|.#...",
    '8': ".###.|#...#|#...#|.###.|#...#|#...#|.###.", '9': ".###.|#...#|#...#|.####|....#|...#.|.##..",
    'A': ".###.|#...#|#...#|#####|#...#|#...#|#...#", 'B': "####.|#...#|#...#|####.|#...#|#...#|####.",
    'C': ".###.|#...#|#....|#....|#....|#...#|.###.", 'D': "####.|#...#|#...#|#...#|#...#|#...#|####.",
    'E': "#####|#....|#....|####.|#....|#....|#####", 'F': "#####|#....|#....|####.|#....|#....|#....",
    'G': ".###.|#...#|#....|#.###|#...#|#...#|.####", 'M': "#...#|##.##|#.#.#|#.#.#|#...#|#...#|#...#",
    'a': ".....|.....|.###.|....#|.####|#...#|.####", 'b': "#....|#....|#.##.|##..#|#...#|#...#|####.",
    'd': "....#|....#|.##.#|#..##|#...#|#...#|.####", 'f': "..##.|.#..#|.#...|###..|.#...|.#...|.#...",
    'g': ".....|.####|#...#|#...#|.####|....#|.###.", 'i': "..#..|.....|.##..|..#..|..#..|..#..|.###.",
    'j': "...#.|.....|..##.|...#.|...#.|#..#.|.##..", 'm': ".....|.....|##.#.|#.#.#|#.#.#|#...#|#...#",
    'n': ".....|.....|#.##.|##..#|#...#|#...#|#...#", 'o': ".....|.....|.###.|#...#|#...#|#...#|.###.",
    'r': ".....|.....|#.##.|##..#|#....|#....|#....", 's': ".....|.....|.####|#....|.###.|....#|####.",
    't': ".#...|.#...|###..|.#...|.#...|.#..#|..##.",
    'u': ".....|.....|#...#|#...#|#...#|#..##|.##.#", 'x': ".....|.....|#...#|.#.#.|..#..|.#.#.|#...#",
    '#': ".#.#.|.#.#.|#####|.#.#.|#####|.#.#.|.#.#.", '/': "....#|....#|...#.|..#..|.#...|#....|#....",
    '(': "...#.|..#..|.#...|.#...|.#...|..#..|...#.", ')': ".#...|..#..|...#.|...#.|...#.|..#..|.#...",
    '+': ".....|..#..|..#..|#####|..#..|..#..|.....", '-': ".....|.....|.....|#####|.....|.....|.....",
    '.': ".....|.....|.....|.....|.....|.##..|.##..", "\u00b0": ".##..|#..#.|#..#.|.##..|.....|.....|.....",
    "\u00f8": ".....|....#|.###.|#.#.#|#.#.#|.###.|#....", "\u0394": ".....|..#..|..#..|.#.#.|.#.#.|#...#|#####",
    '?': ".###.|#...#|....#|...#.|..#..|.....|..#..", ' ': ".....|.....|.....|.....|.....|.....|.....",
}


def _glyph(ch):
    return FONT.get(ch, FONT["?"]).replace("|", "")


class Canvas:
    """很小的點陣畫布（RGB）：長方形、圓頭線段、圓（實心或空心）、點陣字。邊緣用 2×2 取樣做反鋸齒。"""

    def __init__(self, w, h, bg=PAPER):
        self.w, self.h = int(w), int(h)
        self.px = bytearray(_rgb(bg) * (self.w * self.h))

    def _blend(self, x, y, rgb, a):
        if a <= 0 or not (0 <= x < self.w and 0 <= y < self.h):
            return
        i = (y * self.w + x) * 3
        if a >= 1:
            self.px[i:i + 3] = bytes(rgb)
            return
        for c in range(3):
            self.px[i + c] = int(self.px[i + c] * (1 - a) + rgb[c] * a + 0.5)

    def rect(self, x, y, w, h, col):
        rgb = _rgb(col)
        x1, y1 = x + w, y + h
        full_lo, full_hi = max(0, -int(-x)), min(self.w, int(x1))         # 整格都蓋到的那幾欄：一次整段填
        solid = bytes(rgb) * max(0, full_hi - full_lo)
        for py in range(max(0, int(y)), min(self.h, int(y1) + 1)):
            cy = max(0.0, min(py + 1, y1) - max(py, y))
            if cy <= 0:
                continue
            if cy >= 1 and solid:
                i = (py * self.w + full_lo) * 3
                self.px[i:i + len(solid)] = solid
                cols = [c for c in (int(x), full_hi) if c < full_lo or c >= full_hi]
            else:
                cols = range(max(0, int(x)), min(self.w, int(x1) + 1))
            for px in cols:
                if 0 <= px < self.w:
                    cx = max(0.0, min(px + 1, x1) - max(px, x))
                    self._blend(px, py, rgb, cx * cy)

    def _shape(self, x0, y0, x1, y1, inside, col):
        rgb = _rgb(col)
        subs = ((0.25, 0.25), (0.75, 0.25), (0.25, 0.75), (0.75, 0.75))
        for py in range(max(0, int(y0)), min(self.h, int(y1) + 2)):
            for px in range(max(0, int(x0)), min(self.w, int(x1) + 2)):
                n = sum(1 for dx, dy in subs if inside(px + dx, py + dy))
                if n:
                    self._blend(px, py, rgb, n / 4)

    def seg(self, x1, y1, x2, y2, lw, col):
        r = lw / 2
        dx, dy = x2 - x1, y2 - y1
        ll = dx * dx + dy * dy or 1e-9

        def inside(x, y):
            t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / ll))
            ex, ey = x - (x1 + t * dx), y - (y1 + t * dy)
            return ex * ex + ey * ey <= r * r
        self._shape(min(x1, x2) - r, min(y1, y2) - r, max(x1, x2) + r, max(y1, y2) + r, inside, col)

    def circle(self, cx, cy, r, fill, stroke, sw):
        if fill:
            self._shape(cx - r, cy - r, cx + r, cy + r,
                        lambda x, y: (x - cx) ** 2 + (y - cy) ** 2 <= r * r, fill)
        if stroke and sw:
            ro, ri = r + sw / 2, max(0.0, r - sw / 2)
            self._shape(cx - ro, cy - ro, cx + ro, cy + ro,
                        lambda x, y: ri * ri <= (x - cx) ** 2 + (y - cy) ** 2 <= ro * ro, stroke)

    def text(self, x, y, text, size, col, anchor, bold):
        """點陣字：字高約 size 的 0.75；基線在 y。"""
        unit = max(1, int(round(size * 0.75 / 7)))
        width = len(text) * 6 * unit - unit
        left = x - (width / 2 if anchor == "middle" else width if anchor == "end" else 0)
        top = y - 7 * unit
        rgb_col = col
        for n, ch in enumerate(text):
            bits = _glyph(ch)
            gx = left + n * 6 * unit
            for row in range(7):
                for c in range(5):
                    if bits[row * 5 + c] == "#":
                        self.rect(gx + c * unit, top + row * unit, unit + (unit * 0.25 if bold else 0), unit, rgb_col)

    def png(self):
        import struct
        import zlib
        raw = b"".join(b"\x00" + bytes(self.px[y * self.w * 3:(y + 1) * self.w * 3]) for y in range(self.h))

        def chunk(tag, data):
            return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", self.w, self.h, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _rgb(col):
    col = col.lstrip("#")
    return (int(col[0:2], 16), int(col[2:4], 16), int(col[4:6], 16))


def to_png(w, h, shapes, scale=PNG_SCALE):
    cv = Canvas(w * scale, h * scale)
    for s in shapes:
        kind = s[0]
        if kind == "rect":
            _, x, y, rw, rh, col = s
            cv.rect(x * scale, y * scale, rw * scale, rh * scale, col)
        elif kind == "seg":
            _, x1, y1, x2, y2, lw, col = s
            cv.seg(x1 * scale, y1 * scale, x2 * scale, y2 * scale, lw * scale, col)
        elif kind == "circle":
            _, cx, cy, r, fill, stroke, sw = s
            cv.circle(cx * scale, cy * scale, r * scale, fill, stroke, sw * scale)
        elif kind == "text":
            _, x, y, text, size, col, anchor, bold = s
            cv.text(x * scale, y * scale, text, size * scale, col, anchor, bold)
    return cv.png()


def string_notes(ch, frets, key=None):
    """每條弦彈到的音（第6弦→第1弦；不彈的是 None），音名照這個和弦的寫法（chord_spell）。"""
    return tuple(None if f is None else chord_spell(ch, STRING_PC[i] + f, key) for i, f in enumerate(frets))


def diagram_cell(ch, v, footer=None, notes=False, key=None):
    """一個和弦＋它的一個按法 → sheet_shapes 的一格。名稱＝圖上畫的那個和弦（cell_name）；notes＝每條弦下面寫彈到的音。"""
    return {"name": cell_name(ch, v), "frets": tuple(v["frets"]), "fingers": tuple(v["fingers"] or ()),
            "root": ch["root"], "footer": footer, "notes": string_notes(ch, v["frets"], key) if notes else None}


def render_cells(cells, title=""):
    """好幾格 → {"svg", "png", "alt"}（kit.send_image 的一張圖）。"""
    w, h, shapes = sheet_shapes(cells)
    return {"svg": to_svg(w, h, shapes, title), "png": to_png(w, h, shapes), "alt": title[:200]}


def _chunks_of(seq, n):
    return [seq[i:i + n] for i in range(0, len(seq), n)]


# ── 回覆：圖說、翻頁按鈕 ──────────────────────────────────────────────────────

CB_PREFIX = "gtr:"


def resolve_chords(text):
    """使用者打的一串 → (和弦清單, 看不懂的說明)。拼出來的寫法（F major 7）、全形字都收；看不懂的不會被猜成別的和弦，
    而是列在第二個清單：「看不懂「Fx7」（是不是：F7、Fm7？）」。"""
    chords, bad = [], []
    for word in group_chord_words(text):
        ch = parse_chord_loose(word)
        if ch:
            chords.append(ch)
        else:
            sug = suggest_names(word)
            bad.append(f"看不懂「{word}」" + (f"（是不是：{'、'.join(sug)}？）" if sug else ""))
    return chords, bad


def approx_note(ch):
    """用近似種類時的一句（C7b13 → 先用 C7）；不是近似回空字串。"""
    if not ch.get("approx"):
        return ""
    return f"（{own_name(ch)} 先用 {std_name(ch['root'], ch['quality'], ch['bass'])}）"


def page_caption(ch, vs, i):
    """一個按法的圖說：名稱＋短標籤（＋第幾個／共幾個）。不寫按法文字、手指、提醒——都在圖上。"""
    v = vs[i]
    count = f"　{i + 1}／{len(vs)}" if len(vs) > 1 else ""
    return f"🎸 {own_name(ch)} · {v['label']}{count}{approx_note(ch)}"


def pager_markup(ch, i, n):
    """‹ 上一個／下一個 › 換按法（同一則訊息換圖）＋🎵 組成音（每條弦的音畫在圖上）。"""
    name = own_name(ch)
    rows = []
    if n > 1:
        rows.append([{"text": "‹ 上一個", "callback_data": f"{CB_PREFIX}v:{(i - 1) % n}:{name}"},
                     {"text": f"{i + 1}／{n}", "callback_data": f"{CB_PREFIX}v:{i}:{name}"},
                     {"text": "下一個 ›", "callback_data": f"{CB_PREFIX}v:{(i + 1) % n}:{name}"}])
    rows.append([{"text": "🎵 組成音", "callback_data": f"{CB_PREFIX}i:{name}"}])
    return {"inline_keyboard": rows}


def multi_markup(chords):
    """好幾個和弦：每個有別的按法的，一顆「X 換按法」（另開一則可以翻頁的）；最後一顆「🎵 組成音」。"""
    buttons = []
    for ch in chords[:MAX_DIAGRAMS]:
        if len(voicings(ch["root"], ch["quality"], ch["bass"])) > 1:
            buttons.append({"text": f"{own_name(ch)} 換按法", "callback_data": f"{CB_PREFIX}o:{own_name(ch)}"})
    rows = _chunks_of(buttons, 3)
    names = " ".join(own_name(c) for c in chords[:MAX_DIAGRAMS])
    rows.append([{"text": "🎵 組成音", "callback_data": f"{CB_PREFIX}i:{names}"[:200]}])
    return {"inline_keyboard": rows}


# ── 譜：找和弦、移調 ─────────────────────────────────────────────────────────

TOKEN = re.compile(r"[^\s|:：]+")
INLINE = re.compile(r"\[([^\[\]\s]{1,16})\]")
DECOR = re.compile(r"^(?:[-–—/%.*~>…_=]+|[x×X]\d+|\(?[x×X]?\d+[x×X]?\)?|N\.?C\.?|\d+\.|[(){}\[\]]+|\|+|:?\|\|?:?)$")
SECTION = re.compile(r"^[\[(（【]?(?:intro|verse|pre-?chorus|chorus|bridge|outro|interlude|solo|ending|coda|riff|"
                     r"前奏|主歌|副歌|間奏|尾奏|橋段|導歌|過門|獨奏|結尾|[A-Z]\d?段?|[AB]'?|Capo.*|key.*|調.*)"
                     r"[\])）】]?\d*$", re.IGNORECASE)
WRAP = re.compile(r"^([(\[{（【]*)(.*?)([)\]}）】.,*!?;]*)$")


def _token_chord(tok):
    m = WRAP.match(tok)
    core = m.group(2) if m else tok
    ch = parse_chord(core)
    return (ch, m.group(1), m.group(3)) if ch else (None, "", "")


def chord_line(line):
    """這一行是不是「整行都是和弦」：至少一個和弦，其他只能是小節線、反覆記號、段落名稱（前奏：、[Chorus]）。
    回 [(start, end, 和弦, 前綴, 後綴), …]；不是和弦行回 None。"""
    found, other = [], 0
    for m in TOKEN.finditer(line):
        tok = m.group(0)
        ch, pre, post = _token_chord(tok)
        if ch:
            found.append((m.start(), m.end(), ch, pre, post))
        elif DECOR.match(tok) or SECTION.match(tok):
            continue
        else:
            other += 1
    return found if found and other == 0 else None


FLAT_NOTE = "ℹ️ 譜變成一行了（聊天指令會把換行併起來），像和弦的字都照和弦移；要保留排版請用網頁面板貼譜。"


def flattened(text):
    """聊天指令會把換行併成空白（指令樹照空白切參數），整份譜就變成一行。
    只有一行、又不是整行和弦時，分不出哪些是和弦行、哪些是歌詞，就改成「每個像和弦的字都算」。"""
    t = (text or "").strip()
    return bool(t) and "\n" not in t and chord_line(t) is None


def loose_line(line):
    """一行裡每個自己一個字、看起來是和弦的（其他字不管）。格式同 chord_line。"""
    found = []
    for m in TOKEN.finditer(line):
        ch, pre, post = _token_chord(m.group(0))
        if ch:
            found.append((m.start(), m.end(), ch, pre, post))
    return found


def _inline_chords(text):
    return [c for c in (parse_chord(m.group(1)) for m in INLINE.finditer(text)) if c]


def _inline_sub(text, fn):
    return INLINE.sub(lambda m: f"[{fn(parse_chord(m.group(1)))}]" if parse_chord(m.group(1)) else m.group(0), text)


def chords_in(text):
    """譜裡依序出現的每個和弦（和弦行裡的、和 [C] 夾在歌詞裡的）。"""
    if flattened(text):
        line, out, prev = text.strip(), [], 0
        for start, end, ch, _, _ in loose_line(line):
            out += _inline_chords(line[prev:start]) + [ch]
            prev = end
        return out + _inline_chords(line[prev:])
    out = []
    for line in (text or "").splitlines():
        found = chord_line(line)
        if found:
            out += [f[2] for f in found]
        else:
            out += _inline_chords(line)
    return out


def _rewrite_line(line, found, fn):
    """把和弦行裡每個和弦換成 fn(ch)，盡量讓每個和弦還在原本那一欄（歌詞對得上）。"""
    out, prev = "", 0
    for start, end, ch, pre, post in found:
        gap = line[prev:start]
        out += gap
        if gap and gap.endswith(" ") and len(out) > start:
            over = len(out) - start
            trimmed = out.rstrip(" ")
            spaces = len(out) - len(trimmed)
            out = trimmed + " " * max(1, spaces - over)
        out += pre + fn(ch) + post
        prev = end
    return out + line[prev:]


def rewrite(text, fn):
    if flattened(text):
        line, out, prev = text.strip(), "", 0
        for start, end, ch, pre, post in loose_line(line):
            out += _inline_sub(line[prev:start], fn) + pre + fn(ch) + post
            prev = end
        return out + _inline_sub(line[prev:], fn)
    lines = []
    for line in (text or "").splitlines():
        found = chord_line(line)
        if found:
            lines.append(_rewrite_line(line, found, fn))
        else:
            lines.append(_inline_sub(line, fn))
    return "\n".join(lines)


def detect_key(chords):
    """從和弦猜調：每個大調算「有幾個和弦是這個調的和弦」，第一個、最後一個和弦是主和弦再加分；
    關係小調的主和弦（vi）在頭尾、大調的 I 不在結尾 → 當成小調。沒有和弦回 None。"""
    if not chords:
        return None
    diatonic = {0: "M", 2: "m", 4: "m", 5: "M", 7: "M", 9: "m", 11: "d"}

    def kind(ch):
        q = ch["quality"]
        return "m" if q in MINORISH else "d" if q in DIMISH else "*" if q in ("sus2", "sus4", "5", "7sus4") else "M"

    best = None
    for t in range(12):
        score = 0.0
        for ch in chords:
            deg = (ch["root"] - t) % 12
            if deg in diatonic:
                score += 1.0 if kind(ch) in (diatonic[deg], "*") else 0.3
        first, last = chords[0], chords[-1]
        for ch, w in ((first, 1.0), (last, 1.5)):
            if ch["root"] == t and kind(ch) != "m":
                score += w
            elif ch["root"] == (t + 9) % 12 and kind(ch) == "m":
                score += w * 0.8
        if best is None or score > best[0] + 1e-9:
            best = (score, t)
    t = best[1]
    rel = (t + 9) % 12
    first, last = chords[0], chords[-1]
    starts_minor = first["root"] == rel and kind(first) == "m"
    starts_major = first["root"] == t and kind(first) != "m"
    ends_minor = last["root"] == rel and kind(last) == "m"
    return (rel, True) if starts_minor or (ends_minor and not starts_major) else (t, False)


SHIFT_RE = re.compile(r"^(?:([+\-−＋])\s*(\d{1,2})|(升|降|up|down)\s*(\d{1,2})\s*(?:個)?\s*(?:半音|key|格)?)$", re.I)
ARROW_RE = re.compile(r"^(\S*?)\s*(?:→|->|=>|>|到|to|轉|移到|移)\s*(\S+?)\s*(?:調)?$", re.I)


def parse_shift(spec, source_key):
    """'+2'、'-3'、'升2'、'降 1'、'G→A'、'G>A'、'G 到 A'、'到 A'、'→Bb' → (半音, 目標調) 或 None。"""
    s = (spec or "").strip()
    m = SHIFT_RE.match(s)
    if m:
        sign = m.group(1) or m.group(3)
        n = int(m.group(2) or m.group(4))
        if n > 11:
            return None
        n = -n if sign in ("-", "−", "降") or sign.lower() == "down" else n
        return n % 12, None
    m = ARROW_RE.match(s)
    if m:
        src = parse_key(m.group(1)) if m.group(1) else source_key
        dst = parse_key(m.group(2))
        if src is None or dst is None:
            return None
        n = (dst[0] - src[0]) % 12
        # 主音對主音、大小調照原曲（Em 歌「到 G」＝ Gm）；使用者明寫小調（到 Gm）就照他寫的
        target = dst if dst[1] else (dst[0], src[1])
        return n, target
    return None


def shift_label(n):
    n %= 12
    if n == 0:
        return "不移調"
    return f"升 {n} 個半音" if n <= 6 else f"降 {12 - n} 個半音"


def split_spec(text):
    """把「移法」和「譜」分開：第一行是移法（或第一行的第一個字）；沒有譜回 (移法, "")。"""
    text = (text or "").strip("\n")
    lines = text.split("\n")
    first = lines[0].strip()
    rest = "\n".join(lines[1:])
    if parse_shift(first, (0, False)) is not None:
        return first, rest
    # 移法和譜在同一行（聊天指令把換行併成空白）：移法最多三個字（+2、到 Eb、G 到 A），從短的試
    words = first.split()
    for n in range(1, min(3, len(words) - 1) + 1):
        spec = " ".join(words[:n])
        if parse_shift(spec, (0, False)) is not None:
            tail = first.split(None, n)[n]
            return spec, (tail + ("\n" + rest if rest else "")).strip("\n")
    return None, text


def capo_options(chords, key, limit=3):
    """夾第 0～7 格，每一種「手型的調」要按幾個橫按：越少越好，capo 越低越好。回 [(capo, 手型調, 分數, 橫按的和弦), …]。"""
    uniq = []
    for ch in chords:
        k = (ch["root"], ch["quality"], ch["bass"])
        if k not in [(c["root"], c["quality"], c["bass"]) for c in uniq]:
            uniq.append(ch)
    res = []
    for capo in range(8):
        shape_key = ((key[0] - capo) % 12, key[1]) if key else None
        cost, hard, easy = 0.0, [], []
        for ch in uniq:
            d = difficulty(ch, -capo)
            cost += d
            if d >= 3:
                hard.append(chord_name(ch, -capo, shape_key))
            elif d >= 1.5:
                easy.append(chord_name(ch, -capo, shape_key))
        res.append((capo, shape_key, cost + capo * 0.25, hard, easy))
    res.sort(key=lambda r: (r[2], r[0]))
    return res[:limit]


def unique_names(chords, shift=0, key=None):
    seen = []
    for ch in chords:
        n = chord_name(ch, shift, key)
        if n not in seen:
            seen.append(n)
    return seen


def capo_line(opt, chords):
    capo, shape_key, _, hard, easy = opt
    names = " ".join(unique_names(chords, -capo, shape_key))
    head = "不夾 capo" if capo == 0 else f"Capo {capo}"
    shape = f"，用 {key_name(shape_key)} 調手型" if shape_key and capo else ""
    notes = ([f"要橫按：{'、'.join(hard)}"] if hard else []) + ([f"用簡易按法：{'、'.join(easy)}"] if easy else [])
    return f"{head}{shape}：{names}（{'；'.join(notes) if notes else '全部是開放和弦'}）"


# ── 分散和弦 TAB ──────────────────────────────────────────────────────────────

PATTERNS = (
    ("常見型", "T1213121"),
    ("基本交替型", "T123T123"),
    ("綿密型", "T2123212"),
    ("三拍子", "T12321"),
    ("簡單型", "T123"),
)


def parse_pattern(text):
    t = (text or "").strip()
    if t.isdigit() and 1 <= int(t) <= len(PATTERNS):
        return PATTERNS[int(t) - 1][1]
    seq = re.sub(r"[\s\-,.、]", "", t.upper())
    return seq if seq and re.fullmatch(r"[T123]{2,16}", seq) else None


def arp_tab(chords, pattern, key=None):
    """每個和弦一小節；T＝最低的那條弦（和弦的根音或低音），1／2／3＝第3／2／1弦。"""
    rows = [[] for _ in range(6)]                                   # 由第1弦（e）到第6弦
    names = []
    for ch in chords:
        vs = voicings(ch["root"], ch["quality"], ch["bass"])
        if not vs:
            continue
        frets = vs[0]["frets"]
        low = next(i for i, f in enumerate(frets) if f is not None)
        width = max(2, max(len(str(f)) for f in frets if f is not None) + 1)
        names.append((own_name(ch), len(pattern) * width))
        for r in rows:
            r.append("|")
        for tok in pattern:
            s = low if tok == "T" else {"1": 3, "2": 4, "3": 5}[tok]
            f = frets[s]
            for row in range(6):
                cell = str(f) if (5 - row) == s and f is not None else ""
                rows[row].append(cell.ljust(width, "-"))
    if not names:
        return ""
    head = "    " + "".join(" " + n.ljust(w) for n, w in names)
    body = [f"{STRING_NAME[5 - row]}({row + 1})" + "".join(rows[row]) + "|" for row in range(6)]
    return "\n".join([head.rstrip()] + body)


ARP_LEGEND = ("T：拇指，彈根音（最低那條弦）", "1：食指，第 3 弦（G）", "2：中指，第 2 弦（B）", "3：無名指，第 1 弦（e）",
              "e（1 弦）＝最細的弦，E（6 弦）＝最粗的弦（TAB 左邊寫成 e(1)…E(6)）",
              "線上的數字＝左手按第幾格，0＝空弦")


def arp_reply(chords, pattern):
    """分散和弦的回覆：(Html, 純文字)。TAB 放在等寬區塊（richtext.Html 的 <pre>：Telegram 等寬、網頁畫成程式碼區塊），
    說明一行一個記號。"""
    from isdtelekit.core.richtext import Html, esc
    tab = arp_tab(chords, pattern, detect_key(chords))
    name = next((n for n, s in PATTERNS if s == pattern), "自訂")
    head = f"🎸 分散和弦：{name} {'-'.join(pattern)}"
    return (Html(f"<b>{esc(head)}</b>\n<pre>{esc(tab)}</pre>\n" + "\n".join(esc(x) for x in ARP_LEGEND)),
            head + "\n```\n" + tab + "\n```\n" + "\n".join(ARP_LEGEND))


AI_ARP_NOTE = ("（給 AI：每個和弦的左手和弦圖已直接傳給使用者（同一組按法），不用再叫 chord__show。"
               "把上面的 TAB 原封不動貼在等寬區塊給使用者；第1弦 e 在最上面。不要自己重寫、重排或補 TAB。）")


# ── 換和弦（「吉他和弦全書」的換和弦分析器） ──────────────────────────────────

FINGER_NAME = ("", "食指", "中指", "無名指", "小指")


def _finger_positions(frets, fingers):
    out = {}
    for s, f in enumerate(frets):
        if f and fingers[s]:
            out.setdefault(fingers[s], []).append((s, f))
    return out


def _pos_text(lst):
    if len(lst) > 1:
        ss = [6 - s for s, _ in lst]
        return f"第{min(ss)}～{max(ss)}弦第{lst[0][1]}格（橫按）"
    return f"第{6 - lst[0][0]}弦第{lst[0][1]}格"


def analyze_change(a_name, a, b_name, b):
    """從 a 換到 b（a、b 是 voicings() 的按法）：每根手指不動／滑過去／移動／新放下／放開，整個手型平移，難度，低音先到位。"""
    fa = a["fingers"] or fresh_fingers(a["frets"])
    fb = b["fingers"] or fresh_fingers(b["frets"])
    pa, pb = _finger_positions(a["frets"], fa), _finger_positions(b["frets"], fb)
    rows = []
    for k in (1, 2, 3, 4):
        x, y = pa.get(k), pb.get(k)
        if not x and not y:
            continue
        if x and not y:
            rows.append(("放開", f"{FINGER_NAME[k]}放開（{b_name} 用不到）"))
        elif y and not x:
            rows.append(("新放下", f"{FINGER_NAME[k]}新放下：{_pos_text(y)}"))
        elif sorted(x) == sorted(y):
            rows.append(("不動", f"{FINGER_NAME[k]}不要動（{_pos_text(x)}，兩個和弦都要按）"))
        elif len(x) == 1 and len(y) == 1 and x[0][0] == y[0][0]:
            rows.append(("滑過去", f"{FINGER_NAME[k]}沿著第{6 - x[0][0]}弦從第{x[0][1]}格滑到第{y[0][1]}格，手指不要離開弦"))
        else:
            rows.append(("移動", f"{FINGER_NAME[k]}移動：{_pos_text(x)} → {_pos_text(y)}"))
    ea = [(s, f, fa[s]) for s, f in enumerate(a["frets"]) if f]
    eb = {(s, f, fb[s]) for s, f in enumerate(b["frets"]) if f}
    shift = ""
    if ea and len(ea) == len(eb):
        for d in (-2, -1, 1, 2):
            if all((s + d, f, k) in eb for s, f, k in ea):
                shift = f"整個手型不變，往{'細弦（第1弦）' if d > 0 else '粗弦（第6弦）'}方向平移 {abs(d)} 條弦"
                break
        if not shift:
            for t in [t for t in range(-7, 8) if t]:
                if all((s, f + t, k) in eb for s, f, k in ea):
                    shift = f"整個手型不變，往{'琴身' if t > 0 else '琴頭'}方向平移 {abs(t)} 格"
                    break
    count = {st: sum(1 for r in rows if r[0] == st) for st in ("不動", "滑過去", "移動", "新放下")}
    moving = count["移動"] + count["新放下"]
    level = "簡單" if moving <= 1 else "中等" if moving == 2 else "比較難"
    if any(len(v) > 1 for v in pb.values()) and moving >= 2:
        level = "比較難"
    if shift:
        level = "簡單（手型不變）"
    bi = next(i for i, f in enumerate(b["frets"]) if f is not None)
    if b["frets"][bi] == 0:
        bass = f"{b_name} 的最低音是第{6 - bi}弦空弦，換和弦時低音不用按，可以先彈出低音、爭取時間把其他手指放好。"
    else:
        who = FINGER_NAME[fb[bi]] if fb[bi] else "手指"
        bass = f"先放{who}到第{6 - bi}弦第{b['frets'][bi]}格——這是 {b_name} 的最低音，下一拍第一下就要彈到它。"
    return {"rows": rows, "shift": shift, "level": level, "bass": bass, "stay": count["不動"], "slide": count["滑過去"]}


def change_text(a_name, a, b_name, b):
    """換和弦的圖說：只留難度、不用動的手指、整個手型平移（兩個和弦的按法都在圖上）。"""
    r = analyze_change(a_name, a, b_name, b)
    stay = [text.split("不要動")[0] for st, text in r["rows"] if st == "不動"]
    lines = [f"🎸 {a_name} → {b_name}　難度：{r['level']}"]
    if r["shift"]:
        lines.append("✨ " + r["shift"])
    if stay:
        lines.append("不要動：" + "、".join(stay))
    return "\n".join(lines)


# ── 節奏刷法（「吉他和弦全書」的節奏資料） ─────────────────────────────────────
# 記號：D＝下刷 U＝上刷 B＝根音（最低音） b＝第二低的音 X＝切音 -＝空刷。spb＝每拍幾格。

RHYTHMS = (
    ("基本四拍", "4/4", 2, "D-D-D-D-", "最單純、最穩。", "剛開始練拍子；任何四拍子的歌都能先用它撐住。"),
    ("八分音符交替刷", "4/4", 2, "DUDUDUDU", "飽滿、有推進感。", "練右手「下上下上」的鐘擺；搖滾、流行副歌。"),
    ("進行曲／鄉村（碰恰碰恰）", "4/4", 2, "B-D-b-D-", "低音和刷弦輪流，一拍一下，很有精神。", "兒歌、進行曲、鄉村歌曲。"),
    ("Slow Soul（慢靈魂）", "4/4", 2, "D-DUD-DU", "穩定、柔和、沉著。", "抒情慢歌、情歌，華語流行抒情最常見。"),
    ("Slow Soul 低音版", "4/4", 2, "B-DUb-DU", "有低音在走，比較有層次。", "主歌、比較安靜的段落。"),
    ("Slow Soul 低音版 B", "4/4", 2, "B-DUD-DU", "只有第 1 拍彈低音，第 3 拍整個下刷，比低音版更飽滿。", "抒情歌的副歌。"),
    ("Folk Rock（民謠搖滾）", "4/4", 2, "D-DU-UDU", "輕快、往前推；第 3 拍空刷做出切分感。", "民謠、校園民歌、中速流行歌，最萬用的刷法。"),
    ("Folk Rock 低音版", "4/4", 2, "B-DU-UDU", "第 1 拍改彈根音，更有層次。", "主歌、想要有「貝斯感」的時候。"),
    ("Folk Rock 切音版", "4/4", 2, "D-XU-UXU", "跳躍，像有鼓在打。", "輕快的流行歌、副歌。"),
    ("16 Beat 基本練習", "4/4", 4, "DUDUDUDUDUDUDUDU", "密集、細膩。", "先把每拍 4 下練均勻，之後依歌曲拿掉其中幾下。"),
    ("16 Beat 進階 A", "4/4", 4, "B---D-DU-UD-D-DU", "第 2、4 拍是「恰 恰啦」，第 3 拍先空一下再「啦 恰」。", "中慢板的流行抒情、R&B。"),
    ("16 Beat 進階 B", "4/4", 4, "B---D--U-UD-D-DU", "跟 A 很像，但第 2 拍後半先空一下，聲音更有空間。", "想要比較輕、有呼吸感的時候。"),
    ("16 Beat 進階 C", "4/4", 4, "B---D-DU--U-D-DU", "第 3 拍是 8 分音符的「ㄇ 啦」，比 A 少一下。", "中慢板流行抒情。"),
    ("16 Beat 進階 D（連續型）", "4/4", 4, "B-DUD-DU-UDUD-DU", "幾乎每格都有刷，最考驗右手的穩定。", "R&B、節奏感強的抒情歌。"),
    ("16 Beat 切音型", "4/4", 4, "B-DUX-DU-UDUX-DU", "第 2、4 拍改成切音，像有鼓在打。", "節奏明顯的流行歌、R&B。"),
    ("Waltz 華爾滋（蹦恰恰）", "3/4", 2, "B-D-D-", "圓舞曲的搖擺，重音在第 1 拍。", "老歌、校園民謠、三拍子的抒情歌。"),
    ("Waltz 變化（蹦 恰 恰拉）", "3/4", 2, "B-D-DU", "第 3 拍多一個上刷，比蹦恰恰流動一點。", "三拍子的抒情歌。"),
    ("Waltz 流動版", "3/4", 2, "B-DUDU", "比蹦恰恰更流動、更滿。", "三拍子的歌想要聲音飽滿一點時。"),
    ("6/8 拍（低音型）", "6/8", 1, "BDDbDD", "搖籃般左右搖晃；重音在第 1、4 下。", "慢板抒情、聖歌、民謠。速度以八分音符計算。"),
    ("流行搖滾切音（恰 切拉）", "4/4", 2, "D-XUD-XU", "第 2、4 拍切音，像小鼓在打。", "流行搖滾、輕快的副歌。"),
    ("Slow Rock（慢搖滾）", "4/4（每拍三連音）", 3, "BDDDDDbDDDDD", "每拍分三下，有五、六○年代慢情歌的搖擺感。", "老式抒情搖滾、慢情歌。"),
    ("Shuffle（搖擺）", "4/4（三連音感）", 2, "D-DUDUDU", "「長－短、長－短」的跳躍感，像馬蹄聲。", "藍調、搖擺樂、鄉村。"),
)
STRUM_LEGEND = ("D：下刷（從第 6 弦往第 1 弦刷）", "U：上刷（從第 1 弦往第 6 弦刷）", "B：只彈根音（和弦最低那條弦）",
                "b：只彈第二低的音", "X：切音（刷下去馬上用手掌悶住）", "-：空刷（手照擺、不碰弦）",
                "count 那一行是數拍子：1 & 2 &…（16 Beat：1 e & a；三連音：1 la li）")
SUB_COUNTS = {1: [""], 2: ["", "&"], 3: ["", "la", "li"], 4: ["", "e", "&", "a"]}


def strum_count(spb, n):
    """每一格的數拍子：1 & 2 & …、1 e & a …、三連音 1 la li …；6/8（spb＝1）每格一拍。"""
    subs = SUB_COUNTS.get(spb, [""] * spb)
    return [str(i // spb + 1) if i % spb == 0 else subs[i % spb] for i in range(n)]


def find_rhythm(text):
    """'7'、'folk rock'、'華爾滋' → RHYTHMS 的 index；找不到回 None。"""
    t = (text or "").strip()
    if t.isdigit():
        return int(t) - 1 if 1 <= int(t) <= len(RHYTHMS) else None
    low = t.lower().replace(" ", "")
    for i, r in enumerate(RHYTHMS):
        if low and low in r[0].lower().replace(" ", ""):
            return i
    return None


def strum_reply(i):
    """一種刷法：(Html, 純文字)。格子放在等寬區塊。"""
    from isdtelekit.core.richtext import Html, esc
    name, meter, spb, seq, feel, use = RHYTHMS[i]
    counts = strum_count(spb, len(seq))
    width = max(2, max(len(c) for c in counts) + 1)
    grid = ("count " + "".join(c.ljust(width) for c in counts).rstrip() + "\n"
            + "strum " + "".join(t.ljust(width) for t in seq).rstrip())
    head = f"🎸 刷法 {i + 1}：{name}（{meter}）"
    tail = [f"感覺：{feel}", f"用在：{use}"] + list(STRUM_LEGEND)
    return (Html(f"<b>{esc(head)}</b>\n<pre>{esc(grid)}</pre>\n" + "\n".join(esc(x) for x in tail)),
            head + "\n```\n" + grid + "\n```\n" + "\n".join(tail))


def strum_list():
    return "🎸 刷法（/chord_strum 編號或名稱）\n" + "\n".join(
        f"{i + 1}. {r[0]}（{r[1]}）{r[3]}" for i, r in enumerate(RHYTHMS))


# ── 一個調裡的和弦 ───────────────────────────────────────────────────────────

MAJOR_DEG = ((0, "major", "I"), (2, "minor", "ii"), (4, "minor", "iii"), (5, "major", "IV"), (7, "major", "V"),
             (9, "minor", "vi"), (11, "dim", "vii°"))
MINOR_DEG = ((0, "minor", "i"), (2, "dim", "ii°"), (3, "major", "III"), (5, "minor", "iv"), (7, "minor", "v"),
             (8, "major", "VI"), (10, "major", "VII"))
PROGS_MAJOR = (("1564（流行最常見）", (0, 4, 5, 3)), ("卡農", (0, 4, 5, 2, 3, 0, 3, 4)), ("1645（復古甜）", (0, 5, 3, 4)),
               ("6415", (5, 3, 0, 4)), ("ii–V–I", (1, 4, 0)))
PROGS_MINOR = (("i–VI–III–VII", (0, 5, 2, 6)), ("i–iv–v–i", (0, 3, 4, 0)), ("i–VII–VI–V（安達魯西亞）", (0, 6, 5, 7)))


def key_chords(key):
    tonic, minor = key
    degs = MINOR_DEG if minor else MAJOR_DEG
    return [(num, {"root": (tonic + off) % 12, "suffix": QUAL[q][0], "quality": q, "bass": None, "approx": False})
            for off, q, num in degs]


def describe_key(key):
    tonic, minor = key
    chords = key_chords(key)
    lines = [f"🎸 {key_name(key)}{'（小調）' if minor else ' 大調'}的和弦",
             "・".join(f"{num} {chord_name(ch, 0, key)}" for num, ch in chords)]
    main = [chords[i][1] for i in ((0, 3, 4, 5) if not minor else (0, 3, 6, 5))]
    lines.append("最常用四個：" + " ".join(chord_name(ch, 0, key) for ch in main))
    progs = PROGS_MINOR if minor else PROGS_MAJOR
    for name, seq in progs:
        names = []
        for i in seq:
            if i == 7:                                               # 小調的 V：借和聲小調的大三和弦（Am 調用 E）
                names.append(std_name((tonic + 7) % 12, "major", key=key))
            else:
                names.append(chord_name(chords[i][1], 0, key))
        lines.append(f"{name}：{' '.join(names)}")
    return "\n".join(lines)


# ── 小節譜（一格一小節） ─────────────────────────────────────────────────────
# 格式（README「小節譜的格式」）：{"title", "artist", "key", "capo", "time", "tempo", "bars_per_line",
#   "sections": [{"name", "repeat", "bars": [["C"], ["G", "D/F#"], ["Am:3", "G:1"], ["%"], ["N.C."]], "lyrics": [...]}],
#   "notes", "image": {"marks": [{"x": 0.12, "y": 0.30, "chord": "Am"}]}}
# 一格（一小節）是一串字：和弦、和弦:拍數、%（同上一小節）、N.C.（不彈）、?（看不清楚）。

MAX_BARS = 512
MAX_SECTIONS = 40
MAX_MARKS = 400
NC_RE = re.compile(r"^(?:N\.?\s?C\.?|NC|n\.c\.)$")
BEATS_RE = re.compile(r"^(.+?)[:：](\d{1,2})$")
HOLDS = frozenset(("/", ".", "-", "·", "–", "—"))
SAME = frozenset(("%", "％", "〃", "//."))
TIME_RE = re.compile(r"^([1-9]\d?)/(2|4|8|16)$")
BAR_MARK = re.compile(r"[|｜]")
REPEAT_SIGN = re.compile(r"[|｜]\s*[:：]|[:：]\s*[|｜]")
REPEAT_TAIL = re.compile(r"(?:^|\s+|(?<=[|｜]))[(（]?\s*(?:[x×X]\s*(\d{1,2})|(\d{1,2})\s*(?:[x×X]|次|遍))\s*[)）]?\s*$")
REPEAT_ONLY = re.compile(r"^(?:[x×X]\s*\d{1,2}|\d{1,2}\s*(?:[x×X]|次|遍)|[x×X])$")
LABEL_BOX = re.compile(r"^\s*[\[【]([^\[\]【】]{1,24})[\]】]\s*(.*)$")
LABEL_COLON = re.compile(r"^\s*([^|｜:：\[\]【】]{1,16}?)\s*[:：](?!\d)\s*(.*)$")
META = (
    ("title", re.compile(r"^(?:標題|歌名|曲名|title)\s*[:：]\s*(.+)$", re.I)),
    ("artist", re.compile(r"^(?:歌手|演唱|原唱|artist|by)\s*[:：]\s*(.+)$", re.I)),
    ("key", re.compile(r"^(?:key|原調|調)\s*[:：=]?\s*(\S+?)\s*(?:調)?$", re.I)),
    ("capo", re.compile(r"^(?:capo|夾)\s*[:：=]?\s*(\d{1,2})\s*(?:格)?$", re.I)),
    ("time", re.compile(r"^(?:拍號\s*[:：]?\s*)?(\d{1,2}/\d{1,2})$")),
    ("tempo", re.compile(r"^(?:(?:♩|bpm|tempo|速度)\s*[:：=]?\s*(\d{2,3})|(\d{2,3})\s*bpm)$", re.I)),
    ("bars_per_line", re.compile(r"^(?:每行|bars)\s*[:：=]?\s*(\d)\s*(?:小節|格)?$", re.I)),
)
WIDE = re.compile(r"[ᄀ-ᅟ⺀-꓏가-힣豈-﫿︰-﹏＀-｠￠-￦]")
JSON_TOKEN = re.compile(r'\s*(?:([{}\[\]:,])|"((?:[^"\\]|\\.)*)"|(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)|(true|false|null))',
                        re.S)
JSON_ESC = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}


def read_json(text):
    """小小的 JSON 讀取器（本機工具只准用幾個標準庫，所以不 import json）。多的逗號放過、```json 圍欄拿掉；看不懂回 None。"""
    s = re.sub(r"^\s*```[a-zA-Z]*\s*|\s*```\s*$", "", text or "").strip()
    toks, pos = [], 0
    while pos < len(s):
        m = JSON_TOKEN.match(s, pos)
        if not m:
            return None
        toks.append(m)
        pos = m.end()
    at = [0]

    def unescape(raw):
        out = re.sub(r"\\(u[0-9a-fA-F]{4}|.)",
                     lambda e: chr(int(e.group(1)[1:], 16)) if e.group(1)[0] == "u" and len(e.group(1)) == 5
                     else JSON_ESC.get(e.group(1), e.group(1)), raw)
        return out.encode("utf-16", "surrogatepass").decode("utf-16", "replace")

    def value():
        if at[0] >= len(toks):
            raise ValueError
        m = toks[at[0]]
        at[0] += 1
        punct, string, number, word = m.groups()
        if string is not None:
            return unescape(string)
        if number is not None:
            return float(number) if re.search(r"[.eE]", number) else int(number)
        if word is not None:
            return {"true": True, "false": False, "null": None}[word]
        if punct == "[":
            return seq("]", lambda: value())
        if punct == "{":
            pairs = seq("}", pair)
            return {k: v for k, v in pairs}
        raise ValueError

    def pair():
        k = value()
        if not isinstance(k, str) or at[0] >= len(toks) or toks[at[0]].group(1) != ":":
            raise ValueError
        at[0] += 1
        return k, value()

    def seq(close, item):
        out = []
        while True:
            if at[0] >= len(toks):
                raise ValueError
            if toks[at[0]].group(1) == close:
                at[0] += 1
                return out
            out.append(item())
            if at[0] < len(toks) and toks[at[0]].group(1) == ",":
                at[0] += 1
            elif at[0] >= len(toks) or toks[at[0]].group(1) != close:
                raise ValueError

    try:
        result = value()
    except (ValueError, RecursionError):
        return None
    return result if at[0] == len(toks) else None


def _width(text):
    """等寬字型裡的寬度：中日韓的字算 2 格。"""
    return sum(2 if WIDE.match(c) else 1 for c in text)


def split_beats(tok):
    """'Am:3' → ('Am', 3)；'Am' → ('Am', None)。"""
    m = BEATS_RE.match(tok)
    return (m.group(1), int(m.group(2))) if m else (tok, None)


def cell_word(word):
    """小節裡的一個字 → 標準寫法：和弦（照原本寫法，可帶 :拍數）、'%'、'N.C.'、'?'；'/'、'.' 是「多一拍」回 '+'；看不懂回 None。"""
    t = (word or "").strip()
    if t in SAME:
        return "%"
    if t in ("?", "？"):
        return "?"
    if t in HOLDS:
        return "+"
    name, beats = split_beats(t)
    if NC_RE.match(name):
        return "N.C." + (f":{beats}" if beats else "")
    ch, _, _ = _token_chord(name)
    if not ch:
        return None
    return own_name(ch) + (f":{beats}" if beats else "")


def beats_of(time_sig):
    m = TIME_RE.match(time_sig or "")
    return int(m.group(1)) if m else 4


def make_bar(words, bpb=4, unknown=None):
    """一小節的字 → 一格（list）。'C . . G' → ['C:3', 'G:1']；平均分的拍子不寫數字（'G D/F#' → ['G', 'D/F#']）。"""
    items = []                                                      # [名字, 寫明的拍數, 多出來的拍數]
    for w in words:
        c = cell_word(w)
        if c is None:
            if unknown is not None:
                unknown.append(w)
            items.append(["?", None, 0])
        elif c == "+":
            if items:
                items[-1][2] += 1
        else:
            name, beats = split_beats(c)
            items.append([name, beats, 0])
    if any(it[2] for it in items):
        for it in items:
            it[1] = (it[1] or 1) + it[2]
    out = [[name, beats] for name, beats, _ in items]
    if out and all(b for _, b in out) and len({b for _, b in out}) == 1 and sum(b for _, b in out) == bpb:
        out = [[name, None] for name, _ in out]                     # 平均分＝不用寫拍數
    if len(out) == 1:
        out[0][1] = None
    return [name + (f":{beats}" if beats else "") for name, beats in out][:8]


def _stream_bars(items, bpb):
    """沒有小節線、但有 '/' 拍子記號的一行：照拍子排進一小節 bpb 拍（例 C / / / G / / / → | C | G |）。"""
    bars, cur, used = [], [], 0
    for name, beats in items:
        while beats > 0:
            take = min(beats, bpb - used)
            cur.append([name, take])
            used += take
            beats -= take
            if used == bpb:
                bars.append(cur)
                cur, used = [], 0
    if cur:
        bars.append(cur)
    return [make_bar([f"{n}:{b}" for n, b in bar], bpb) for bar in bars]


def _plain_line(line, offset, bpb):
    """沒有小節線的一行：整行都是和弦＝一個和弦一小節（有 '/' 拍子記號或 'C:2' 拍數就照拍子排，沒寫的算一拍）。
    回 (小節們, 每小節在這行的欄位)；不是和弦行（例如歌詞）回 (None, None)。"""
    words, cols, holds = [], [], False
    for m in re.finditer(r"\S+", line):
        w = m.group(0)
        c = cell_word(w)
        if c is None:
            if DECOR.match(w) or SECTION.match(w):
                continue
            return None, None
        holds = holds or c == "+" or split_beats(c)[1] is not None     # 有拍子記號或寫了拍數：照拍子排
        words.append(c)
        cols.append(_width(line[:m.start()]) + offset)
    if not words or all(w == "+" for w in words):
        return None, None
    if holds:
        items = []
        for w in words:
            if w == "+":
                if items:
                    items[-1][1] += 1
                continue
            name, beats = split_beats(w)
            items.append([name, beats or 1])
        return _stream_bars(items, bpb), []
    return [[w] for w in words], cols


def _bar_line(line, bpb, unknown):
    """有小節線的一行：| C | G D/F# | Am . . G | % |。中間空的格＝同上一小節。"""
    segs = BAR_MARK.split(re.sub(r"[|｜]{2,}", "|", REPEAT_SIGN.sub("|", line)))
    if segs and not segs[0].strip():
        segs = segs[1:]
    if segs and not segs[-1].strip():
        segs = segs[:-1]
    bars = []
    for seg in segs:
        words = [w for w in seg.split() if not re.fullmatch(r"[(（]?[x×X]?\d{0,2}[x×X]?[)）]?", w) or cell_word(w)]
        bars.append(make_bar(words, bpb, unknown) if words else ["%"])
    return [b for b in bars if b]


def _inline_line(line):
    """ChordPro：這是[G]一首[D]簡單的[Em]歌 → 每個和弦一小節，歌詞是它後面那段字。"""
    parts = INLINE.split(line)
    if len(parts) < 3:
        return None, None
    bars, lyrics, lead = [], [], parts[0].strip()
    for i in range(1, len(parts), 2):
        c = cell_word(parts[i])
        if c is None or c == "+":
            continue
        bars.append([c])
        lyrics.append(parts[i + 1].strip())
    if not bars:
        return None, None
    if lead:
        lyrics[0] = (lead + " " + lyrics[0]).strip()
    return bars, lyrics


def _lyric_slices(text, cols):
    """歌詞照和弦的欄位切開（中文字算 2 格寬）。"""
    out, pos, col = [""] * len(cols), 0, 0
    for ch in text:
        while pos + 1 < len(cols) and col >= cols[pos + 1] - 1:
            pos += 1
        out[pos] += ch
        col += _width(ch)
    return [x.strip() for x in out]


def _meta(line, chart):
    """「Key: G」「Capo 2」「4/4」「♩=90」「標題：…」這種資訊行（可以用兩個空白、｜、逗號分開寫在同一行）。"""
    parts = [p.strip() for p in re.split(r"\s{2,}|[｜,，;；]", line.strip()) if p.strip()]
    found = {}
    for p in parts:
        for field, rx in META:
            m = rx.match(p)
            if m:
                found[field] = next(g for g in m.groups() if g)
                break
        else:
            return False
    if "key" in found and parse_key(found["key"]) is None:
        return False
    for field, v in found.items():
        chart[field] = int(v) if field in ("capo", "tempo", "bars_per_line") else v.strip()
    return bool(found)


def _label(line):
    """段落名稱：[主歌]、【副歌】×2、前奏：、Verse 1:、單獨一行的 Chorus、【×2】（沒有名字、整段重複）。
    回 (名稱, 同一行剩下的, 整段重複幾次)；不是段落回 (None, line, 1)。"""
    for rx in (LABEL_BOX, LABEL_COLON):
        m = rx.match(line)
        inner = m.group(1).strip() if m else ""
        if not inner or cell_word(inner):
            continue
        if rx is LABEL_BOX and REPEAT_ONLY.match(inner):
            n = int(re.sub(r"\D", "", inner))
            return "", m.group(2), n if 2 <= n <= 16 else 1
        if REPEAT_ONLY.match(inner):
            continue
        reps, body = _repeat(m.group(2))
        return (inner, "", reps) if reps > 1 and not body.strip() else (inner, m.group(2), 1)
    t = line.strip()
    if SECTION.match(t) and not cell_word(t) and not DECOR.match(t):
        return t.strip("[]()（）【】"), "", 1
    return None, line, 1


def _repeat(line):
    """行尾的 (x2)、x3、2次，或 |: … :| → (次數, 拿掉之後的行)；沒有回 (1, line)。"""
    m = REPEAT_TAIL.search(line)
    if m and (m.group(1) or m.group(2)):
        n = int(m.group(1) or m.group(2))
        if 2 <= n <= 16:
            return n, line[:m.start()]
    if re.search(r"[:：]\s*[|｜]", line):
        return 2, line
    return 1, line


def parse_progression(text):
    """打的或貼的和弦進行 → 小節譜（dict，格式見 README）；回 (譜, 看不懂的字)。
    認得：| C | G D/F# | Am | F |、C G Am F（一個和弦一小節）、C / / / G / / /（照拍子）、[主歌]／前奏：段落、
    %、N.C.、(x2)、|: :|、Key／Capo／4/4／♩=90 資訊行、和弦在上歌詞在下（歌詞照欄位分到小節）、[C] 夾在歌詞裡。"""
    chart = {"title": "", "artist": "", "key": "", "capo": 0, "time": "4/4", "tempo": None, "bars_per_line": 4,
             "sections": [], "notes": ""}
    unknown, sec, last, prev_n, closed = [], None, None, 0, False  # last：上一行和弦的 (段落, 第一個小節, 欄位)

    def section(name):
        s = {"name": name, "bars": [], "lyrics": []}
        chart["sections"].append(s)
        return s

    def repeat(n, reps):
        """最後 n 小節重複 reps 次：剛好是整段＝整段重複；不是就把這幾小節拆成自己一段（沒有名字）。"""
        cur = chart["sections"][-1]
        if len(cur["bars"]) > n:
            moved_b, moved_l = cur["bars"][-n:], cur["lyrics"][-n:]
            del cur["bars"][-n:], cur["lyrics"][-n:]
            cur = section("")
            cur["bars"], cur["lyrics"] = moved_b, moved_l
        cur["repeat"] = reps
        return cur

    for raw in (text or "").splitlines():
        line = raw.rstrip()
        if not line.strip():
            last = None
            continue
        if not chart["sections"] and _meta(line, chart):
            continue
        bpb = beats_of(chart["time"])
        label, rest, hdr_reps = _label(line)
        if label is not None:
            sec, last, prev_n, closed = section(label), None, 0, False
            if hdr_reps > 1:
                sec["repeat"] = hdr_reps
            if not rest.strip():
                continue
        offset = _width(line[:len(line) - len(rest)]) if label is not None else 0
        reps, body = _repeat(rest)
        if not body.strip():                                        # 單獨一行的 (x2)：上一行重複
            if reps > 1 and prev_n:
                sec, last, closed = repeat(prev_n, reps), None, True
            continue
        lyrics, cols = None, None
        if BAR_MARK.search(body):
            bars = _bar_line(body, bpb, unknown)
        else:
            bars, cols = _plain_line(body, offset, bpb)
            if bars is None:
                bars, lyrics = _inline_line(body)
        if not bars:                                                # 歌詞行：照欄位分給上一行的和弦
            if last:
                s, start, c = last
                for i, lyr in enumerate(_lyric_slices(body, c)):
                    s["lyrics"][start + i] = lyr
                if reps > 1:                                        # 歌詞行尾的 (x2)：上面那行和弦重複
                    sec, closed = repeat(prev_n, reps), True
            last = None
            continue
        if sec is None or closed:
            sec, closed = section(""), False
        start = len(sec["bars"])
        sec["bars"] += bars
        sec["lyrics"] += lyrics or [""] * len(bars)
        last = (sec, start, cols) if cols and len(cols) == len(bars) else None
        prev_n = len(bars)
        if reps > 1:
            sec, last, closed = repeat(len(bars), reps), None, True
    return chart, unknown


def _num(v, lo, hi, default):
    try:
        n = int(v)
    except (TypeError, ValueError):
        return default
    return n if lo <= n <= hi else default


def _text(v, limit):
    return str(v).strip()[:limit] if isinstance(v, (str, int, float)) and not isinstance(v, bool) else ""


def normalize_chart(obj):
    """AI 填的（或解析出來的）小節譜 → 整理好、檢查過的；回 (譜, 問題)。看不懂的和弦換成 '?' 並列在問題裡。"""
    problems, unknown = [], []
    if not isinstance(obj, dict):
        return None, ["不是小節譜（要是一個 {…}）"]
    time_sig = obj.get("time") if TIME_RE.match(str(obj.get("time") or "")) else "4/4"
    bpb = beats_of(time_sig)
    chart = {"title": _text(obj.get("title"), 80), "artist": _text(obj.get("artist"), 80), "key": "",
             "capo": _num(obj.get("capo"), 0, 11, 0), "time": time_sig, "tempo": _num(obj.get("tempo"), 20, 320, None),
             "bars_per_line": _num(obj.get("bars_per_line"), 1, 8, 4), "sections": [], "notes": _text(obj.get("notes"), 500)}
    key = _text(obj.get("key"), 12)
    if key and parse_key(key):
        chart["key"] = key_name(parse_key(key))
    elif key:
        problems.append(f"看不懂調「{key}」，改用程式猜的")
    total = 0
    for s in (obj.get("sections") or [])[:MAX_SECTIONS]:
        if not isinstance(s, dict):
            continue
        bars = []
        for b in (s.get("bars") or []):
            if total >= MAX_BARS:
                problems.append(f"太長了，只收前 {MAX_BARS} 小節")
                break
            words = b.split() if isinstance(b, str) else [w for x in b for w in str(x).split()] if isinstance(b, list) else []
            bars.append(make_bar(words, bpb, unknown) if words else ["%"])
            total += 1
        if not bars:
            continue
        sec = {"name": _text(s.get("name"), 24), "bars": bars}
        if _num(s.get("repeat"), 2, 16, None):
            sec["repeat"] = int(s["repeat"])
        lyrics = [_text(x, 80) for x in (s.get("lyrics") or [])][:len(bars)] if isinstance(s.get("lyrics"), list) else []
        if any(lyrics):
            sec["lyrics"] = lyrics + [""] * (len(bars) - len(lyrics))
        chart["sections"].append(sec)
    marks = []
    image = obj.get("image") if isinstance(obj.get("image"), dict) else {}
    for mk in (image.get("marks") or [])[:MAX_MARKS]:
        if not isinstance(mk, dict):
            continue
        c = cell_word(_text(mk.get("chord"), 16))
        try:
            x, y = float(mk.get("x")), float(mk.get("y"))
        except (TypeError, ValueError):
            continue
        if c and c != "+" and 0 <= x <= 1 and 0 <= y <= 1:
            marks.append({"x": round(x, 4), "y": round(y, 4), "chord": split_beats(c)[0]})
    if marks:
        chart["image"] = {"marks": marks}
    if unknown:
        problems.append("看不懂的和弦先標成 ?：" + "、".join(dict.fromkeys(unknown)))
    if not chart["key"]:
        found = chart_chords(chart)
        if found:
            chart["key"] = key_name(detect_key(found))
    return chart, problems


def chart_input(text):
    """/chord_chart 收到的字 → (譜, 問題)：{ 開頭當 JSON，其他當和弦進行或譜。"""
    t = (text or "").strip()
    if re.match(r"^(?:```[a-zA-Z]*\s*)?\{", t):
        obj = read_json(t)
        if obj is None:
            return None, ["JSON 格式不對（括號、引號、逗號）"]
        return normalize_chart(obj)
    chart, unknown = parse_progression(t)
    chart, problems = normalize_chart(chart)
    if unknown:
        problems = [p for p in problems if not p.startswith("看不懂的和弦")] + \
            ["看不懂的字標成 ?：" + "、".join(dict.fromkeys(unknown))]
    return chart, problems


def chart_chords(chart):
    """譜裡依序出現的每個和弦（parse_chord 的 dict）；%、N.C.、? 跳過。照片上的標記不算。"""
    out = []
    for s in chart.get("sections") or []:
        for bar in s["bars"]:
            for tok in bar:
                ch = parse_chord(split_beats(tok)[0])
                if ch:
                    out.append(ch)
    return out


def chart_names(chart):
    """譜裡用到的和弦，照譜上的寫法、不重複、照出現順序。"""
    out = []
    for s in chart.get("sections") or []:
        for bar in s["bars"]:
            for tok in bar:
                name = split_beats(tok)[0]
                if parse_chord(name) and name not in out:
                    out.append(name)
    return out


def _tp_token(tok, n, key):
    name, beats = split_beats(tok)
    ch = parse_chord(name)
    if not ch:
        return tok
    return chord_name(ch, n, key) + (f":{beats}" if beats else "")


def transpose_chart(chart, n, key):
    """整份小節譜（和照片標記）移 n 個半音、照 key 的調號寫；回新的一份，原本的不動。"""
    out = dict(chart, key=key_name(key) if key else chart.get("key", ""))
    out["sections"] = [dict(s, bars=[[_tp_token(t, n, key) for t in bar] for bar in s["bars"]])
                       for s in chart.get("sections") or []]
    if chart.get("image"):
        out["image"] = {"marks": [dict(m, chord=_tp_token(m["chord"], n, key)) for m in chart["image"]["marks"]]}
    return out


def bar_text(bar):
    """一格的字：平均分拍＝和弦之間空兩格；有寫拍數＝每多一拍一個「.」（Am . . G）。"""
    if any(split_beats(t)[1] for t in bar):
        parts = []
        for t in bar:
            name, beats = split_beats(t)
            parts.append(name + " ." * ((beats or 1) - 1))
        return " ".join(parts)
    return "  ".join(bar)


def chart_head(chart):
    bits = [f"{chart['key']} 調" if chart.get("key") else "", chart.get("time") or "",
            f"Capo {chart['capo']}" if chart.get("capo") else "", f"♩={chart['tempo']}" if chart.get("tempo") else ""]
    name = " — ".join(x for x in (chart.get("title"), chart.get("artist")) if x)
    return (name + "｜" if name else "") + "・".join(b for b in bits if b)


def chart_text(chart, per_line=None):
    """等寬字的小節格子：每段一個標題、每行 per_line 小節、每格一樣寬；有歌詞的行下面列一行 ♪。"""
    per = per_line or chart.get("bars_per_line") or 4
    cells = [bar_text(b) for s in chart["sections"] for b in s["bars"]]
    w = max([6] + [len(c) for c in cells])
    lines = []
    for s in chart["sections"]:
        rep = f"×{s['repeat']}" if s.get("repeat") else ""
        if s.get("name") or rep:
            lines.append(f"【{s['name']}】{rep}" if s.get("name") else f"【{rep}】")
        lyr = s.get("lyrics") or []
        for i in range(0, len(s["bars"]), per):
            row = s["bars"][i:i + per]
            lines.append("|" + "|".join(" " + bar_text(b).ljust(w) + " " for b in row) + "|")
            words = [x for x in lyr[i:i + per] if x]
            if words:
                lines.append("  ♪ " + " / ".join(words))
    return "\n".join(lines)


# ── 工具 ─────────────────────────────────────────────────────────────────────

MAX_SHEET = 12000
CHUNK = 3500
USAGE_TP = ("用法：/chord_tp <移法> 再貼譜（譜放下一行）\n"
            "移法：+2、-3、升2、降1、G→A、到 A\n"
            "譜：和弦在上一行、歌詞在下一行，或 [C] 夾在歌詞裡都可以。\n"
            "同一份譜再換一種移法：/chord_tp +1（不用再貼）")


def empty():
    return {"last": "", "at": 0, "chart": None, "chart_at": 0}


def chunks(text, size=CHUNK):
    """太長的訊息切成幾則（照行切）。"""
    out, cur = [], ""
    for line in text.split("\n"):
        if cur and len(cur) + len(line) + 1 > size:
            out.append(cur)
            cur = ""
        cur = (cur + "\n" + line) if cur else line
    if cur:
        out.append(cur)
    return out or [""]


TIER_OF = {**{q: "basic" for q in QUAL_ORDER}, **{q: "extended" for q in EXTENDED_ORDER},
           **{q: "omit" for q in OMIT_ORDER}}


def _lib_voicings(vs):
    """面板的按法：全部都給（shown＝false 的是【待實測】，面板不畫）；沒有文字說明。"""
    shown = _shown(vs)
    return [{"frets": list(v["frets"]), "fingers": list(v["fingers"]), "label": short_label(v), "kind": v["kind"],
             "source": v["source"], "shown": any(v is s for s in shown)} for v in vs]


def library():
    """面板用：資料裡的全部和弦（跟聊天裡同一份）。lib：「根音_種類」→ 按法；slash：斜線和弦（common＝低音是三、五、
    降七音，面板預設只列這些）；qualities：種類（tier：basic 預設顯示、extended 放「更多」、omit 只在查名稱時用）。"""
    lib, slash = {}, []
    for (r, q, bass), (tier, vs) in all_chords():
        if bass is None:
            lib[f"{SHARP[r]}_{q}"] = _lib_voicings(vs)
        else:
            slash.append({"name": std_name(r, q, bass), "root": r, "quality": q, "bass": bass,
                          "common": (bass - r) % 12 in SLASH_COMMON, "voicings": _lib_voicings(vs)})
    quals = [{"id": q, "suffix": QUAL[q][0], "label": QUAL[q][1], "tones": list(QUAL[q][2]), "tier": TIER_OF[q]}
             for q in QUAL_ORDER + EXTENDED_ORDER + OMIT_ORDER]
    return {"lib": lib, "slash": slash, "qualities": quals, "suffix_map": {k: v for k, v in SUFFIX_EXACT.items()},
            "patterns": [{"name": n, "seq": s} for n, s in PATTERNS]}


USAGE_CHART = ("用法：/chord_chart 換行貼和弦進行（或譜、或小節譜 JSON）\n"
               "・| C | G D/F# | Am | F |（一格一小節；一格裡兩個和弦＝各兩拍，Am . . G＝Am 三拍、G 一拍）\n"
               "・C G Am F（沒有小節線＝一個和弦一小節）\n"
               "・[主歌]、前奏：寫段落；%＝同上一小節；N.C.＝不彈；(x2)＝這行重複\n"
               "・第一行可以先寫移法：/chord_chart +2；不貼＝用上次的譜")


def install(app, pack):
    g = pack.group

    def last_sheet(user):
        return (pack.store.of(user).load(empty()) or {}).get("last", "")

    def remember(user, sheet):
        sheet = sheet[:MAX_SHEET]

        def put(d):
            d["last"], d["at"] = sheet, int(time.time())
        pack.store.of(user).update(put, empty())

    def send(api, chat_id, text):
        for part in chunks(text):
            api.send_message(chat_id, part)

    send_image = getattr(kit, "send_image", None)          # SYNOX SDK 0.2.5 起；舊版 SYNOX 沒有＝只送文字
    edit_image = getattr(kit, "edit_image", None)

    def interactive(api):
        """按鈕翻頁只給人用：經 AI 呼叫（via_ai）的一律不出按鈕，回固定的預設按法＋文字。"""
        return not getattr(api, "via_ai", False)

    def picture(api, chat_id, cells, caption, title, markup=None):
        """送和弦圖（一張，好幾個和弦排一列）；送不了（舊版 SYNOX、channel 不收）回 False，呼叫的人改送文字。"""
        if send_image is None or not cells:
            return False
        try:
            img = render_cells(cells, title)
        except Exception:                                   # 畫圖壞掉不擋文字
            return False
        out = send_image(api, chat_id, [img], caption=caption, reply_markup=markup)
        return bool((out or {}).get("ok"))

    def picture_or_text(api, chat_id, cells, caption, title, markup=None, text=None):
        """圖＋圖說（使用者看到的）；經 AI 呼叫時不出按鈕，文字（text，沒給＝圖說）另外給 AI（SYNOX 會再補
        「已經傳了 N 張圖」）；圖送不出去就送文字。"""
        via_ai = getattr(api, "via_ai", False)
        ok = picture(api, chat_id, cells, caption, title, None if via_ai else markup)
        if via_ai or not ok:
            send(api, chat_id, text or caption)
            if cells:
                html, plain = chord_tab_reply(cells, AI_TAB_NOTE if via_ai else "")
                if len(plain) > CHUNK:
                    send(api, chat_id, plain)
                else:
                    api.send_message(chat_id, html)

    def unknown_reply(api, chat_id, raw, bad):
        api.send_message(chat_id, "❓ " + "；".join(bad or [f"看不懂「{raw}」是什麼和弦"])
                         + "\n例：/chord Am7、/chord D/F#、/chord Bb F Gm、/chord F major 7")

    def first_voicing(c):
        vs = voicings(c["root"], c["quality"], c["bass"])
        return vs[0] if vs else None

    def chord_cells(chords, pick, notes=False, key=None):
        """每個和弦挑一個按法 → (圖的格子, 備用文字的行, 找不到按法的名稱)。"""
        cells, lines, missing = [], [], []
        for c in chords[:MAX_DIAGRAMS]:
            v = pick(c)
            if v is None:
                missing.append(own_name(c))
                continue
            cells.append(diagram_cell(c, v, notes=notes, key=key))
            lines.append(short_line(c, v))
        return cells, lines, missing

    def tail_lines(chords, bad=(), missing=()):
        """圖說最後的短句：近似的（C7b13 先用 C7）、找不到按法的、看不懂的。"""
        out = [approx_note(c).strip("（）") for c in chords[:MAX_DIAGRAMS] if c.get("approx")]
        if missing:
            out.append("找不到好按的按法：" + "、".join(missing))
        if bad:
            out.append("⚠️ " + "；".join(bad))
        return out

    def show_chords(api, chat_id, chords, bad=(), detail=False):
        """只給圖：一個和弦＝第一個按法（可以翻頁）；好幾個＝每個的第一個按法排成一張。圖說只有名稱＋短標籤。
        detail＝再送一張標了組成音的圖。"""
        names = [own_name(c) for c in chords]
        if len(chords) == 1:
            ch = chords[0]
            vs = voicings(ch["root"], ch["quality"], ch["bass"])
            if not vs:
                api.send_message(chat_id, f"🎸 {names[0]}：找不到好按的按法。")
                return
            caption = page_caption(ch, vs, 0)
            markup = pager_markup(ch, 0, len(vs)) if interactive(api) else None
            cells, lines = [diagram_cell(ch, vs[0])], [short_line(ch, vs[0])]
            tail = tail_lines([], bad)
        else:
            cells, lines, missing = chord_cells(chords, first_voicing)
            caption = "🎸 " + " ".join(names)
            markup = multi_markup(chords) if interactive(api) else None
            tail = tail_lines(chords, bad, missing)
        caption = "\n".join([caption] + tail)
        picture_or_text(api, chat_id, cells, caption, " ".join(names) + " 和弦圖", markup,
                        text="\n".join([caption.split("\n")[0]] + lines + tail))
        if detail:
            notes_picture(api, chat_id, chords, (), True)

    def notes_picture(api, chat_id, chords, bad=(), every=False):
        """標了組成音的和弦圖：每條弦下面寫彈到的音。every＝每個和弦的全部按法（/chord_info），不然＝第一個（/chord_tones）。"""
        key = detect_key(chords) if len(chords) > 1 else None
        if every:
            cells, lines, missing = [], [], []
            for c in chords[:MAX_DIAGRAMS]:
                vs = voicings(c["root"], c["quality"], c["bass"])
                if not vs:
                    missing.append(own_name(c))
                for v in vs:
                    cells.append(diagram_cell(c, v, notes=True, key=key))
                    lines.append(short_line(c, v))
            head = "🎸 " + "　".join(f"{own_name(c)}：{len(voicings(c['root'], c['quality'], c['bass']))} 種按法"
                                    for c in chords[:MAX_DIAGRAMS])
        else:
            cells, lines, missing = chord_cells(chords, first_voicing, notes=True, key=key)
            head = "🎵 " + "　".join(f"{own_name(c)}：{tone_names(c, key)}" for c in chords[:MAX_DIAGRAMS])
        caption = "\n".join([head] + tail_lines(chords, bad, missing))
        cells = cells[:MAX_DIAGRAMS * 2]
        notes_text = [f"{ln}　每條弦：{' '.join(n or 'x' for n in c['notes'])}" for ln, c in zip(lines, cells)]
        picture_or_text(api, chat_id, cells, caption, " ".join(own_name(c) for c in chords) + " 組成音",
                        text="\n".join([caption] + notes_text))

    def parse_input(api, chat_id, raw):
        """一串和弦 → (和弦, 看不懂的)。都看不懂就回覆、回 None。"""
        chords, bad = resolve_chords(raw)
        if not chords:
            unknown_reply(api, chat_id, raw, bad)
            return None
        return chords, bad

    def show(api, chat_id, user, values):
        raw = values["text"].strip()
        detail = bool(re.search(r"(?:^|\s)(?:說明|詳細|detail|info|組成音)$", raw, re.I))
        if detail:
            raw = re.sub(r"\s*(?:說明|詳細|detail|info|組成音)$", "", raw, flags=re.I).strip()
        key = parse_key(raw)
        if key and raw.endswith(("調", "小調", "大調")):
            key_reply(api, chat_id, key)
            return
        got = parse_input(api, chat_id, raw)
        if got:
            show_chords(api, chat_id, got[0], got[1], detail)

    def info(api, chat_id, user, values):
        got = parse_input(api, chat_id, values["text"].strip())
        if got:
            notes_picture(api, chat_id, got[0], got[1], every=True)

    def alt(api, chat_id, user, values):
        raw = values["text"].strip()
        m = re.match(r"^(.*?)\s+(\d{1,2})$", raw)
        idx = int(m.group(2)) - 1 if m else 0
        got = parse_input(api, chat_id, m.group(1) if m else raw)
        if not got:
            return
        ch = got[0][0]
        vs = voicings(ch["root"], ch["quality"], ch["bass"])
        if not vs:
            api.send_message(chat_id, f"🎸 {own_name(ch)}：找不到好按的按法。")
            return
        if not 0 <= idx < len(vs):
            api.send_message(chat_id, f"❓ {own_name(ch)} 只有 {len(vs)} 種按法（1～{len(vs)}）。")
            return
        caption = page_caption(ch, vs, idx)
        markup = pager_markup(ch, idx, len(vs)) if interactive(api) else None
        full = caption + "\n" + "\n".join(f"{i + 1}. {short_line(ch, v)}" for i, v in enumerate(vs))
        picture_or_text(api, chat_id, [diagram_cell(ch, vs[idx])], caption, f"{own_name(ch)} 和弦圖", markup, text=full)

    def page_to(api, chat_id, message_id, ch, i, edit):
        vs = voicings(ch["root"], ch["quality"], ch["bass"])
        if not vs:
            return
        i %= len(vs)
        caption, markup = page_caption(ch, vs, i), pager_markup(ch, i, len(vs))
        img = render_cells([diagram_cell(ch, vs[i])], f"{own_name(ch)} 和弦圖")
        if edit and edit_image is not None:
            edit_image(api, chat_id, message_id, [img], caption=caption, reply_markup=markup)
        elif send_image is not None:
            send_image(api, chat_id, [img], caption=caption, reply_markup=markup)
        else:
            api.send_message(chat_id, caption + "\n" + short_line(ch, vs[i]), reply_markup=markup)

    def on_button(api, cb):
        """和弦圖的按鈕：v:<第幾個>:<和弦>＝這一則換成那個按法；o:<和弦>＝另開一則翻頁；i:<和弦…>＝標了組成音的圖；
        m:<根音>＝這個根音的延伸和弦。"""
        try:
            api.answer_callback_query(cb.cq_id)
        except Exception:
            pass
        parts = cb.data[len(CB_PREFIX):].split(":", 2)
        action = parts[0] if parts else ""
        if action == "v" and len(parts) == 3 and parts[1].isdigit():
            chords, _ = resolve_chords(parts[2])
            if chords:
                page_to(api, cb.chat_id, cb.message_id, chords[0], int(parts[1]), edit=True)
        elif action == "o" and len(parts) >= 2:
            chords, _ = resolve_chords(":".join(parts[1:]))
            if chords:
                ch = chords[0]
                page_to(api, cb.chat_id, 0, ch, 1 if len(voicings(ch["root"], ch["quality"], ch["bass"])) > 1 else 0,
                        edit=False)
        elif action == "i" and len(parts) >= 2:
            chords, _ = resolve_chords(":".join(parts[1:]))
            if chords:
                notes_picture(api, cb.chat_id, chords)
        elif action == "m" and len(parts) >= 2:
            root_reply(api, cb.chat_id, ":".join(parts[1:]), more=True)

    def tones(api, chat_id, user, values):
        got = parse_input(api, chat_id, values["text"].strip())
        if got:
            notes_picture(api, chat_id, got[0], got[1])

    def easy(api, chat_id, user, values):
        got = parse_input(api, chat_id, values["text"].strip())
        if not got:
            return
        chords, bad = got
        cells, lines, missing = chord_cells(chords, easiest)
        labels = []
        for c in chords[:MAX_DIAGRAMS]:
            v = easiest(c)
            if v is not None:
                hard = v["kind"] not in ("open", "easy") and v["label"] != "開放"
                other = no_barre_slash(c) if hard else None
                labels.append(f"{own_name(c)} · {v['label']}" + (f"（不想橫按：{other}）" if other else
                                                                  "（要橫按）" if hard else ""))
        caption = "\n".join(["🎸 最好按的按法：" + "　".join(labels)] + tail_lines(chords, bad, missing))
        picture_or_text(api, chat_id, cells, caption, " ".join(own_name(c) for c in chords) + " 簡易和弦圖",
                        text="\n".join([caption] + lines))

    def root_reply(api, chat_id, raw, more=False):
        """一個根音的和弦排成一張圖：預設＝常用的 8 種；more＝延伸和弦（11、13、7b9…）。"""
        import unicodedata
        raw = unicodedata.normalize("NFKC", (raw or "").strip())
        raw = raw[:1].upper() + raw[1:]
        name = raw.replace(" ", "")
        pc = note_pc(name)
        if pc is None:
            api.send_message(chat_id, f"❓ 「{raw}」不是根音。例：/chord_all C、/chord_all Bb、/chord_all F# 更多")
            return
        quals = EXTENDED_ORDER if more else ALL_QUALITIES
        chords = [{"root": pc, "root_txt": name, "suffix": QUAL[q][0], "quality": q, "bass": None, "approx": False}
                  for q in quals]
        cells, lines, _ = chord_cells(chords, first_voicing)
        caption = f"🎸 {name} 開頭的{'延伸和弦' if more else '常用和弦'}"
        markup = None
        if not more and interactive(api):
            markup = {"inline_keyboard": [[{"text": "更多（延伸和弦）", "callback_data": f"{CB_PREFIX}m:{name}"}]]}
        picture_or_text(api, chat_id, cells, caption, f"{name} {'延伸' if more else '常用'}和弦圖", markup,
                        text="\n".join([caption] + lines))

    def all_(api, chat_id, user, values):
        raw = values["text"].strip()
        more = bool(re.search(r"\s*(?:更多|延伸|more)$", raw, re.I))
        root_reply(api, chat_id, re.sub(r"\s*(?:更多|延伸|more)$", "", raw, flags=re.I), more)

    def basic(api, chat_id, user, values):
        chords = [parse_chord(n) for n in BASIC]
        cells, lines, _ = chord_cells(chords, first_voicing)
        caption = "🎸 入門先練這 8 個（都不用橫按）"
        picture_or_text(api, chat_id, cells, caption, "入門和弦圖", text="\n".join([caption] + lines))

    def prog(api, chat_id, user, values):
        import unicodedata
        raw = unicodedata.normalize("NFKC", (values.get("text") or "").strip())
        head, _, pick = raw.partition(" ")
        key = parse_key(head)
        if key is None:
            api.send_message(chat_id, "❓ 第一個字寫調：/chord_prog G、/chord_prog G 卡農、/chord_prog Am 2")
            return
        found = find_progression(key, pick)
        if found is None:
            api.send_message(chat_id, f"❓ {key_name(key)} 調沒有「{pick}」這個進行，可以選：\n" + progression_list(key))
            return
        name, chords = found
        names = [chord_name(c, 0, key) for c in chords]
        uniq = [dict(c, root_txt=spell(c["root"], key)) for c in _uniq(chords)]
        cells, lines, _ = chord_cells(uniq, easiest)
        caption = (f"🎸 {key_name(key)} 調・{name}\n" + " → ".join(names)
                   + "\n其他進行：" + "；".join(progression_list(key).split("\n")))
        picture_or_text(api, chat_id, cells, caption, f"{key_name(key)} 調 {name} 和弦圖",
                        text="\n".join([caption] + lines))

    def key_reply(api, chat_id, key):
        """一個調：和弦與常見進行（字），加這個調七個和弦的圖。"""
        chords = [dict(ch, root_txt=spell(ch["root"], key)) for _, ch in key_chords(key)]
        cells, lines, _ = chord_cells(chords, easiest)
        caption = describe_key(key)
        picture_or_text(api, chat_id, cells, caption, f"{key_name(key)} 調和弦圖", text="\n".join([caption] + lines))

    def tp(api, chat_id, user, values):
        spec, sheet = split_spec(values["text"])
        if spec is None:
            api.send_message(chat_id, "❓ 第一行要寫怎麼移（+2、-3、G→A、到 A）。\n" + USAGE_TP)
            return
        if not sheet.strip():
            sheet = last_sheet(user)
            if not sheet:
                api.send_message(chat_id, "📄 還沒有譜。" + USAGE_TP)
                return
        else:
            remember(user, sheet)
        chords = chords_in(sheet)
        if not chords:
            api.send_message(chat_id, "❓ 這份譜裡找不到和弦。和弦要自己一行（C  G  Am  F），或寫成 [C] 夾在歌詞裡。")
            return
        src = detect_key(chords)
        parsed = parse_shift(spec, src)
        if parsed is None:
            api.send_message(chat_id, f"❓ 看不懂移法「{spec}」。\n" + USAGE_TP)
            return
        n, target = parsed
        dst = target or ((src[0] + n) % 12, src[1])
        out = rewrite(sheet, lambda ch: chord_name(ch, n, dst))
        names = unique_names(chords, n, dst)
        shown_src = ((dst[0] - n) % 12, dst[1])
        head = [f"🎸 移調：{key_name(shown_src)} → {key_name(dst)}（{shift_label(n)}）",
                f"和弦：{' '.join(names)}"]
        hard = [chord_name(ch, n, dst) for ch in _uniq(chords) if difficulty(ch, n) >= 3]
        if hard:
            head.append(f"要橫按：{'、'.join(hard)}")
            moved = [dict(c, root=(c["root"] + n) % 12, bass=None if c["bass"] is None else (c["bass"] + n) % 12)
                     for c in chords]
            best = capo_options(moved, dst)[0]
            if best[0]:
                head.append(f"💡 少按橫按：{capo_line(best, moved)}（/chord_capo 看整份）")
        if flattened(sheet):
            head.append(FLAT_NOTE)
        send(api, chat_id, "\n".join(head) + "\n\n" + out)

    def capo(api, chat_id, user, values):
        raw = (values.get("text") or "").strip("\n")
        first, _, rest = raw.partition("\n")
        head, _, tail = first.strip().partition(" ")
        force = None
        if re.fullmatch(r"(?:capo\s*)?\d{1,2}", first.strip(), re.I):
            force, raw = int(re.sub(r"\D", "", first)), rest
        elif re.fullmatch(r"\d{1,2}", head) and tail:
            force, raw = int(head), (tail + ("\n" + rest if rest else ""))
        key_only = parse_key(raw.strip()) if raw.strip() and "\n" not in raw.strip() and " " not in raw.strip() else None
        if key_only:
            chords = [ch for _, ch in key_chords(key_only)[:6]]
            sheet = ""
            src = key_only
        else:
            sheet = raw if raw.strip() else last_sheet(user)
            if raw.strip():
                remember(user, raw)
            chords = chords_in(sheet)
            if not chords:
                api.send_message(chat_id, "📄 給我譜或調：/chord_capo Bb、/chord_capo（用上次貼的譜）、"
                                          "/chord_capo 3（直接改成夾第 3 格的手型）")
                return
            src = detect_key(chords)
        if force is not None and not 0 <= force <= 11:
            api.send_message(chat_id, "❓ Capo 只能夾第 0～11 格。")
            return
        lines = [f"🎸 Capo 建議（原調 {key_name(src)}；夾越低越好、橫按越少越好）"]
        opts = capo_options(chords, src)
        for i, opt in enumerate(opts, 1):
            lines.append(f"{i}. {capo_line(opt, chords)}{' ⭐' if i == 1 else ''}")
        use = force if force is not None else opts[0][0]
        shape_key = ((src[0] - use) % 12, src[1])
        if force is not None and all(o[0] != force for o in opts):
            cost = capo_options(chords, src, limit=12)
            mine = next(o for o in cost if o[0] == force)
            lines.append(f"你選的：{capo_line(mine, chords)}")
        if sheet:
            lines += ["", f"── 夾 Capo {use}、照 {key_name(shape_key)} 調手型彈的譜 ──" if use else "── 原譜 ──",
                      rewrite(sheet, lambda ch: chord_name(ch, -use, shape_key))]
            if flattened(sheet):
                lines.append(FLAT_NOTE)
        send(api, chat_id, "\n".join(lines))

    def arp(api, chat_id, user, values):
        raw = values["text"].strip()
        words = [t for t in re.split(r"[\s,，、]+", raw) if t]
        pattern = PATTERNS[0][1]
        # 最後一個字是型態（1～5 或 T1213121）、而且不是和弦的尾巴（Am 7 的 7 不算型態：型態只認 1～5）
        if words and parse_pattern(words[-1]) and not parse_chord(words[-1]) \
                and (not words[-1].isdigit() or int(words[-1]) <= len(PATTERNS)):
            pattern = parse_pattern(words.pop())
        chords, bad = resolve_chords(" ".join(words))
        if not chords:
            api.send_message(chat_id, ("❓ " + "；".join(bad) + "\n" if bad else "❓ ")
                             + "例：/chord_arp Am F C G、/chord_arp C 2（第 2 種型態）、/chord_arp G T121\n"
                             + "\n".join(f"{i}. {n} {s}" for i, (n, s) in enumerate(PATTERNS, 1)))
            return
        html, text = arp_reply(chords, pattern)
        if getattr(api, "via_ai", False):
            from isdtelekit.core.richtext import Html, esc
            html, text = Html(html + "\n" + esc(AI_ARP_NOTE)), text + "\n" + AI_ARP_NOTE
        if bad:
            from isdtelekit.core.richtext import Html, esc
            warn = "⚠️ " + "；".join(bad)
            html, text = Html(html + "\n" + esc(warn)), text + "\n" + warn
        if len(text) > CHUNK:
            send(api, chat_id, text)
        else:
            api.send_message(chat_id, html)
        cells = [diagram_cell(c, vs[0]) for c in chords[:MAX_DIAGRAMS]
                 for vs in [voicings(c["root"], c["quality"], c["bass"])] if vs]
        if not picture(api, chat_id, cells, "左手按法（和 TAB 同一組）", " ".join(own_name(c) for c in chords) + " 和弦圖") \
                and cells:
            api.send_message(chat_id, chord_tab_reply(cells, "左手按法（和 TAB 同一組）")[0])     # 圖送不出去：文字版

    def change(api, chat_id, user, values):
        chords, bad = resolve_chords(values["text"].strip())
        if len(chords) != 2:
            api.send_message(chat_id, ("❓ " + "；".join(bad) + "\n" if bad else "❓ ")
                             + "給我兩個和弦：/chord_change C Am（從 C 換到 Am）")
            return
        a, b = chords
        va = voicings(a["root"], a["quality"], a["bass"])
        vb = voicings(b["root"], b["quality"], b["bass"])
        if not va or not vb:
            api.send_message(chat_id, "🎸 其中一個和弦找不到好按的按法。")
            return
        caption = change_text(own_name(a), va[0], own_name(b), vb[0])
        picture_or_text(api, chat_id, [diagram_cell(a, va[0]), diagram_cell(b, vb[0])], caption,
                        f"{own_name(a)} 換到 {own_name(b)}",
                        text="\n".join([caption, short_line(a, va[0]), short_line(b, vb[0])]))

    def strum(api, chat_id, user, values):
        raw = (values.get("text") or "").strip()
        if not raw:
            send(api, chat_id, strum_list())
            return
        i = find_rhythm(raw)
        if i is None:
            api.send_message(chat_id, f"❓ 找不到刷法「{raw}」。\n" + strum_list())
            return
        html, _text = strum_reply(i)
        api.send_message(chat_id, html)

    def key_(api, chat_id, user, values):
        key = parse_key(values["text"])
        if key is None:
            chords = chords_in(values["text"]) or [c for c in (parse_chord(t) for t in values["text"].split()) if c]
            if not chords:
                api.send_message(chat_id, "❓ 例：/chord_key G、/chord_key Am、/chord_key Bb")
                return
            key = detect_key(chords)
            api.send_message(chat_id, f"🔎 這些和弦看起來是 {key_name(key)} 調。")
        key_reply(api, chat_id, key)

    def saved(user):
        return pack.store.of(user).load(empty()) or {}

    def keep_chart(user, chart):
        def put(d):
            d["chart"], d["chart_at"] = chart, int(time.time())
        pack.store.of(user).update(put, empty())

    def chart_cmd(api, chat_id, user, values):
        raw = (values.get("text") or "").strip("\n")
        spec, body = split_spec(raw)
        if spec is None:
            body = raw
        chart, problems = None, []
        if not body.strip():
            d = saved(user)
            if d.get("chart") and d.get("chart_at", 0) >= d.get("at", 0):
                chart = d["chart"]                                  # 上次的小節譜比上次貼的譜新
            elif d.get("last"):
                chart, problems = chart_input(d["last"])
            else:
                api.send_message(chat_id, "📄 還沒有譜。" + USAGE_CHART)
                return
        else:
            chart, problems = chart_input(body)
            if chart and not body.lstrip().startswith(("{", "```")):
                remember(user, body)
        if not chart or not chart["sections"]:
            api.send_message(chat_id, "❓ " + ("；".join(problems) + "\n" if problems else "這裡面找不到和弦。\n") + USAGE_CHART)
            return
        chords = chart_chords(chart)
        head = []
        if spec is not None:
            src = parse_key(chart["key"]) or detect_key(chords)
            parsed = parse_shift(spec, src) if src else None
            if parsed is None:
                api.send_message(chat_id, f"❓ 看不懂移法「{spec}」。\n" + USAGE_CHART)
                return
            n, target = parsed
            dst = target or ((src[0] + n) % 12, src[1])
            chart = transpose_chart(chart, n, dst)
            head.append(f"移調：{key_name(((dst[0] - n) % 12, dst[1]))} → {key_name(dst)}（{shift_label(n)}）")
        keep_chart(user, chart)
        nbars = sum(len(s["bars"]) for s in chart["sections"])
        lines = [f"🎸 小節譜：{chart_head(chart)}（{nbars} 小節）"] + head
        if chords:
            lines.append("和弦：" + " ".join(chart_names(chart)))
        if chart.get("capo") and chords:                        # 譜上的 capo：寫的和弦＝夾了之後按的手型
            src = parse_key(chart["key"]) or detect_key(chords)
            sound = ((src[0] + chart["capo"]) % 12, src[1])
            lines.append(f"譜上夾 Capo {chart['capo']}：照上面的和弦按，聽起來是 {key_name(sound)} 調"
                         "（面板可以換成不夾、或夾別格的手型）")
        lines += ["", chart_text(chart), ""]
        if chart.get("notes"):
            lines.append("📝 " + chart["notes"])
        lines += ["⚠️ " + p for p in problems]
        lines.append("📋 完整的小節譜（和弦圖、移調、Capo、照片標記、列印）在網頁面板的「小節譜」分頁。")
        send(api, chat_id, "\n".join(lines))

    def data_route(user):
        """面板（panel.html）：按法資料＋這個人上次貼的譜＋上次的小節譜。只回這個人自己的。"""
        out = library()
        d = saved(user)
        out["last"] = d.get("last", "")
        out["chart"] = d.get("chart")
        return out

    show_node = kit.command(
        g, "show", show, "查和弦：直接回和弦圖（圖片，只有名稱＋短標籤，不附文字說明）；一次好幾個就排成一張圖。"
        "使用者要「圖」就用這個。回給你的文字附了工具排好的文字 TAB（第1弦在上）＋手指，要給文字版就原封不動貼它，不要自己寫。"
        "要分散和弦／指彈譜改叫 arp（它也附和弦圖，不用兩個都叫）", default=True, positional=1,
        usage="<和弦…> [組成音]（例：Am7、D/F# Bb F Gm Cm、F major 7、C7(omit5)；最後加「組成音」再附標了音名的圖）",
        fields=[Field("text", "和弦名稱，可以一次好幾個（D/F# Bb F Gm Cm）；最後加「組成音」再附標了音名的圖", required=True)])
    kit.command(g, "info", info, "一個和弦的全部按法排成一張圖，每條弦下面寫彈到的音", positional=1,
                usage="<和弦…>（例：F、Bbmaj7）",
                fields=[Field("text", "和弦名稱，可以一次好幾個", required=True)])
    kit.command(g, "alt", alt, "一個和弦的第 N 種按法（和弦圖）；不寫 N＝第 1 種，回覆會列出共有幾種", positional=1,
                usage="<和弦> [第幾種]（例：F 2、G 3）",
                fields=[Field("text", "和弦，後面可以加第幾種按法", required=True)])
    kit.command(g, "change", change, "從 A 換到 B：兩個和弦圖並排，附難度與不用動的手指", positional=1,
                usage="<和弦A> <和弦B>（例：C Am、G D/F#）",
                fields=[Field("text", "兩個和弦：從哪個換到哪個", required=True)])
    kit.command(g, "strum", strum, "節奏刷法：不寫＝列出 22 種，寫編號或名稱＝那一種的刷法格子", positional=1,
                usage="[編號或名稱]（例：7、folk rock、華爾滋）",
                fields=[Field("text", "刷法的編號或名稱（不寫＝列出全部）")])
    kit.command(g, "easy", easy, "最好按的按法：每個和弦挑不用大橫按的那個（和弦圖）", positional=1,
                usage="<和弦…>（例：F Bm B、Bb Cm）",
                fields=[Field("text", "和弦名稱，可以一次好幾個", required=True)])
    kit.command(g, "tones", tones, "和弦的組成音：和弦圖的每條弦下面寫彈到的音，圖說列出組成音", positional=1,
                usage="<和弦…>（例：Cmaj7、D/F#、Bdim7）",
                fields=[Field("text", "和弦名稱，可以一次好幾個", required=True)])
    kit.command(g, "all", all_, "一個根音的常用和弦（大三、小三、7、m7、maj7、sus2、sus4、add9）排成一張和弦圖；"
                "後面加「更多」＝延伸和弦（11、13、7b9、6/9…）", positional=1,
                usage="<根音> [更多]（例：C、Bb、F# 更多）",
                fields=[Field("text", "根音（C、Bb、F#…）", required=True)])
    kit.command(g, "basic", basic, "入門先練的 8 個開放和弦（C G Am Em D A E Dm）的和弦圖", positional=0,
                usage="", fields=[])
    kit.command(g, "prog", prog, "一個調的常見和弦進行（1564、卡農…），附和弦圖；不寫進行＝第一個", positional=1,
                usage="<調> [進行的編號或名稱]（例：G、G 卡農、Am 2）",
                fields=[Field("text", "調，後面可以寫第幾個進行或名稱", required=True)])
    kit.command(g, "tp", tp, "貼一份譜直接移調", effect=WRITE, positional=1,
                usage="<移法> 換行貼譜（移法：+2、-3、G→A、到 A；不貼譜＝用上次那份）",
                fields=[Field("text", "移法，下一行起是譜", required=True)])
    kit.command(g, "capo", capo, "夾 Capo 用哪組手型最好彈", effect=WRITE, positional=1,
                usage="[格數] [譜或調]（例：Bb；3；不寫＝用上次貼的譜）",
                fields=[Field("text", "譜或調，可以先寫要夾第幾格")])
    kit.command(g, "arp", arp, "分散和弦（指彈）的 TAB 譜（等寬）＋每個和弦的左手和弦圖，一次給齊。"
                "使用者同時要「和弦」和「分散／指彈」（例：給我 Am F C G 的和弦，都要分散）只叫這個；"
                "一首歌只有部分段落要分散：那段叫這個、其他段叫 show", positional=1,
                usage="<和弦…> [型態 1～5 或 T1213121]",
                fields=[Field("text", "和弦，最後可以加型態", required=True)])
    kit.command(g, "key", key_, "一個調裡有哪些和弦（附和弦圖）", positional=1, usage="<調>（例：G、Am、Bb）",
                fields=[Field("text", "調，或一串和弦讓我猜調", required=True)])
    kit.command(g, "chart", chart_cmd, "整理成一格一小節的和弦譜", effect=WRITE, positional=1,
                usage="[移法] 換行貼進行、譜或小節譜 JSON（例：| C | G D/F# | Am | F |；不貼＝用上次的譜）",
                fields=[Field("text", "和弦進行、譜或小節譜 JSON，第一行可以先寫移法")])
    try:
        app.registry.bind_callback(CB_PREFIX, show_node.path, on_button)
    except ValueError:
        pass        # pack reload：舊的前綴還綁著（SYNOX 已知限制），沿用舊的那一個
    pack.web_route("data", data_route)


def _uniq(chords):
    out, seen = [], set()
    for ch in chords:
        k = (ch["root"], ch["quality"], ch["bass"])
        if k not in seen:
            seen.add(k)
            out.append(ch)
    return out
