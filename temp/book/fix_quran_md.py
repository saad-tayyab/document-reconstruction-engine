#!/usr/bin/env python3
"""Clean and reformat Quran markdown: remove running heads, normalize verses, emit HTML."""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parent
INPUT_PATH = ROOT / "marker" / "raw.md"
OUTPUT_PATH = ROOT / "marker" / "raw_cleaned.md"
AUDIT_PATH = ROOT / "marker" / "audit_report.txt"

SURAH_HEADER = re.compile(r"^## (\d{1,3}) [A-Z]")
IMAGE_LINE = re.compile(r"^!\[.*?\]\(.*?\)\s*$")

SURAHS: dict[int, dict[str, str | int]] = {
    1: {"arabic": "Al-Fatiha", "english": "Opening", "verses": 7},
    2: {"arabic": "Al-Baqara", "english": "The Cow", "verses": 286},
    3: {"arabic": "Al-Imran", "english": "House of 'Imran", "verses": 200},
    4: {"arabic": "Al-Nisa", "english": "Women", "verses": 176},
    5: {"arabic": "Al-Ma'ida", "english": "The Laden Table", "verses": 120},
    6: {"arabic": "Al-An'am", "english": "Cattle", "verses": 165},
    7: {"arabic": "Al-A'raf", "english": "The Heights", "verses": 206},
    8: {"arabic": "Al-Anfal", "english": "The Spoils", "verses": 75},
    9: {"arabic": "Al-Tawba", "english": "Repentance", "verses": 129},
    10: {"arabic": "Yunus", "english": "Jonah", "verses": 109},
    11: {"arabic": "Hud", "english": "Hud", "verses": 123},
    12: {"arabic": "Yusuf", "english": "Joseph", "verses": 111},
    13: {"arabic": "Al-Ra'd", "english": "Thunder", "verses": 43},
    14: {"arabic": "Ibrahim", "english": "Abraham", "verses": 52},
    15: {"arabic": "Al-Hijr", "english": "Al-Hijr", "verses": 99},
    16: {"arabic": "Al-Nahl", "english": "Bees", "verses": 128},
    17: {"arabic": "Al-Isra", "english": "The Night Journey", "verses": 111},
    18: {"arabic": "Al-Kahf", "english": "The Cave", "verses": 110},
    19: {"arabic": "Maryam", "english": "Mary", "verses": 98},
    20: {"arabic": "Ta-Ha", "english": "Ta Ha", "verses": 135},
    21: {"arabic": "Al-Anbiya", "english": "The Prophets", "verses": 112},
    22: {"arabic": "Al-Hajj", "english": "The Pilgrimage", "verses": 78},
    23: {"arabic": "Al-Mu'minun", "english": "Believers", "verses": 118},
    24: {"arabic": "Al-Nur", "english": "Light", "verses": 64},
    25: {"arabic": "Al-Furqan", "english": "The One Criterion", "verses": 77},
    26: {"arabic": "Al-Shu'ara", "english": "Poets", "verses": 227},
    27: {"arabic": "Al-Naml", "english": "The Ants", "verses": 93},
    28: {"arabic": "Al-Qasas", "english": "The Story", "verses": 88},
    29: {"arabic": "Al-Ankabut", "english": "The Spider", "verses": 69},
    30: {"arabic": "Al-Rum", "english": "The Byzantines", "verses": 60},
    31: {"arabic": "Luqman", "english": "Luqman", "verses": 34},
    32: {"arabic": "Al-Sajda", "english": "Prostration", "verses": 30},
    33: {"arabic": "Al-Ahzab", "english": "The Leagued Forces", "verses": 73},
    34: {"arabic": "Saba", "english": "Sheba", "verses": 54},
    35: {"arabic": "Fatir", "english": "Originator", "verses": 45},
    36: {"arabic": "Ya-Sin", "english": "Ya Sin", "verses": 83},
    37: {"arabic": "Al-Saffat", "english": "The Ranks", "verses": 182},
    38: {"arabic": "Sad", "english": "Sad", "verses": 88},
    39: {"arabic": "Al-Zumar", "english": "Successive Throngs", "verses": 75},
    40: {"arabic": "Ghafir", "english": "Forgiver", "verses": 85},
    41: {"arabic": "Fussilat", "english": "Expounded", "verses": 54},
    42: {"arabic": "Al-Shura", "english": "Counsel", "verses": 53},
    43: {"arabic": "Al-Zukhruf", "english": "Embellishment", "verses": 89},
    44: {"arabic": "Al-Dukhan", "english": "Smoke", "verses": 59},
    45: {"arabic": "Al-Jathiya", "english": "Kneeling", "verses": 37},
    46: {"arabic": "Al-Ahqaf", "english": "The Dunes", "verses": 35},
    47: {"arabic": "Muhammad", "english": "Muhammad", "verses": 38},
    48: {"arabic": "Al-Fath", "english": "Victory", "verses": 29},
    49: {"arabic": "Al-Hujurat", "english": "The Walled Rooms", "verses": 18},
    50: {"arabic": "Qaf", "english": "Qaf", "verses": 45},
    51: {"arabic": "Al-Dhariyat", "english": "The Scattering Winds", "verses": 60},
    52: {"arabic": "Al-Tur", "english": "The Mount", "verses": 49},
    53: {"arabic": "Al-Najm", "english": "The Stars", "verses": 62},
    54: {"arabic": "Al-Qamar", "english": "The Moon", "verses": 55},
    55: {"arabic": "Al-Rahman", "english": "The All-Merciful", "verses": 78},
    56: {"arabic": "Al-Waqi'a", "english": "The Inevitable", "verses": 96},
    57: {"arabic": "Al-Hadid", "english": "Iron", "verses": 29},
    58: {"arabic": "Al-Mujadila", "english": "She Who Argues", "verses": 22},
    59: {"arabic": "Al-Hashr", "english": "The Amassing", "verses": 24},
    60: {"arabic": "Al-Mumtahina", "english": "The Tester", "verses": 13},
    61: {"arabic": "Al-Saff", "english": "The Battle Line", "verses": 14},
    62: {"arabic": "Al-Jumu'a", "english": "The Friday Prayer", "verses": 11},
    63: {"arabic": "Al-Munafiqun", "english": "The Hypocrites", "verses": 11},
    64: {"arabic": "Al-Taghabun", "english": "Defraudment", "verses": 18},
    65: {"arabic": "Al-Talaq", "english": "Divorce", "verses": 12},
    66: {"arabic": "Al-Tahrim", "english": "The Forswearing", "verses": 12},
    67: {"arabic": "Al-Mulk", "english": "Sovereignty", "verses": 30},
    68: {"arabic": "Al-Qalam", "english": "The Pen", "verses": 52},
    69: {"arabic": "Al-Haqqa", "english": "The Indisputable", "verses": 52},
    70: {"arabic": "Al-Ma'arij", "english": "The Ascending Pathways", "verses": 44},
    71: {"arabic": "Nuh", "english": "Noah", "verses": 28},
    72: {"arabic": "Al-Jinn", "english": "The Jinn", "verses": 28},
    73: {"arabic": "Al-Muzzammil", "english": "The Enwrapped", "verses": 20},
    74: {"arabic": "Al-Muddaththir", "english": "The Cloaked", "verses": 56},
    75: {"arabic": "Al-Qiyama", "english": "The Resurrection", "verses": 40},
    76: {"arabic": "Al-Insan", "english": "Man", "verses": 31},
    77: {"arabic": "Al-Mursalat", "english": "The Winds Unleashed", "verses": 50},
    78: {"arabic": "Al-Naba", "english": "The Tiding", "verses": 40},
    79: {"arabic": "Al-Nazi'at", "english": "The Soul-Renders", "verses": 46},
    80: {"arabic": "Abasa", "english": "He Frowned", "verses": 42},
    81: {"arabic": "Al-Takwir", "english": "The Final Enwrapping", "verses": 29},
    82: {"arabic": "Al-Infitar", "english": "The Shattering", "verses": 19},
    83: {"arabic": "Al-Mutaffifin", "english": "The Stinters", "verses": 36},
    84: {"arabic": "Al-Inshiqaq", "english": "The Splitting Asunder", "verses": 25},
    85: {"arabic": "Al-Buruj", "english": "Constellations", "verses": 22},
    86: {"arabic": "Al-Tariq", "english": "The Nightcomer", "verses": 17},
    87: {"arabic": "Al-A'la", "english": "The Most High", "verses": 19},
    88: {"arabic": "Al-Ghashiya", "english": "The Whelming Doom", "verses": 26},
    89: {"arabic": "Al-Fajr", "english": "The Dawn", "verses": 30},
    90: {"arabic": "Al-Balad", "english": "The City", "verses": 20},
    91: {"arabic": "Al-Shams", "english": "The Sun", "verses": 15},
    92: {"arabic": "Al-Layl", "english": "The Night", "verses": 21},
    93: {"arabic": "Al-Duha", "english": "The Blazing Morning", "verses": 11},
    94: {"arabic": "Al-Sharh", "english": "Open Breast", "verses": 8},
    95: {"arabic": "Al-Tin", "english": "The Fig", "verses": 8},
    96: {"arabic": "Al-Alaq", "english": "Cell-Masses Clinging", "verses": 19},
    97: {"arabic": "Al-Qadr", "english": "Destiny", "verses": 5},
    98: {"arabic": "Al-Bayyina", "english": "The Living Clear Proof", "verses": 8},
    99: {"arabic": "Al-Zalzala", "english": "The Earthquake", "verses": 8},
    100: {"arabic": "Al-Adiyat", "english": "The Battle-Chargers", "verses": 11},
    101: {"arabic": "Al-Qari'a", "english": "The Hammerer", "verses": 11},
    102: {"arabic": "Al-Takathur", "english": "Competing for Worldly Gain", "verses": 8},
    103: {"arabic": "Al-Asr", "english": "End of the Day", "verses": 3},
    104: {"arabic": "Al-Humaza", "english": "The Slanderer", "verses": 9},
    105: {"arabic": "Al-Fil", "english": "The War Elephant", "verses": 5},
    106: {"arabic": "Quraysh", "english": "Quraysh", "verses": 4},
    107: {"arabic": "Al-Ma'un", "english": "Simplest Household Things", "verses": 7},
    108: {"arabic": "Al-Kawthar", "english": "Abundance", "verses": 3},
    109: {"arabic": "Al-Kafirun", "english": "Unbelievers", "verses": 6},
    110: {"arabic": "Al-Nasr", "english": "Victorious Help", "verses": 3},
    111: {"arabic": "Al-Masad", "english": "Tight-Wound Fiber", "verses": 5},
    112: {"arabic": "Al-Ikhlas", "english": "Sincerity", "verses": 4},
    113: {"arabic": "Al-Falaq", "english": "Daybreak", "verses": 5},
    114: {"arabic": "Al-Nas", "english": "Men", "verses": 6},
}

