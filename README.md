# agent-team

A multi-agent code-development system built on the [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk).
One orchestrator agent coordinates four specialist subagents — **planner**,
**coder**, **reviewer**, **tester** — to carry a coding task from request to
tested implementation.

## How it works

The orchestrator is a single `query()` call running with a system prompt that
tells it to delegate every planning, coding, review, and testing step via the
built-in `Task` tool, rather than doing that work itself. The four subagents
are declared programmatically as `AgentDefinition`s (`agent_team/agents.py`),
each scoped to the tools it actually needs:

| Agent | Role | Tools |
|---|---|---|
| `planner` | Turns the task into a file-level implementation plan | read-only (`Read`, `Grep`, `Glob`) |
| `coder` | Implements the plan | `Read`, `Write`, `Edit`, `Bash`, `Grep`, `Glob` |
| `reviewer` | Reviews the diff for correctness, security, simplification | read-only + `Bash` (e.g. `git diff`) |
| `tester` | Writes and runs tests, reports pass/fail | `Read`, `Write`, `Edit`, `Bash`, `Grep`, `Glob` |

The orchestrator loops plan → code → review → test, sending findings back to
`coder` until the diff is clean and tests pass, then summarizes.

```
            ┌────────────┐
            │ orchestrator│  (Task tool delegates to each agent below)
            └──────┬──────┘
      ┌─────────────┼──────────────┬─────────────┐
      ▼             ▼              ▼             ▼
  planner        coder         reviewer       tester
 (read-only)  (read/write/    (read-only    (read/write/
              bash)           + bash)        bash)
```

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

Authenticate with `ANTHROPIC_API_KEY` (copy `.env.example` to `.env`) or
`ant auth login`.

## Usage

```bash
agent-team "Add input validation to the /signup endpoint and cover it with tests" --cwd /path/to/repo
```

Or as a library:

```python
import asyncio
from agent_team import run_task

async def main():
    async for line in run_task(
        "Add input validation to the /signup endpoint and cover it with tests",
        cwd="/path/to/repo",
    ):
        print(line)

asyncio.run(main())
```

### Flags

- `--cwd` — target repository (default: current directory)
- `--model` — orchestrator model (default: `claude-opus-5`)
- `--worker-model` — override the model for all four subagents (e.g. a
  cheaper model for high-volume coder/tester work); omitted, each subagent
  inherits `--model`
- `--permission-mode` — `acceptEdits` (default, auto-approves file edits and
  bash commands), `default` (prompts for approval), `plan` (propose without
  applying), `dontAsk`, `bypassPermissions`, `auto`
- `--max-turns` — cap on agentic tool-use round trips

## Notes

- `acceptEdits` lets the team edit files and run shell commands in `--cwd`
  without per-action confirmation — point it at a repo you're fine with it
  modifying (a branch or worktree), or use `--permission-mode default` /
  `plan` for a human-in-the-loop workflow.
- Subagent `description` fields are what the orchestrator reads to decide
  who to delegate to — edit them in `agent_team/agents.py` if you want to
  change routing behavior, and edit the `*_PROMPT` constants to change how
  each specialist works.
