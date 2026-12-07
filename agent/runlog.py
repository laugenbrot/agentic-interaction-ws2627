"""Run logging: one JSONL file per run, one JSON object per line."""

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .config import MODEL

LOG_DIR = Path("logs")


class RunLog:
    """Writes one JSONL file per run: one JSON object per line."""

    def __init__(self, condition: str, origin: str = "requested",
                 signal: dict | None = None) -> None:
        LOG_DIR.mkdir(exist_ok=True)  # create logs/ if its missing
        self.run_id: str = uuid.uuid4().hex
        self.condition: str = condition
        self.origin: str = origin
        self.signal: dict | None = signal
        # timestamp of the session start, local time, e.g. 2026-11-17T07-37-08
        # (":" is not allowed in filenames on all systems, so it becomes "-")
        started_at = datetime.now().isoformat(timespec="seconds")
        self.path: Path = LOG_DIR / f"{started_at.replace(':', '-')}_{self.run_id}.jsonl"

    # example: add("tool_call", ok=True, tool="get_calendar", date="2023-01-01")
    def add(self, event: str, ok: bool, **fields: object) -> None:
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "run_id": self.run_id,
            "event": event,
            "ok": ok,
            "model": MODEL,
            "condition": self.condition,
            "origin": self.origin,
            **fields,
        }
        # A triggered run carries the signal that triggered it on every
        # line, so the run can be told apart from a requested one.
        if self.signal is not None:
            record["signal"] = self.signal
        # creates/appends to the log file
        # json.dumps() dir as json string
        # ensure_ascii=False for umlauts
        with self.path.open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
