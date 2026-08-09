"""Wildberries Seller API client.

Reads credentials at construction time and never logs or returns them.
Wildberries splits its API across several hosts by category — this client
covers Statistics (sales/stocks), Content (cards), and Marketplace (FBS
orders). Endpoints marked `# verify` are implemented from documentation the
author was not able to confirm against a live account or network access —
check them against https://dev.wildberries.ru before trusting the numbers,
especially the Marketplace API, which changes more often than Statistics.
"""

import logging
from datetime import date, datetime, time
from typing import Any

import httpx

logger = logging.getLogger(__name__)

STATISTICS_BASE_URL = "https://statistics-api.wildberries.ru"
CONTENT_BASE_URL = "https://content-api.wildberries.ru"
MARKETPLACE_BASE_URL = "https://marketplace-api.wildberries.ru"


class WBClient:
    def __init__(self, api_token: str, ads_token: str | None = None, timeout: float = 30.0):
        if not api_token:
            raise ValueError("WB api_token is required")
        self._api_token = api_token
        self._ads_token = ads_token
        self._timeout = timeout

    def _headers(self) -> dict[str, str]:
        # WB's Authorization header takes the raw token, no "Bearer" prefix.
        return {"Authorization": self._api_token}

    def _get(self, base_url: str, path: str, params: dict[str, Any] | None = None) -> Any:
        url = base_url.rstrip("/") + "/" + path.lstrip("/")
        try:
            response = httpx.get(
                url, params=params, headers=self._headers(), timeout=self._timeout
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            logger.error(
                "WB API error %s on %s: %s", exc.response.status_code, path, exc.response.text[:500]
            )
            raise
        except httpx.HTTPError as exc:
            logger.error("WB API request failed on %s: %s", path, exc)
            raise

    def _post(self, base_url: str, path: str, json_body: dict[str, Any]) -> Any:
        url = base_url.rstrip("/") + "/" + path.lstrip("/")
        try:
            response = httpx.post(
                url, json=json_body, headers=self._headers(), timeout=self._timeout
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            logger.error(
                "WB API error %s on %s: %s", exc.response.status_code, path, exc.response.text[:500]
            )
            raise
        except httpx.HTTPError as exc:
            logger.error("WB API request failed on %s: %s", path, exc)
            raise

    def get_stocks(self, date_from: date | None = None) -> list[dict[str, Any]]:
        """Current stock levels. `dateFrom` is a required cursor param on this
        endpoint, not a real filter — an old default date returns the full
        current snapshot."""
        params = {"dateFrom": (date_from or date(2019, 1, 1)).isoformat()}
        result = self._get(STATISTICS_BASE_URL, "/api/v1/supplier/stocks", params)
        return result if isinstance(result, list) else []

    def get_sales_report(self, date_from: date, date_to: date | None = None) -> list[dict[str, Any]]:
        """Sales/buyouts. The Statistics API only filters by dateFrom (from
        that date to now) — date_to is applied client-side."""
        params = {"dateFrom": date_from.isoformat()}
        result = self._get(STATISTICS_BASE_URL, "/api/v1/supplier/sales", params)
        rows = result if isinstance(result, list) else []
        if date_to:
            rows = [r for r in rows if str(r.get("saleDate", ""))[:10] <= date_to.isoformat()]
        return rows

    def get_fbs_orders(
        self, date_from: date, date_to: date | None = None, limit: int = 1000
    ) -> list[dict[str, Any]]:
        """FBS orders via the Marketplace API (cursor-paginated).
        # verify: exact path/params — this API changes more often than
        the statistics endpoints above."""
        orders: list[dict[str, Any]] = []
        next_cursor = 0
        since_ts = int(datetime.combine(date_from, time.min).timestamp())
        while True:
            page = self._get(
                MARKETPLACE_BASE_URL,
                "/api/v3/orders",
                {"limit": min(limit, 1000), "next": next_cursor, "dateFrom": since_ts},
            )
            batch = page.get("orders", [])
            if not batch:
                break
            orders.extend(batch)
            next_cursor = page.get("next", 0)
            if not next_cursor or len(orders) >= limit:
                break
        if date_to:
            until = date_to.isoformat()
            orders = [o for o in orders if str(o.get("createdAt", ""))[:10] <= until]
        return orders[:limit]

    def get_product_cards(self, limit: int = 1000) -> list[dict[str, Any]]:
        """Product cards via the Content API."""
        cards: list[dict[str, Any]] = []
        cursor: dict[str, Any] = {"limit": min(limit, 100)}
        while True:
            page = self._post(
                CONTENT_BASE_URL,
                "/content/v2/get/cards/list",
                {"settings": {"cursor": cursor, "filter": {"withPhoto": -1}}},
            )
            items = page.get("cards", [])
            if not items:
                break
            cards.extend(items)
            new_cursor = page.get("cursor", {})
            if not new_cursor.get("updatedAt") or len(cards) >= limit:
                break
            cursor = {
                "limit": min(limit, 100),
                "updatedAt": new_cursor["updatedAt"],
                "nmID": new_cursor.get("nmID"),
            }
        return cards[:limit]
