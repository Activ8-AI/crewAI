"""Policy-enforced sweep for Activ8 AI."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from custodian_log_binder import CustodianLogBinder
from genesis_trace import GenesisTrace
from meta_mega_codex.policy_suite import PolicySuite, load_policy_document
from meta_mega_codex.governor_base import BaseGovernor, ControlEvaluation


class Activ8Governor(BaseGovernor):
    """Activ8 governor enforcing Activ8-specific policies."""

    def __init__(
        self,
        log_binder: CustodianLogBinder | None = None,
        trace: GenesisTrace | None = None,
    ) -> None:
        suite = PolicySuite(
            domain=load_policy_document("activ8_domain_policy.json"),
            copilot=load_policy_document("activ8-ai-copilot.json"),
        )
        super().__init__(
            name="activ8",
            policy_suite=suite,
            log_sink=log_binder or CustodianLogBinder(),
            trace_sink=trace or GenesisTrace(),
        )

    def extra_facts(self) -> dict:
        return {
            "tokens": {
                "required": ["PAT_ACTIV8_AI"],
            },
            "process": {
                "charter": "Meta Mega Codex",
                "layer": "activ8-governor",
            },
        }

    def evaluate_additional_controls(self, _runtime_facts) -> Iterable[ControlEvaluation]:
        dashboard = Path("artifacts/meta_mega_codex/dashboard.json")
        status = dashboard.exists()
        return [
            ControlEvaluation(
                control_id="ACT-DASH-001",
                title="Evidence dashboard exists",
                status="pass" if status else "warn",
                severity="medium",
                details=f"Dashboard located at {dashboard} :: exists={status}",
                target="artifacts.meta_mega_codex.dashboard",
                expectation={"operator": "truthy", "value": True},
                guidance="Run governor_evidence_aggregator.py to refresh dashboard artifacts.",
            )
        ]


def run() -> None:
    """CLI helper."""

    governor = Activ8Governor()
    result = governor.run()
    print(f"Activ8 governor completed with status={result.status} evidence={result.evidence_path}")


if __name__ == "__main__":
    run()
