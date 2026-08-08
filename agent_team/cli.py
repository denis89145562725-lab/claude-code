"""CLI entry point: `agent-team "<task>"`."""

import argparse
import asyncio
import os
import sys

from .orchestrator import run_task


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="agent-team",
        description="Run a coding task through a planner/coder/reviewer/tester agent team.",
    )
    parser.add_argument("task", help="Task description for the team to carry out.")
    parser.add_argument(
        "--cwd",
        default=os.getcwd(),
        help="Target repository the team works in (default: current directory).",
    )
    parser.add_argument(
        "--model",
        default="claude-opus-5",
        help="Model for the orchestrator (default: claude-opus-5).",
    )
    parser.add_argument(
        "--worker-model",
        default=None,
        help=(
            "Optional model override for every subagent (planner/coder/reviewer/"
            "tester). Omit to let each inherit --model."
        ),
    )
    parser.add_argument(
        "--permission-mode",
        default="acceptEdits",
        choices=["default", "acceptEdits", "plan", "dontAsk", "bypassPermissions", "auto"],
        help="SDK permission mode (default: acceptEdits).",
    )
    parser.add_argument(
        "--max-turns",
        type=int,
        default=None,
        help="Cap on agentic tool-use round trips.",
    )
    return parser.parse_args(argv)


async def _main_async(args: argparse.Namespace) -> None:
    async for line in run_task(
        args.task,
        cwd=args.cwd,
        model=args.model,
        worker_model=args.worker_model,
        permission_mode=args.permission_mode,
        max_turns=args.max_turns,
    ):
        print(line)


def main() -> None:
    args = _parse_args(sys.argv[1:])
    asyncio.run(_main_async(args))


if __name__ == "__main__":
    main()
