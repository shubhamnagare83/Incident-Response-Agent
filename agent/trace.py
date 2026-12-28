"""One JSON-lines trace file per conversation."""
import json
import os
import re
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class Trace:
    def __init__(self, session_id):
        folder = Path(os.environ.get("TRACE_DIR") or ROOT / "traces")
        folder.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^\w.-]", "_", session_id)
        self.path = folder / f"{name}_{time.strftime('%Y%m%dT%H%M%S')}.jsonl"

    def write(self, event, **data):
        record = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "event": event, **data}
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
