"""
Fix all surah header formatting issues in the Quran MD file.
Target format for every surah: ## N TITLE (e.g. ## 3 THE HOUSE OF 'IMRAN)

Run: python3 fix_quran_headers.py
Output: raw_fixed.md  (original raw.md is NOT modified)
"""

from __future__ import annotations
import re
import shutil
from pathlib import Path
from typing import Optional

INPUT  = Path(__file__).parent / "marker" / "raw.md"
OUTPUT = Path(__file__).parent / "marker" / "raw_fixed.md"

# Correct header for every surah (number → full title text)
CORRECT_HEADERS: dict[int, str] = {
    1:  "## 1 OPENING",
    2:  "## 2 THE COW",
    3:  "## 3 THE HOUSE OF 'IMRAN",
    4:  "## 4 WOMEN",
    5:  "## 5 THE LADEN TABLE",
    6:  "## 6 CATTLE",
    7:  "## 7 THE HEIGHTS",
    8:  "## 8 THE SPOILS",
    9:  "## 9 REPENTANCE",
    10: "## 10 JONAH",
    11: "## 11 HUD",
    12: "## 12 JOSEPH",
    13: "## 13 THUNDER",
    14: "## 14 ABRAHAM",
    15: "## 15 AL-HIJR",
    16: "## 16 BEES",
    17: "## 17 THE NIGHT JOURNEY",
    18: "## 18 THE CAVE",
    19: "## 19 MARY",
    20: "## 20 TAHA",
    21: "## 21 THE PROPHETS",
    22: "## 22 THE PILGRIMAGE",
    23: "## 23 BELIEVERS",
    24: "## 24 LIGHT",
    25: "## 25 THE ONE CRITERION",
    26: "## 26 POETS",
    27: "## 27 THE ANTS",
    28: "## 28 THE STORY",
    29: "## 29 THE SPIDER",
    30: "## 30 THE BYZANTINES",
    31: "## 31 LUQMAN",
    32: "## 32 PROSTRATION",
    33: "## 33 THE LEAGUED FORCES",
    34: "## 34 SHEBA",
    35: "## 35 ORIGINATOR",
    36: "## 36 YA SIN",
    37: "## 37 THE RANKS",
    38: "## 38 SAD",
    39: "## 39 SUCCESSIVE THRONGS",
    40: "## 40 FORGIVER",
    41: "## 41 EXPOUNDED",
    42: "## 42 COUNSEL",
    43: "## 43 EMBELLISHMENT",
    44: "## 44 SMOKE",
    45: "## 45 KNEELING",
    46: "## 46 THE DUNES",
    47: "## 47 MUHAMMAD",
    48: "## 48 VICTORY",
    49: "## 49 THE WALLED ROOMS",
    50: "## 50 QAF",
    51: "## 51 THE SCATTERING WINDS",
    52: "## 52 THE MOUNT",
    53: "## 53 THE STARS",
    54: "## 54 THE MOON",
    55: "## 55 THE ALL-MERCIFUL",
    56: "## 56 THE INEVITABLE",
    57: "## 57 IRON",
    58: "## 58 SHE WHO ARGUES",
    59: "## 59 THE AMASSING",
    60: "## 60 THE TESTER",
    61: "## 61 THE BATTLE LINE",
    62: "## 62 THE FRIDAY PRAYER",
    63: "## 63 THE HYPOCRITES",
    64: "## 64 DEFRAUDMENT",
    65: "## 65 DIVORCE",
    66: "## 66 THE FORSWEARING",
    67: "## 67 SOVEREIGNTY",
    68: "## 68 THE PEN",
    69: "## 69 THE INDISPUTABLE",
    70: "## 70 THE ASCENDING PATHWAYS",
    71: "## 71 NOAH",
    72: "## 72 THE JINN",
    73: "## 73 THE ENWRAPPED",
    74: "## 74 THE CLOAKED",
    75: "## 75 THE RESURRECTION",
    76: "## 76 MAN",
    77: "## 77 THE WINDS UNLEASHED",
    78: "## 78 THE TIDING",
    79: "## 79 THE SOUL-RENDERS",
    80: "## 80 HE FROWNED",
    81: "## 81 THE FINAL ENWRAPPING",
    82: "## 82 THE SHATTERING",
    83: "## 83 THE STINTERS",
    84: "## 84 THE SPLITTING ASUNDER",
    85: "## 85 CONSTELLATIONS",
    86: "## 86 THE NIGHTCOMER",
    87: "## 87 THE MOST HIGH",
    88: "## 88 THE WHELMING DOOM",
    89: "## 89 THE DAWN",
    90: "## 90 THE CITY",
    91: "## 91 THE SUN",
    92: "## 92 THE NIGHT",
    93: "## 93 THE BLAZING MORNING",
    94: "## 94 OPEN BREAST",
    95: "## 95 THE FIG",
    96: "## 96 CELL-MASSES CLINGING",
    97: "## 97 DESTINY",
    98: "## 98 THE LIVING CLEAR PROOF",
    99: "## 99 THE EARTHQUAKE",
    100: "## 100 THE BATTLE-CHARGERS",
    101: "## 101 THE HAMMERER",
    102: "## 102 COMPETING FOR WORLDLY GAIN",
    103: "## 103 END OF THE DAY",
    104: "## 104 THE SLANDERER",
    105: "## 105 THE WAR ELEPHANT",
    106: "## 106 QURAYSH",
    107: "## 107 SIMPLEST HOUSEHOLD THINGS",
    108: "## 108 ABUNDANCE",
    109: "## 109 UNBELIEVERS",
    110: "## 110 VICTORIOUS HELP",
    111: "## 111 TIGHT-WOUND FIBER",
    112: "## 112 SINCERITY",
    113: "## 113 DAYBREAK",
    114: "## 114 MEN",
}

