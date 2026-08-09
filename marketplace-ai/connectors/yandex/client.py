"""Yandex Market (Yandex Business) Partner API client.

Reads credentials at construction time and never logs or returns them.
Endpoints marked `# verify` are implemented from documentation the author
was not able to confirm against a live account or network access — check
them against https://yandex.ru/dev/market/partner-api/ before trusting the
numbers. Yandex Market's Partner API has gone through several revisions;
this targets the businessId/campaignId-based version current as of the
author's training data.
"""

import logging
from datetime import date
from typing import Any

import httpx

logger = logging.getLogger(__name__)

BASE_URL = "https://api.partner.market.yandex.ru"


class YandexClient:
    def __init__(self, oauth_token: str, business_id: str, campaign_id: str, timeout: float = 30.0):
        if not oauth_token or not business_id or not campaign_id:
            raise ValueError("Yandex oauth_token/business_id/campaign_id are required")
        self._oauth_token = oauth_token
        self._business_id = business_id
        self._campaign_id = campaign_id
        self._timeout = timeout

    def _headers(self) -> dict[str, str]:
        # verify: some API versions expect "OAuth <token>" instead of "Bearer".
        return {
            "Authorization": f"Bearer {self._oauth_token}",
            "Content-Type": "application/json",
        }

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        url = BASE_URL.rstrip("/") + "/" + path.lstrip("/")
        try:
            response = httpx.request(
                method, url, headers=self._headers(), timeout=self._timeout, **kwargs
            )
            response.raise_for_status()
            return response.json()
        except httpx.HTTPStatusError as exc:
            logger.error(
                "Yandex Market API error %s on %s: %s",
                exc.response.status_code,
                path,
                exc.response.text[:500],
            )
            raise
        except httpx.HTTPError as exc:
            logger.error("Yandex Market API request failed on %s: %s", path, exc)
            raise

    def get_product_cards(self, limit: int = 200) -> list[dict[str, Any]]:
        """Offer catalog for the business.
        # verify: offer-mapping-entries endpoint shape/pagination."""
        offers: list[dict[str, Any]] = []
        page_token = None
        while True:
            params: dict[str, Any] = {"limit": min(limit, 200)}
            if page_token:
                params["page_token"] = page_token
            page = self._request(
                "GET", f"/businesses/{self._business_id}/offer-mappings", params=params
            )
            batch = page.get("result", {}).get("offerMappings", [])
            if not batch:
                break
            offers.extend(batch)
            page_token = page.get("result", {}).get("paging", {}).get("nextPageToken")
            if not page_token or len(offers) >= limit:
                break
        return offers[:limit]

    def get_stocks(self) -> list[dict[str, Any]]:
        """Stock levels by warehouse.
        # verify: this endpoint's shape has changed more than once."""
        result = self._request(
            "POST", f"/campaigns/{self._campaign_id}/offers/stocks", json={}
        )
        return result.get("result", {}).get("warehouses", [])

    def get_sales_report(self, date_from: date, date_to: date) -> list[dict[str, Any]]:
        """Order/sales stats for a date range."""
        result = self._request(
            "POST",
            f"/campaigns/{self._campaign_id}/stats/orders",
            json={"dateFrom": date_from.isoformat(), "dateTo": date_to.isoformat()},
        )
        return result.get("result", {}).get("orders", [])

    def get_fbs_orders(
        self, date_from: date, date_to: date, limit: int = 200
    ) -> list[dict[str, Any]]:
        """FBS/DBS orders in a date range."""
        orders: list[dict[str, Any]] = []
        page = 1
        while True:
            result = self._request(
                "GET",
                f"/campaigns/{self._campaign_id}/orders",
                params={
                    "fromDate": date_from.strftime("%d-%m-%Y"),
                    "toDate": date_to.strftime("%d-%m-%Y"),
                    "page": page,
                    "pageSize": min(limit, 50),
                },
            )
            batch = result.get("orders", [])
            if not batch:
                break
            orders.extend(batch)
            pager = result.get("pager", {})
            if page >= pager.get("pagesCount", page) or len(orders) >= limit:
                break
            page += 1
        return orders[:limit]
