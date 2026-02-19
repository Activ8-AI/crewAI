#!/usr/bin/env python3
"""Meta Mega Codex logger.

Captures relay metadata together with a snapshot of the execution environment and
stores everything inside PreservationVault.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

SAFE_ENV_PREFIXES = ("CODEX_", "CFMS_", "GITHUB_")


class CodexLoggerError(RuntimeError):
    """Raised for logger failures."""


def _load_relay_payload(run_dir: Path) -> Dict[str, Any]:
    candidates = [
        run_dir / "relay.json",
        run_dir / "outputs" / "relay_record.json",
    ]
    for path in candidates:
        if path.exists():
            with path.open("r", encoding="utf-8") as handle:
                return json.load(handle)
    raise CodexLoggerError(f"No relay artifact found in {run_dir}")


def _git_metadata(base_dir: Path) -> Dict[str, Any]:
    try:
        commit = (
            subprocess.check_output(["git", "-C", str(base_dir), "rev-parse", "HEAD"], text=True)
            .strip()
        )
        branch = (
            subprocess.check_output(["git", "-C", str(base_dir), "rev-parse", "--abbrev-ref", "HEAD"], text=True)
            .strip()
        )
        return {"commit": commit, "branch": branch}
    except (subprocess.CalledProcessError, FileNotFoundError):
        return {}


def _environment_snapshot(record_env: bool) -> Dict[str, Any]:
    snapshot: Dict[str, Any] = {
        "python_version": sys.version,
        "platform": platform.platform(),
        "executable": sys.executable,
    }
    if record_env:
        whitelisted = {
            key: value
            for key, value in os.environ.items()
            if key == "CI" or key.startswith(SAFE_ENV_PREFIXES)
        }
        snapshot["env_whitelist"] = whitelisted
    return snapshot


def _build_log_record(
    *,
    run_dir: Path,
    relay_payload: Dict[str, Any],
    git_info: Dict[str, Any],
    record_env: bool,
    extra_notes: Optional[str],
) -> Dict[str, Any]:
    timestamp = datetime.now(timezone.utc).isoformat()
    record: Dict[str, Any] = {
        "timestamp": timestamp,
        "run_dir": str(run_dir),
        "relay": {
            "persona": relay_payload.get("persona"),
            "role": relay_payload.get("role"),
            "stack_meta": relay_payload.get("stack_meta"),
            "cfms_invariants": relay_payload.get("cfms_invariants"),
        },
        "git": git_info,
        "environment": _environment_snapshot(record_env),
    }
    if extra_notes:
        record["notes"] = extra_notes
    return record


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Log a Meta Mega Codex run.")
    parser.add_argument("--run-dir", required=True, help="Path to the run directory inside PreservationVault.")
    parser.add_argument("--record-env", action="store_true", help="Record whitelisted environment variables.")
    parser.add_argument("--notes", help="Optional notes to capture with the log.")
    args = parser.parse_args(argv)

    run_dir = Path(args.run_dir)
    relay_payload = _load_relay_payload(run_dir)
    git_info = _git_metadata(Path(".").resolve())

    record = _build_log_record(
        run_dir=run_dir,
        relay_payload=relay_payload,
        git_info=git_info,
        record_env=args.record_env,
        extra_notes=args.notes,
    )

    log_path = run_dir / "log.json"
    with log_path.open("w", encoding="utf-8") as handle:
        json.dump(record, handle, indent=2)

    print(json.dumps({"log": str(log_path)}, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except CodexLoggerError as exc:
        raise SystemExit(f"error: {exc}") from exc
