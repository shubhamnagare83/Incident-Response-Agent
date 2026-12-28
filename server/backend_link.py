"""Imports data/backend.py (the company's functions; we never change it)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "data"))

import backend  # noqa: E402

DOCS = ROOT / "data" / "docs"
