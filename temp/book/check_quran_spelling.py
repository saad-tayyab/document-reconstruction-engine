#!/usr/bin/env python3
"""Spell and grammar check for Quran translation text.

Reads raw_cleaned.md, reports issues excluding surah names and Arabic/transliterated terms.
Writes marker/spelling_report.txt

Spelling uses /usr/share/dict/words for fast lookup; pyspellchecker supplies suggestions
only for unknown words (capped). Grammar via LanguageTool is optional (--grammar, slow).
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INPUT_PATH = ROOT / "marker" / "raw_cleaned.md"
REPORT_PATH = ROOT / "marker" / "spelling_report.txt"
SYSTEM_DICT_PATH = Path("/usr/share/dict/words")
MAX_SUGGESTIONS = 500  # cap pyspellchecker work

sys.path.insert(0, str(ROOT))
from fix_quran_md import SURAHS  # noqa: E402

ARABIC_SCRIPT = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")
HTML_TAG = re.compile(r"<[^>]+>")
SURAH_NUM = re.compile(r'<div class="surah-number">(\d{1,3})</div>')
SURAH_TITLE = re.compile(r'<div class="surah-title">([^<]+)</div>')
VERSE_NUM = re.compile(r'<span class="verse-number">(\d{1,3})\.</span>')
WORD_TOKEN = re.compile(r"[A-Za-z][A-Za-z'\u2019-]*[A-Za-z]|[A-Za-z]")

EXTRA_ALLOW = {
    "allah", "quran", "qur", "muhammad", "messenger", "messengers",
    "believers", "unbelievers", "disbelievers", "godfearing", "afterlife",
    "hereafter", "jinn", "jinns", "shaytan", "satan", "iblis",
    "pharaoh", "pharaohs", "moses", "abraham", "ishmael", "isaac", "jacob",
    "yusuf", "yunus", "nuh", "noah", "adam", "eve", "maryam", "marium",
    "zachariah", "solomon", "david", "luqman", "hud", "salih",
    "shuayb", "thamud", "quraysh", "mecca", "makkah", "medina",
    "kaaba", "hajj", "umrah", "zakat", "sadaqa", "salah",
    "sura", "surah", "suras", "ayah", "ayat", "bismillah",
    "rahman", "rahim", "inshallah", "alhamdulillah",
    "sallallahu", "alayhi", "salam", "salaam", "dua", "duas", "imam", "imams",
    "hadith", "sunnah", "sharia", "fiqh", "tafsir", "kafir", "kuffar",
    "munafiq", "hypocrites", "polytheists", "idolaters",
    "scripture", "scriptures", "torah", "injil", "gospel", "psalms", "zabur",
    "beheld", "beholder", "transliteration", "transliterated",
    "verily", "hath", "unto", "thee", "thou", "thy", "hast", "doth",
    "whoso", "whosoever", "thereof", "herein", "hereof", "whereof",
}


@dataclass
class TextUnit:
    surah: str
    verse: str
    text: str
    source: str


@dataclass
class SpellIssue:
    word: str
    suggestions: list[str]
    context: str
    location: str
    count: int = 1
    locations: list[str] = field(default_factory=list)


@dataclass
class GrammarIssue:
    message: str
    context: str
    location: str
    rule: str = ""


@dataclass
class Report:
    spell_issues: dict[str, SpellIssue] = field(default_factory=dict)
    words_checked: int = 0
    words_skipped: int = 0


def _parts(name: str) -> set[str]:
    out: set[str] = set()
    cleaned = name.replace("'", "'").replace("-", " ")
    for piece in re.split(r"[\s'()]+", cleaned):
        piece = piece.strip(".,;:")
        if len(piece) > 1:
            out.add(piece.lower())
    return out


def build_allowlist() -> set[str]:
    allowed: set[str] = set(EXTRA_ALLOW)
    for info in SURAHS.values():
        english = str(info["english"])
        arabic = str(info["arabic"])
        allowed.update(_parts(english))
        allowed.update(_parts(arabic))
        allowed.add(english.lower())
        allowed.add(arabic.lower())
        for word in english.split():
            allowed.add(word.lower())
    for info in SURAHS.values():
        ar = str(info["arabic"]).lower()
        if ar.startswith("al-"):
            allowed.add(ar[3:])
            allowed.add("al")
    return allowed


def load_system_dict() -> set[str]:
    if not SYSTEM_DICT_PATH.exists():
        raise SystemExit(f"System dictionary not found: {SYSTEM_DICT_PATH}")
    words: set[str] = set()
    with SYSTEM_DICT_PATH.open(encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            w = line.strip().lower()
            if w:
                words.add(w)
    return words


def strip_html(text: str) -> str:
    return html.unescape(HTML_TAG.sub(" ", text))


def dict_variants(token: str) -> list[str]:
    low = token.lower().strip("'")
    variants = [low]
    if low.endswith("'s"):
        variants.append(low[:-2])
    if low.endswith("s'"):
        variants.append(low[:-1])
    if low.endswith("s") and len(low) > 3:
        variants.append(low[:-1])
    return variants


def is_known_word(token: str, allowed: set[str], system_dict: set[str]) -> bool:
    for v in dict_variants(token):
        if v in allowed or v in system_dict:
            return True
    return False


def should_skip_token(token: str, allowed: set[str]) -> bool:
    if ARABIC_SCRIPT.search(token):
        return True
    low = token.lower().strip("'")
    if not low or len(low) < 2:
        return True
    if low in allowed:
        return True
    parts = re.split(r"[-'\u2019]", low)
    if parts and all(p in allowed or len(p) <= 2 for p in parts if p):
        return True
    if low.isupper() and len(low) <= 4:
        return True
    return False


def parse_units(content: str) -> list[TextUnit]:
    units: list[TextUnit] = []
    first_surah = SURAH_NUM.search(content)
    if first_surah and first_surah.start() > 0:
        prose = strip_html(content[: first_surah.start()])
        for para in re.split(r"\n\s*\n", prose):
            p = para.strip()
            if p and not p.startswith("#"):
                units.append(TextUnit("Front Matter", "-", p, "prose"))

    pos = 0
    while True:
        m = SURAH_NUM.search(content, pos)
        if not m:
            break
        sn = m.group(1)
        title_m = SURAH_TITLE.search(content, m.end())
        title = title_m.group(1).strip() if title_m else f"Surah {sn}"
        current_surah = f"{sn} {title.title()}"

        block_end = SURAH_NUM.search(content, m.end() + 1)
        block = content[m.start() : block_end.start() if block_end else len(content)]

        current_verse = "-"
        for line in block.splitlines():
            vm = VERSE_NUM.search(line)
            if vm:
                current_verse = vm.group(1)
            if "verse-segment" not in line:
                continue
            seg = strip_html(line).strip()
            if not seg or ARABIC_SCRIPT.search(seg):
                continue
            units.append(TextUnit(current_surah, current_verse, seg, "verse"))

        pos = m.end() + 1
        if not block_end:
            break

    return units


def suggest_corrections(unknown_words: list[str]) -> dict[str, list[str]]:
    """Best-effort suggestions for unknown words (capped)."""
    try:
        from spellchecker import SpellChecker
    except ImportError:
        return {}

    spell = SpellChecker(language="en", distance=2)
    out: dict[str, list[str]] = {}
    for i, low in enumerate(unknown_words[:MAX_SUGGESTIONS]):
        if i and i % 100 == 0:
            print(f"  suggestions: {i}/{min(len(unknown_words), MAX_SUGGESTIONS)}", file=sys.stderr)
        best = spell.correction(low)
        if best and best != low:
            out[low] = [best]
        else:
            cands = spell.candidates(low) or set()
            out[low] = [s for s in list(cands)[:3] if s != low]
    return out


def check_spelling(
    units: list[TextUnit], allowed: set[str], system_dict: set[str]
) -> Report:
    report = Report()
    unknown_counts: dict[str, int] = defaultdict(int)
    first_hit: dict[str, tuple[str, str, str, int, int]] = {}

    for unit in units:
        if ARABIC_SCRIPT.search(unit.text):
            continue
        loc = f"{unit.surah}, v.{unit.verse}" if unit.source == "verse" else unit.surah
        for match in WORD_TOKEN.finditer(unit.text):
            word = match.group(0)
            if should_skip_token(word, allowed):
                report.words_skipped += 1
                continue
            report.words_checked += 1
            if is_known_word(word, allowed, system_dict):
                continue
            low = word.lower()
            unknown_counts[low] += 1
            if low not in first_hit:
                first_hit[low] = (word, loc, unit.text, match.start(), match.end())

    print(
        f"Found {len(unknown_counts)} unique unknown words; fetching suggestions…",
        file=sys.stderr,
    )
    sorted_unknown = sorted(unknown_counts.keys(), key=lambda w: -unknown_counts[w])
    suggestions = suggest_corrections(sorted_unknown)

    for low in sorted_unknown:
        word, loc, text, start, end = first_hit[low]
        ctx = text[max(0, start - 40) : min(len(text), end + 40)]
        report.spell_issues[low] = SpellIssue(
            word=word,
            suggestions=suggestions.get(low, []),
            context=ctx,
            location=loc,
            count=unknown_counts[low],
        )

    return report


def merge_units_for_grammar(units: list[TextUnit]) -> list[TextUnit]:
    merged: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    for unit in units:
        key = (unit.surah, unit.verse, unit.source)
        merged[key].append(unit.text)
    out: list[TextUnit] = []
    seen_text: set[str] = set()
    for (surah, verse, source), parts in merged.items():
        text = " ".join(parts)
        if len(text) < 20 or text in seen_text:
            continue
        seen_text.add(text)
        out.append(TextUnit(surah, verse, text, source))
    return out


def check_grammar(units: list[TextUnit], allowed: set[str]) -> list[GrammarIssue]:
    try:
        import language_tool_python
    except ImportError:
        print("LanguageTool not installed; skipping grammar.", file=sys.stderr)
        return []

    merged = merge_units_for_grammar(units)
    print(f"Running grammar check on {len(merged)} unique blocks…", file=sys.stderr)

    try:
        tool = language_tool_python.LanguageTool("en-US")
    except Exception as exc:
        print(f"LanguageTool unavailable: {exc}", file=sys.stderr)
        return []

    issues: list[GrammarIssue] = []
    seen: set[tuple[str, str, str]] = set()

    for i, unit in enumerate(merged, 1):
        if ARABIC_SCRIPT.search(unit.text):
            continue
        if i % 500 == 0:
            print(f"  grammar progress: {i}/{len(merged)}", file=sys.stderr)
        loc = f"{unit.surah}, v.{unit.verse}" if unit.source == "verse" else unit.surah
        try:
            matches = tool.check(unit.text)
        except Exception:
            continue
        for m in matches:
            if m.ruleIssueType == "misspelling":
                continue
            flagged = unit.text[m.offset : m.offset + m.errorLength]
            if should_skip_token(flagged, allowed):
                continue
            key = (m.message, flagged.lower(), loc)
            if key in seen:
                continue
            seen.add(key)
            start = max(0, m.offset - 30)
            end = min(len(unit.text), m.offset + m.errorLength + 30)
            issues.append(
                GrammarIssue(
                    message=m.message,
                    context=unit.text[start:end],
                    location=loc,
                    rule=m.ruleId,
                )
            )
    return issues


def format_report(report: Report, grammar: list[GrammarIssue], grammar_ran: bool) -> str:
    lines: list[str] = [
        "Quran Translation — Spelling & Grammar Report",
        "=" * 60,
        f"Source: {INPUT_PATH.name}",
        f"Dictionary: {SYSTEM_DICT_PATH}",
        f"Words checked: {report.words_checked}",
        f"Words skipped (allowlist / Arabic / short): {report.words_skipped}",
        f"Unique suspected misspellings: {len(report.spell_issues)}",
        f"Grammar issues: {len(grammar) if grammar_ran else 'skipped (use --grammar)'}",
        "",
        "NOTE: Surah English/Arabic names and Arabic script are excluded.",
        "      Many flagged words may be valid archaic, poetic, or transliterated English.",
        "",
        "SPELLING",
        "-" * 60,
    ]

    if not report.spell_issues:
        lines.append("No suspected misspellings found.")
    else:
        for low in sorted(report.spell_issues.keys()):
            iss = report.spell_issues[low]
            sug = ", ".join(iss.suggestions) if iss.suggestions else "(no suggestions)"
            lines.append(f"\n  {iss.word}  (×{iss.count})")
            lines.append(f"    Suggestions: {sug}")
            lines.append(f"    First seen:  {iss.location}")
            lines.append(f"    Context:     …{iss.context}…")

    lines.extend(["", "GRAMMAR", "-" * 60])
    if not grammar_ran:
        lines.append("Grammar check skipped. Re-run with: python3 check_quran_spelling.py --grammar")
    elif not grammar:
        lines.append("No grammar issues found.")
    else:
        by_rule: dict[str, list[GrammarIssue]] = defaultdict(list)
        for g in grammar:
            by_rule[g.message].append(g)
        for msg in sorted(by_rule.keys()):
            items = by_rule[msg]
            lines.append(f"\n  [{items[0].rule}] {msg}  (×{len(items)})")
            for g in items[:5]:
                lines.append(f"    {g.location}: …{g.context}…")
            if len(items) > 5:
                lines.append(f"    … and {len(items) - 5} more")

    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Spell/grammar check Quran translation")
    parser.add_argument(
        "--grammar",
        action="store_true",
        help="Run LanguageTool grammar check (slow, 10+ minutes)",
    )
    args = parser.parse_args()

    if not INPUT_PATH.exists():
        raise SystemExit(f"Missing input: {INPUT_PATH}")

    print("Loading system dictionary…", file=sys.stderr)
    system_dict = load_system_dict()
    allowed = build_allowlist()

    content = INPUT_PATH.read_text(encoding="utf-8")
    units = parse_units(content)
    print(f"Parsed {len(units)} text segments.", file=sys.stderr)

    print("Running spelling check…", file=sys.stderr)
    report = check_spelling(units, allowed, system_dict)

    grammar: list[GrammarIssue] = []
    if args.grammar:
        grammar = check_grammar(units, allowed)

    text = format_report(report, grammar, grammar_ran=args.grammar)
    REPORT_PATH.write_text(text + "\n", encoding="utf-8")

    print("\n".join(text.splitlines()[:14]))
    print(f"\n… full report: {len(report.spell_issues)} spelling"
          + (f", {len(grammar)} grammar" if args.grammar else ""))
    print(f"Wrote: {REPORT_PATH}")


if __name__ == "__main__":
    main()
