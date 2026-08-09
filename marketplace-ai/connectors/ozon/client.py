"""Ozon Seller API client.

Reads credentials at construction time and never logs or returns them.
Endpoints marked `# verify` are implemented from documentation the author
was not able to confirm against a live account or network access — check
them against https://docs.ozon.ru/api/seller/ before trusting the numbers.
"""

import logging
from datetime import date
from typing import Any

import httpx

logger = logging.getLogger(__name__)

BASE_URL = "https://api-seller.ozon.ru"


class OzonClient:
    def __init__(self, client_id: str, api_key: str, timeout: float = 30.0):
        if not client_id or not api_key:
            raise ValueError("Ozon client_id/api_key are required")
        self._client_id = client_id
        self._api_key = api_key
        self._timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {
            "Client-Id": self._client_id,
            "Api-Key": self._api_key,
            "Content-Type": "application/json",
        }

    def _post(self, path: str, json_body: dict[str, Any]) -> dict[str, Any]:
        url = BASE_URL.rstrip("/") + "/" + path.lstrip("/")
        try:
            response = httpx.post(
                url, json=json_body, headers=self._headers(), timeout=self._timeout
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            logger.error(
                "Ozon API error %s on %s: %s",
                exc.response.status_code,
                path,
                exc.response.text[:500],
            )
            raise
        except httpx.HTTPError as exc:
            logger.error("Ozon API request failed on %s: %s", path, exc)
            raise

    def get_product_cards(self, limit: int = 1000) -> list[dict[str, Any]]:
        """Product catalog with card info, via /v3/product/list + /v2/product/info/list."""
        products: list[dict[str, Any]] = []
        last_id = ""
        while True:
            page = self._post(
                "/v3/product/list",
                {"filter": {}, "last_id": last_id, "limit": min(limit, 1000)},
            )
            items = page.get("result", {}).get("items", [])
            if not items:
                break
            product_ids = [item["product_id"] for item in items]
            info = self._post("/v2/product/info/list", {"product_id": product_ids})
            products.extend(info.get("result", {}).get("items", []))
            last_id = page.get("result", {}).get("last_id", "")
            if not last_id or len(products) >= limit:
                break
        return products[:limit]

    def get_stocks(self, limit: int = 1000) -> list[dict[str, Any]]:
        """Stock levels per SKU/warehouse.  # verify: endpoint version (v3 vs v4)."""
        stocks: list[dict[str, Any]] = []
        cursor = ""
        while True:
            page = self._post(
                "/v4/product/info/stocks",
                {"filter": {}, "cursor": cursor, "limit": min(limit, 1000)},
            )
            items = page.get("items", [])
            if not items:
                break
            stocks.extend(items)
            cursor = page.get("cursor", "")
            if not cursor or len(stocks) >= limit:
                break
        return stocks[:limit]

    def get_fbs_orders(
        self, date_from: date, date_to: date, limit: int = 1000
    ) -> list[dict[str, Any]]:
        """FBS postings (orders) in a date range, via /v3/posting/fbs/list."""
        orders: list[dict[str, Any]] = []
        offset = 0
        while True:
            page = self._post(
                "/v3/posting/fbs/list",
                {
                    "dir": "ASC",
                    "filter": {
                        "since": f"{date_from.isoformat()}T00:00:00Z",
                        "to": f"{date_to.isoformat()}T23:59:59Z",
                    },
                    "limit": min(limit - offset, 1000) if limit else 1000,
                    "offset": offset,
                    "with": {"analytics_data": False, "financial_data": False},
                },
            )
            postings = page.get("result", {}).get("postings", [])
            if not postings:
                break
            orders.extend(postings)
            offset += len(postings)
            if not page.get("result", {}).get("has_next") or (limit and len(orders) >= limit):
                break
        return orders[:limit] if limit else orders

    def get_sales_report(self, date_from: date, date_to: date) -> list[dict[str, Any]]:
        """Daily revenue/ordered-units via the Analytics API.
        # verify: metric names — Ozon has renamed these before."""
        body = {
            "date_from": date_from.isoformat(),
            "date_to": date_to.isoformat(),
            "metrics": ["revenue", "ordered_units"],
            "dimension": ["day", "sku"],
            "limit": 1000,
            "offset": 0,
        }
        result = self._post("/v1/analytics/data", body)
        return result.get("result", {}).get("data", [])
