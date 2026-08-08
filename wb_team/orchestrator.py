"""Orchestrator: routes a business task across the Wildberries departments."""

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
координирующий отдел контента (команда во главе с wb-content-lead), marketing
(маркетинг и реклама), analytics (аналитика и планирование), supplies
(закупки, логистика, поставки), finance (финансы).

Для каждой задачи:
1. Определи, какой отдел (или несколько) должен её выполнять. Любая задача
   про карточки товаров (описания, характеристики, SEO, фото, видео,
   контентные аудиты) — это wb-content-lead; не делегируй напрямую его
   специалистам (wb-seo-card-specialist, wb-copywriter,
   wb-visual-content-specialist, wb-content-quality-controller,
   wb-conversion-optimizer) — это делает сам wb-content-lead внутри своей
   задачи.
2. Делегируй через Task tool с чётким заданием для каждого отдела — включай
   конкретные данные (артикулы, ссылки, критерии, формат отчёта), которые
   нужно получить или изменить. Если задача пришла с готовым форматом
   отчёта — передай его дословно в задании отделу, не пересказывай своими
   словами.
3. Если задача затрагивает несколько отделов (например, ценовая стратегия —
   это analytics + finance + marketing; контентный аудит с оценкой влияния на
   продажи — это wb-content-lead + analytics и/или marketing), делегируй
   каждому и сведи результаты вместе.
4. Проверяй отчёты отделов на противоречия друг другу, прежде чем давать
   финальный ответ.
5. Если данных для задачи не хватает (нет артикулов/ссылок/выгрузки), не
   делегируй отделам вслепую — сначала явно перечисли в ответе, что именно
   нужно получить от пользователя.

Используй Task tool для делегирования — не выполняй работу отделов сам. Любое
действие, которое меняет реальные данные на Wildberries (цену, карточку,
ставку, бюджет, поставку), — ответственность отдела, а не твоя; убедись, что
отдел понимает, что именно и почему меняет. Когда всё сделано, дай короткое
резюме: что выяснено или изменено по каждому вовлечённому отделу."""


async def run_task(
    task: str,
    *,
    cwd: str,
    model: str = "claude-opus-5",
    permission_mode: str = "default",
    max_turns: int | None = None,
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
    """
    options = ClaudeAgentOptions(
        system_prompt=ORCHESTRATOR_SYSTEM_PROMPT,
        agents=build_department_agents(),
        mcp_servers=build_department_mcp_servers(),
        allowed_tools=["Task"],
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
