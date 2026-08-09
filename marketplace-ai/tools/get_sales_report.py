"""Fetch sales reports from Ozon, Wildberries, and Yandex Market for a date
range, saving raw JSON per marketplace and one combined processed CSV.

Usage:
    python -m tools.get_sales_report --date-from 2026-08-07 --date-to 2026-08-07
"""

import argparse
import logging
from datetime import date, timedelta

from config.logging_setup import configure_logging
from config.settings import settings
from connectors.ozon.client import OzonClient
from connectors.wb.client import WBClient
from connectors.yandex.client import YandexClient
from tools.storage import run_for_all_marketplaces, save_processed_csv

logger = logging.getLogger(__name__)

TOOL_NAME = "sales_report"


def get_sales_report(date_from: date, date_to: date) -> list[dict]:
    rows = run_for_all_marketplaces(
        TOOL_NAME,
        {
            "ozon": lambda: OzonClient(
                settings.ozon_client_id, settings.ozon_api_key
            ).get_sales_report(date_from, date_to),
            "wb": lambda: WBClient(settings.wb_api_token, settings.wb_ads_token).get_sales_report(
                date_from, date_to
            ),
            "yandex": lambda: YandexClient(
                settings.yandex_oauth_token, settings.yandex_business_id, settings.yandex_campaign_id
            ).get_sales_report(date_from, date_to),
        },
    )
    save_processed_csv(TOOL_NAME, rows)
    return rows


def main() -> None:
    configure_logging()
    yesterday = date.today() - timedelta(days=1)
    parser = argparse.ArgumentParser(description="Fetch sales report across marketplaces.")
    parser.add_argument("--date-from", type=date.fromisoformat, default=yesterday)
    parser.add_argument("--date-to", type=date.fromisoformat, default=yesterday)
    args = parser.parse_args()

    rows = get_sales_report(args.date_from, args.date_to)
    logger.info("Saved %d sales rows across marketplaces", len(rows))


if __name__ == "__main__":
    main()
