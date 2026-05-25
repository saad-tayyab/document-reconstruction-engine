"""Configuration loader.

Reads `config.yaml` from the project root (or a path passed in) and exposes a
typed-ish dict via `load_config()`. Environment variables override a small set
of sensitive fields (API keys) so we never ship secrets in YAML.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict

import yaml


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"


def _resolve_paths(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Turn relative paths in the YAML into absolute paths under PROJECT_ROOT."""
    paths = cfg.setdefault("paths", {})
    for key, default in (
        ("input_dir", "input"),
        ("output_dir", "output"),
        ("temp_dir", "temp"),
        ("log_dir", "logs"),
    ):
        raw = paths.get(key, default)
        p = Path(raw)
        if not p.is_absolute():
            p = PROJECT_ROOT / p
        p.mkdir(parents=True, exist_ok=True)
        paths[key] = str(p)
    return cfg


def _inject_secrets(cfg: Dict[str, Any]) -> Dict[str, Any]:
    llm = cfg.setdefault("llm", {})
    # API keys never live in YAML — pulled from env at run time only.
    llm["openai_api_key"] = os.getenv("OPENAI_API_KEY", "")
    llm["anthropic_api_key"] = os.getenv("ANTHROPIC_API_KEY", "")
    # Marker uses GEMINI by default for --use_llm; allow override too.
    marker = cfg.setdefault("marker", {})
    marker["gemini_api_key"] = os.getenv("GEMINI_API_KEY", "")
    return cfg


def load_config(path: str | os.PathLike | None = None) -> Dict[str, Any]:
    cfg_path = Path(path) if path else DEFAULT_CONFIG_PATH
    if not cfg_path.exists():
        raise FileNotFoundError(f"Config file not found: {cfg_path}")
    with cfg_path.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    cfg = _resolve_paths(cfg)
    cfg = _inject_secrets(cfg)
    cfg["_project_root"] = str(PROJECT_ROOT)
    cfg["_config_path"] = str(cfg_path)
    return cfg
