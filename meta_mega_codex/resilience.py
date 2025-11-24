"""Resilience and retry helpers for the Meta Mega Codex."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Protocol, TypeVar
import math
import time


T = TypeVar("T")


class WatchdogHook(Protocol):
    """Callback signature for reporting retry state."""

    def __call__(self, state: "FailoverState", event: str) -> None: ...


@dataclass
class BackoffStrategy:
    """Configuration describing runtime backoff behavior."""

    base_seconds: float = 1.0
    factor: float = 2.0
    max_interval: float = 30.0

    def duration_for(self, attempt: int) -> float:
        interval = self.base_seconds * math.pow(self.factor, max(0, attempt - 1))
        return min(self.max_interval, interval)


@dataclass
class FailoverState:
    """Mutable record of retry attempts for a governor."""

    governor: str
    attempts: int = 0
    last_error: str | None = None
    last_timestamp: str | None = None
    history: list[dict[str, str]] = field(default_factory=list)

    def register_failure(self, error: Exception) -> None:
        self.attempts += 1
        timestamp = datetime.now(tz=timezone.utc).isoformat()
        self.last_error = repr(error)
        self.last_timestamp = timestamp
        self.history.append({"timestamp": timestamp, "error": repr(error)})


class RetryExhaustedError(RuntimeError):
    """Raised when retries are fully exhausted."""


class RetryController:
    """Centralized retry/backoff controller used by resilient runner."""

    def __init__(
        self,
        strategy: BackoffStrategy | None = None,
        max_attempts: int = 3,
        watchdog_hook: WatchdogHook | None = None,
    ) -> None:
        self.strategy = strategy or BackoffStrategy()
        self.max_attempts = max_attempts
        self.watchdog_hook = watchdog_hook

    def execute(self, governor: str, operation: Callable[[], T]) -> T:
        state = FailoverState(governor=governor)
        while state.attempts < self.max_attempts:
            try:
                result = operation()
                if self.watchdog_hook:
                    self.watchdog_hook(state, "success")
                return result
            except Exception as exc:  # noqa: BLE001
                state.register_failure(exc)
                if self.watchdog_hook:
                    self.watchdog_hook(state, "failure")
                if state.attempts >= self.max_attempts:
                    raise RetryExhaustedError(
                        f"{governor} exhausted retries ({self.max_attempts})"
                    ) from exc
                self._backoff_delay(state.attempts)
        raise RetryExhaustedError(f"{governor} exhausted retries ({self.max_attempts})")

    def _backoff_delay(self, attempt_number: int) -> None:
        interval = self.strategy.duration_for(attempt_number)
        time.sleep(min(interval, 2.0))
