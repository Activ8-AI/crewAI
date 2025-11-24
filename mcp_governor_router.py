"""Router that maps invocation phrases to governor executions."""

from __future__ import annotations

from argparse import ArgumentParser

from resilient_governor_runner import ResilientGovernorRunner


class MCPGovernorRouter:
    """Lightweight phrase-based router for MCP governance commands."""

    def __init__(self) -> None:
        self.runner = ResilientGovernorRunner()

    def route(self, phrase: str) -> dict[str, str]:
        phrase_lower = phrase.lower()
        targets: list[str] = []
        if "activ8" in phrase_lower:
            targets.append("activ8")
        if "lma" in phrase_lower or "lmaos" in phrase_lower:
            targets.append("lma")
        if "personal" in phrase_lower:
            targets.append("personal")

        if not targets:
            targets = ["activ8", "lma", "personal"]

        return self.runner.run(targets)


def parse_args() -> str:
    parser = ArgumentParser(description="Route MCP commands to Meta Mega Codex governors.")
    parser.add_argument(
        "--phrase",
        type=str,
        required=True,
        help="Invocation phrase such as 'Charter On — Execute Meta Mega Codex.'",
    )
    args = parser.parse_args()
    return args.phrase


def main() -> None:
    phrase = parse_args()
    router = MCPGovernorRouter()
    status_map = router.route(phrase)
    print(f"Router executed phrase '{phrase}' -> {status_map}")


if __name__ == "__main__":
    main()