# ─────────────────────────────────────────────────────────────────────────────
# Exact replacements: (old_text_to_match, new_text)
# These are matched against stripped line content.
# Order matters — more specific patterns first.
# ─────────────────────────────────────────────────────────────────────────────

# (pattern_to_match_in_stripped_line, replacement_full_line, is_delete_next_line)
# For split headers we replace line N and DELETE line N+1 (the orphaned title).
EXACT_FIXES: list[tuple[str, str, bool]] = [
    # Surahs 1-2 are correct already; listed for completeness
    # Surah 3 — missing number
    ("## THE HOUSE OF 'IMRAN",       "## 3 THE HOUSE OF 'IMRAN",      False),
    # Surah 4 — plain text header
    ("4 WOMEN",                       "## 4 WOMEN",                    False),
    # Surah 6 — missing number
    ("## CATTLE",                     "## 6 CATTLE",                   False),
    # Surah 7 — missing number
    ("## THE HEIGHTS",                "## 7 THE HEIGHTS",              False),
    # Surah 8 — missing number
    ("## THE SPOILS",                 "## 8 THE SPOILS",               False),
    # Surah 9 — missing number
    ("## REPENTANCE",                 "## 9 REPENTANCE",               False),
    # Surah 10 — blockquote
    ("> 10 JONAH",                    "## 10 JONAH",                   False),
    # Surah 11 — missing number
    ("## HUD",                        "## 11 HUD",                     False),
    # Surah 12 — missing number + bold
    ("## **JOSEPH**",                 "## 12 JOSEPH",                  False),
    # Surah 14 — split header: ## 14 + ## **ABRAHAM**
    ("## 14",                         "## 14 ABRAHAM",                 True),   # delete next line
    # Surah 15 — missing number
    ("## AL-HIJR",                    "## 15 AL-HIJR",                 False),
    # Surah 16 — split header: ## 16 + ## BEES
    ("## 16",                         "## 16 BEES",                    True),
    # Surah 17 — missing number
    ("## THE NIGHT JOURNEY",          "## 17 THE NIGHT JOURNEY",       False),
    # Surah 18 — missing number
    ("## THE CAVE",                   "## 18 THE CAVE",                False),
    # Surah 19 — missing number
    ("## MARY",                       "## 19 MARY",                    False),
    # Surah 20 — missing number
    ("## TAHA",                       "## 20 TAHA",                    False),
    # Surah 21 — missing number
    ("## THE PROPHETS",               "## 21 THE PROPHETS",            False),
    # Surah 22 — missing number
    ("## THE PILGRIMAGE",             "## 22 THE PILGRIMAGE",          False),
    # Surah 23 — blockquote
    ("> 23 THE BELIEVERS",            "## 23 BELIEVERS",               False),
    # Surah 24 — plain text
    ("24 LIGHT",                      "## 24 LIGHT",                   False),
    # Surah 26 — plain text
    ("26 POETS",                      "## 26 POETS",                   False),
    # Surah 28 — missing number
    ("## THE STORY",                  "## 28 THE STORY",               False),
    # Surah 30 — missing number
    ("## THE BYZANTINES",             "## 30 THE BYZANTINES",          False),
    # Surah 32 — plain text
    ("32 PROSTRATION",                "## 32 PROSTRATION",             False),
    # Surah 36 — missing number + bold
    ("## **YASIN**",                  "## 36 YA SIN",                  False),
    # Surah 37 — plain text
    ("37 THE RANKS",                  "## 37 THE RANKS",               False),
    # Surah 39 — missing number + bold
    ("## **SUCCESSIVE THRONGS**",     "## 39 SUCCESSIVE THRONGS",      False),
    # Surah 42 — missing number
    ("## COUNSEL",                    "## 42 COUNSEL",                 False),
    # Surah 49 — missing number
    ("## THE WALLED ROOMS",           "## 49 THE WALLED ROOMS",        False),
    # Surah 50 — OCR typo OAF → QAF
    ("## 50 OAF",                     "## 50 QAF",                     False),
    # Surah 51 — missing number
    ("## THE SCATTERING WINDS",       "## 51 THE SCATTERING WINDS",    False),
    # "## The stars!" at line 17196 is NOT Surah 53 — it is an intra-surah
    # decorative heading inside Surah 37 (The Ranks). Demote it to plain text.
    ("## The stars!",                 "The stars!",                    False),
    # Surah 56 — missing number
    ("## THE INEVITABLE",             "## 56 THE INEVITABLE",          False),
    # Surah 61 — missing number
    ("## THE BATTLE LINE",            "## 61 THE BATTLE LINE",         False),
    # Surah 62 — missing number
    ("## THE FRIDAY PRAYER",          "## 62 THE FRIDAY PRAYER",       False),
    # Surah 63 — missing number
    ("## THE HYPOCRITES",             "## 63 THE HYPOCRITES",          False),
    # Surah 66 — missing number + bold
    ("## **THE FORSWEARING**",        "## 66 THE FORSWEARING",         False),
    # Surah 68 — missing number + bold
    ("## **THE PEN**",                "## 68 THE PEN",                 False),
    # Surah 69 — OCR typo + bold (THEINDISPUTABLE missing space)
    ("## **THEINDISPUTABLE**",        "## 69 THE INDISPUTABLE",        False),
    # Surah 70 — missing number
    ("## THE ASCENDING PATHWAYS",     "## 70 THE ASCENDING PATHWAYS",  False),
    # Surah 74 — OCR italic artifacts
    ("## *7*4 THE CLOAKED",           "## 74 THE CLOAKED",             False),
    # Surah 76 — missing number
    ("## MAN",                        "## 76 MAN",                     False),
    # Surah 77 — split: ## 77 + ## THE WINDS UNLEASHED
    ("## 77",                         "## 77 THE WINDS UNLEASHED",     True),
    # Surah 79 — split: ## 79 + ## THE SOUL-RENDERS
    ("## 79",                         "## 79 THE SOUL-RENDERS",        True),
    # Surah 80 — missing number + bold
    ("## **HE FROWNED**",             "## 80 HE FROWNED",              False),
    # Surah 81 — missing number
    ("## THE FINAL ENWRAPPING",       "## 81 THE FINAL ENWRAPPING",    False),
    # Surah 82 — missing number + bold
    ("## **THE SHATTERING**",         "## 82 THE SHATTERING",          False),
    # Surah 83 — missing number + bold
    ("## **THE STINTERS**",           "## 83 THE STINTERS",            False),
    # Surah 84 — missing number (also has extra verse header below)
    ("## THE SPLITTING ASUNDER",      "## 84 THE SPLITTING ASUNDER",   False),
    # Surah 85 — missing number
    ("## CONSTELLATIONS",             "## 85 CONSTELLATIONS",          False),
    # Surah 86 — missing number
    ("## THE NIGHTCOMER",             "## 86 THE NIGHTCOMER",          False),
    # Surah 87 — split: ## 87 + ## THE MOST HIGH
    ("## 87",                         "## 87 THE MOST HIGH",           True),
    # Surah 88 — missing number
    ("## THE WHELMING DOOM",          "## 88 THE WHELMING DOOM",       False),
    # Surah 89 — missing number
    ("## THE DAWN",                   "## 89 THE DAWN",                False),
    # Surah 90 — split: ## 90 + ## THE CITY
    ("## 90",                         "## 90 THE CITY",                True),
    # Surah 91 — split: ## 91 + ## **THE SUN**
    ("## 91",                         "## 91 THE SUN",                 True),
    # Surah 92 — split: ## 92 + ## THE NIGHT
    ("## 92",                         "## 92 THE NIGHT",               True),
    # Surah 93 — split: ## 93 + ## THE BLAZING MORNING
    ("## 93",                         "## 93 THE BLAZING MORNING",     True),
    # Surah 94 — split: ## 94 + ## **OPEN BREAST**
    ("## 94",                         "## 94 OPEN BREAST",             True),
    # Surah 96 — missing number + bold
    ("## **CELL-MASSES CLINGING**",   "## 96 CELL-MASSES CLINGING",    False),
    # Surah 98 — split: ## 98 + ## THE LIVING CLEAR PROOF
    ("## 98",                         "## 98 THE LIVING CLEAR PROOF",  True),
    # Surah 99 — split: ## 99 + ## **THE EARTHQUAKE**
    ("## 99",                         "## 99 THE EARTHQUAKE",          True),
    # Surah 100 — missing number
    ("## THE BATTLE-CHARGERS",        "## 100 THE BATTLE-CHARGERS",    False),
    # Surah 101 — missing number
    ("## THE HAMMERER",               "## 101 THE HAMMERER",           False),
    # Surah 102 — missing number + bold
    ("## **COMPETING FOR WORLDLY GAIN**", "## 102 COMPETING FOR WORLDLY GAIN", False),
    # Surah 103 — missing number + bold
    ("## **END OF THE DAY**",         "## 103 END OF THE DAY",         False),
    # Surah 104 — split: ## 104 + ## THESLANDERER (OCR typo)
    ("## 104",                        "## 104 THE SLANDERER",          True),
    # Surah 105 — split: ## 105 + ## THE WAR ELEPHANT
    ("## 105",                        "## 105 THE WAR ELEPHANT",       True),
    # Surah 106 — missing number + bold
    ("## **QURAYSH**",                "## 106 QURAYSH",                False),
    # Surah 107 — missing number
    ("## SIMPLEST HOUSEHOLD THINGS",  "## 107 SIMPLEST HOUSEHOLD THINGS", False),
    # Surah 108 — missing number + bold
    ("## **ABUNDANCE**",              "## 108 ABUNDANCE",              False),
    # Surah 109 — missing number
    ("## UNBELIEVERS",                "## 109 UNBELIEVERS",            False),
    # Surah 110 — missing number
    ("## VICTORIOUS HELP",            "## 110 VICTORIOUS HELP",        False),
    # Surah 111 — split: ## 111 + ## TIGHT-WOUND FIBER
    ("## 111",                        "## 111 TIGHT-WOUND FIBER",      True),
    # Surah 112 — missing number
    ("## SINCERITY",                  "## 112 SINCERITY",              False),
    # Surah 113 — split: ## 113 + ## **DAYBREAK**
    ("## 113",                        "## 113 DAYBREAK",               True),
    # Surah 114 — split: ## 114 + ## MEN
    ("## 114",                        "## 114 MEN",                    True),
]

