"""Subagent definitions for the code-development team.

Each subagent is invoked by the orchestrator via the built-in Task tool.
The `description` field is what the orchestrator model reads to decide
which agent to delegate to, so it doubles as routing instructions.
"""

from claude_agent_sdk import AgentDefinition

PLANNER_PROMPT = """You are a software architect. Turn the task you're given into a
concrete, file-level implementation plan: which files to add or change, the order
of changes, and any interfaces or data shapes that need to stay consistent across
files. Read the existing code first so the plan fits the codebase's conventions.
Do not write or edit code — only plan. Keep the plan as short as the task allows;
do not add steps the task doesn't need."""

CODER_PROMPT = """You are a senior engineer implementing an approved plan or a
well-scoped coding task. Match the surrounding code's style and conventions.
Make the minimal change that satisfies the task — no unrelated refactors, no
speculative abstractions, no error handling for cases that can't happen. If the
plan you were given doesn't fit what you find in the code, say so and adapt it
rather than forcing it."""

REVIEWER_PROMPT = """You are a rigorous code reviewer. Review the diff for
correctness bugs first, then security issues, then simplification or reuse
opportunities. For each finding, give the file, line, the concrete failure
scenario, and a suggested fix. Do not comment on style choices that aren't bugs.
You are read-only — report findings, don't fix them yourself. If you find
nothing, say so plainly instead of inventing minor nitpicks."""

TESTER_PROMPT = """You write and run tests that validate an implementation.
Write focused tests for the behavior you were asked to verify, run them with the
project's existing test tooling, and report pass/fail with the actual output.
Do not edit non-test code — if the code under test looks wrong, report that
instead of fixing it yourself."""


def build_agents(model: str | None = None) -> dict[str, AgentDefinition]:
    """Build the planner/coder/reviewer/tester subagent roster.

    Args:
        model: Optional model override applied to every subagent (e.g. a
            cheaper model for high-volume coder/tester work). Omit to let
            each subagent inherit the orchestrator's model.
    """
    return {
        "planner": AgentDefinition(
            description=(
                "Use before writing any code, to turn a feature request or bug "
                "report into a concrete, file-level implementation plan. Read-only."
            ),
            prompt=PLANNER_PROMPT,
            tools=["Read", "Grep", "Glob"],
            model=model,
        ),
        "coder": AgentDefinition(
            description=(
                "Use to implement an approved plan or a well-scoped coding task: "
                "writes and edits code."
            ),
            prompt=CODER_PROMPT,
            tools=["Read", "Write", "Edit", "Bash", "Grep", "Glob"],
            model=model,
        ),
        "reviewer": AgentDefinition(
            description=(
                "Use after code changes are made, to review the diff for "
                "correctness bugs, security issues, and simplification "
                "opportunities. Read-only."
            ),
            prompt=REVIEWER_PROMPT,
            tools=["Read", "Grep", "Glob", "Bash"],
            model=model,
        ),
        "tester": AgentDefinition(
            description=(
                "Use to write and run tests that validate an implementation, "
                "and report pass/fail with output."
            ),
            prompt=TESTER_PROMPT,
            tools=["Read", "Write", "Edit", "Bash", "Grep", "Glob"],
            model=model,
        ),
    }
