"""Fetch product cards from Ozon, Wildberries, and Yandex Market, saving
raw JSON per marketplace and one combined processed CSV.

Usage:
    python -m tools.get_product_cards
"""

import logging

from config.logging_setup import configure_logging
from config.settings import settings
from connectors.ozon.client import OzonClient
from connectors.wb.client import WBClient
from connectors.yandex.client import YandexClient
from tools.storage import run_for_all_marketplaces, save_processed_csv

logger = logging.getLogger(__name__)

TOOL_NAME = "product_cards"


def get_product_cards() -> list[dict]:
    rows = run_for_all_marketplaces(
        TOOL_NAME,
        {
            "ozon": lambda: OzonClient(
                settings.ozon_client_id, settings.ozon_api_key
            ).get_product_cards(),
            "wb": lambda: WBClient(settings.wb_api_token, settings.wb_ads_token).get_product_cards(),
            "yandex": lambda: YandexClient(
                settings.yandex_oauth_token, settings.yandex_business_id, settings.yandex_campaign_id
            ).get_product_cards(),
        },
    )
    save_processed_csv(TOOL_NAME, rows)
    return rows


def main() -> None:
    configure_logging()
    rows = get_product_cards()
    logger.info("Saved %d product cards across marketplaces", len(rows))


if __name__ == "__main__":
    main()
