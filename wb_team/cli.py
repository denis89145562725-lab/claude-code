"""CLI entry point: `wb-team "<task>"`."""

import argparse
import asyncio
import os
import sys

from .orchestrator import run_task


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="wb-team",
        description="Route a Wildberries seller task across five department agents.",
    )
    parser.add_argument("task", help="Business task or question for the team.")
    parser.add_argument(
        "--cwd",
        default=os.getcwd(),
        help="Directory for local report files (default: current directory).",
    )
    parser.add_argument(
        "--model",
        default="claude-opus-5",
        help="Model for the orchestrator and department agents (default: claude-opus-5).",
    )
    parser.add_argument(
        "--permission-mode",
        default="default",
        choices=["default", "acceptEdits", "plan", "dontAsk", "bypassPermissions", "auto"],
        help=(
            "SDK permission mode (default: default — prompts for approval before "
            "any Wildberries API call that could change real data)."
        ),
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
        permission_mode=args.permission_mode,
        max_turns=args.max_turns,
    ):
        print(line)


def main() -> None:
    args = _parse_args(sys.argv[1:])
    asyncio.run(_main_async(args))


if __name__ == "__main__":
    main()
