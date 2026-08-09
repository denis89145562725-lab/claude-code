"""Central place to load marketplace credentials from the environment.

Every connector reads its token(s) through this module — nothing above the
connector layer (tools, scenarios, a future LLM agent) ever sees a raw
token. Never log or print a `Settings` field directly; use `mask_token()`
if you need to confirm a credential is configured without revealing it.
"""

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    ozon_client_id: str = os.environ.get("OZON_CLIENT_ID", "")
    ozon_api_key: str = os.environ.get("OZON_API_KEY", "")
    wb_api_token: str = os.environ.get("WB_API_TOKEN", "")
    wb_ads_token: str = os.environ.get("WB_ADS_TOKEN", "")
    yandex_oauth_token: str = os.environ.get("YANDEX_OAUTH_TOKEN", "")
    yandex_business_id: str = os.environ.get("YANDEX_BUSINESS_ID", "")
    yandex_campaign_id: str = os.environ.get("YANDEX_CAMPAIGN_ID", "")


settings = Settings()


def mask_token(token: str) -> str:
    """Mask all but the last 4 characters — safe to log to confirm a
    credential is present without revealing it."""
    if not token:
        return "<empty>"
    if len(token) <= 4:
        return "*" * len(token)
    return "*" * (len(token) - 4) + token[-4:]
