# agent-team

Three projects in this repo:

- **`agent_team`** (this README) — a Claude Agent SDK code-development team:
  **planner**, **coder**, **reviewer**, **tester**, carrying a coding task
  from request to tested implementation.
- **[`wb_team`](wb_team/README.md)** — a Claude Agent SDK Wildberries seller
  operations team: **content** (itself a 6-agent sub-team), **marketing**,
  **analytics**, **supplies**, **finance**, each wired to its own scoped
  Wildberries Seller API tool.
- **[`marketplace-ai`](marketplace-ai/README.md)** — no LLM orchestrator (yet;
  see `agents/orchestrator.md` for the planned role): plain Python connectors
  and data-collection tools for Ozon, Wildberries, and Yandex Market, plus a
  `daily_report.py` scenario that builds a markdown sales/stocks/orders
  summary.

`agent_team` and `wb_team` share one orchestrator + subagents architecture
(delegate via the `Task` tool, surface each subagent's result as a labeled
report). `marketplace-ai` is a separate, deterministic data pipeline that an
agent like the other two could call as tools, rather than an agent itself.

## agent_team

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

Each delegation is a `Task` tool call; when a subagent finishes, its final
message comes back to the orchestrator as that tool's result — the agent's
**report**. `run_task` surfaces both directions of this in its output:

```
[delegate -> planner] Plan the signup validation change
[report <- planner] 1. Add a validate() helper in signup.py ...
[delegate -> coder] Implement the plan above
[report <- coder] Added validate() and wired it into the /signup handler ...
[delegate -> reviewer] Review the diff
[report <- reviewer] No correctness issues found. One simplification: ...
[delegate -> tester] Write and run tests for the new validation
[report <- tester] Added test_signup_validation.py — 4/4 passed ...
[done: success]
```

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

### What the orchestrator needs

| Input | Required | Notes |
|---|---|---|
| `task` | yes | The goal, in plain language. This is all it uses to decide what to hand each agent. |
| `cwd` | yes | The repository the whole team works in. |
| Definition of done | no | If it matters (e.g. "tests must pass", "no unresolved reviewer findings"), say so in `task` — the orchestrator has no other source of truth for when to stop looping. |
| `permission_mode` | no | How much autonomy the team gets to edit files / run bash without confirmation. |
| `worker_model` / `max_turns` | no | Cost and runaway-loop controls. |

It does **not** need per-agent instructions — `agent_team/agents.py` already
tells it who each subagent is and when to use them.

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
