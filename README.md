# scan-to-epub

A faithful document-reconstruction engine. Feeds a scanned book PDF through
Marker (OCR + layout) and produces a clean, standards-compliant EPUB.

This is **not** a text rewriter. The pipeline preserves the original wording
verbatim — its job is to recover *structure* (chapters, headings, paragraphs)
without altering meaning.

---

## Why this exists

OCR'd books usually arrive as a wall of broken lines: page numbers stuck
mid-paragraph, hyphenated words split across lines, headings demoted to body
text. This pipeline runs Marker for the heavy lifting, then a strict
structure-only cleaner, then an optional (and tightly guarded) LLM pass
that's only allowed to relabel headings or merge/split paragraphs — never
to change words. Output is a real EPUB with a working table of contents.

---

## Architecture

```
input PDF
    │
    ▼
┌────────────────────────────────────────────────────────────┐
│ 1. MarkerRunner            src/marker_runner.py            │
│    Marker (Surya OCR + layout) -> raw markdown + JSON      │
│    Device autodetects CUDA / MPS / CPU.                    │
└────────────────────────────────────────────────────────────┘
    │  raw.md  (verbatim, page-broken)
    ▼
┌────────────────────────────────────────────────────────────┐
│ 2. Cleaner                 src/cleaner.py                  │
│    • drop repeated headers/footers & page numbers          │
│    • merge hyphenated line-breaks   (exam-\nple -> example)│
│    • join soft wraps inside paragraphs (never headings)    │
│    • normalise whitespace; never touches words             │
└────────────────────────────────────────────────────────────┘
    │  cleaned markdown
    ▼
┌────────────────────────────────────────────────────────────┐
│ 3. LLMEnhancer (optional)  src/llm_enhancer.py             │
│    OpenAI / Anthropic / Ollama.                            │
│    Allowed: retag heading, merge para, split para.         │
│    Hard guard: response is REJECTED unless its alphanumeric│
│    token sequence equals the input's (no rewriting).       │
└────────────────────────────────────────────────────────────┘
    │  final markdown
    ▼
┌────────────────────────────────────────────────────────────┐
│ 4. EpubBuilder             src/epub_builder.py             │
│    ebooklib (default) OR pandoc. Splits chapters on the    │
│    configured heading level; writes nav + spine + CSS.     │
└────────────────────────────────────────────────────────────┘
    │
    ▼
output/<book>.epub  +  output/<book>.md  (+ optional .debug.json)
```

## Project layout

```
scan-to-epub/
├── main.py                  # thin shim
├── config.yaml              # everything you'd want to tune
├── requirements.txt
├── README.md
├── input/                   # drop PDFs here for --watch
├── output/                  # final.epub + final.md land here
├── temp/                    # marker intermediates (per-book subfolder)
├── logs/                    # one timestamped log per run
└── src/
    ├── __init__.py
    ├── main.py              # CLI / orchestration
    ├── config.py            # YAML + env loader
    ├── utils.py             # logging, stage timer, device picker
    ├── marker_runner.py     # Marker wrapper
    ├── cleaner.py           # structure refinement
    ├── llm_enhancer.py      # optional LLM layer + word-preservation guard
    └── epub_builder.py      # ebooklib / pandoc backends
```

---

## Setup

Requires **Python 3.10+**.

### 1. Create a venv

```powershell
cd C:\Users\Hareem\Desktop\scan-to-epub
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

### 2. (Recommended) Install CUDA-enabled torch + torchvision first

On your Ryzen 5 + RTX 2060 Super, CUDA 12.1 wheels work well. **Install both
packages together from the same index** — installing them separately (or
letting pip resolve `torchvision` later via `requirements.txt`) is the #1
cause of the `RuntimeError: operator torchvision::nms does not exist`
error. They must come from the same channel and matching version.

```powershell
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
```

If you skip this step, pip will install the CPU build of torch as a
dependency of marker-pdf and everything still works — just slower.

#### Recovering from a torch/torchvision mismatch

If you hit `operator torchvision::nms does not exist`, your two packages
came from different builds. Fix it by reinstalling them as a matched pair:

```powershell
pip uninstall -y torch torchvision
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu121
```

Verify with:

```powershell
python -c "import torch; print(torch.__version__, torch.version.cuda, torch.cuda.is_available())"
```

You want a `+cu121`-suffixed version and `True` for `cuda.is_available()`.

### 3. Install everything else

```powershell
pip install -r requirements.txt
```

### 4. (Optional) Pandoc backend

Only needed if you set `epub.backend: pandoc` in `config.yaml`. Install via
<https://pandoc.org/installing.html>.

### 5. LLM backend (Ollama by default)

Both LLM hooks (`marker.use_llm` and `llm.enabled`) are **on by default**
and routed to a local [Ollama](https://ollama.com) instance — no API keys,
nothing leaves your machine.

Install Ollama, then pull the two models the config points at:

```powershell
ollama pull qwen2.5vl:7b   # vision model for Marker (tables / equations / layout) — ~6 GB
ollama pull qwen2.5:7b     # text model for post-processing (heading / paragraph fixes) — ~4.7 GB
```

Make sure `ollama serve` is running (the desktop app starts it
automatically) before you launch the pipeline. The defaults assume it's
reachable at `http://localhost:11434`; change `marker.ollama_base_url`
and `llm.ollama_host` in `config.yaml` if you've moved it.

