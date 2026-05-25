"""Logging, progress, and small file helpers shared across modules."""

from __future__ import annotations

import hashlib
import logging
import shutil
import sys
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from time import perf_counter
from typing import Iterator


LOG_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def setup_logging(log_dir: str | Path, debug: bool = False) -> logging.Logger:
    """Configure root logger to write to both a timestamped file and stdout."""
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_file = log_dir / f"run-{stamp}.log"

    root = logging.getLogger()
    # Wipe any handlers left over from a previous run (notebooks, tests).
    for h in list(root.handlers):
        root.removeHandler(h)

    root.setLevel(logging.DEBUG if debug else logging.INFO)
    fmt = logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT)

    fh = logging.FileHandler(log_file, encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(fmt)
    root.addHandler(fh)

    sh = logging.StreamHandler(sys.stdout)
    sh.setLevel(logging.DEBUG if debug else logging.INFO)
    sh.setFormatter(fmt)
    root.addHandler(sh)

    # Framework spam (urllib3 / PIL / transformers / torch) is muted always —
    # it's pure noise. Marker is kept at INFO so per-stage progress shows up;
    # its tqdm bars go to stderr regardless of this setting.
    for noisy in ("urllib3", "PIL", "transformers", "torch"):
        logging.getLogger(noisy).setLevel(logging.WARNING if not debug else logging.INFO)

    log = logging.getLogger("scan2epub")
    log.info("Logging to %s", log_file)
    return log


@contextmanager
def stage(name: str) -> Iterator[None]:
    """Context manager that logs entry/exit + duration for a pipeline stage."""
    log = logging.getLogger("scan2epub.stage")
    log.info("▶ %s", name)
    start = perf_counter()
    try:
        yield
    except Exception:
        log.exception("✘ %s failed after %.1fs", name, perf_counter() - start)
        raise
    else:
        log.info("✔ %s done in %.1fs", name, perf_counter() - start)


def file_sha1(path: str | Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while True:
            buf = f.read(chunk)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


def clean_dir(path: str | Path) -> None:
    p = Path(path)
    if p.exists():
        shutil.rmtree(p)
    p.mkdir(parents=True, exist_ok=True)


def safe_stem(path: str | Path) -> str:
    """Filesystem-safe stem (no spaces / odd chars) for derived filenames."""
    raw = Path(path).stem
    out = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in raw)
    return out.strip("_") or "book"


def detect_device(requested: str = "auto") -> str:
    """Pick a torch device string. Falls back gracefully when CUDA missing."""
    requested = (requested or "auto").lower()
    if requested in ("cpu", "mps"):
        return requested
    try:
        import torch  # noqa: WPS433 — optional import on purpose
    except Exception:
        return "cpu"
    if requested == "cuda":
        return "cuda" if torch.cuda.is_available() else "cpu"
    # auto
    if torch.cuda.is_available():
        return "cuda"
    if getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
        return "mps"
    return "cpu"