VERSE_COUNTS = {n: int(info["verses"]) for n, info in SURAHS.items()}

# Running-head patterns (page cross-refs from printed book — ALL CAPS names only)
REF_NUM = r"[\d\.]+(?:[\-—–,][\d\.]+)*"
_SURAH_NAMES = sorted({str(info["english"]).upper() for info in SURAHS.values()}, key=len, reverse=True)
SURAH_NAME = "(?:" + "|".join(re.escape(n) for n in _SURAH_NAMES) + ")"

RUNNING_HEAD_INLINE = re.compile(
    rf"(?:\*\*{REF_NUM}\*\*\s*{SURAH_NAME}|{SURAH_NAME}\s+{REF_NUM}|{REF_NUM}\s+{SURAH_NAME})",
)
RUNNING_HEAD_ONLY = re.compile(
    rf"^(?:\*\*{REF_NUM}\*\*\s*{SURAH_NAME}|{SURAH_NAME}\s+{REF_NUM}|{REF_NUM}\s+{SURAH_NAME})\s*$",
)

# Bottom-of-page refs in OCR (e.g. "108" between surahs)
PAGE_NUMBER_ONLY = re.compile(r"^\d{1,4}$")

BULLET_LINE = re.compile(r"^(\s*)-\s+(.*)$")
BLOCKQUOTE_LINE = re.compile(r"^>\s+(.*)$")
BOLD_VERSE = re.compile(r"\*{1,2}(\d+)\.\*{1,2}\s*")
VERSE_START = re.compile(r"^(\d{1,3})\.\s+(.*)$")

