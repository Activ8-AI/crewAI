"""Aggregate governor evidence into a single dashboard."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import json


ARTIFACT_ROOT = Path("artifacts/meta_mega_codex")


@dataclass
class AggregatedRecord:
    governor: str
    status: str
    run_id: str
    path: Path
    timestamp: str


class GovernorEvidenceAggregator:
    """Loads governor evidence artifacts and builds dashboards."""

    def __init__(self, artifact_root: Path | None = None) -> None:
        self.root = artifact_root or ARTIFACT_ROOT
        self.root.mkdir(parents=True, exist_ok=True)

    def aggregate(self) -> dict[str, Any]:
        records = self._collect_records()
        payload = {
            "generated_at": datetime.now(tz=timezone.utc).isoformat(),
            "records": [self._record_to_dict(record) for record in records],
        }
        self._write_json(payload)
        self._write_markdown(records, payload["generated_at"])
        return payload

    def _collect_records(self) -> list[AggregatedRecord]:
        results: list[AggregatedRecord] = []
        if not self.root.exists():
            return results
        for governor_dir in self.root.iterdir():
            if not governor_dir.is_dir():
                continue
            for artifact in sorted(governor_dir.glob("*.json")):
                with artifact.open("r", encoding="utf-8") as handle:
                    data = json.load(handle)
                results.append(
                    AggregatedRecord(
                        governor=str(data.get("governor")),
                        status=str(data.get("status", data.get("State", "unknown"))),
                        run_id=str(data.get("run_id", artifact.stem)),
                        path=artifact,
                        timestamp=str(data.get("time", data.get("generated_at", ""))),
                    )
                )
        results.sort(key=lambda rec: rec.timestamp, reverse=True)
        return results

    def _record_to_dict(self, record: AggregatedRecord) -> dict[str, Any]:
        return {
            "governor": record.governor,
            "status": record.status,
            "run_id": record.run_id,
            "path": str(record.path),
            "timestamp": record.timestamp,
        }

    def _write_json(self, payload: dict[str, Any]) -> None:
        dashboard = self.root / "dashboard.json"
        with dashboard.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)

    def _write_markdown(self, records: list[AggregatedRecord], generated_at: str) -> None:
        dashboard_md = self.root / "dashboard.md"
        lines = [
            "# Meta Mega Codex Evidence Dashboard",
            "",
            f"- Generated at: {generated_at}",
            "- Records:",
        ]
        for record in records:
            lines.append(
                f"  - **{record.governor}** run `{record.run_id}` status `{record.status}` "
                f"@ {record.timestamp} ({record.path})"
            )
        with dashboard_md.open("w", encoding="utf-8") as handle:
            handle.write("\n".join(lines))


def main() -> None:
    aggregator = GovernorEvidenceAggregator()
    payload = aggregator.aggregate()
    print(f"Aggregated {len(payload['records'])} evidence entries -> {ARTIFACT_ROOT/'dashboard.json'}")


if __name__ == "__main__":
    main()
