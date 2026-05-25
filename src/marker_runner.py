"""Wrapper around marker-pdf.

Marker exposes a Python API (`marker.converters.pdf.PdfConverter`) and a CLI
(`marker_single`). We use the Python API because it is much faster on long
books — model weights stay in memory and we control the device.

The wrapper guarantees:
  * deterministic output paths under /temp/<book>/marker/
  * markdown + (optionally) structured json for debugging
  * device selection that falls back to CPU if CUDA isn't usable
  * NO post-processing of the text — we hand the raw markdown to the cleaner
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from .utils import detect_device, safe_stem

log = logging.getLogger("scan2epub.marker")


def _log_device_details(device: str) -> None:
    """One-shot diagnostic so the user can confirm GPU is actually engaged."""
    if device == "cuda":
        try:
            import torch

            idx = torch.cuda.current_device()
            name = torch.cuda.get_device_name(idx)
            total_gb = torch.cuda.get_device_properties(idx).total_memory / (1024 ** 3)
            alloc_gb = torch.cuda.memory_allocated(idx) / (1024 ** 3)
            log.info("CUDA active: %s (%.1f GB total, %.2f GB already allocated)", name, total_gb, alloc_gb)
        except Exception as exc:  # noqa: BLE001 — diagnostic only, never fatal
            log.warning("CUDA selected but device probe failed: %s", exc)
    elif device == "mps":
        log.info("MPS (Apple Silicon) active — no memory stats available")
    else:
        log.info("Running on CPU — expect ~5–15 sec/page (set marker.device=cuda for GPU)")


@dataclass
class MarkerResult:
    markdown_path: Path
    json_path: Optional[Path]
    images_dir: Path
    metadata: Dict[str, Any]
    raw_markdown: str


class MarkerRunner:
    def __init__(self, cfg: Dict[str, Any]):
        self.cfg = cfg
        self.marker_cfg = cfg.get("marker", {})
        self.device = detect_device(self.marker_cfg.get("device", "auto"))
        log.info("Marker device: %s", self.device)
        _log_device_details(self.device)

    # ---- public ----------------------------------------------------------

    def run(self, pdf_path: str | Path) -> MarkerResult:
        pdf_path = Path(pdf_path)
        out_dir = Path(self.cfg["paths"]["temp_dir"]) / safe_stem(pdf_path) / "marker"
        out_dir.mkdir(parents=True, exist_ok=True)

        converter = self._build_converter()
        log.info("Running Marker on %s (%d KB)", pdf_path.name, pdf_path.stat().st_size // 1024)
        rendered = converter(str(pdf_path))

        md_text, metadata, images = self._extract_rendered(rendered)

        md_path = out_dir / "raw.md"
        md_path.write_text(md_text, encoding="utf-8")

        json_path: Optional[Path] = None
        if self.marker_cfg.get("also_emit_json", True):
            json_path = out_dir / "raw.json"
            json_payload = {
                "metadata": metadata,
                # Marker's rendered object exposes a json-able dict via .dict()/.model_dump()
                # on newer versions; we fall back to a minimal payload otherwise.
                "document": self._dump_document(rendered),
            }
            json_path.write_text(
                json.dumps(json_payload, indent=2, ensure_ascii=False, default=str),
                encoding="utf-8",
            )

        images_dir = out_dir / "images"
        images_dir.mkdir(exist_ok=True)
        for name, data in (images or {}).items():
            (images_dir / name).write_bytes(data)

        log.info(
            "Marker produced %d chars of markdown, %d images",
            len(md_text),
            len(images or {}),
        )
        return MarkerResult(
            markdown_path=md_path,
            json_path=json_path,
            images_dir=images_dir,
            metadata=metadata,
            raw_markdown=md_text,
        )

    # ---- internals -------------------------------------------------------

    def _build_converter(self):
        """Construct a Marker PdfConverter with our config baked in."""
        # Imported lazily so that simply importing this module doesn't pull
        # in torch / surya weights when the user is only inspecting config.
        from marker.converters.pdf import PdfConverter
        from marker.models import create_model_dict
        from marker.config.parser import ConfigParser

        cli_args: Dict[str, Any] = {
            "output_format": self.marker_cfg.get("output_format", "markdown"),
            "force_ocr": bool(self.marker_cfg.get("force_ocr", True)),
            "languages": ",".join(self.marker_cfg.get("languages", ["en"])),
            "use_llm": bool(self.marker_cfg.get("use_llm", False)),
        }
        page_range = self.marker_cfg.get("page_range")
        if page_range:
            cli_args["page_range"] = page_range
        # Surya batch sizes — only forward if the user actually set one, so
        # marker's own defaults stay in effect for unset knobs.
        rec_bs = self.marker_cfg.get("recognition_batch_size")
        if rec_bs is not None:
            cli_args["recognition_batch_size"] = int(rec_bs)

        if cli_args["use_llm"]:
            # Pick the backend. Default stays Gemini for back-compat; set
            # marker.llm_service in config.yaml to route elsewhere (e.g. Ollama).
            llm_service = self.marker_cfg.get("llm_service")
            if llm_service:
                cli_args["llm_service"] = llm_service
            # Ollama-specific knobs — marker-pdf reads these off the config dict
            # when llm_service is marker.services.ollama.OllamaService.
            if self.marker_cfg.get("ollama_base_url"):
                cli_args["ollama_base_url"] = self.marker_cfg["ollama_base_url"]
            if self.marker_cfg.get("ollama_model"):
                cli_args["ollama_model"] = self.marker_cfg["ollama_model"]
            # Gemini fallback — only needed if the user reverts llm_service.
            if self.marker_cfg.get("gemini_api_key"):
                cli_args["gemini_api_key"] = self.marker_cfg["gemini_api_key"]

        parser = ConfigParser(cli_args)

        converter = PdfConverter(
            config=parser.generate_config_dict(),
            artifact_dict=create_model_dict(device=self.device),
            processor_list=parser.get_processors(),
            renderer=parser.get_renderer(),
            llm_service=parser.get_llm_service() if cli_args["use_llm"] else None,
        )
        return converter

    @staticmethod
    def _extract_rendered(rendered) -> tuple[str, Dict[str, Any], Dict[str, bytes]]:
        """Marker's rendered object differs slightly between versions — be defensive."""
        # Newer marker: marker.output.text_from_rendered(rendered) returns (text, ext, images)
        try:
            from marker.output import text_from_rendered

            text, _ext, images = text_from_rendered(rendered)
        except Exception:
            text = getattr(rendered, "markdown", None) or getattr(rendered, "text", "") or ""
            images = getattr(rendered, "images", {}) or {}

        metadata = getattr(rendered, "metadata", {}) or {}
        return text, dict(metadata), dict(images)

    @staticmethod
    def _dump_document(rendered) -> Any:
        for attr in ("model_dump", "dict"):
            fn = getattr(rendered, attr, None)
            if callable(fn):
                try:
                    return fn()
                except Exception:  # noqa: BLE001 — best-effort debug dump
                    pass
        return {"_note": "rendered object not json-serializable; see raw.md"}