# Poetic line breaks — punctuation that ends a displayed line in the book layout
_STRONG_BREAK = frozenset(":?!;")
_CLOSING_QUOTES = "'\"'\u2018\u2019\u201c\u201d"
_EMDASH = "\u2014"


def split_poetic_text(text: str) -> list[str]:
    """Split segment text into poetic lines at major punctuation boundaries."""
    text = text.replace("\\n", "\n").strip()
    if not text:
        return []

    lines: list[str] = []
    for paragraph in re.split(r"\n+", text):
        paragraph = paragraph.strip()
        if paragraph:
            lines.extend(_split_paragraph_poetic(paragraph))
    return [ln for ln in lines if ln]


def _split_paragraph_poetic(text: str) -> list[str]:
    """Break one paragraph at : ? ! ; — and sentence-ending periods."""
    if not text:
        return []

    parts: list[str] = []
    start = 0
    i = 0
    length = len(text)

    while i < length:
        ch = text[i]

        if ch in _STRONG_BREAK:
            if ch == ":" and _is_time_colon(text, i):
                i += 1
                continue
            end = i + 1
            while end < length and text[end] in _CLOSING_QUOTES:
                end += 1
            chunk = text[start:end].strip()
            if chunk:
                parts.append(chunk)
            i = end
            while i < length and text[i].isspace():
                i += 1
            start = i
            continue

        if ch == _EMDASH or (ch == "-" and i + 1 < length and text[i + 1] == "-"):
            dash_end = i + 2 if ch == "-" else i + 1
            chunk = text[start:dash_end].strip()
            if chunk:
                parts.append(chunk)
            i = dash_end
            while i < length and text[i].isspace():
                i += 1
            start = i
            continue

        if ch == "." and i > 0 and _is_sentence_period(text, i):
            end = i + 1
            while end < length and text[end] in _CLOSING_QUOTES:
                end += 1
            chunk = text[start:end].strip()
            if chunk:
                parts.append(chunk)
            i = end
            while i < length and text[i].isspace():
                i += 1
            start = i
            continue

        i += 1

    tail = text[start:].strip()
    if tail:
        parts.append(tail)
    return parts if parts else [text.strip()]