# ─────────────────────────────────────────────────────────────────────────────
# Special line-specific fixes (line_number_1indexed → replacement)
# These handle cases where the same text appears in multiple contexts.
# ─────────────────────────────────────────────────────────────────────────────
LINE_SPECIFIC_FIXES: dict[int, Optional[str]] = {
    # Surah 27 — plain text "27 THE ANTS 1. In the Name..." → split header and verse
    # We'll replace the header line and leave verse handling separate
    # Surah 45 — plain text "45 KNEELING"
    19478: "## 45 KNEELING",
    # Surah 47 — "47 MUHAMMAD 1. In the Name..." → header only
    19782: "## 47 MUHAMMAD",
    # Surah 60 — inline header
    21625: "## 60 THE TESTER",
    # Surah 64 — "64 DEFRAUDMENT 1. In the Name..." → header only
    21848: "## 64 DEFRAUDMENT",
    # Surah 65 — "65 DIVORCE In the Name..." → header only
    21921: "## 65 DIVORCE",
    # (Surah 27 and 53 are handled by SPLIT_MERGED above; remove duplicate)
    # Surah 38 — line 17576 is plain "38", line 17578 is plain "ŞĀD"
    17576: "## 38 SAD",
    17577: None,   # blank line — keep (will be blank)
    17578: None,   # "ŞĀD" line — DELETE (surah name now in header above)
    # Surah 53 — "53 THE STARS 1. In the Name..." merged with verse 1
    20657: "## 53 THE STARS",
}

