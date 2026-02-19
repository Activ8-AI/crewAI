#!/usr/bin/env python3
"""Generate Meta Mega Codex digest reports."""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional


def _load_json(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def _load_criteria(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"Evaluation criteria file missing: {path}")
    data = _load_json(path)
    return data.get("criteria", [])


def _compute_weighted_score(criteria: List[Dict[str, Any]], scores: Optional[Dict[str, float]]) -> Optional[float]:
    if not scores:
        return None
    numerator = 0.0
    denominator = 0.0
    for item in criteria:
        key = item.get("key")
        weight = float(item.get("weight", 0))
        if key in scores:
            numerator += weight * float(scores[key])
            denominator += weight
    if denominator == 0:
        return None
    return round(numerator / denominator, 4)


def _collect_runs(vault_root: Path) -> Iterable[Path]:
    runs_dir = vault_root / "runs"
    if not runs_dir.exists():
        return []

    def _looks_like_run_dir(path: Path) -> bool:
        return any(
            candidate.exists()
            for candidate in (
                path / "relay.json",
                path / "evaluation.json",
                path / "log.json",
                path / "outputs" / "relay_record.json",
            )
        )

    run_dirs: set[Path] = set()
    for path in sorted(candidate for candidate in runs_dir.iterdir() if candidate.is_dir()):
        if _looks_like_run_dir(path):
            run_dirs.add(path)
            continue

        # Support nested run layouts like runs/YYYY-MM-DD/HHMMSS/
        for child in sorted(candidate for candidate in path.iterdir() if candidate.is_dir()):
            if _looks_like_run_dir(child):
                run_dirs.add(child)

    return sorted(run_dirs)


def _load_relay(run_dir: Path) -> Optional[Dict[str, Any]]:
    for candidate in [run_dir / "relay.json", run_dir / "outputs" / "relay_record.json"]:
        if candidate.exists():
            return _load_json(candidate)
    return None


def _load_evaluation(run_dir: Path) -> Optional[Dict[str, Any]]:
    evaluation_path = run_dir / "evaluation.json"
    if not evaluation_path.exists():
        return None
    return _load_json(evaluation_path)


def build_digest(
    *,
    vault_root: Path,
    criteria_path: Path,
) -> Dict[str, Any]:
    criteria = _load_criteria(criteria_path)
    runs_payload: List[Dict[str, Any]] = []

    for run_dir in _collect_runs(vault_root):
        relay = _load_relay(run_dir)
        evaluation = _load_evaluation(run_dir)
        weighted_score = None
        scores = None
        notes = None

        if evaluation:
            scores = evaluation.get("scores")
            notes = evaluation.get("notes")
            weighted_score = _compute_weighted_score(criteria, scores)

        runs_payload.append(
            {
                "run_id": run_dir.relative_to(vault_root).as_posix(),
                "persona": (relay or {}).get("persona"),
                "role": (relay or {}).get("role"),
                "stack_id": ((relay or {}).get("stack_meta") or {}).get("id"),
                "weighted_score": weighted_score,
                "scores": scores,
                "notes": notes,
            }
        )

    evaluated = [item for item in runs_payload if item["weighted_score"] is not None]
    average_score = round(
        sum(item["weighted_score"] for item in evaluated) / len(evaluated),
        4,
    ) if evaluated else None

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "vault_root": str(vault_root),
        "criteria_path": str(criteria_path),
        "run_count": len(runs_payload),
        "evaluated_runs": len(evaluated),
        "average_score": average_score,
        "runs": runs_payload,
    }


def _render_markdown(digest: Dict[str, Any]) -> str:
    lines = [
        f"# Meta Mega Codex Digest — {digest['generated_at']}",
        "",
        f"- Vault root: `{digest['vault_root']}`",
        f"- Runs processed: {digest['run_count']}",
        f"- Evaluated runs: {digest['evaluated_runs']}",
    ]
    if digest.get("average_score") is not None:
        lines.append(f"- Average weighted score: {digest['average_score']}")
    lines.append("")

    if digest["runs"]:
        lines.append("| Run | Persona | Role | Stack | Weighted Score | Notes |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for item in digest["runs"]:
            score = item["weighted_score"]
            score_text = f"{score:.4f}" if score is not None else "pending"
            notes = item.get("notes") or ""
            lines.append(
                f"| {item['run_id']} | {item['persona'] or '-'} | {item['role'] or '-'} | "
                f"{item['stack_id'] or '-'} | {score_text} | {notes} |"
            )
    else:
        lines.append("_No runs found._")

    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Generate a digest report for PreservationVault runs.")
    parser.add_argument("--vault-root", default="PreservationVault", help="Path to the PreservationVault directory.")
    parser.add_argument("--criteria-file", default="codex_evaluation.json", help="Evaluation definition file.")
    parser.add_argument("--output", help="Optional explicit path for the markdown digest.")
    args = parser.parse_args(argv)

    vault_root = Path(args.vault_root)
    criteria_file = Path(args.criteria_file)
    digest = build_digest(vault_root=vault_root, criteria_path=criteria_file)

    digest_dir = vault_root / "digests"
    digest_dir.mkdir(parents=True, exist_ok=True)
    if args.output:
        output_path = Path(args.output)
    else:
        timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d_%H%M%S")
        output_path = digest_dir / f"digest-{timestamp}.md"

    output_path.write_text(_render_markdown(digest), encoding="utf-8")
    print(json.dumps({"digest": str(output_path), "summary": digest}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
