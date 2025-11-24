"""Append-only trace log for Meta Mega Codex."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import json


class GenesisTrace:
    """Structured trace stream for auditing governor lifecycles."""

    def __init__(self, trace_path: Path | None = None) -> None:
        self.trace_path = trace_path or Path("artifacts/logs/genesis_trace.log")
        self.trace_path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, governor: str, event: str, payload: dict[str, Any]) -> None:
        entry = {
            "timestamp": datetime.now(tz=timezone.utc).isoformat(),
            "governor": governor,
            "event": event,
            "payload": payload,
        }
        with self.trace_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")

    def recent(self, limit: int = 100) -> list[dict[str, Any]]:
        if not self.trace_path.exists():
            return []
        with self.trace_path.open("r", encoding="utf-8") as handle:
            lines = handle.readlines()[-limit:]
        return [json.loads(line) for line in lines]
