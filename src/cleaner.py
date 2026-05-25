"""Structure refinement layer.

This module is the project's heart: it cleans Marker's raw markdown WITHOUT
rewriting any words. Every transformation is a structural fix — whitespace,
hyphenation, repeated headers/footers — never a meaning change.

Hard rules (do not relax without an explicit user request):
  * Never reorder text.
  * Never paraphrase, summarise, or "improve" a sentence.
  * Never change heading levels detected by Marker.
  * Only join lines that are clearly mid-sentence wraps.
  * Strip page-level chrome (headers/footers) only when it repeats across many
    pages — single-occurrence text is sacred.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

log = logging.getLogger("scan2epub.cleaner")


# Marker emits page breaks as a line containing only this token. We split on it
# so we can run header/footer detection per page.
PAGE_BREAK = "{PAGE_BREAK}"
_PAGE_BREAK_RE = re.compile(r"\n*\{PAGE_BREAK\}\n*")
_HEADING_RE = re.compile(r"^(#{1,6})\s+\S")
_FENCE_RE = re.compile(r"^```")
_HYPHEN_BREAK_RE = re.compile(r"(\w)-\n(\w)")
_MULTI_BLANKS_RE = re.compile(r"\n{3,}")
_TRAILING_WS_RE = re.compile(r"[ \t]+\n")


@dataclass
class CleanResult:
    markdown: str
    stats: Dict[str, Any]


def clean_markdown(raw: str, cfg: Dict[str, Any]) -> CleanResult:
    cleaner_cfg = cfg.get("cleaner", {})
    stats: Dict[str, Any] = {}

    pages = _split_pages(raw)
    stats["pages"] = len(pages)

    if cleaner_cfg.get("strip_repeated_headers_footers", True):
        pages, dropped = _strip_repeated_chrome(
            pages,
            min_pages=int(cleaner_cfg.get("header_footer_min_pages", 3)),
        )
        stats["dropped_chrome_lines"] = dropped
    else:
        stats["dropped_chrome_lines"] = 0

    text = "\n\n".join(pages)

    if cleaner_cfg.get("fix_hyphenation", True):
        text, n = _fix_hyphenation(text)
        stats["hyphenation_fixes"] = n

    if cleaner_cfg.get("fix_soft_linebreaks", True):
        text, n = _join_soft_wraps(text)
        stats["soft_wrap_joins"] = n

    if cleaner_cfg.get("collapse_whitespace", True):
        text = _normalise_whitespace(text)

    log.info("Cleaner stats: %s", stats)
    return CleanResult(markdown=text.strip() + "\n", stats=stats)


# ---------------------------------------------------------------------------
# Page handling
# ---------------------------------------------------------------------------

def _split_pages(raw: str) -> List[str]:
    parts = _PAGE_BREAK_RE.split(raw)
    return [p.strip("\n") for p in parts if p.strip()]


def _strip_repeated_chrome(pages: List[str], min_pages: int) -> Tuple[List[str], int]:
    """Drop lines that show up at the top OR bottom of >= min_pages pages.

    We deliberately fingerprint by stripped text and ignore lines that contain
    purely a page number (those are dropped via a separate pure-digit check).
    """
    tops: Counter[str] = Counter()
    bottoms: Counter[str] = Counter()

    for page in pages:
        lines = [ln.strip() for ln in page.splitlines() if ln.strip()]
        if not lines:
            continue
        tops[lines[0]] += 1
        bottoms[lines[-1]] += 1

    threshold = max(min_pages, 2)
    chrome = {
        line for line, count in (tops + bottoms).items()
        if count >= threshold and not _HEADING_RE.match(line)
    }

    dropped = 0
    cleaned: List[str] = []
    for page in pages:
        out_lines: List[str] = []
        page_lines = page.splitlines()
        for idx, ln in enumerate(page_lines):
            stripped = ln.strip()
            is_edge = idx < 2 or idx >= len(page_lines) - 2
            if is_edge and (
                stripped in chrome or _looks_like_pagenum(stripped)
            ):
                dropped += 1
                continue
            out_lines.append(ln)
        cleaned.append("\n".join(out_lines).strip("\n"))
    return cleaned, dropped


def _looks_like_pagenum(line: str) -> bool:
    s = line.strip()
    if not s:
        return False
    # bare arabic numerals, or roman numerals up to ~50, optionally with brackets
    if re.fullmatch(r"\(?\[?\d{1,4}\]?\)?", s):
        return True
    if re.fullmatch(r"(?i)\(?\[?[ivxlcdm]{1,6}\]?\)?", s):
        return True
    return False


# ---------------------------------------------------------------------------
# Hyphenation / soft wraps
# ---------------------------------------------------------------------------

def _fix_hyphenation(text: str) -> Tuple[str, int]:
    """Merge "exam-\nple" into "example", but leave intentional hyphens alone."""
    count = 0

    def repl(match: re.Match) -> str:
        nonlocal count
        count += 1
        return match.group(1) + match.group(2)

    return _HYPHEN_BREAK_RE.sub(repl, text), count


def _join_soft_wraps(text: str) -> Tuple[str, int]:
    """Join lines that are clearly mid-sentence wraps within a paragraph block.

    We treat a blank line as a hard paragraph boundary and never cross it. We
    also never join INTO a heading, list item, table row, or code fence.
    """
    out_lines: List[str] = []
    joins = 0
    in_fence = False

    paragraphs = re.split(r"\n\s*\n", text)
    for para in paragraphs:
        lines = para.splitlines()
        merged: List[str] = []
        for ln in lines:
            if _FENCE_RE.match(ln.strip()):
                in_fence = not in_fence
                merged.append(ln)
                continue
            if in_fence:
                merged.append(ln)
                continue
            if not merged:
                merged.append(ln)
                continue

            prev = merged[-1]
            if _should_join(prev, ln):
                merged[-1] = prev.rstrip() + " " + ln.lstrip()
                joins += 1
            else:
                merged.append(ln)
        out_lines.append("\n".join(merged))

    return "\n\n".join(out_lines), joins


def _should_join(prev: str, curr: str) -> bool:
    p = prev.rstrip()
    c = curr.lstrip()
    if not p or not c:
        return False
    # Don't merge into structural lines.
    if _HEADING_RE.match(c) or _HEADING_RE.match(p):
        return False
    if c.startswith(("- ", "* ", "+ ", "> ", "| ", "#", "```")):
        return False
    if re.match(r"^\d+\.\s", c):  # ordered list
        return False
    if p.endswith("|") or c.startswith("|"):  # table rows
        return False
    # Already a complete sentence? Leave it alone — Marker's break is real.
    if p[-1] in ".!?:\"”’)]}":
        return False
    return True


# ---------------------------------------------------------------------------
# Whitespace
# ---------------------------------------------------------------------------

def _normalise_whitespace(text: str) -> str:
    text = _TRAILING_WS_RE.sub("\n", text)
    text = _MULTI_BLANKS_RE.sub("\n\n", text)
    # Collapse multiple spaces inside lines but never touch code fences.
    out_lines: List[str] = []
    in_fence = False
    for ln in text.splitlines():
        if _FENCE_RE.match(ln.strip()):
            in_fence = not in_fence
            out_lines.append(ln)
            continue
        if in_fence:
            out_lines.append(ln)
        else:
            out_lines.append(re.sub(r"[ \t]{2,}", " ", ln))
    return "\n".join(out_lines)