def _is_time_colon(text: str, i: int) -> bool:
    return (
        i > 0
        and i + 1 < len(text)
        and text[i - 1].isdigit()
        and text[i + 1].isdigit()
    )


def _is_sentence_period(text: str, i: int) -> bool:
    if i + 1 >= len(text):
        return False
    prev = text[i - 1]
    if not (prev.isalpha() or prev in _CLOSING_QUOTES):
        return False
    j = i + 1
    while j < len(text) and text[j].isspace():
        j += 1
    if j >= len(text):
        return False
    nxt = text[j]
    return nxt.isupper() or nxt in "'\"\u2018\u201c"


def _is_orphan_punctuation(text: str) -> bool:
    s = text.strip()
    if not s:
        return True
    return bool(re.fullmatch(r"[\s'\"'\u2018\u2019\u201c\u201d,;:—–\-\.\?!]+", s))


def merge_orphan_punctuation_segments(segments: list[Segment]) -> list[Segment]:
    """Join punctuation-only lines with their neighbor (never leave '—' or '?' alone)."""
    segs = [s for s in segments if s.text.strip()]
    if not segs:
        return segs

    merged: list[Segment] = []
    i = 0
    while i < len(segs):
        seg = segs[i]
        orphan = seg.text.strip()

        if not _is_orphan_punctuation(orphan):
            merged.append(seg)
            i += 1
            continue

        # Lone em dash / hyphen → prefix the next line
        if orphan in ("—", "--", "-") and i + 1 < len(segs):
            nxt = segs[i + 1]
            merged.append(
                Segment(text=f"{orphan} {nxt.text.strip()}", indent=nxt.indent)
            )
            i += 2
            continue

        # Closing punctuation (. ? ! ; , and combos like ?') → suffix previous line
        if merged and re.fullmatch(r"[\.\?!;,]+['\"\u2019\u201d]?", orphan):
            prev = merged[-1]
            merged[-1] = Segment(text=prev.text.rstrip() + orphan, indent=prev.indent)
            i += 1
            continue

        # Lone opening quote → prefix next line
        if orphan in ("'", '"', "\u2018", "\u201c") and i + 1 < len(segs):
            nxt = segs[i + 1]
            merged.append(Segment(text=orphan + nxt.text.strip(), indent=seg.indent))
            i += 2
            continue

        # Fallback: attach to previous, else prefix next
        if merged:
            prev = merged[-1]
            sep = "" if prev.text.endswith(("—", "-")) or orphan.startswith(("'", '"')) else " "
            merged[-1] = Segment(text=f"{prev.text.rstrip()}{sep}{orphan}", indent=prev.indent)
        elif i + 1 < len(segs):
            nxt = segs[i + 1]
            merged.append(
                Segment(text=f"{orphan} {nxt.text.strip()}".strip(), indent=seg.indent)
            )
            i += 2
            continue
        i += 1

    return merged


def refine_poetic_segments(verse: Verse) -> None:
    """Expand each segment into multiple lines at punctuation boundaries."""
    for group_idx, group in enumerate(verse.groups):
        expanded: list[Segment] = []
        for seg in group:
            for piece in split_poetic_text(seg.text):
                expanded.append(Segment(text=piece, indent=seg.indent))
        verse.groups[group_idx] = merge_orphan_punctuation_segments(expanded)


THEMES_SECTION = re.compile(r"^## THEMES OF SURAS\s*$", re.IGNORECASE)
THEME_HEADER = re.compile(r"^(?:#{1,2}\s*|-\s*)?(\d{1,3})\.\s+(.+)$", re.IGNORECASE)
MARKDOWN_HEADER = re.compile(r"^#{1,3}\s+")
THEME_TITLE_PAGE = re.compile(r"^(.+?)\s+\d{1,4}\s*(.*)$", re.DOTALL)
TOC_BULLET = re.compile(r"^(\s*-\s+\d{1,3}\..*)$")
TOC_TABLE_CELL = re.compile(r"^(\s*\|.*\|\s*)$")
CONTENTS_PAGE_REF = re.compile(
    r"^((?:The Quran|Themes of Suras|The Quran Beheld).*)"
    r"\s+(?:x+|ix|iv|xxxiv|xxx|\d{1,4})\s*$",
    re.IGNORECASE,
)
TOC_BULLET_ENTRY = re.compile(r"^\s*-\s+(\d{1,3})\.\s+(.+?)(?:\s+\d{1,4})?\s*$")
TOC_TABLE_ENTRY = re.compile(r"^\s*\|\s*(\d{1,3})\.\s*\|\s*(.+?)(?:\s+\d{1,4})?\s*\|\s*$")
TOC_ARABIC_SUFFIX = re.compile(r"\(([^)]+)\)\s*$")


@dataclass
class TocEntry:
    english: str
    arabic: Optional[str] = None


