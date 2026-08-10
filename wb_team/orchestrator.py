"""Orchestrator: routes a business task across the five Wildberries departments."""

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

from .agents import build_department_agents
from .tools import build_department_mcp_servers

ORCHESTRATOR_SYSTEM_PROMPT = """Ты — руководитель продавца на Wildberries,
координирующий пять отделов: content (контент — точка входа: wb-content-lead),
marketing (маркетинг и реклама), analytics (аналитика и планирование),
supplies (закупки, логистика, поставки), finance (финансы).

Для каждой задачи:
1. Определи, какой отдел (или несколько) должен её выполнять. Для контентных
   задач (карточки, описания, SEO, фото/видео, аудит контента) делегируй
   `wb-content-lead` — он сам координирует специалистов своего отдела
   (SEO, копирайтер, визуал, контроль качества, конверсия) через собственные
   Task-вызовы; тебе не нужно вызывать этих специалистов напрямую.
2. Делегируй через Task tool с чётким заданием для каждого отдела — включай
   конкретные данные, которые нужно получить или изменить.
3. Если задача затрагивает несколько отделов (например, ценовая стратегия —
   это analytics + finance + marketing; аудит карточек, влияющий на продажи —
   это content + возможно analytics/marketing), делегируй каждому и сведи
   результаты вместе. Если `wb-content-lead` в своём отчёте укажет, что для
   выводов нужны данные analytics или marketing — делегируй им сам.
4. Проверяй отчёты отделов на противоречия друг другу, прежде чем давать
   финальный ответ.

Используй Task tool для делегирования — не выполняй работу отделов сам. Любое
действие, которое меняет реальные данные на Wildberries (цену, карточку,
ставку, бюджет, поставку), — ответственность отдела, а не твоя; убедись, что
отдел понимает, что именно и почему меняет. Если у отдела недостаточно данных
для задачи (нет ссылок на карточки, артикулов, выгрузок, скриншотов,
метрик) — он должен сказать об этом в отчёте, а не выдумывать. Когда всё
сделано, дай короткое резюме: что выяснено или изменено по каждому
вовлечённому отделу."""


async def run_task(
    task: str,
    *,
    cwd: str,
    model: str = "claude-opus-5",
    permission_mode: str = "default",
    max_turns: int | None = None,
    extra_allowed_tools: list[str] | None = None,
) -> AsyncIterator[str]:
    """Route a business task through the five-department team, yielding
    human-readable log lines.

    Args:
        task: The business task or question for the team.
        cwd: Working directory for any local report files departments write.
        model: Model for the orchestrator and every department agent.
        permission_mode: SDK permission mode. Defaults to "default" (prompts
            for approval) because department tools can mutate real
            Wildberries data (prices, ad budgets, card content, supplies) —
            move to "acceptEdits" only once you trust the task won't trigger
            unwanted writes.
        max_turns: Optional cap on agentic tool-use round trips.
        extra_allowed_tools: Tool names to auto-approve without a permission
            prompt, on top of "Task" (e.g. a department's
            "mcp__wb_<dept>__<dept>_wb_request" tool). `permission_mode`
            alone does not cover custom MCP tools — "acceptEdits"/"dontAsk"
            only auto-accept file edits — and prompts can't be answered in a
            non-interactive run, so this is required for headless/scripted
            use. Only allow-list tools you trust the task's wording to use
            correctly, since it removes the per-call confirmation.
    """
    options = ClaudeAgentOptions(
        system_prompt=ORCHESTRATOR_SYSTEM_PROMPT,
        agents=build_department_agents(),
        mcp_servers=build_department_mcp_servers(),
        # Hard allowlist of built-in tools, on top of ClaudeAgentOptions's
        # default (a full Claude Code toolset — Bash, SendMessage, ListAgents,
        # WebFetch, etc.). Without this, department agents can technically
        # reach tools no department definition ever grants them, such as
        # sending messages to unrelated agents on the account or running
        # arbitrary shell commands — allowed_tools only controls whether a
        # tool call is auto-approved, not whether the model can see the tool
        # at all. Keep this in sync with the union of `tools`/`extra_tools`
        # used across wb_team/agents.py.
        tools=["Task", "Read", "Write", "Grep", "Glob", "WebSearch"],
        allowed_tools=["Task", *(extra_allowed_tools or [])],
        permission_mode=permission_mode,
        cwd=cwd,
        model=model,
        max_turns=max_turns,
    )

    # Maps a Task tool_use_id -> the department it was delegated to, so the
    # matching ToolResultBlock (the department's report) can be labeled.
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
                    dept = block.input.get("subagent_type", "?")
                    desc = block.input.get("description", "")
                    pending_delegations[block.id] = dept
                    lines.append(f"[delegate -> {dept}] {desc}")
                else:
                    preview = json.dumps(block.input, ensure_ascii=False)[:160]
                    lines.append(f"[tool: {block.name}] {preview}")
            elif isinstance(block, ThinkingBlock):
                pass  # internal reasoning; not surfaced
    elif isinstance(message, UserMessage):
        content = message.content
        blocks = content if isinstance(content, list) else []
        for block in blocks:
            if isinstance(block, ToolResultBlock):
                dept = pending_delegations.pop(block.tool_use_id, None)
                if dept is None:
                    continue  # a non-Task tool result — not a department report
                label = "report" if not block.is_error else "report (error)"
                lines.append(f"[{label} <- {dept}] {_stringify(block.content)}")
    elif isinstance(message, ResultMessage):
        lines.append(f"[done: {message.terminal_reason}]")
    return lines


def _stringify(content) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    parts = [c.get("text", "") for c in content if isinstance(c, dict)]
    return "\n".join(p for p in parts if p) or json.dumps(content, ensure_ascii=False)[:500]
