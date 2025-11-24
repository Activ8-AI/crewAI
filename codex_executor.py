#!/usr/bin/env python3
"""Codex executor module.

The executor receives a resolved stack configuration plus a payload and produces a
normalized JSON artifact describing how the advisory persona should respond.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml


class CodexExecutorError(RuntimeError):
    """Raised when the executor cannot fulfill a request."""


def _read_yaml(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise CodexExecutorError(f"Expected mapping in {path}, got {type(data).__name__}")
    return data


@dataclass
class CodexExecutor:
    stack_config: Dict[str, Any]
    run_dir: Path
    config_dir: Path

    def __post_init__(self) -> None:
        self.run_dir = Path(self.run_dir)
        self.outputs_dir = self.run_dir / "outputs"
        self.outputs_dir.mkdir(parents=True, exist_ok=True)
        self.config_dir = Path(self.config_dir)
        self.policies = _read_yaml(self.config_dir / "policies.yaml")
        self.environment = _read_yaml(self.config_dir / "environment.yaml")

    # --------------------------------------------------------------------- API
    def execute(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        self._validate_stack()

        timestamp = datetime.now(timezone.utc).isoformat()
        meta = self.stack_config.get("meta", {})
        routing = self.stack_config.get("routing", {})
        cfms_summary = self._summarize_invariants()

        result = {
            "generated_at": timestamp,
            "stack": {
                "id": meta.get("id"),
                "version": meta.get("version"),
                "purpose": meta.get("purpose"),
            },
            "routing": routing,
            "payload": payload,
            "invariants": cfms_summary,
            "policy_snapshot": self._policy_snapshot(),
            "agents": [
                self._render_agent(agent, payload, routing, cfms_summary)
                for agent in self.stack_config.get("agents", [])
            ],
            "environment": self.environment.get("environment", {}),
        }

        self._write_output(result)
        return result

    # ----------------------------------------------------------------- helpers
    def _validate_stack(self) -> None:
        if "agents" not in self.stack_config or not self.stack_config["agents"]:
            raise CodexExecutorError("Stack configuration is missing the `agents` list.")
        if "cfms_invariants" not in self.stack_config:
            raise CodexExecutorError(
                "Stack configuration did not include CFMS invariants. "
                "Add `_cfms_invariants.yaml` via the `include` key."
            )

        for agent in self.stack_config["agents"]:
            outputs = agent.get("outputs", [])
            normalized = any(
                output.get("format") == "json" and bool(output.get("normalize"))
                for output in outputs
            )
            if not normalized:
                raise CodexExecutorError(
                    f"Agent `{agent.get('name', 'unknown')}` must declare a normalized JSON output."
                )

    def _summarize_invariants(self) -> List[Dict[str, Any]]:
        invariants = self.stack_config.get("cfms_invariants", {})
        summary = []
        for key, payload in invariants.items():
            enforcement = payload.get("enforcement", [])
            summary.append({"name": key, "checks": enforcement})
        return summary

    def _policy_snapshot(self) -> Dict[str, Any]:
        modules = self.policies.get("modules", {})
        snapshot = {}
        for module_name, body in modules.items():
            snapshot[module_name] = {
                "summary": body.get("summary"),
                "policies": body.get("policies", []),
            }
        return snapshot

    def _render_agent(
        self,
        agent: Dict[str, Any],
        payload: Dict[str, Any],
        routing: Dict[str, Any],
        cfms_summary: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        persona = routing.get("persona", "unknown persona")
        role = routing.get("role", "unknown role")
        focus_fields = ["focus", "topic", "request", "objective"]
        focus = next((payload.get(field) for field in focus_fields if payload.get(field)), "general advisory needs")

        cfms_list = ", ".join(inv["name"] for inv in cfms_summary) or "none"
        rationale_bits = [
            f"Persona `{persona}` operating in the `{role}` role.",
            f"CFMS guards applied: {cfms_list}",
        ]
        if payload:
            rationale_bits.append(f"Payload keys: {', '.join(payload.keys())}")

        return {
            "name": agent.get("name"),
            "model": agent.get("model"),
            "normalized_output": True,
            "focus": focus,
            "rationale": "; ".join(rationale_bits),
            "outputs": agent.get("outputs", []),
            "advisory": {
                "summary": (
                    f"Provide actionable guidance for persona `{persona}` focusing on `{focus}` "
                    f"while staying within the `{role}` advisory charter."
                ),
                "next_steps": [
                    "Cross-check recommendations with charter-standard policies.",
                    "Document assumptions alongside any actionable steps.",
                ],
            },
        }

    def _write_output(self, payload: Dict[str, Any]) -> None:
        path = self.outputs_dir / "executor.json"
        with path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)


def _parse_payload(raw: str) -> Dict[str, Any]:
    """Allow inline JSON or @file references."""
    raw = raw.strip()
    if raw.startswith("@"):
        ref_path = Path(raw[1:])
        with ref_path.open("r", encoding="utf-8") as handle:
            raw = handle.read()
    data = json.loads(raw or "{}")
    if not isinstance(data, dict):
        raise CodexExecutorError("Payload must decode to an object/dictionary.")
    return data


def _load_stack_file(path: Path) -> Dict[str, Any]:
    if not path.exists():
        raise CodexExecutorError(f"Stack file not found: {path}")
    with path.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise CodexExecutorError(f"Stack file must contain a YAML mapping: {path}")
    return data


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Execute a Meta Mega Codex stack.")
    parser.add_argument("--stack-file", required=True, help="Path to the stack YAML file.")
    parser.add_argument("--payload", default="{}", help="Inline JSON payload or @<file> reference.")
    parser.add_argument("--run-dir", required=True, help="Directory where outputs will be written.")
    parser.add_argument("--config-dir", default="config", help="Directory containing global policies and environment.")
    args = parser.parse_args(argv)

    stack_config = _load_stack_file(Path(args.stack_file))
    payload = _parse_payload(args.payload)

    executor = CodexExecutor(stack_config=stack_config, run_dir=Path(args.run_dir), config_dir=Path(args.config_dir))
    result = executor.execute(payload)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
