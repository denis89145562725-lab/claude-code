# marketplace-ai

AI-оркестратор маркетплейсов: безопасные коннекторы к Ozon, Wildberries и
Яндекс Маркету, инструменты сбора отчётов и первый сценарий — ежедневный
сводный отчёт. В отличие от `agent_team`/`wb_team` в этом же репозитории,
здесь нет LLM-оркестратора — это детерминированный пайплайн данных
(коннекторы → инструменты → markdown-отчёт), а `agents/orchestrator.md`
описывает роль будущего агента, который будет вызывать этот пайплайн.

## Структура

```
marketplace-ai/
├── agents/orchestrator.md   — роль главного агента (описание, не код)
├── connectors/               — клиенты Ozon / WB / Yandex Market API
│   ├── ozon/client.py
│   ├── wb/client.py
│   └── yandex/client.py
├── tools/                    — инструменты сбора данных
│   ├── get_sales_report.py
│   ├── get_stocks_report.py
│   ├── get_fbs_orders.py
│   ├── get_product_cards.py
│   └── storage.py            — общие raw/processed хелперы
├── data/raw/                 — сырые JSON-ответы API (по одному на маркетплейс)
├── data/processed/           — обработанные CSV-таблицы
├── reports/daily/            — ежедневные markdown-отчёты
├── config/
│   ├── settings.py           — загрузка .env, mask_token()
│   └── logging_setup.py
└── daily_report.py           — сценарий: продажи + остатки + FBS-заказы за вчера
```

## Установка

```bash
cd marketplace-ai
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # заполнить токены
```

## Запуск

```bash
python daily_report.py                 # отчёт за вчера
python daily_report.py --date 2026-08-07

# или отдельный инструмент:
python -m tools.get_sales_report --date-from 2026-08-07 --date-to 2026-08-07
python -m tools.get_stocks_report
python -m tools.get_fbs_orders --date-from 2026-08-07 --date-to 2026-08-07
python -m tools.get_product_cards
```

Запускать нужно из корня `marketplace-ai/` (не изнутри `tools/`) — импорты
вида `from config.settings import settings` рассчитаны на это.

## ⚠️ Эндпоинты API требуют проверки перед использованием

Этот код писался без доступа к реальным аккаунтам Ozon/WB/Яндекс Маркета и
без сетевого доступа к их API из среды разработки. Каждый эндпоинт, в
котором есть сомнение, помечен комментарием `# verify` прямо в
`connectors/*/client.py`. Прежде чем полагаться на реальные цифры:

1. Сверьте пути эндпоинтов с актуальной документацией:
   - Ozon Seller API: https://docs.ozon.ru/api/seller/
   - Wildberries: https://dev.wildberries.ru
   - Яндекс Маркет Partner API: https://yandex.ru/dev/market/partner-api/
2. Прогоните каждый инструмент на тестовом аккаунте и сверьте
   `data/raw/<tool>_<marketplace>.json` с реальным ответом API.
3. Особое внимание:
   - Ozon `/v1/analytics/data` — состав метрик менялся;
   - WB `/api/v3/orders` (Marketplace API, FBS-заказы) — меняется чаще, чем
     Statistics API;
   - Yandex `offer-mappings` / `offers/stocks` / `orders` — несколько
     версий API сосуществуют, авторизация может требовать `OAuth <token>`
     вместо `Bearer <token>`.

## Безопасность

- Токены читаются только внутри `connectors/*/client.py`, из
  `config/settings.py`, который загружает `.env`. Ничего выше по стеку
  (инструменты, `daily_report.py`, будущий LLM-агент) токены не видит и не
  логирует.
- `config/settings.py` даёт `mask_token()` для безопасного логирования
  факта наличия токена без его значения.
- `.env` — в `.gitignore`, не коммитьте реальные токены.
- Если для одного маркетплейса токены не заданы или API вернул ошибку,
  `tools/storage.py:run_for_all_marketplaces` логирует это и продолжает с
  остальными — один сломанный источник не блокирует весь отчёт.
- Все текущие инструменты — **read-only** (GET/аналитика), ничего не
  изменяют на маркетплейсах.

## Что не сделано (осознанно)

- Поля разных маркетплейсов не приведены к общей схеме — CSV содержит
  «сырые» имена полей каждого API, помеченные колонкой `marketplace`.
  Объединение схем — отдельная задача, для которой сначала нужно
  подтвердить реальные названия полей (см. предупреждение выше).
- `daily_report.py` считает только количество строк по каждому
  маркетплейсу — не суммирует выручку/остатки в одну цифру, так как для
  этого нужны подтверждённые названия полей (выручка называется по-разному
  в разных API).
