"""Policy-enforced sweep for LMAOS."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from custodian_log_binder import CustodianLogBinder
from genesis_trace import GenesisTrace
from meta_mega_codex.governor_base import BaseGovernor, ControlEvaluation
from meta_mega_codex.policy_suite import PolicySuite, load_policy_document


class LMAGovernor(BaseGovernor):
    """Governor enforcing the LMAOS domain + copilot policies."""

    def __init__(
        self,
        log_binder: CustodianLogBinder | None = None,
        trace: GenesisTrace | None = None,
    ) -> None:
        suite = PolicySuite(
            domain=load_policy_document("lma_domain_policy.json"),
            copilot=load_policy_document("lma-copilot.json"),
        )
        super().__init__(
            name="lma",
            policy_suite=suite,
            log_sink=log_binder or CustodianLogBinder(),
            trace_sink=trace or GenesisTrace(),
        )

    def extra_facts(self) -> dict:
        return {
            "tokens": {
                "required": ["PAT_LMA"],
            },
            "process": {
                "charter": "Meta Mega Codex",
                "layer": "lma-governor",
            },
        }

    def evaluate_additional_controls(self, _runtime_facts) -> Iterable[ControlEvaluation]:
        evidence_dir = Path("artifacts/meta_mega_codex/lma")
        evidence_dir.mkdir(parents=True, exist_ok=True)
        total_files = len(list(evidence_dir.glob("*.json")))
        healthy = total_files > 0
        return [
            ControlEvaluation(
                control_id="LMA-ART-001",
                title="Evidence stream present",
                status="pass" if healthy else "warn",
                severity="medium",
                details=f"{total_files} evidence files detected under {evidence_dir}",
                target=str(evidence_dir),
                expectation={"operator": "gte", "value": 1},
                guidance="Execute the LMA governor sweep to refresh evidence before routing.",
            )
        ]


def run() -> None:
    governor = LMAGovernor()
    result = governor.run()
    print(f"LMA governor completed with status={result.status} evidence={result.evidence_path}")


if __name__ == "__main__":
    run()
