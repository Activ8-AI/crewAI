"""Watchdog for stale detection and escalation."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
import json

from custodian_log_binder import CustodianLogBinder
from genesis_trace import GenesisTrace


class GovernorWatchdog:
    """Inspects logs/traces to detect stale execution intervals."""

    def __init__(self, threshold_minutes: int = 60) -> None:
        self.threshold_minutes = threshold_minutes
        self.log_binder = CustodianLogBinder()
        self.trace = GenesisTrace()

    def scan(self) -> dict[str, Any]:
        recent_entries = self.trace.recent(limit=1)
        now = datetime.now(tz=timezone.utc)
        if not recent_entries:
            return {"status": "alert", "reason": "no-trace", "age_minutes": None}

        latest = recent_entries[-1]
        last_time = datetime.fromisoformat(latest["timestamp"])
        age_minutes = (now - last_time).total_seconds() / 60

        status = "ok" if age_minutes <= self.threshold_minutes else "alert"
        if status == "alert":
            self.log_binder.append(
                "Watchdog escalation",
                metadata={"age_minutes": age_minutes, "threshold": self.threshold_minutes},
            )
        return {"status": status, "age_minutes": age_minutes, "last_event": latest}


def main() -> None:
    watchdog = GovernorWatchdog()
    report = watchdog.scan()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