def parse_toc_entries(front: str) -> dict[int, TocEntry]:
    """Parse Contents list from front matter (raw.md lines ~11–128)."""
    entries: dict[int, TocEntry] = {}
    in_contents = False
    for line in front.splitlines():
        stripped = line.strip()
        if stripped == "## CONTENTS":
            in_contents = True
            continue
        if THEMES_SECTION.match(stripped):
            break
        if not in_contents:
            continue
        m = TOC_BULLET_ENTRY.match(stripped) or TOC_TABLE_ENTRY.match(stripped)
        if not m:
            continue
        num = int(m.group(1))
        title = re.sub(r"\s+\d{1,4}\s*$", "", m.group(2).strip())
        am = TOC_ARABIC_SUFFIX.search(title)
        if am:
            entries[num] = TocEntry(english=title[: am.start()].strip(), arabic=am.group(1).strip())
        else:
            entries[num] = TocEntry(english=title)
    return entries


def format_surah_header_title(block: SurahBlock, toc: dict[int, TocEntry]) -> str:
    info = SURAHS[block.number]
    title = block.title.split(" ", 1)[1] if " " in block.title else block.title
    if title.upper() != str(info["english"]).upper() and str(info["english"]).upper() in block.title.upper():
        title = str(info["english"])
    title = title.upper()
    entry = toc.get(block.number)
    if entry and entry.arabic:
        return f"{title} ({entry.arabic})"
    return title


@dataclass
class Segment:
    text: str
    indent: int = 0


@dataclass
class Verse:
    number: int
    groups: list[list[Segment]] = field(default_factory=list)

    @property
    def segments(self) -> list[Segment]:
        return [seg for group in self.groups for seg in group]

    @segments.setter
    def segments(self, value: list[Segment]) -> None:
        self.groups = [value] if value else []


@dataclass
class SurahBlock:
    number: int
    title: str
    body_lines: list[str]


def split_file(text: str) -> tuple[str, list[SurahBlock], str]:
    lines = text.splitlines()
    surah_starts: list[tuple[int, int, str]] = []

    for i, line in enumerate(lines):
        m = SURAH_HEADER.match(line.strip())
        if not m:
            continue
        num = int(m.group(1))
        if 1 <= num <= 114:
            title = line.strip().removeprefix("## ").strip()
            surah_starts.append((i, num, title))

    if len(surah_starts) != 114:
        found = [s[1] for s in surah_starts]
        missing = sorted(set(range(1, 115)) - set(found))
        raise RuntimeError(f"Expected 114 surahs, found {len(surah_starts)}. Missing: {missing}")

    first_idx = surah_starts[0][0]
    front = "\n".join(lines[:first_idx]).strip()

    last_start = surah_starts[-1][0]
    back_start = len(lines)
    for i in range(last_start + 1, len(lines)):
        stripped = lines[i].strip()
        if stripped.startswith("## ") and not SURAH_HEADER.match(stripped):
            back_start = i
            break

    blocks: list[SurahBlock] = []
    for j, (start, num, title) in enumerate(surah_starts):
        end = surah_starts[j + 1][0] if j + 1 < len(surah_starts) else back_start
        body = lines[start + 1 : end]
        blocks.append(SurahBlock(number=num, title=title, body_lines=body))

    back = "\n".join(lines[back_start:]).strip()
    return front, blocks, back


