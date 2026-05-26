#!/usr/bin/env python3
"""Build an EPUB from the cleaned Quran markdown/HTML."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

import markdown as md_lib
from ebooklib import epub

ROOT = Path(__file__).resolve().parent
MD_PATH = ROOT / "marker" / "raw_cleaned.md"
CSS_PATH = ROOT / "marker" / "quran.css"
COVER_PATH = ROOT / "marker" / "images" / "cover.jpg"
OUT_PATH = ROOT / "marker" / "quran-beheld.epub"

TITLE = "The Quran Beheld"
AUTHOR = "Nuh Ha Mim Keller"
LANGUAGE = "en"

PAGE_CONTAINER = re.compile(r'<div class="page-container">', re.MULTILINE)
PROSE_BLOCK = re.compile(r'<div class="prose">\s*\n(.*?)\n\s*</div>', re.DOTALL)
SURAH_NUMBER = re.compile(r'<div class="surah-number">(\d{1,3})</div>')
SURAH_TITLE = re.compile(r'<div class="surah-title">([^<]+)</div>')


def split_chapters(text: str) -> list[tuple[str, str, str]]:
    """114 surah HTML blocks and optional back matter (no front matter)."""
    first_page = PAGE_CONTAINER.search(text)
    if not first_page:
        raise RuntimeError("No surah page-container blocks found in raw_cleaned.md")

    surah_region = text[first_page.start() :]

    # Back matter: prose block after the last page-container closes.
    last_close = surah_region.rfind("</div>\n</div>")
    if last_close == -1:
        last_close = surah_region.rfind("</div>")
    back = ""
    if last_close != -1:
        tail = surah_region[last_close:].strip()
        prose_match = PROSE_BLOCK.search(tail)
        if prose_match:
            back = prose_match.group(1).strip()
            surah_region = surah_region[: last_close + len("</div>\n</div>")]

    chapters: list[tuple[str, str, str]] = []

    parts = PAGE_CONTAINER.split(surah_region)
    # parts[0] is empty; each subsequent part is surah body until next split
    for part in parts[1:]:
        block = '<div class="page-container">' + part
        # Trim at closing tags of this surah block
        end = block.rfind("</div>\n</div>")
        if end != -1:
            block = block[: end + len("</div>\n</div>")]
        num_m = SURAH_NUMBER.search(block)
        title_m = SURAH_TITLE.search(block)
        num = num_m.group(1) if num_m else "?"
        title = title_m.group(1).strip() if title_m else f"Surah {num}"
        chapters.append((f"Surah {num}: {title.title()}", block, "html"))

    if back:
        chapters.append(("Back Matter", back, "markdown"))

    if len([c for c in chapters if c[0].startswith("Surah")]) != 114:
        count = len([c for c in chapters if c[0].startswith("Surah")])
        raise RuntimeError(f"Expected 114 surah chapters, found {count}")

    return chapters


def render_body(body: str, fmt: str) -> str:
    if fmt == "html":
        return body
    return md_lib.markdown(body, extensions=["extra", "sane_lists", "smarty"])


def wrap_xhtml(title: str, body_html: str) -> str:
    safe = title.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<!DOCTYPE html>'
        '<html xmlns="http://www.w3.org/1999/xhtml">'
        f"<head><title>{safe}</title>"
        '<link rel="stylesheet" type="text/css" href="style/main.css"/>'
        "</head>"
        f"<body>{body_html}</body></html>"
    )


def add_cover(book: epub.EpubBook, css: epub.EpubItem) -> epub.EpubHtml:
    if not COVER_PATH.exists():
        raise FileNotFoundError(f"Cover image not found: {COVER_PATH}")

    cover_data = COVER_PATH.read_bytes()
    book.set_cover("images/cover.jpg", cover_data, create_page=False)

    cover_page = epub.EpubHtml(title="Cover", file_name="cover.xhtml", lang=LANGUAGE)
    cover_page.content = (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<!DOCTYPE html>'
        '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">'
        "<head><title>Cover</title>"
        '<link rel="stylesheet" type="text/css" href="style/main.css"/>'
        "</head>"
        '<body epub:type="cover">'
        f'<div class="cover"><img src="images/cover.jpg" alt="{TITLE}"/></div>'
        "</body></html>"
    ).encode("utf-8")
    cover_page.add_item(css)
    book.add_item(cover_page)
    return cover_page


def build() -> Path:
    raw = MD_PATH.read_text(encoding="utf-8")
    css_text = CSS_PATH.read_text(encoding="utf-8")
    chapters = split_chapters(raw)

    book = epub.EpubBook()
    book.set_identifier(f"urn:uuid:{uuid.uuid4()}")
    book.set_title(TITLE)
    book.set_language(LANGUAGE)
    book.add_author(AUTHOR)
    book.add_metadata("DC", "publisher", "Stanchion Press")

    css = epub.EpubItem(
        uid="style_main",
        file_name="style/main.css",
        media_type="text/css",
        content=css_text,
    )
    book.add_item(css)

    cover_page = add_cover(book, css)

    epub_chapters = []
    for idx, (chapter_title, body, fmt) in enumerate(chapters, 1):
        html_body = render_body(body, fmt)
        if fmt == "markdown":
            html_body = f'<div class="prose">{html_body}</div>'
        chapter = epub.EpubHtml(
            title=chapter_title,
            file_name=f"chap_{idx:03d}.xhtml",
            lang=LANGUAGE,
        )
        chapter.content = wrap_xhtml(chapter_title, html_body).encode("utf-8")
        chapter.add_item(css)
        book.add_item(chapter)
        epub_chapters.append(chapter)

    book.toc = tuple(epub_chapters)
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = [cover_page, "nav"] + epub_chapters

    epub.write_epub(str(OUT_PATH), book)
    return OUT_PATH


if __name__ == "__main__":
    out = build()
    size_kb = out.stat().st_size / 1024
    print(f"EPUB written: {out} ({size_kb:.1f} KB)")
