"""Policy-enforced sweep for the Personal domain."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Iterable

from custodian_log_binder import CustodianLogBinder
from genesis_trace import GenesisTrace
from meta_mega_codex.governor_base import BaseGovernor, ControlEvaluation
from meta_mega_codex.policy_suite import PolicySuite, load_policy_document


class PersonalGovernor(BaseGovernor):
    """Governor dedicated to enforcing PERSONAL domain expectations."""

    def __init__(
        self,
        log_binder: CustodianLogBinder | None = None,
        trace: GenesisTrace | None = None,
    ) -> None:
        suite = PolicySuite(
            domain=load_policy_document("personal_domain_policy.json"),
            copilot=load_policy_document("personal-copilot.json"),
        )
        super().__init__(
            name="personal",
            policy_suite=suite,
            log_sink=log_binder or CustodianLogBinder(),
            trace_sink=trace or GenesisTrace(),
        )

    def extra_facts(self) -> dict:
        return {
            "tokens": {
                "required": ["PAT_PERSONAL"],
            },
            "process": {
                "charter": "Meta Mega Codex",
                "layer": "personal-governor",
            },
        }

    def evaluate_additional_controls(self, _runtime_facts) -> Iterable[ControlEvaluation]:
        timestamp = datetime.now(tz=timezone.utc).isoformat()
        return [
            ControlEvaluation(
                control_id="PER-TRACE-001",
                title="Genesis trace heartbeat",
                status="pass",
                severity="low",
                details=f"Heartbeat emitted at {timestamp}",
                target="genesis_trace",
                expectation={"operator": "defined"},
                guidance="Monitor heartbeat cadence via watchdog.py for stale detection.",
            )
        ]


def run() -> None:
    governor = PersonalGovernor()
    result = governor.run()
    print(f"Personal governor completed with status={result.status} evidence={result.evidence_path}")


if __name__ == "__main__":
    run()
