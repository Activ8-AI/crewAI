#!/usr/bin/env python3
"""Meta Mega Codex relay.

The relay selects the appropriate stack based on persona+role routing rules,
invokes the executor, and emits a normalized relay record.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

import yaml

from codex_executor import CodexExecutor, CodexExecutorError, _parse_payload


class CodexRelayError(RuntimeError):
    """Raised when the relay cannot dispatch a stack."""


def _deep_merge(base: Dict[str, Any], new_data: Dict[str, Any]) -> Dict[str, Any]:
    for key, value in new_data.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            base[key] = _deep_merge(dict(base[key]), value)
        elif key in base and isinstance(base[key], list) and isinstance(value, list):
            base[key] = [*base[key], *value]
        else:
            base[key] = value
    return base


def _load_yaml(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise CodexRelayError(f"Stack include not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise CodexRelayError(f"Expected mapping in {path}")
    return data


def _load_stack_with_includes(path: Path, seen: Optional[Set[Path]] = None) -> Dict[str, Any]:
    seen = seen or set()
    resolved = path.resolve()
    if resolved in seen:
        raise CodexRelayError(f"Circular include detected for {resolved}")
    seen.add(resolved)
    try:
        data = _load_yaml(resolved)
        includes = data.get("include", [])
        if isinstance(includes, str):
            includes = [includes]

        merged: Dict[str, Any] = {}
        for include in includes:
            include_path = (resolved.parent / include).resolve()
            merged = _deep_merge(merged, _load_stack_with_includes(include_path, seen))

        own_data = dict(data)
        own_data.pop("include", None)
        merged = _deep_merge(merged, own_data)
        return merged
    finally:
        seen.remove(resolved)


def _find_stack_file(stacks_dir: Path, persona: str, role: str) -> Path:
    for candidate in sorted(stacks_dir.glob("*.yaml")):
        with candidate.open("r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
        routing = data.get("routing", {})
        if routing.get("persona") == persona and routing.get("role") == role:
            return candidate
    raise CodexRelayError(f"No stack found for persona={persona} role={role} in {stacks_dir}")


def _ensure_run_dirs(run_dir: Path) -> None:
    (run_dir / "outputs").mkdir(parents=True, exist_ok=True)


def build_relay_record(
    *,
    persona: str,
    role: str,
    stack_path: Path,
    stack_config: Dict[str, Any],
    payload: Dict[str, Any],
    execution_result: Dict[str, Any],
) -> Dict[str, Any]:
    timestamp = datetime.now(timezone.utc).isoformat()

    return {
        "timestamp": timestamp,
        "persona": persona,
        "role": role,
        "stack_file": str(stack_path),
        "stack_meta": stack_config.get("meta", {}),
        "routing": stack_config.get("routing", {}),
        "payload": payload,
        "cfms_invariants": stack_config.get("cfms_invariants", {}),
        "execution": execution_result,
    }


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Dispatch a Meta Mega Codex relay run.")
    parser.add_argument("--persona", required=True, help="Persona identifier to route.")
    parser.add_argument("--role", required=True, help="Role identifier to route.")
    parser.add_argument("--payload", default="{}", help="Inline JSON payload or @<file> reference.")
    parser.add_argument("--stacks-dir", default="stacks", help="Directory containing stack YAML files.")
    parser.add_argument("--stack-file", help="Explicit stack file to use; overrides persona/role lookup.")
    parser.add_argument("--run-dir", required=True, help="Directory where run artifacts are written.")
    parser.add_argument("--config-dir", default="config", help="Directory containing environment/policies.")
    args = parser.parse_args(argv)

    run_dir = Path(args.run_dir)
    _ensure_run_dirs(run_dir)

    stacks_dir = Path(args.stacks_dir)
    if args.stack_file:
        stack_path = Path(args.stack_file)
    else:
        stack_path = _find_stack_file(stacks_dir, args.persona, args.role)

    stack_config = _load_stack_with_includes(stack_path)
    routing = stack_config.get("routing", {})
    if routing.get("persona") != args.persona or routing.get("role") != args.role:
        raise CodexRelayError(
            "Persona/role mismatch between requested routing and stack definition: "
            f"requested=({args.persona}, {args.role}) stack=({routing.get('persona')}, {routing.get('role')})"
        )

    payload = _parse_payload(args.payload)

    executor = CodexExecutor(stack_config=stack_config, run_dir=run_dir, config_dir=Path(args.config_dir))
    execution_result = executor.execute(payload)

    relay_record = build_relay_record(
        persona=args.persona,
        role=args.role,
        stack_path=stack_path,
        stack_config=stack_config,
        payload=payload,
        execution_result=execution_result,
    )

    relay_path = run_dir / "outputs" / "relay_record.json"
    with relay_path.open("w", encoding="utf-8") as handle:
        json.dump(relay_record, handle, indent=2)

    print(json.dumps(relay_record, indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (CodexRelayError, CodexExecutorError) as exc:
        raise SystemExit(f"error: {exc}") from exc