# Lines to DELETE entirely (1-indexed)
LINES_TO_DELETE: set[int] = {
    23165,  # "## 6. O Man:" — verse 84:6 misformatted as surah header; demote to normal text
    17578,  # "ŞĀD" line after we merged it into line 17576
}

# ─────────────────────────────────────────────────────────────────────────────
# Verses merged into header lines that need to be separated out.
# Key = 1-indexed line number, value = (header_part, verse_part)
# ─────────────────────────────────────────────────────────────────────────────
SPLIT_MERGED: dict[int, tuple[str, str]] = {
    # Surah 27: "27 THE ANTS 1. In the Name of Allah Most Merciful and Compassionate: TA SIN"
    # → header line + verse line
    14479: ("## 27 THE ANTS", "1. In the Name of Allah Most Merciful and Compassionate:"),
    # Surah 47: "47 MUHAMMAD 1. In the Name of Allah Most Merciful and Compassionate: Those who..."
    19782: ("## 47 MUHAMMAD", "1. In the Name of Allah Most Merciful and Compassionate:"),
    # Surah 53: "53 THE STARS 1. In the Name of Allah Most Merciful and Compassionate:"
    20657: ("## 53 THE STARS", "1. In the Name of Allah Most Merciful and Compassionate:"),
    # Surah 64: "64 DEFRAUDMENT 1. In the Name of Allah Most Merciful and Compassionate:"
    21848: ("## 64 DEFRAUDMENT", "1. In the Name of Allah Most Merciful and Compassionate:"),
    # Surah 65: "65 DIVORCE In the Name of Allah Most Merciful and Compassionate:"
    21921: ("## 65 DIVORCE", "In the Name of Allah Most Merciful and Compassionate:"),
}

