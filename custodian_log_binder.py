"""Append-only custodian log implementation."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import json


class CustodianLogBinder:
    """Ensures charter-level append-only logging semantics."""

    def __init__(self, log_path: Path | None = None) -> None:
        self.log_path = log_path or Path("artifacts/logs/custodian.log")
        self.log_path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, message: str, metadata: dict[str, Any] | None = None) -> None:
        entry = {
            "timestamp": datetime.now(tz=timezone.utc).isoformat(),
            "message": message,
            "metadata": metadata or {},
        }
        with self.log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")

    def tail(self, limit: int = 50) -> list[dict[str, Any]]:
        if not self.log_path.exists():
            return []
        with self.log_path.open("r", encoding="utf-8") as handle:
            lines = handle.readlines()[-limit:]
        return [json.loads(line) for line in lines]