def strip_running_heads(text: str) -> str:
    text = RUNNING_HEAD_INLINE.sub("", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def is_running_head_line(line: str) -> bool:
    s = line.strip()
    if not s:
        return False
    if RUNNING_HEAD_ONLY.match(s):
        return True
    if RUNNING_HEAD_INLINE.fullmatch(s):
        return True
    return False


def is_page_number_line(line: str) -> bool:
    """Standalone digits from printed book page footers (not verse text)."""
    return bool(PAGE_NUMBER_ONLY.match(line.strip()))


def is_stray_markdown_header(line: str) -> bool:
    """Drop ### theme/section markers OCR'd into surah bodies."""
    return bool(MARKDOWN_HEADER.match(line.strip()))


def strip_blockquote_markers(text: str) -> str:
    """Remove nested markdown blockquote prefixes from OCR lines."""
    s = text.strip()
    while s.startswith(">"):
        s = re.sub(r"^>\s*", "", s, count=1).strip()
    return s


def is_blockquote_ref_line(line: str) -> bool:
    """Drop OCR cross-refs like '> > 20' or '> > 404' (printed page/surah markers)."""
    s = strip_blockquote_markers(line.strip())
    if not s:
        return bool(line.strip())
    return bool(PAGE_NUMBER_ONLY.match(s))


def is_junk_line(line: str) -> bool:
    return (
        is_running_head_line(line)
        or is_page_number_line(line)
        or is_blockquote_ref_line(line)
        or is_stray_markdown_header(line)
    )


def remove_running_heads(text: str) -> str:
    lines = text.splitlines()
    cleaned: list[str] = []
    for line in lines:
        if is_running_head_line(line):
            continue
        if is_page_number_line(line):
            continue
        if is_blockquote_ref_line(line):
            continue
        if is_stray_markdown_header(line):
            continue
        stripped = strip_running_heads(line)
        if stripped:
            cleaned.append(stripped)
    return "\n".join(cleaned)


def parse_bullet_depth(line: str) -> tuple[int, str]:
    m = BULLET_LINE.match(line)
    if m:
        spaces = len(m.group(1).replace("\t", "  "))
        depth = min(3, spaces // 2 + 1)
        return depth, m.group(2).strip()
    m = BLOCKQUOTE_LINE.match(line)
    if m:
        return 0, m.group(1).strip()
    return 0, line.strip()


def strip_bold_markers(text: str) -> str:
    """Remove markdown bold markers left by OCR (e.g. **ALIF LAM MIM**)."""
    return text.replace("**", "")


def normalize_line(line: str) -> tuple[int, str]:
    indent, text = parse_bullet_depth(line)
    text = strip_blockquote_markers(text)
    text = BOLD_VERSE.sub(r"\1. ", text)
    text = re.sub(r"\*{1,2}(\d+)\*{1,2}\.", r"\1.", text)
    text = strip_bold_markers(text)
    text = re.sub(r"\s{2,}", " ", text).strip()
    return indent, text


def split_crammed_verse_parts(
    text: str, max_verse: int, indent: int
) -> list[tuple[Optional[int], str, int]]:
    """Split text containing multiple inline verse numbers."""
    matches = [
        m
        for m in re.finditer(r"(?<!\d)(\d{1,3})\.(?:\s+|(?=[A-Z'\"(]))", text)
        if 1 <= int(m.group(1)) <= max_verse
    ]
    if len(matches) <= 1:
        m = VERSE_START.match(text)
        if m and 1 <= int(m.group(1)) <= max_verse:
            return [(int(m.group(1)), m.group(2).strip(), indent)]
        cleaned = strip_running_heads(text)
        return [(None, cleaned, indent)] if cleaned else []

    parts: list[tuple[Optional[int], str, int]] = []
    for i, m in enumerate(matches):
        vnum = int(m.group(1))
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        chunk = strip_running_heads(text[start:end].strip())
        if chunk or i == 0:
            parts.append((vnum, chunk, indent))
    return parts


def split_preamble_groups(lines: list[str]) -> list[list[tuple[int, str]]]:
    """Blank-line-separated groups of (indent, text) from unnumbered opening lines."""
    groups: list[list[tuple[int, str]]] = []
    current: list[tuple[int, str]] = []
    for raw_line in lines:
        if not raw_line.strip():
            if current:
                groups.append(current)
                current = []
            continue
        if IMAGE_LINE.match(raw_line.strip()):
            continue
        if is_junk_line(raw_line):
            continue
        if raw_line.strip().startswith("## "):
            continue
        indent, text = normalize_line(raw_line)
        text = strip_running_heads(text)
        if text:
            current.append((indent, text))
    if current:
        groups.append(current)
    return groups


def find_first_numbered_verse(body_lines: list[str], max_verse: int) -> tuple[int, int]:
    """Return (line_index, verse_number) of the first explicit verse marker."""
    for i, raw_line in enumerate(body_lines):
        if not raw_line.strip():
            continue
        if IMAGE_LINE.match(raw_line.strip()):
            continue
        if is_junk_line(raw_line):
            continue
        if raw_line.strip().startswith("## "):
            continue
        indent, text = normalize_line(raw_line)
        text = strip_running_heads(text)
        if not text:
            continue
        parts = split_crammed_verse_parts(text, max_verse, indent)
        for vnum, _chunk, _part_indent in parts:
            if vnum is not None:
                return i, vnum
    return -1, 0


def groups_to_verses(groups: list[list[tuple[int, str]]], start_num: int) -> list[Verse]:
    verses: list[Verse] = []
    for offset, group in enumerate(groups):
        segments = [Segment(text=text, indent=indent) for indent, text in group]
        verses.append(Verse(number=start_num + offset, groups=[segments]))
    return verses


def append_segment(verse: Verse, seg: Segment, new_group: bool = False) -> None:
    if new_group or not verse.groups:
        verse.groups.append([])
    verse.groups[-1].append(seg)


def peel_gap_verses(verses: list[Verse], current: Verse, new_vnum: int) -> None:
    """When numbered verse jumps ahead, assign trailing paragraph groups to missing verses."""
    gap = new_vnum - current.number - 1
    if gap <= 0 or len(current.groups) <= 1:
        return

    peel_count = min(gap, len(current.groups) - 1)
    peeled = current.groups[-peel_count:]
    current.groups = current.groups[:-peel_count]

    insert_at = verses.index(current) + 1
    for i, group in enumerate(peeled):
        verses.insert(insert_at + i, Verse(number=current.number + 1 + i, groups=[group]))


def extract_preamble_verses(body_lines: list[str], max_verse: int) -> tuple[list[Verse], list[str]]:
    """Assign unnumbered opening text to verses 1..N-1 before the first numbered verse N."""
    first_idx, first_vnum = find_first_numbered_verse(body_lines, max_verse)
    if first_idx <= 0 or first_vnum <= 1:
        return [], body_lines

    groups = split_preamble_groups(body_lines[:first_idx])
    if not groups:
        return [], body_lines

    needed = first_vnum - 1
    selected = groups[-needed:] if len(groups) >= needed else groups
    start_num = first_vnum - len(selected)
    return groups_to_verses(selected, start_num), body_lines[first_idx:]


def strip_theme_title_page(title: str) -> tuple[str, str]:
    """Remove trailing page number; return (title, optional inline theme text)."""
    m = THEME_TITLE_PAGE.match(title.strip())
    if not m:
        return title.strip(), ""
    clean_title = m.group(1).strip()
    inline = m.group(2).strip()
    return clean_title, inline


def parse_themes(front: str) -> dict[int, str]:
    themes: dict[int, list[str]] = {}
    in_themes = False
    current_num: Optional[int] = None
    orphan_lines: list[str] = []

    for line in front.splitlines():
        if THEMES_SECTION.match(line.strip()):
            in_themes = True
            continue
        if not in_themes:
            continue
        if IMAGE_LINE.match(line.strip()):
            continue

        m = THEME_HEADER.match(line.strip())
        if m:
            num = int(m.group(1))
            _title, inline = strip_theme_title_page(m.group(2))
            current_num = num
            themes[num] = []
            if inline:
                themes[num].append(inline)
            continue

        stripped = line.strip()
        if not stripped:
            continue
        if stripped.startswith("#") and not THEME_HEADER.match(stripped):
            if current_num == 113:
                orphan_lines.append(stripped.lstrip("#").strip())
            continue
        if current_num is not None:
            themes[current_num].append(stripped)

    if orphan_lines and 114 not in themes:
        themes[114] = orphan_lines

    return {num: "\n\n".join(parts) for num, parts in themes.items() if parts}


def strip_line_page_refs(line: str) -> str:
    stripped = line.rstrip()
    if TOC_BULLET.match(stripped):
        return re.sub(r"\s+\d{1,4}\s*$", "", stripped)
    if TOC_TABLE_CELL.match(stripped):
        return re.sub(r"\s+\d{1,4}(\s*\|)", r"\1", stripped)
    if CONTENTS_PAGE_REF.match(stripped):
        return CONTENTS_PAGE_REF.sub(r"\1", stripped)
    if THEMES_SECTION.match(stripped):
        return stripped

    m = THEME_HEADER.match(stripped)
    if m:
        title, inline = strip_theme_title_page(m.group(2))
        hash_prefix = re.match(r"^(#+)", stripped)
        header_prefix = hash_prefix.group(1) if hash_prefix else "##"
        rebuilt = f"{header_prefix} {m.group(1)}. {title}"
        if inline:
            rebuilt = f"{rebuilt} {inline}"
        return rebuilt

    return stripped


def clean_front_matter(front: str) -> str:
    return "\n".join(strip_line_page_refs(line) for line in front.splitlines())


def remove_themes_section(front: str) -> str:
    """Drop per-surah theme prose from front matter after themes are extracted."""
    lines = front.splitlines()
    result: list[str] = []
    in_themes = False

    for line in lines:
        if THEMES_SECTION.match(line.strip()):
            in_themes = True
            continue
        if in_themes:
            if THEME_HEADER.match(line.strip()):
                continue
            if line.strip():
                continue
            continue
        result.append(line)

    return "\n".join(result).strip()


def parse_surah_body(body_lines: list[str], max_verse: int) -> list[Verse]:
    preamble, remaining = extract_preamble_verses(body_lines, max_verse)
    verses: list[Verse] = list(preamble)
    current: Optional[Verse] = verses[-1] if verses else None
    new_group = bool(current and current.groups)

    for raw_line in remaining:
        if not raw_line.strip():
            new_group = True
            continue
        if IMAGE_LINE.match(raw_line.strip()):
            continue
        if raw_line.strip().startswith("## "):
            continue
        if is_junk_line(raw_line):
            continue

        indent, text = normalize_line(raw_line)
        text = strip_running_heads(text)
        if not text:
            continue

        parts = split_crammed_verse_parts(text, max_verse, indent)
        for vnum, chunk, part_indent in parts:
            if vnum is not None:
                if current is not None and current.number != vnum:
                    peel_gap_verses(verses, current, vnum)
                if verses and verses[-1].number == vnum:
                    current = verses[-1]
                else:
                    current = Verse(number=vnum)
                    verses.append(current)
                new_group = False
                if chunk:
                    append_segment(
                        current, Segment(text=chunk, indent=part_indent), new_group=new_group
                    )
                    new_group = False
            elif chunk:
                if current is None:
                    current = Verse(number=0)
                    verses.append(current)
                append_segment(
                    current, Segment(text=chunk, indent=part_indent), new_group=new_group
                )
                new_group = False

    result: list[Verse] = []
    for v in verses:
        cleaned_groups: list[list[Segment]] = []
        for group in v.groups:
            cleaned = [
                s
                for s in group
                if s.text.strip()
                and not is_running_head_line(s.text)
                and not is_page_number_line(s.text)
                and not is_stray_markdown_header(s.text)
            ]
            if cleaned:
                cleaned_groups.append(cleaned)
        v.groups = cleaned_groups
        if v.number > 0 and v.segments:
            refine_poetic_segments(v)
            result.append(v)
    return result


def escape_html_text(text: str) -> str:
    """Escape for HTML text nodes; keep apostrophes as literal characters."""
    return html.escape(text, quote=False)


def indent_class(level: int) -> str:
    if level <= 0:
        return ""
    return f" indent-{min(level, 3)}"


def render_surah_html(
    block: SurahBlock,
    verses: list[Verse],
    theme: Optional[str] = None,
    toc: Optional[dict[int, TocEntry]] = None,
) -> str:
    title = format_surah_header_title(block, toc or {})

    lines = [
        '<div class="page-container">',
        '  <div class="content-frame">',
        f'    <div class="surah-number">{block.number}</div>',
        f'    <div class="surah-title">{escape_html_text(title)}</div>',
    ]

    if theme and theme.strip():
        lines.append('    <div class="surah-theme">')
        for para in theme.split("\n\n"):
            para = para.strip()
            if para:
                lines.append(f'      <p>{escape_html_text(para)}</p>')
        lines.append("    </div>")

    for verse in verses:
        if verse.number <= 0:
            continue
        lines.append('    <div class="text-block">')
        for idx, seg in enumerate(verse.segments):
            cls = f'verse-segment{indent_class(seg.indent)}'
            text = escape_html_text(seg.text)
            if idx == 0:
                lines.append(
                    f'      <span class="{cls}">'
                    f'<span class="verse-number">{verse.number}.</span> {text}</span>'
                )
            else:
                lines.append(f'      <span class="{cls}">{text}</span>')
        lines.append("    </div>")

    lines.extend(["  </div>", "</div>"])
    return "\n".join(lines)


def audit_surah(block: SurahBlock, verses: list[Verse]) -> dict:
    expected = VERSE_COUNTS[block.number]
    found_nums = [v.number for v in verses if v.number > 0]
    unique = sorted(set(found_nums))
    duplicates = sorted({n for n in unique if found_nums.count(n) > 1})
    missing = sorted(set(range(1, expected + 1)) - set(unique))
    extra = sorted(n for n in unique if n > expected)

    status = "OK"
    issues: list[str] = []
    if missing:
        issues.append(f"MISSING: {', '.join(map(str, missing[:20]))}" + ("..." if len(missing) > 20 else ""))
    if duplicates:
        issues.append(f"DUPLICATE: {', '.join(map(str, duplicates[:20]))}")
    if extra:
        issues.append(f"EXTRA: {', '.join(map(str, extra[:20]))}")
    if len(unique) != expected and not missing and not extra:
        issues.append(f"COUNT: found {len(unique)}, expected {expected}")
    if issues:
        status = "; ".join(issues)

    info = SURAHS[block.number]
    return {
        "num": block.number,
        "english": info["english"],
        "arabic": info["arabic"],
        "expected": expected,
        "found": len(unique),
        "status": status,
    }


def build_audit_report(results: list[dict]) -> str:
    header = f"{'Surah':>5}  {'English':<28} {'Arabic':<18} {'Exp':>4} {'Found':>5}  Status"
    sep = "-" * len(header)
    rows = [header, sep]
    ok = 0
    for r in results:
        rows.append(
            f"{r['num']:>5}  {r['english']:<28} {r['arabic']:<18} "
            f"{r['expected']:>4} {r['found']:>5}  {r['status']}"
        )
        if r["status"] == "OK":
            ok += 1
    rows.extend(["", f"Summary: {ok}/114 surahs OK"])
    return "\n".join(rows)


def process() -> None:
    raw = INPUT_PATH.read_text(encoding="utf-8")
    front, blocks, back = split_file(raw)
    themes = parse_themes(front)
    toc = parse_toc_entries(front)

    output_parts: list[str] = []
    audit_results: list[dict] = []
    for block in blocks:
        max_v = VERSE_COUNTS[block.number]
        verses = parse_surah_body(block.body_lines, max_v)
        audit_results.append(audit_surah(block, verses))
        output_parts.append(render_surah_html(block, verses, themes.get(block.number), toc))

    if back.strip():
        output_parts.append(f'<div class="prose">\n\n{back.strip()}\n\n</div>')

    OUTPUT_PATH.write_text("\n\n".join(output_parts) + "\n", encoding="utf-8")
    report = build_audit_report(audit_results)
    AUDIT_PATH.write_text(report + "\n", encoding="utf-8")

    print(report)
    print(f"\nWrote: {OUTPUT_PATH}")
    print(f"Wrote: {AUDIT_PATH}")


if __name__ == "__main__":
    process()
