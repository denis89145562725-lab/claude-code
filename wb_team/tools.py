"""Generic Wildberries Seller API request tools, one per department.

Each department gets its own MCP tool scoped to its own base host and its
own API token. The token is read from the environment *inside* the tool
function and never enters the model's context — the model only ever sees
the department name, the path it asked to call, and the response body.

Wildberries's Seller API surface changes over time; verify these default
base URLs against the current docs (https://dev.wildberries.ru) and
override any of them with the matching *_BASE_URL environment variable
below if they've moved.
"""

import json
import os
from typing import Any

import httpx

from claude_agent_sdk import create_sdk_mcp_server, tool

# Each department's default API host and the env vars that configure it.
# Wildberries can issue either one API key scoped to every category, or
# separate keys per category — WB_API_TOKEN covers the first case; a
# department-specific *_API_TOKEN overrides it for the second.
DEPARTMENTS: dict[str, dict[str, str]] = {
    "content": {
        "default_base_url": "https://content-api.wildberries.ru",
        "base_url_env": "WB_CONTENT_API_BASE_URL",
        "token_env": "WB_CONTENT_API_TOKEN",
    },
    "marketing": {
        "default_base_url": "https://advert-api.wildberries.ru",
        "base_url_env": "WB_MARKETING_API_BASE_URL",
        "token_env": "WB_MARKETING_API_TOKEN",
    },
    "analytics": {
        "default_base_url": "https://statistics-api.wildberries.ru",
        "base_url_env": "WB_ANALYTICS_API_BASE_URL",
        "token_env": "WB_ANALYTICS_API_TOKEN",
    },
    "supplies": {
        "default_base_url": "https://supplies-api.wildberries.ru",
        "base_url_env": "WB_SUPPLIES_API_BASE_URL",
        "token_env": "WB_SUPPLIES_API_TOKEN",
    },
    "finance": {
        "default_base_url": "https://finance-api.wildberries.ru",
        "base_url_env": "WB_FINANCE_API_BASE_URL",
        "token_env": "WB_FINANCE_API_TOKEN",
    },
}

FALLBACK_TOKEN_ENV = "WB_API_TOKEN"


def _token_for(dept: str) -> str:
    cfg = DEPARTMENTS[dept]
    token = os.environ.get(cfg["token_env"]) or os.environ.get(FALLBACK_TOKEN_ENV)
    if not token:
        raise RuntimeError(
            f"No Wildberries API token configured for the '{dept}' department. "
            f"Set {cfg['token_env']} (department-specific key) or "
            f"{FALLBACK_TOKEN_ENV} (shared key)."
        )
    return token


def _base_url_for(dept: str) -> str:
    cfg = DEPARTMENTS[dept]
    return os.environ.get(cfg["base_url_env"], cfg["default_base_url"])


def _parse_json_arg(value: Any) -> Any:
    if value in (None, "", "null"):
        return None
    if isinstance(value, (dict, list)):
        return value
    return json.loads(value)


def _make_request_tool(dept: str):
    tool_name = f"{dept}_wb_request"
    description = (
        f"Call the Wildberries Seller API for the {dept} department. Give an "
        "absolute API path (e.g. '/content/v2/get/cards/list'), an HTTP method, "
        "and optional 'query' / 'body' as JSON-encoded strings (pass '{}' if "
        "not needed). GET/HEAD are read-only and safe; POST/PUT/PATCH/DELETE "
        "change real production data (prices, ad budgets, stock, card content) "
        "— use them only when the task explicitly calls for a change, and say "
        "plainly in your report exactly what was changed."
    )

    @tool(
        tool_name,
        description,
        {"path": str, "method": str, "query": str, "body": str},
    )
    async def request(args: dict[str, Any]) -> dict[str, Any]:
        try:
            method = (args.get("method") or "GET").upper()
            path = args["path"]
            query = _parse_json_arg(args.get("query"))
            body = _parse_json_arg(args.get("body"))

            # Plain string concatenation (not urljoin) is deliberate: it keeps
            # the request pinned to this department's host even if the model
            # passes something that looks like an absolute URL as `path`.
            url = _base_url_for(dept).rstrip("/") + "/" + path.lstrip("/")
            headers = {"Authorization": _token_for(dept)}

            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.request(
                    method, url, params=query, json=body, headers=headers
                )

            try:
                payload = response.json()
            except ValueError:
                payload = response.text

            result_text = json.dumps(
                {"status_code": response.status_code, "body": payload},
                ensure_ascii=False,
            )[:8000]
            return {
                "content": [{"type": "text", "text": result_text}],
                "is_error": response.status_code >= 400,
            }
        except Exception as exc:  # noqa: BLE001 - report to the agent, don't crash the session
            return {
                "content": [{"type": "text", "text": f"Request failed: {exc}"}],
                "is_error": True,
            }

    return request


def build_department_mcp_servers() -> dict[str, Any]:
    """One MCP server per department, each exposing a single `<dept>_wb_request` tool."""
    return {
        f"wb_{dept}": create_sdk_mcp_server(
            name=f"wb_{dept}",
            version="1.0.0",
            tools=[_make_request_tool(dept)],
        )
        for dept in DEPARTMENTS
    }
