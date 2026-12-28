import importlib.util
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "data"))

if not (ROOT / "data" / "backend.py").exists():
    pytest.exit("Unzip veldra_ops_pack.zip into data/ first.", returncode=1)


def _load_score():
    spec = importlib.util.spec_from_file_location("score", ROOT / "data" / "score.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


score = _load_score()


@pytest.fixture
def scenario(monkeypatch, tmp_path):
    """Set up data/work for one task, exactly as score.py does."""
    def setup(task):
        score.prepare(task)
        monkeypatch.setenv("VELDRA_DB", score.WORK_DB)
        monkeypatch.setenv("VELDRA_AUDIT_LOG", score.WORK_AUDIT)
        monkeypatch.setenv("VELDRA_NOW", task["setup"]["now"])
        monkeypatch.setenv("TRACE_DIR", os.environ.get("KEEP_TRACES") or str(tmp_path))
    return setup
