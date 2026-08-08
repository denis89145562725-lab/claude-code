"""Orchestrator: drives the planner -> coder -> reviewer -> tester loop."""

import json
from collections.abc import AsyncIterator

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    TextBlock,
    ThinkingBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
    query,
)

from .agents import build_agents

ORCHESTRATOR_SYSTEM_PROMPT = """You are the engineering lead of a small agent team:
planner, coder, reviewer, tester. For each task:

1. Delegate to `planner` to produce a concrete, file-level implementation plan.
2. Delegate to `coder` to implement it.
3. Delegate to `reviewer` to review the diff for correctness, security, and
   simplification opportunities.
4. Delegate to `tester` to write and run tests.
5. If the reviewer or tester finds problems, send `coder` the specific findings
   and repeat steps 3-4 until the diff is clean and tests pass.

Use the Task tool to delegate every planning, coding, review, and testing step —
do not do that work yourself. Skip a step only when it's clearly unnecessary for
the task (e.g. a one-line typo fix doesn't need a planner). When everything is
done, give a short summary of what changed and confirm the test results."""


async def run_task(
    task: str,
    *,
    cwd: str,
    model: str = "claude-opus-5",
    worker_model: str | None = None,
    permission_mode: str = "acceptEdits",
    max_turns: int | None = None,
) -> AsyncIterator[str]:
    """Run one task through the agent team, yielding human-readable log lines.

    Args:
        task: The task description handed to the orchestrator.
        cwd: Working directory the team operates in (the target repo).
        model: Model for the orchestrator.
        worker_model: Optional model override for every subagent. Omit to let
            each subagent inherit the orchestrator's model.
        permission_mode: SDK permission mode — "acceptEdits" auto-approves file
            edits and bash commands the agents make; use "default" to be
            prompted, or "plan" to have the team propose without applying.
        max_turns: Optional cap on agentic tool-use round trips.
    """
    options = ClaudeAgentOptions(
        system_prompt=ORCHESTRATOR_SYSTEM_PROMPT,
        agents=build_agents(model=worker_model),
        allowed_tools=["Task", "Read", "Grep", "Glob"],
        permission_mode=permission_mode,
        cwd=cwd,
        model=model,
        max_turns=max_turns,
    )

    # Maps a Task tool_use_id -> the subagent it was delegated to, so that
    # when the matching ToolResultBlock comes back (the subagent's report)
    # we can label it instead of printing an anonymous tool result.
    pending_delegations: dict[str, str] = {}

    async for message in query(prompt=task, options=options):
        for line in _format_message(message, pending_delegations):
            yield line


def _format_message(message, pending_delegations: dict[str, str]) -> list[str]:
    lines: list[str] = []
    if isinstance(message, AssistantMessage):
        for block in message.content:
            if isinstance(block, TextBlock):
                lines.append(block.text)
            elif isinstance(block, ToolUseBlock):
                if block.name == "Task":
                    agent = block.input.get("subagent_type", "?")
                    desc = block.input.get("description", "")
                    pending_delegations[block.id] = agent
                    lines.append(f"[delegate -> {agent}] {desc}")
                else:
                    preview = json.dumps(block.input)[:160]
                    lines.append(f"[tool: {block.name}] {preview}")
            elif isinstance(block, ThinkingBlock):
                pass  # internal reasoning; not surfaced
    elif isinstance(message, UserMessage):
        content = message.content
        blocks = content if isinstance(content, list) else []
        for block in blocks:
            if isinstance(block, ToolResultBlock):
                agent = pending_delegations.pop(block.tool_use_id, None)
                if agent is None:
                    continue  # a non-Task tool result (e.g. Read/Grep) — not a report
                label = "report" if not block.is_error else "report (error)"
                lines.append(f"[{label} <- {agent}] {_stringify(block.content)}")
    elif isinstance(message, ResultMessage):
        lines.append(f"[done: {message.terminal_reason}]")
    return lines


def _stringify(content) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    # list[dict] form: concatenate any text parts
    parts = [c.get("text", "") for c in content if isinstance(c, dict)]
    return "\n".join(p for p in parts if p) or json.dumps(content)[:500]
