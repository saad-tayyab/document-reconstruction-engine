"""Markdown -> EPUB.

Two backends:
  * ebooklib (default, no system deps) — splits on the configured heading
    level, builds one XHTML file per chapter, writes a proper nav + spine.
  * pandoc — shells out to `pandoc` if installed; produces excellent EPUBs but
    requires the binary.
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Any, Dict, List, Tuple

from .utils import safe_stem

log = logging.getLogger("scan2epub.epub")


def build_epub(
    markdown_path: Path,
    cfg: Dict[str, Any],
    source_pdf: Path,
) -> Path:
    out_dir = Path(cfg["paths"]["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{safe_stem(source_pdf)}.epub"

    epub_cfg = cfg.get("epub", {})
    backend = (epub_cfg.get("backend") or "ebooklib").lower()
    title = epub_cfg.get("title") or _humanise(safe_stem(source_pdf))
    author = epub_cfg.get("author") or "Unknown Author"

    log.info("Building EPUB (%s) -> %s", backend, out_path)

    if backend == "pandoc":
        _build_with_pandoc(markdown_path, out_path, title, author, epub_cfg)
    else:
        _build_with_ebooklib(markdown_path, out_path, title, author, epub_cfg)

    log.info("EPUB written: %s (%.1f KB)", out_path, out_path.stat().st_size / 1024)
    return out_path


# ---------------------------------------------------------------------------
# ebooklib backend
# ---------------------------------------------------------------------------

def _build_with_ebooklib(
    md_path: Path,
    out_path: Path,
    title: str,
    author: str,
    epub_cfg: Dict[str, Any],
) -> None:
    from ebooklib import epub
    import markdown as md_lib

    split_level = int(epub_cfg.get("chapter_split_level", 1))
    language = epub_cfg.get("language", "en")
    publisher = epub_cfg.get("publisher", "scan-to-epub")
    include_toc = bool(epub_cfg.get("include_toc", True))

    raw = md_path.read_text(encoding="utf-8")
    chapters = _split_into_chapters(raw, split_level=split_level)

    book = epub.EpubBook()
    book.set_identifier(f"urn:uuid:{uuid.uuid4()}")
    book.set_title(title)
    book.set_language(language)
    book.add_author(author)
    book.add_metadata("DC", "publisher", publisher)

    css = epub.EpubItem(
        uid="style_main",
        file_name="style/main.css",
        media_type="text/css",
        content=_DEFAULT_CSS,
    )
    book.add_item(css)

    epub_chapters = []
    for idx, (chapter_title, body_md) in enumerate(chapters, 1):
        html_body = md_lib.markdown(body_md, extensions=["extra", "sane_lists", "smarty"])
        chapter = epub.EpubHtml(
            title=chapter_title,
            file_name=f"chap_{idx:03d}.xhtml",
            lang=language,
        )
        chapter.content = _wrap_xhtml(chapter_title, html_body)
        chapter.add_item(css)
        book.add_item(chapter)
        epub_chapters.append(chapter)

    if include_toc:
        book.toc = tuple(epub_chapters)
        book.add_item(epub.EpubNcx())
        book.add_item(epub.EpubNav())
        book.spine = ["nav"] + epub_chapters
    else:
        book.spine = list(epub_chapters)

    epub.write_epub(str(out_path), book)


_DEFAULT_CSS = """
body { font-family: Georgia, serif; line-height: 1.5; margin: 1em; }
h1, h2, h3 { font-family: 'Helvetica Neue', Arial, sans-serif; }
h1 { font-size: 1.6em; margin-top: 2em; }
h2 { font-size: 1.3em; margin-top: 1.5em; }
h3 { font-size: 1.1em; margin-top: 1.2em; }
p  { text-indent: 1.2em; margin: 0.2em 0; }
blockquote { margin: 1em 1.5em; font-style: italic; }
"""


def _wrap_xhtml(title: str, body_html: str) -> str:
    safe_title = (title or "Chapter").replace("&", "&amp;").replace("<", "&lt;")
    return (
        '<?xml version="1.0" encoding="utf-8"?>'
        '<!DOCTYPE html>'
        '<html xmlns="http://www.w3.org/1999/xhtml">'
        f"<head><title>{safe_title}</title>"
        '<link rel="stylesheet" type="text/css" href="style/main.css"/></head>'
        f"<body>{body_html}</body></html>"
    )


def _split_into_chapters(markdown: str, split_level: int) -> List[Tuple[str, str]]:
    """Split markdown on the configured heading level. Front-matter (text before
    the first chapter heading) gets a synthetic "Front Matter" chapter so
    nothing is dropped."""
    pattern = re.compile(rf"^(#{{{split_level}}})\s+(.+)$", re.MULTILINE)
    matches = list(pattern.finditer(markdown))

    if not matches:
        return [("Body", markdown.strip())]

    chapters: List[Tuple[str, str]] = []

    first = matches[0]
    if first.start() > 0:
        preface = markdown[: first.start()].strip()
        if preface:
            chapters.append(("Front Matter", preface))

    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(markdown)
        chapter_title = m.group(2).strip()
        body = markdown[m.start():end].strip()
        chapters.append((chapter_title, body))

    return chapters


def _humanise(stem: str) -> str:
    return re.sub(r"[_\-]+", " ", stem).strip().title() or "Untitled"


# ---------------------------------------------------------------------------
# pandoc backend
# ---------------------------------------------------------------------------

def _build_with_pandoc(
    md_path: Path,
    out_path: Path,
    title: str,
    author: str,
    epub_cfg: Dict[str, Any],
) -> None:
    if not shutil.which("pandoc"):
        raise RuntimeError(
            "pandoc backend selected but `pandoc` binary not found on PATH. "
            "Install pandoc or set epub.backend: ebooklib in config.yaml."
        )
    split_level = int(epub_cfg.get("chapter_split_level", 1))
    cmd = [
        "pandoc",
        str(md_path),
        "-o", str(out_path),
        "--from", "markdown",
        "--to", "epub3",
        f"--split-level={split_level}",
        "--toc",
        "--metadata", f"title={title}",
        "--metadata", f"author={author}",
        "--metadata", f"lang={epub_cfg.get('language', 'en')}",
    ]
    log.debug("pandoc cmd: %s", " ".join(cmd))
    subprocess.run(cmd, check=True)
