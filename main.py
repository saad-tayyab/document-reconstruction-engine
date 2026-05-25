"""Top-level shim so `python main.py book.pdf` works as advertised in the README."""

from src.main import main

if __name__ == "__main__":
    raise SystemExit(main())