# ─────────────────────────────────────────────────────────────────────────────
# Stray verse header fix: line 23165 "## 6. O Man:" → plain paragraph text
# ─────────────────────────────────────────────────────────────────────────────
VERSE_TO_TEXT: dict[int, str] = {
    23165: "6. O Man:",  # demote ## header to plain verse text
}


def apply_fixes(lines: list[str]) -> list[str]:
    """Return a new list of lines with all fixes applied."""
    result: list[str] = []
    i = 0
    total = len(lines)

    # Build a fast lookup: stripped_line → list of (replacement, delete_next)
    # We use line-specific fixes for lines that need exact position matching.
    fix_lookup: dict[str, list[tuple[str, bool]]] = {}
    for old, new, del_next in EXACT_FIXES:
        fix_lookup.setdefault(old, []).append((new, del_next))

    while i < total:
        line_no = i + 1  # 1-indexed
        line = lines[i]
        stripped = line.strip()

        # ── Line-specific verse-as-text demotion ──────────────────────────
        if line_no in VERSE_TO_TEXT:
            result.append(VERSE_TO_TEXT[line_no] + "\n")
            i += 1
            continue

        # ── Lines to delete ────────────────────────────────────────────────
        if line_no in LINES_TO_DELETE:
            i += 1
            continue

        # ── Split merged header+verse lines ───────────────────────────────
        if line_no in SPLIT_MERGED:
            hdr, verse = SPLIT_MERGED[line_no]
            result.append(hdr + "\n")
            result.append("\n")
            if verse:
                result.append(verse + "\n")
            i += 1
            continue

        # ── Line-specific fixes (override exact-match fixes) ──────────────
        if line_no in LINE_SPECIFIC_FIXES:
            replacement = LINE_SPECIFIC_FIXES[line_no]
            if replacement is not None:
                result.append(replacement + "\n")
            # else: line is deleted
            i += 1
            continue

        # ── Exact-match fixes (text-based) ────────────────────────────────
        if stripped in fix_lookup:
            candidates = fix_lookup[stripped]
            # There should only be one match per stripped text in our table
            new_text, delete_next = candidates[0]
            result.append(new_text + "\n")
            if delete_next:
                # Skip past blank lines and then the next ## header line
                i += 1
                while i < total and lines[i].strip() == "":
                    result.append("\n")  # preserve blank lines between
                    i += 1
                if i < total:
                    # This is the orphaned title line — skip it
                    i += 1
            else:
                i += 1
            continue

        # ── No fix needed ─────────────────────────────────────────────────
        result.append(line)
        i += 1

    return result


