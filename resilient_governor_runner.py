"""Structured failover runner with backoff + retries."""

from __future__ import annotations

from argparse import ArgumentParser
from typing import Iterable

from activ8_governor import Activ8Governor
from custodian_log_binder import CustodianLogBinder
from genesis_trace import GenesisTrace
from lma_governor import LMAGovernor
from meta_mega_codex.resilience import BackoffStrategy, RetryController
from personal_governor import PersonalGovernor


class ResilientGovernorRunner:
    """Coordinates all governors with retries and backoff."""

    def __init__(self) -> None:
        self.log_binder = CustodianLogBinder()
        self.trace = GenesisTrace()
        strategy = BackoffStrategy(base_seconds=1.0, factor=2.0, max_interval=8.0)
        self.retry_controller = RetryController(strategy=strategy, max_attempts=3, watchdog_hook=self._log_watchdog)
        self.registry = {
            "activ8": Activ8Governor,
            "lma": LMAGovernor,
            "personal": PersonalGovernor,
        }

    def run(self, targets: Iterable[str] | None = None) -> dict[str, str]:
        active_targets = set(targets) if targets else set(self.registry.keys())
        status_map: dict[str, str] = {}
        for name, governor_cls in self.registry.items():
            if name not in active_targets:
                continue
            def operation() -> str:
                governor = governor_cls(self.log_binder, self.trace)
                result = governor.run()
                status_map[name] = result.status
                return result.status
            self.retry_controller.execute(name, operation)
        return status_map

    def _log_watchdog(self, state, event: str) -> None:
        self.trace.record("runner", f"retry-{event}", {
            "governor": state.governor,
            "attempts": state.attempts,
            "last_error": state.last_error,
        })


def parse_args() -> list[str]:
    parser = ArgumentParser(description="Run Meta Mega Codex governors with resilience.")
    parser.add_argument(
        "--targets",
        nargs="+",
        choices=["activ8", "lma", "personal"],
        help="Optional subset of governors to run.",
    )
    args = parser.parse_args()
    return args.targets or []


def main() -> None:
    runner = ResilientGovernorRunner()
    targets = parse_args()
    status_map = runner.run(targets or None)
    print(f"Resilient runner completed: {status_map}")


if __name__ == "__main__":
    main()
