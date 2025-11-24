"""Policy loading and validation utilities for the Meta Mega Codex."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable
import json


@dataclass(frozen=True)
class Control:
    """Represents a single enforcement control within a policy document."""

    id: str
    title: str
    description: str
    severity: str
    enforcement: str
    target: str
    expectation: Any
    guidance: str | None = None


@dataclass(frozen=True)
class PolicyDocument:
    """Typed view of a policy artifact."""

    handle: str
    kind: str
    version: str
    updated_at: str
    owner: str
    scope: dict[str, Any]
    controls: tuple[Control, ...]
    evidence_requirements: dict[str, Any]

    def control_ids(self) -> tuple[str, ...]:
        return tuple(control.id for control in self.controls)


@dataclass(frozen=True)
class PolicySuite:
    """Grouping of domain and copilot policies for a single governor."""

    domain: PolicyDocument
    copilot: PolicyDocument

    def all_controls(self) -> tuple[Control, ...]:
        return (*self.domain.controls, *self.copilot.controls)

    def versions(self) -> dict[str, str]:
        return {
            "domain": self.domain.version,
            "copilot": self.copilot.version,
        }


def _coerce_control(payload: dict[str, Any]) -> Control:
    required_fields = {
        "id",
        "title",
        "description",
        "severity",
        "enforcement",
        "target",
        "expectation",
    }
    missing = required_fields - payload.keys()
    if missing:
        raise ValueError(f"Control missing fields: {', '.join(sorted(missing))}")
    return Control(
        id=str(payload["id"]),
        title=str(payload["title"]),
        description=str(payload["description"]),
        severity=str(payload["severity"]).lower(),
        enforcement=str(payload["enforcement"]).lower(),
        target=str(payload["target"]),
        expectation=payload["expectation"],
        guidance=str(payload["guidance"]) if payload.get("guidance") else None,
    )


def load_policy_document(path: str | Path) -> PolicyDocument:
    """Load and validate a policy JSON artifact."""

    policy_path = Path(path).resolve()
    if not policy_path.exists():
        raise FileNotFoundError(f"Policy file missing: {policy_path}")
    with policy_path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    meta = payload.get("meta")
    if not meta:
        raise ValueError(f"Policy {policy_path} missing `meta` section")

    controls_payload: Iterable[dict[str, Any]] = payload.get("controls", [])
    controls = tuple(_coerce_control(control) for control in controls_payload)
    if not controls:
        raise ValueError(f"Policy {policy_path} requires at least one control")

    scope = payload.get("scope", {})
    evidence_requirements = payload.get("evidence", {})

    return PolicyDocument(
        handle=str(meta.get("policy_id")),
        kind=str(meta.get("kind")),
        version=str(meta.get("version")),
        updated_at=str(meta.get("updated_at")),
        owner=str(meta.get("owner")),
        scope=dict(scope),
        controls=controls,
        evidence_requirements=dict(evidence_requirements),
    )