#### Using a cloud provider instead

If you'd rather hit a hosted model, switch in `config.yaml`:

- For the post-processing LLM, set `llm.provider` to `openai` or `anthropic`.
- For Marker, set `marker.llm_service` to its Gemini default
  (`marker.services.gemini.GeminiService`) and provide a key.

Then export whichever key you need:

```powershell
$env:OPENAI_API_KEY    = "sk-..."
$env:ANTHROPIC_API_KEY = "sk-ant-..."
$env:GEMINI_API_KEY    = "..."          # only for marker.use_llm with Gemini
```

Keys are read from env, never written to YAML.

#### Turning the LLM layers off

If you want a pure-OCR run (fastest, no LLM dependency at all), set
`marker.use_llm: false` and `llm.enabled: false`, or pass `--no-llm` on
the command line to disable just the post-processing layer.

---

## Usage

### One-off

```powershell
python main.py input\book.pdf
```

### Watch mode (drop files into /input)

```powershell
python main.py --watch
```

### Useful flags

| flag           | effect |
|----------------|--------|
| `--config X`   | use a different YAML |
| `--debug`      | verbose logs + keep temp files |
| `--no-llm`     | force-disable the LLM layer for this run |

Outputs land in `output/`:

```
output/
  book.epub        # the final artefact
  book.md          # the cleaned markdown that built it
  book.debug.json  # only with --debug
```

Per-run logs are in `logs/run-YYYYMMDD-HHMMSS.log`.

---

## Configuration cheat sheet (`config.yaml`)

| key | meaning |
|-----|---------|
| `marker.use_llm` | Marker's LLM-assisted layout/table/equation mode (default: on) |
| `marker.llm_service` | fully-qualified marker service class — defaults to Ollama |
| `marker.ollama_base_url` | where Ollama is listening (default `http://localhost:11434`) |
| `marker.ollama_model` | vision model for Marker (default `qwen2.5vl:7b`) |
| `marker.force_ocr` | OCR every page even if it has a text layer (safer for scans) |
| `marker.device` | `auto` / `cuda` / `cpu` / `mps` |
| `marker.page_range` | e.g. `"0-9"` to debug on the first 10 pages |
| `cleaner.fix_hyphenation` | merge `exam-\nple` -> `example` |
| `cleaner.strip_repeated_headers_footers` | drop repeating chrome |
| `llm.enabled` | master switch for the post-processing LLM layer (default: on) |
| `llm.provider` | `ollama` (default) / `openai` / `anthropic` |
| `llm.model` | model name for the chosen provider (default `qwen2.5:7b`) |
| `llm.ollama_host` | where Ollama is listening (default `http://localhost:11434`) |
| `epub.backend` | `ebooklib` (default) or `pandoc` |
| `epub.chapter_split_level` | 1 = split on `#`, 2 = split on `##` |

---

## Performance notes

- **CUDA path (RTX 2060 Super, 8 GB VRAM):** Marker's Surya models fit
  comfortably. Expect ~1 page/sec on a typical novel scan, faster on clean
  text-only pages.
- **CPU fallback:** works but slow (~5–15 sec/page). Use `marker.page_range`
  while you're tuning config.
- **Marker + Ollama vision:** `marker.use_llm` calls `qwen2.5vl:7b` on
  pages with tables, equations, or messy layout. On a 2060 Super expect
  an extra ~1–3 sec/page touched by the vision model; on CPU, 5–15 sec.
  If you don't need it, flip `marker.use_llm: false`.
- **Post-processing LLM cost:** the cleaner gets the markdown 95 % of the
  way there. The LLM operates on small 4 KB chunks at temperature 0, so
  even a long book is cheap (and free on Ollama). Anything the LLM tries
  to *rewrite* is silently rejected by the word-preservation guard
  (`_preserves_words` in `src/llm_enhancer.py`).

---

## Fidelity guarantees

The pipeline will refuse to:

- reorder text
- paraphrase, translate, or "improve" sentences
- alter heading levels except via the explicit LLM `retag_heading` operation,
  which is itself guarded so it can only change `#`-markers, not words
- drop any line that isn't either (a) a repeating header/footer across
  `>= header_footer_min_pages` pages or (b) a bare page-number-looking line
  at the very top/bottom of a page

If you find a case where the output diverges from the original wording,
that's a bug — please file it with the offending PDF page.
