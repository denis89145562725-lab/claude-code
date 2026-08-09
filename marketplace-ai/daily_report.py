"""Scenario: pull yesterday's sales, stocks, and FBS orders across Ozon,
Wildberries, and Yandex Market, and write a markdown summary to
reports/daily/<date>.md.

Usage:
    python daily_report.py [--date 2026-08-07]
"""

import argparse
import logging
from datetime import date, timedelta
from pathlib import Path

from config.logging_setup import configure_logging
from tools.get_fbs_orders import get_fbs_orders
from tools.get_sales_report import get_sales_report
from tools.get_stocks_report import get_stocks_report

logger = logging.getLogger(__name__)

REPORTS_DIR = Path(__file__).resolve().parent / "reports" / "daily"


def _count_by_marketplace(rows: list[dict]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        marketplace = row.get("marketplace", "unknown")
        counts[marketplace] = counts.get(marketplace, 0) + 1
    return counts


def _section(title: str, rows: list[dict]) -> list[str]:
    lines = [f"## {title}", "", f"Всего строк: {len(rows)}", ""]
    counts = _count_by_marketplace(rows)
    if not counts:
        lines.append("- нет данных ни по одному маркетплейсу (см. логи выше на ошибки)")
    for marketplace in ("ozon", "wb", "yandex"):
        lines.append(f"- {marketplace}: {counts.get(marketplace, 0)}")
    lines.append("")
    return lines


def build_daily_report(target_date: date) -> Path:
    sales = get_sales_report(target_date, target_date)
    stocks = get_stocks_report()
    orders = get_fbs_orders(target_date, target_date)

    lines = [f"# Дневной отчёт — {target_date.isoformat()}", ""]
    lines += _section("Продажи", sales)
    lines += _section("Остатки", stocks)
    lines += _section("FBS-заказы", orders)
    lines += [
        "---",
        "",
        "Сырые данные по каждому маркетплейсу: `data/raw/`. Обработанные "
        "таблицы: `data/processed/`.",
        "",
        "Часть эндпоинтов в коннекторах требует проверки по актуальной "
        "документации маркетплейсов — см. комментарии `# verify` в "
        "`connectors/*/client.py` и README.md проекта, прежде чем полагаться "
        "на точные цифры.",
    ]

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / f"{target_date.isoformat()}.md"
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description="Build the daily cross-marketplace report.")
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        default=date.today() - timedelta(days=1),
        help="Report date (default: yesterday).",
    )
    args = parser.parse_args()

    path = build_daily_report(args.date)
    logger.info("Daily report written to %s", path)


if __name__ == "__main__":
    main()
