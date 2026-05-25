"""Entry point for the scan-to-epub pipeline.

Usage:
    python -m src.main path/to/book.pdf
    python -m src.main --watch                  # poll /input for new files
    python -m src.main book.pdf --config alt.yaml --debug

The script can be invoked either via `python -m src.main` (preferred, keeps
relative imports working) or via the top-level shim `python main.py`.
"""

from __future__ import annotations

import argparse
import logging
import sys
import time
from pathlib import Path
from typing import Iterable, Set

# Allow `python src/main.py` AND `python -m src.main` to both work.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from src.config import load_config  # type: ignore
    from src.utils import setup_logging, stage, safe_stem
    from src.marker_runner import MarkerRunner
    from src.cleaner import clean_markdown
    from src.llm_enhancer import LLMEnhancer
    from src.epub_builder import build_epub
else:
    from .config import load_config
    from .utils import setup_logging, stage, safe_stem
    from .marker_runner import MarkerRunner
    from .cleaner import clean_markdown
    from .llm_enhancer import LLMEnhancer
    from .epub_builder import build_epub


SUPPORTED_EXTS = {".pdf", ".png", ".jpg", ".jpeg", ".tiff", ".tif"}


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="scan-to-epub",
        description="Convert scanned PDFs into structured EPUBs (Marker + cleaner + optional LLM).",
    )
    p.add_argument("input", nargs="?", help="Path to a PDF or image file")
    p.add_argument("--config", default=None, help="Override path to config.yaml")
    p.add_argument("--watch", action="store_true", help="Watch the configured input dir and process new files")
    p.add_argument("--debug", action="store_true", help="Verbose logging + keep temp files")
    p.add_argument("--no-llm", action="store_true", help="Force-disable the LLM enhancement layer")
    return p.parse_args()


def process_one(path: Path, cfg: dict, no_llm: bool = False) -> Path:
    """Run the full pipeline on a single input file. Returns the EPUB path."""
    log = logging.getLogger("scan2epub")
    log.info("=" * 72)
    log.info("Processing: %s", path)
    log.info("=" * 72)

    if path.suffix.lower() not in SUPPORTED_EXTS:
        raise ValueError(f"Unsupported file type: {path.suffix} (expected one of {SUPPORTED_EXTS})")
    if not path.exists():
        raise FileNotFoundError(path)

    # 1) Marker (OCR + structure)
    with stage("Marker OCR + structure extraction"):
        runner = MarkerRunner(cfg)
        marker_out = runner.run(path)

    # 2) Cleaner (whitespace, hyphenation, repeated chrome)
    with stage("Structure refinement (cleaner)"):
        cleaned = clean_markdown(marker_out.raw_markdown, cfg)

    # 3) Optional LLM structural pass
    md_for_epub = cleaned.markdown
    if not no_llm and cfg.get("llm", {}).get("enabled"):
        with stage("LLM structural enhancement"):
            enhancer = LLMEnhancer(cfg)
            enh = enhancer.enhance(cleaned.markdown)
            md_for_epub = enh.markdown
            log.info("LLM: %d chunks changed, %d rejected", enh.chunks_changed, enh.chunks_rejected)
    elif no_llm:
        log.info("LLM layer skipped (--no-llm)")

    # 4) Persist intermediate artefacts to /output
    out_dir = Path(cfg["paths"]["output_dir"])
    final_md = out_dir / f"{safe_stem(path)}.md"
    final_md.write_text(md_for_epub, encoding="utf-8")
    log.info("Wrote markdown: %s", final_md)

    if marker_out.json_path and cfg.get("runtime", {}).get("debug"):
        debug_json = out_dir / f"{safe_stem(path)}.debug.json"
        debug_json.write_bytes(marker_out.json_path.read_bytes())
        log.info("Wrote debug json: %s", debug_json)

    # 5) Build EPUB
    with stage("EPUB build"):
        epub_path = build_epub(final_md, cfg, source_pdf=path)

    log.info("DONE -> %s", epub_path)
    return epub_path


def watch_loop(cfg: dict, no_llm: bool, poll_seconds: float = 3.0) -> None:
    log = logging.getLogger("scan2epub.watch")
    input_dir = Path(cfg["paths"]["input_dir"])
    seen: Set[Path] = set()
    log.info("Watching %s for new files (Ctrl+C to stop)...", input_dir)
    try:
        while True:
            for entry in _scan_new(input_dir, seen):
                try:
                    process_one(entry, cfg, no_llm=no_llm)
                except Exception:
                    log.exception("Failed to process %s", entry)
                finally:
                    seen.add(entry)
            time.sleep(poll_seconds)
    except KeyboardInterrupt:
        log.info("Watcher stopped.")


def _scan_new(input_dir: Path, seen: Set[Path]) -> Iterable[Path]:
    if not input_dir.exists():
        return []
    out = []
    for p in sorted(input_dir.iterdir()):
        if not p.is_file() or p.suffix.lower() not in SUPPORTED_EXTS:
            continue
        if p in seen:
            continue
        # Skip files that look like they're still being copied (size grows).
        size1 = p.stat().st_size
        time.sleep(0.5)
        try:
            size2 = p.stat().st_size
        except FileNotFoundError:
            continue
        if size1 != size2:
            continue
        out.append(p)
    return out


def main() -> int:
    args = parse_args()
    cfg = load_config(args.config)
    if args.debug:
        cfg.setdefault("runtime", {})["debug"] = True

    setup_logging(cfg["paths"]["log_dir"], debug=cfg.get("runtime", {}).get("debug", False))
    log = logging.getLogger("scan2epub")
    log.info("scan-to-epub starting (config=%s)", cfg["_config_path"])

    if args.watch:
        watch_loop(cfg, no_llm=args.no_llm)
        return 0

    if not args.input:
        log.error("No input given. Pass a PDF path or use --watch.")
        return 2

    try:
        process_one(Path(args.input).resolve(), cfg, no_llm=args.no_llm)
    except Exception:
        log.exception("Pipeline failed")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
