"""Optional LLM enhancement layer.

The LLM is allowed to make STRUCTURAL decisions only:
  * retag a paragraph as a heading (or vice versa)
  * merge two paragraphs that were wrongly split
  * split one paragraph that was wrongly merged

Any response that changes word-level content (other than whitespace / heading
markers) is rejected and the chunk is left untouched. This guard is the whole
reason we ship this layer behind a feature flag — it must be impossible for
the LLM to silently paraphrase the book.

Providers supported:
  * openai     -> chat.completions
  * anthropic  -> messages
  * ollama     -> local HTTP API at /api/chat
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from time import perf_counter
from typing import Any, Dict, List, Optional

from tqdm import tqdm
from tqdm.contrib.logging import logging_redirect_tqdm

log = logging.getLogger("scan2epub.llm")


SYSTEM_PROMPT = """You are a STRUCTURAL editor for OCR'd book text.

You will receive a chunk of markdown that may have wrong heading levels or
incorrectly merged/split paragraphs. Return the SAME text with only these
allowed changes:

1. Change a line's heading marker (`#`, `##`, `###`) to better reflect its role.
2. Merge two paragraphs by removing the blank line between them.
3. Split one paragraph into two by inserting a blank line.

ABSOLUTE RULES:
- Do NOT change, add, remove, reorder, paraphrase, translate or "fix" any words.
- Do NOT change punctuation, capitalisation, or spelling.
- Do NOT add commentary, explanation, or code fences around the output.
- Preserve every non-whitespace character of the original, in the same order.

Output the corrected markdown only.
"""


@dataclass
class EnhanceResult:
    markdown: str
    chunks_changed: int
    chunks_rejected: int


class LLMEnhancer:
    def __init__(self, cfg: Dict[str, Any]):
        self.cfg = cfg.get("llm", {})
        self.provider = (self.cfg.get("provider") or "openai").lower()
        self.model = self.cfg.get("model")
        self.temperature = float(self.cfg.get("temperature", 0.0))
        self.max_tokens = int(self.cfg.get("max_tokens_per_chunk", 1500))

    def enabled(self) -> bool:
        return bool(self.cfg.get("enabled", False))

    def enhance(self, markdown: str) -> EnhanceResult:
        if not self.enabled():
            return EnhanceResult(markdown=markdown, chunks_changed=0, chunks_rejected=0)

        chunks = _chunk_markdown(markdown, target_chars=4000)
        total = len(chunks)
        log.info("LLM enhancement enabled (%s/%s) — %d chunks", self.provider, self.model, total)

        changed = 0
        rejected = 0
        out: List[str] = []
        # logging_redirect_tqdm keeps the bar pinned to the bottom of the
        # console while per-chunk log lines stream above it cleanly.
        with logging_redirect_tqdm():
            bar = tqdm(chunks, desc="LLM", unit="chunk", total=total, dynamic_ncols=True)
            for i, chunk in enumerate(bar, 1):
                t0 = perf_counter()
                try:
                    response = self._call(chunk)
                except Exception as exc:  # noqa: BLE001 — never let LLM break the pipeline
                    elapsed_ms = int((perf_counter() - t0) * 1000)
                    log.warning("Chunk %d/%d: error in %dms (%s) — keeping original", i, total, elapsed_ms, exc)
                    out.append(chunk)
                    rejected += 1
                    bar.set_postfix(changed=changed, rejected=rejected)
                    continue

                elapsed_ms = int((perf_counter() - t0) * 1000)
                if _preserves_words(chunk, response):
                    if response.strip() != chunk.strip():
                        changed += 1
                        log.info("Chunk %d/%d: changed (%dms)", i, total, elapsed_ms)
                    else:
                        log.info("Chunk %d/%d: no-op (%dms)", i, total, elapsed_ms)
                    out.append(response)
                else:
                    log.warning("Chunk %d/%d: REJECTED — LLM altered content (%dms)", i, total, elapsed_ms)
                    rejected += 1
                    out.append(chunk)
                bar.set_postfix(changed=changed, rejected=rejected)

        return EnhanceResult(markdown="\n\n".join(out), chunks_changed=changed, chunks_rejected=rejected)

    # ---- providers -------------------------------------------------------

    def _call(self, chunk: str) -> str:
        if self.provider == "openai":
            return self._call_openai(chunk)
        if self.provider == "anthropic":
            return self._call_anthropic(chunk)
        if self.provider == "ollama":
            return self._call_ollama(chunk)
        raise ValueError(f"Unknown LLM provider: {self.provider}")

    def _call_openai(self, chunk: str) -> str:
        from openai import OpenAI

        key = self.cfg.get("openai_api_key")
        if not key:
            raise RuntimeError("OPENAI_API_KEY env var is not set")
        client = OpenAI(api_key=key)
        resp = client.chat.completions.create(
            model=self.model or "gpt-4o-mini",
            temperature=self.temperature,
            max_tokens=self.max_tokens,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": chunk},
            ],
        )
        return resp.choices[0].message.content or ""

    def _call_anthropic(self, chunk: str) -> str:
        import anthropic

        key = self.cfg.get("anthropic_api_key")
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY env var is not set")
        client = anthropic.Anthropic(api_key=key)
        msg = client.messages.create(
            model=self.model or "claude-sonnet-4-6",
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": chunk}],
        )
        # response is a list of content blocks
        return "".join(block.text for block in msg.content if getattr(block, "type", "") == "text")

    def _call_ollama(self, chunk: str) -> str:
        import requests

        host = self.cfg.get("ollama_host", "http://localhost:11434").rstrip("/")
        payload = {
            "model": self.model or "qwen2.5:7b",
            "stream": False,
            "options": {"temperature": self.temperature, "num_predict": self.max_tokens},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": chunk},
            ],
        }
        r = requests.post(f"{host}/api/chat", json=payload, timeout=300)
        r.raise_for_status()
        data = r.json()
        return data.get("message", {}).get("content", "")


# ---------------------------------------------------------------------------
# Chunking + word-preservation guard
# ---------------------------------------------------------------------------

def _chunk_markdown(md: str, target_chars: int = 4000) -> List[str]:
    """Split on blank lines, then greedily pack paragraphs up to target size."""
    paras = re.split(r"\n\s*\n", md.strip())
    chunks: List[str] = []
    buf: List[str] = []
    size = 0
    for p in paras:
        if size + len(p) > target_chars and buf:
            chunks.append("\n\n".join(buf))
            buf, size = [], 0
        buf.append(p)
        size += len(p) + 2
    if buf:
        chunks.append("\n\n".join(buf))
    return chunks


_WORD_RE = re.compile(r"[A-Za-z0-9]+")


def _preserves_words(original: str, candidate: str) -> bool:
    """True iff candidate keeps the same alphanumeric tokens in the same order.

    Heading markers, whitespace and blank-line placement may change freely.
    Anything else means the LLM rewrote content and the chunk is rejected.
    """
    return _WORD_RE.findall(original) == _WORD_RE.findall(candidate)
