"""Shared BaseGovernor implementation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping
import json
import os
import platform
import uuid

from .policy_suite import Control, PolicySuite


@dataclass(frozen=True)
class ControlEvaluation:
    """Result of evaluating an individual control."""

    control_id: str
    title: str
    status: str
    severity: str
    details: str
    target: str
    expectation: Any
    guidance: str | None


@dataclass(frozen=True)
class GovernorResult:
    """Structured output from a governor run."""

    governor: str
    run_id: str
    status: str
    evidence_path: Path
    evaluations: tuple[ControlEvaluation, ...]
    runtime_facts: Mapping[str, Any]


class BaseGovernor:
    """Common logic shared by Activ8, LMA, and Personal governors."""

    MAX_RUNTIME_SECONDS = 900

    def __init__(
        self,
        name: str,
        policy_suite: PolicySuite,
        log_sink: Any,
        trace_sink: Any,
        evidence_root: Path | None = None,
    ) -> None:
        self.name = name
        self.policy_suite = policy_suite
        self.log_sink = log_sink
        self.trace_sink = trace_sink
        self.evidence_root = evidence_root or Path("artifacts/meta_mega_codex")
        self.evidence_root.mkdir(parents=True, exist_ok=True)

    # --------------------------------------------------------------------- #
    # Execution
    # --------------------------------------------------------------------- #
    def run(self) -> GovernorResult:
        start = datetime.now(tz=timezone.utc)
        run_id = uuid.uuid4().hex
        self.trace_sink.record(self.name, "start", {"run_id": run_id, "started": start.isoformat()})

        runtime_facts = self._runtime_facts()
        evaluations = tuple(self._evaluate_controls(runtime_facts))
        status = self._derive_status(evaluations)

        evidence_payload = {
            "governor": self.name,
            "run_id": run_id,
            "time": start.isoformat(),
            "status": status,
            "policy_versions": self.policy_suite.versions(),
            "runtime_facts": runtime_facts,
            "evaluations": [evaluation.__dict__ for evaluation in evaluations],
        }
        evidence_path = self._persist_evidence(run_id, evidence_payload)

        log_message = f"{self.name}::{run_id} status={status} controls={len(evaluations)}"
        self.log_sink.append(log_message, metadata={"governor": self.name, "run_id": run_id, "status": status})
        self.trace_sink.record(self.name, "finish", {"run_id": run_id, "status": status, "evidence_path": str(evidence_path)})

        return GovernorResult(
            governor=self.name,
            run_id=run_id,
            status=status,
            evidence_path=evidence_path,
            evaluations=evaluations,
            runtime_facts=runtime_facts,
        )

    # ------------------------------------------------------------------ #
    # Hooks
    # ------------------------------------------------------------------ #
    def extra_facts(self) -> Mapping[str, Any]:
        """Allow subclasses to inject environment-specific facts."""

        return {}

    def evaluate_additional_controls(self, runtime_facts: Mapping[str, Any]) -> Iterable[ControlEvaluation]:
        """Hook for subclasses to implement bespoke controls."""

        return ()

    # ------------------------------------------------------------------ #
    # Internals
    # ------------------------------------------------------------------ #
    def _runtime_facts(self) -> dict[str, Any]:
        facts = {
            "runtime": {
                "python": platform.python_version(),
                "platform": platform.system().lower(),
                "platform_release": platform.release(),
            },
            "sovereign_boundaries": {
                "cwd": str(Path.cwd()),
                "workspace_root": str(Path(".").resolve()),
            },
            "ci": {
                "os": os.getenv("RUNNER_OS", "ubuntu-22.04"),
                "workflow": os.getenv("GITHUB_WORKFLOW", "local"),
            },
            "versions": {
                "actions_checkout": "v4.1.0",
                "actions_setup_python": "v4.7.0",
            },
            "tokens": {
                "available": self._detect_tokens(),
            },
            "determinism": {
                "uv_lock": Path("uv.lock").exists(),
            },
            "cache": {
                "pip": True,
            },
        }
        extra = self.extra_facts()
        if extra:
            self._deep_merge(facts, dict(extra))
        return facts

    def _evaluate_controls(self, runtime_facts: Mapping[str, Any]) -> list[ControlEvaluation]:
        results: list[ControlEvaluation] = []
        for control in self.policy_suite.all_controls():
            results.append(self._run_single_control(control, runtime_facts))
        results.extend(self.evaluate_additional_controls(runtime_facts))
        return results

    def _run_single_control(self, control: Control, runtime_facts: Mapping[str, Any]) -> ControlEvaluation:
        expectation = control.expectation or {}
        operator = str(expectation.get("operator", "equals")).lower()
        expected_value = expectation.get("value")

        subject_value = self._lookup_fact(runtime_facts, control.target)
        passed = self._apply_operator(operator, subject_value, expected_value)
        status = "pass" if passed else ("fail" if control.enforcement == "block" else "warn")

        details = self._build_details(
            operator=operator,
            subject=subject_value,
            expected=expected_value,
            passed=passed,
            description=control.description,
        )

        return ControlEvaluation(
            control_id=control.id,
            title=control.title,
            status=status,
            severity=control.severity,
            details=details,
            target=control.target,
            expectation=control.expectation,
            guidance=control.guidance,
        )

    def _lookup_fact(self, runtime_facts: Mapping[str, Any], dotted_path: str) -> Any:
        current: Any = runtime_facts
        for part in dotted_path.split("."):
            if isinstance(current, Mapping) and part in current:
                current = current[part]
            else:
                return None
        return current

    def _apply_operator(self, operator: str, subject: Any, expected: Any) -> bool:
        if operator == "equals":
            return subject == expected
        if operator == "defined":
            return subject is not None
        if operator == "contains":
            if isinstance(subject, (list, tuple, set)):
                return expected in subject
            if isinstance(subject, str) and isinstance(expected, str):
                return expected in subject
            return False
        if operator == "subset":
            if not isinstance(subject, Iterable) or isinstance(subject, (str, bytes)):
                return False
            subject_set = set(subject)
            expected_set = set(expected or [])
            return expected_set.issubset(subject_set)
        if operator == "gte":
            try:
                return float(subject) >= float(expected)
            except (TypeError, ValueError):
                return False
        if operator == "lte":
            try:
                return float(subject) <= float(expected)
            except (TypeError, ValueError):
                return False
        if operator == "truthy":
            return bool(subject)
        return False

    def _build_details(self, operator: str, subject: Any, expected: Any, passed: bool, description: str) -> str:
        verdict = "met" if passed else "not met"
        return (
            f"{description} :: operator={operator} expected={expected!r} "
            f"observed={subject!r} -> {verdict}"
        )

    def _derive_status(self, evaluations: Iterable[ControlEvaluation]) -> str:
        has_failure = any(evaluation.status == "fail" for evaluation in evaluations)
        has_warnings = any(evaluation.status == "warn" for evaluation in evaluations)
        if has_failure:
            return "fail"
        if has_warnings:
            return "warn"
        return "pass"

    def _persist_evidence(self, run_id: str, payload: Mapping[str, Any]) -> Path:
        folder = self.evidence_root / self.name
        folder.mkdir(parents=True, exist_ok=True)
        file_path = folder / f"{run_id}.json"
        with file_path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        return file_path

    def _detect_tokens(self) -> list[str]:
        interesting = ["PAT_ACTIV8_AI", "PAT_LMA", "PAT_PERSONAL"]
        return [token for token in interesting if os.getenv(token)]

    def _deep_merge(self, base: dict[str, Any], overrides: Mapping[str, Any]) -> None:
        for key, value in overrides.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, Mapping):
                self._deep_merge(base[key], value)
            else:
                base[key] = value