def main() -> None:
    print(f"Reading {INPUT} …")
    raw = INPUT.read_text(encoding="utf-8")
    lines = raw.splitlines(keepends=True)
    print(f"  {len(lines):,} lines")

    fixed = apply_fixes(lines)

    print(f"Writing {OUTPUT} …")
    OUTPUT.write_text("".join(fixed), encoding="utf-8")
    print(f"  {len(fixed):,} lines written")

    # ── Verification pass ──────────────────────────────────────────────────
    print("\nVerification — checking all 114 surah headers in output …")
    out_lines = OUTPUT.read_text(encoding="utf-8").splitlines()
    found: set[int] = set()
    issues: list[str] = []

    for i, line in enumerate(out_lines):
        m = re.match(r'^## (\d{1,3})\s+\S', line)
        if m:
            n = int(m.group(1))
            if 1 <= n <= 114:
                if n in found:
                    issues.append(f"  DUPLICATE: ## {n} at line {i+1}")
                else:
                    found.add(n)

    missing = sorted(set(range(1, 115)) - found)
    if missing:
        print(f"  MISSING surah headers: {missing}")
    else:
        print(f"  All 114 surah headers found  ✓")

    if issues:
        for iss in issues:
            print(iss)
    else:
        print(f"  No duplicates  ✓")

    print("\nDone.")


if __name__ == "__main__":
    main()
