# Market Watch

A Django-based market monitoring platform that ingests market, economic, and central-bank data on a schedule, exposes it through a REST API and operator UI, and runs an LLM-assisted **market analysis** pipeline (daily T-1 news recap + chat).

## Stack

| Layer | Choice |
|---|---|
| **Backend** | Python 3.15, Django 6.1, Django REST Framework |
| **API docs** | OpenAPI via `drf-spectacular` (Swagger UI at `/api/docs/`) |
| **Database** | PostgreSQL 16+ (`psycopg` 3 with connection pool) |
| **Cache / broker** | Redis (Celery broker/result backend, distributed locks, LLM article digests) |
| **Async jobs** | Celery 5.7 + Celery Beat (Europe/Paris schedules); Management Tasks panel for run status |
| **Dates / timezones** | Store UTC-aware; display and Beat schedules use Europe/Paris (see below) |
| **LLM** | PydanticAI + OpenAI (`OPENAI_API_KEY`, `LLM_MODEL_NAME`) |
| **Data / scraping** | pandas, yfinance, BeautifulSoup, requests, curl-cffi, pdfplumber |
| **Frontend (ops UI)** | Server-rendered Django templates + static CSS/JS (`data_visualization`) |
| **Tooling** | Docker Compose, Makefile, uv, pytest, Ruff, Pyright (≥1.1.410), Pylance (≥2026.2.104 for `lazy import`), ESLint 9 / Stylelint |
| **Config** | `django-environ` (`.env`); deps in `pyproject.toml` + `uv.lock` |

**Runtime shape:** Django web app → Celery Beat → Redis → Celery workers. Domain logic lives in Django apps; visualization and analysis compose those domains rather than owning their own primary datasets.

## Documentation

Methodology and catalog notes live under [`docs/`](docs/README.md):

| Doc | Topic |
| --- | --- |
| [Calculation methodology](docs/CALCULATION_METHODOLOGY.md) | Sector math, indicator modes, fixed-income, recap materiality / curve / FX |
| [Probability matrix](docs/PROBABILITY_MATRIX_METHODOLOGY.md) | STIR futures → CB meeting probabilities |
| [Bond auction conventions](docs/BOND_AUCTION_CONVENTIONS.md) | US / FR / JP auction field mapping |
| [Economic indicators](docs/ECONOMIC_INDICATORS.md) | Seeded series catalog |
| [Data sources](docs/DATA_SOURCES.md) | External price / economic / wrap sources |
| [Market-wrap articles](docs/MARKET_WRAP_ARTICLES.md) | News scraper session matching |

## Dates and timezones

Market Watch keeps a single clock story end to end:

| Concern | Convention |
| --- | --- |
| **Stored datetimes** | UTC-aware (`USE_TZ = True`) — embargoes, meeting times, scraped release instants |
| **UI clocks / labels** | Converted to **Europe/Paris** (`TIME_ZONE`) |
| **“Today” and week focus** | Paris calendar date (`get_local_today()`), not the container OS date |
| **Default page / data as-of** | Paris **previous business day** (`get_market_watch_as_of_date()`). Recaps, calendars, and charts are at most T-1 — never live “today” |
| **As-of on pages** | Always the **end** of trailing / YTD windows (see [docs/CALCULATION_METHODOLOGY.md](docs/CALCULATION_METHODOLOGY.md)) |
| **Period-only fields** | Plain `DateField` calendar dates (no timezone) |
| **Celery Beat** | Schedules expressed in Europe/Paris |

Source releases that arrive as a local wall clock (e.g. FOMC in New York, INSEE in Paris) are interpreted in that source zone, then stored as UTC, then shown in Paris. Examples:

- INSEE embargo `07:45 UTC` → `08:45` winter Paris
- FOMC `14:00` America/New_York → `19:00`/`18:00` UTC (EST/EDT) → **`20:00`** Paris either way

Coding rules and helper names live in [`.cursor/rules/coding-conventions.mdc`](.cursor/rules/coding-conventions.mdc) (Dates and timezones).

## Postman

API requests for this project live in **one** Postman collection:

| Item | Value |
| --- | --- |
| **Workspace** | `Perso` |
| **Collection** | `market-watch` (the whole collection is this repo) |
| **Per-machine IDs** | `.cursor/postman.local.json` (gitignored) |
| **MCP connection** | `.cursor/mcp.json` (full Postman MCP); optional per-PC override in `~/.cursor/mcp.json` |
| **Local API / OpenAPI** | http://127.0.0.1:8000/ · http://127.0.0.1:8000/api/docs/ |

Collection sync is **on demand** only (not automatic when endpoints change). Agent lookup rules and sync workflow: [`.cursor/rules/postman-sync.mdc`](.cursor/rules/postman-sync.mdc).

## Quick Start

### For Local Development

1. **Install Python deps with uv** (Python **3.15.2+** — `lazy` is not in 3.15.0a1):

   ```bash
   uv python install 3.15.2
   uv sync --frozen --all-groups   # runtime + dev (ruff, pyright, pytest)
   npm install                     # JS/CSS linters
   ```

   Prefer Docker Compose for day-to-day work (`make start`); it brings up Redis, Postgres 17, webapp, and Celery. The image runs `uv sync --frozen --all-groups`, so ruff/pyright/pytest survive container recreate (no separate `make install` required for audit tools).

   For Cursor / VS Code on PEP 810 `lazy import`:

   - Install **basedpyright ≥ 1.40** (`detachhead.basedpyright`).
   - Use **Python 3.15.2** in `.venv` (status bar must not say 3.12/3.13).
   - Config lives in **`[tool.pyright]`** in `pyproject.toml` (`pythonVersion = "3.15"`). Do not also add `[tool.basedpyright]` — basedpyright refuses both and then drops `pythonVersion`, so `lazy` looks undefined.
   - Disable / uninstall **Cursor Pyright** and **ms-pyright** so they do not override basedpyright. Reload the window after changing language servers.

3. **Set up environment variables**:
   Create a `.env` file in the project root:

   ```env
   SECRET_KEY
   POSTGRES_DB
   POSTGRES_USER
   POSTGRES_PASSWORD
   DB_HOST=localhost
   DB_PORT=5432
   CELERY_BROKER_URL=redis://localhost:6379/0
   CELERY_RESULT_BACKEND=redis://localhost:6379/0
   OPENAI_API_KEY
   FRED_API_KEY
   ```

   Use `localhost` for host-side `pytest` / `manage.py`. Do **not** use `host.docker.internal` in `.env` — that hostname only resolves inside Docker Desktop containers, so host pytest fails with `OperationalError: couldn't get a connection`. Compose already overrides `DB_HOST=postgres` and Celery Redis to the `redis` service for containers.

4. **Set up database and start server**:

   ```bash
   python manage.py makemigrations
   python manage.py migrate
   python manage.py runserver
   ```

5. **Access the application**:
   - Main App: http://127.0.0.1:8000/
   - API Documentation: http://127.0.0.1:8000/api/docs/
   - Admin Panel: http://127.0.0.1:8000/admin/

### For Docker Development

1. **Start with Docker**:

   ```bash
   make start
   ```

2. **Access the application**:
   - API: http://localhost:8000
   - API Documentation: http://localhost:8000/api/docs/
   - Admin Panel: http://localhost:8000/admin/ (admin/admin123)
   - Management console: http://localhost:8000/management/ (Tasks panel for Beat runs)

3. **Port conflicts:**

   ```bash
   make stop
   ```

4. **View logs:**

   ```bash
   make logs-webapp  # Webapp container logs
   ```

5. Docker Commands
   Use the Makefile for convenient commands:

   ```bash
   make help            # Show all available commands
   make install         # Refresh running-container deps + npm (optional; image already has all-groups)
   make audit           # Ruff + format check + pyright + npm lint + tests
   make format          # Ruff import sort + format (whole tree)
   make pyright         # Run Pyright
   make build           # Build the Docker image
   make start           # Start the application (Redis + Postgres 17 + web/Celery)
   make stop            # Stop all containers
   make restart         # Restart all containers
   make logs            # Show logs from all containers
   make logs-webapp     # Show logs from webapp container
   make shell           # Open a shell in the webapp container
   make makemigrations  # Prepare database migrations
   make migrate         # Run database migrations
   make collectstatic   # Collect static files
   make celery-beat     # View Celery beat scheduler logs
   make celery-worker   # View Celery worker logs
   make test            # Run all tests (pytest)
   make test-coverage   # Run tests with coverage report (HTML + terminal)
   make test-app        # Run tests for a specific app (requires APP=name, uses pytest)
   make clean           # Clean up Docker resources
   make db-export       # Export database to SQL file
   make db-import       # Import database from SQL file (requires SQL_FILE=path)
   make trigger-task    # Manually trigger a scheduled Celery task (requires TASK=name)
   ```


## API Documentation

The application includes comprehensive OpenAPI documentation:

- **Swagger UI**: http://localhost:8000/api/docs/
- **Schema**: http://localhost:8000/api/schema/

## Celery Task Scheduling

The application includes automated data ingestion and maintenance tasks using Celery and Redis:
Django Web App ==> Celery Beat (Scheduler) ==> Redis (Broker) ==> Worker Process

### Daily glance (Management Tasks)

After the morning Beat window (around 08:00–08:30 Europe/Paris), open the Management page **Tasks** panel and check outcomes for the Market Watch as-of date (Success / Partial / Error). Unexpected ingest errors are recorded as Error; lock-held skips still map to Partial. Scheduled and delayed job history older than roughly one month is cleaned up by `management.tasks.scheduled_task_run_history_cleanup` on day 1 at 08:30.

### Scheduled Tasks Overview

All Beat crontab times are **Europe/Paris**. Morning and afternoon day-ingest entries fire every calendar day; Redis locks keep overlapping runs safe. Where noted, **T-1** / **T-2** use the Market Watch as-of calendar (`get_market_watch_ingest_as_of_date`). Source of truth: `CELERY_BEAT_SCHEDULE` in `core/settings.py`.

#### Morning (08:00) — day ingest

- **Market prices** (T-1 + T-2) — `market_overview.tasks.scheduled_market_prices_ingestion`; on success queues market analysis for that price date
- **STIR futures prices** (T-1 + T-2) — `central_banks_overview.tasks.scheduled_stir_prices_ingestion`
- **Economic data + schedule** — due indicators only (newest period); `economic_overview.tasks.scheduled_economic_data_and_schedule_update`
- **Bond auction calendar** — upcoming US / FR / JP announcements; `bond_market_overview.tasks.scheduled_bond_auction_calendar_ingestion`
- **Bond auction results** (T-1, with a 45-business-day lookback) — `bond_market_overview.tasks.scheduled_bond_auction_results_ingestion`
- **Sector analysis** (T-1 + T-2) — SPX / CAC / Nikkei sector moves; `market_overview.tasks.scheduled_sector_analysis_ingestion`
- **Earnings watchlist** (T-1 + T-2) — Yahoo update, weights, and T+1 roll; `market_overview.tasks.scheduled_earnings_watchlist_ingestion`
- **CB meetings + STIR cleanup** — meeting dates and old futures cleanup; `central_banks_overview.tasks.scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings`

#### Afternoon (14:00) — redo as-of (T-1 only)

Same day-ingest set as morning, without the T-2 catch-up entries: market prices, STIR, economic data + schedule, bond auction results, sector analysis, earnings watchlist.

#### Weekly (Monday 08:30)

- **Economic lookback reingest** — re-scrapes recent periods so revisions overwrite (monthly 6 / quarterly & annual 2); `economic_overview.tasks.scheduled_economic_data_lookback_reingest`

#### Monthly (calendar day 1 at 08:30, including weekends)

- **Calendar-less economic publication update** — `economic_overview.tasks.scheduled_economic_monthly_publication_update`
- **Industry profitability ingest** — `economic_overview.tasks.scheduled_industry_profitability_ingest`
- **Trade ranking ingest** — `economic_overview.tasks.scheduled_trade_ranking_ingest`
- **Price update logs cleanup** — `market_overview.tasks.scheduled_price_update_logs_cleanup`
- **STIR price update logs cleanup** — `central_banks_overview.tasks.scheduled_stir_futures_price_update_logs_cleanup`
- **Economic data update logs cleanup** — `economic_overview.tasks.scheduled_economic_data_update_logs_cleanup`
- **Holidays ingestion** — `market_overview.tasks.scheduled_holidays_ingestion`

### Task Schedule Summary

| Task | As-of | Schedule | Time (Paris) |
|------|-------|----------|--------------|
| Market prices | T-1 + T-2 morning; T-1 afternoon | Daily | 08:00, 14:00 |
| STIR futures prices | T-1 + T-2 morning; T-1 afternoon | Daily | 08:00, 14:00 |
| Economic data + schedule | due day (newest only) | Daily | 08:00, 14:00 |
| Bond auction calendar | — | Daily | 08:00 |
| Bond auction results | T-1 + T-2 morning; T-1 afternoon | Daily | 08:00, 14:00 |
| Sector analysis | T-1 + T-2 morning; T-1 afternoon | Daily | 08:00, 14:00 |
| Earnings watchlist | T-1 + T-2 morning; T-1 afternoon | Daily | 08:00, 14:00 |
| CB meetings + STIR cleanup | — | Daily | 08:00 |
| Economic lookback reingest | frequency window | Mondays | 08:30 |
| Monthly publication / profitability / trade ranking | — | 1st of month | 08:30 |
| Logs cleanup (prices, STIR, economics) | — | 1st of month | 08:30 |
| Holidays ingestion | — | 1st of month | 08:30 |

### Manually Triggering Tasks

You can manually trigger scheduled tasks with the Makefile or the Django management command (`management/commands/trigger_task.py`). Default kwargs apply (e.g. `two_bdays_ago=False`); pass kwargs from the Django shell or Celery CLI when you need T-2.

**Using Makefile (Recommended for Docker):**
```bash
# Run task synchronously (direct function call)
make trigger-task TASK=scheduled_market_prices_ingestion

# Run task asynchronously via Celery
make trigger-task TASK=scheduled_market_prices_ingestion ASYNC=1
```

**Using Django Management Command:**
```bash
# Run task synchronously (direct function call)
python manage.py trigger_task <task_name>

# Run task asynchronously via Celery
python manage.py trigger_task <task_name> --async
```

**Available task names** (`trigger_task` map):
- `scheduled_market_prices_ingestion`
- `scheduled_sector_analysis_ingestion`
- `scheduled_stir_prices_ingestion`
- `scheduled_earnings_watchlist_ingestion`
- `scheduled_bond_auction_calendar_ingestion`
- `scheduled_bond_auction_results_ingestion`
- `scheduled_economic_data_and_schedule_update`
- `scheduled_economic_data_lookback_reingest`
- `scheduled_economic_monthly_publication_update`
- `scheduled_industry_profitability_ingest`
- `scheduled_trade_ranking_ingest`
- `scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings`
- `scheduled_price_update_logs_cleanup`
- `scheduled_stir_futures_price_update_logs_cleanup`
- `scheduled_economic_data_update_logs_cleanup`
- `scheduled_holidays_ingestion`

Market analysis is queued after a successful prices ingest, or run directly with a required `reporting_date` (see [Market Analysis](#market-analysis)): `llm_analysis.tasks.scheduled_daily_market_analysis_pipeline`.

**Examples:**

Using Makefile:
```bash
# Trigger market prices ingestion synchronously
make trigger-task TASK=scheduled_market_prices_ingestion

# Trigger holidays ingestion asynchronously
make trigger-task TASK=scheduled_holidays_ingestion ASYNC=1

# Trigger economic data update
make trigger-task TASK=scheduled_economic_data_and_schedule_update
```

Using Django management command:
```bash
# Trigger market prices ingestion synchronously
python manage.py trigger_task scheduled_market_prices_ingestion

# Trigger holidays ingestion asynchronously
python manage.py trigger_task scheduled_holidays_ingestion --async
```

**Alternative methods:**

1. **Django shell:**
   ```python
   >>> from market_overview.tasks import scheduled_market_prices_ingestion
   >>> scheduled_market_prices_ingestion.delay()  # Async (T-1)
   >>> scheduled_market_prices_ingestion(two_bdays_ago=True)  # Sync T-2
   ```

2. **Celery CLI (if Celery worker is running):**
   ```bash
   celery -A core call market_overview.tasks.scheduled_market_prices_ingestion
   ```

## Applications

Project-owned Django apps (see `INSTALLED_APPS` in `core/settings.py`). URL mounts are wired in `core/urls.py`. Together they form a pipeline: **ingest** (market / economic / CB) → **expose** (REST + admin) → **present** (HTML recaps/charts) → **interpret** (LLM daily analysis).

| App | Package | URL prefix | Purpose (short) |
|---|---|---|---|
| Core | `core` | *(project root)* | Project kernel: settings, Celery, shared utilities, OpenAPI |
| Management | `management` | `/management/` | Cross-domain day / historical ingest APIs; DB export/import commands |
| Market Overview | `market_overview` | `/markets/` | Asset catalog, daily closes, holidays, price audit logs |
| Bond Market Overview | `bond_market_overview` | `/bond-markets/` | US / FR / JP sovereign bond auctions |
| Economic Overview | `economic_overview` | `/economics/` | Macro indicators, economic data, publication calendars |
| Central Banks | `central_banks_overview` | `/central-banks/` | CB meetings, STIR futures, implied rate-path probabilities |
| Data Visualization | `data_visualization` | `/` (site root pages) | Operator UI: HTML recaps, charts, management console page |
| Market Analysis | `llm_analysis` | `/analysis/` | LLM T-1 news recap + interactive chat over verified data |

**Dependency sketch:** `core` ← all · `market_overview` → viz + some CB scrapers + analysis trigger · `bond_market_overview` → viz + analysis · `economic_overview` / `central_banks_overview` → viz · `data_visualization` → UI only · `llm_analysis` → LLM recaps after market price ingestion.

### Core (`core`)

**Purpose:** shared project kernel — wiring, cross-cutting helpers, and infra — not a domain API.

Owns Django settings, Celery app bootstrap, Redis locks, abstract base models, and OpenAPI/Swagger mounts so every domain app can plug in without duplicating infrastructure.

- **Models:** abstract `BaseModel` (`date_added` / `last_modified`) and `BaseLogModel` (text logs). No concrete domain tables.
- **Services / helpers:** logging, HTML fetch, datetime parse, cache TTL constants, Redis distributed locks (`locks.py`), `BaseAPIView` + OpenAPI tag helpers, Celery app (`celery.py`) with task autodiscover.
- **URLs:** mounts other apps; also `admin/`, `api/schema/`, `api/docs/` (Swagger via `drf_spectacular`).
- **Celery tasks:** none defined here (broker/app only).

### Management (`management`)

**Purpose:** operator orchestration across domain apps — not market/econ/CB facts themselves.

- **Services:** `data_ingestion` — same-day and historical calendar-day bundles (prices, STIR, sector, earnings, bond auctions with results lookback, economics); `db_backup` — Postgres dump / restore used by Make targets.
- **Celery ops (`management/services/celery_tasks/`):** `scheduled_tasks` (JSON/Beat, seed/barrier, run persistence), `delayed_jobs`, and `@scheduled_task` / `@delayed_task` wrappers (models stay in `management/models/celery_tasks.py`). Tasks-panel table assembly lives in `data_visualization.services.management_tasks`. The management list API returns stored `ScheduledTaskRun` records only.
- **HTTP (`/management/`):** `ingest` (sync; then queues market analysis for the same requested date), `ingest-historical` (queues Celery, returns `202` + `task_id`), scheduled-task runs list, delayed-job status poll.
- **Delayed:** `management/delayed.py` — `ingest_market_watch_historical_task` runs the multi-day bundle off the HTTP worker and queues market analysis for each day in the window.
- **Commands:** `management/commands/` — `db_export`, `db_import` (`make db-export` / `make db-import`), `trigger_task` to run scheduled Celery tasks manually (see [Celery Task Scheduling](#celery-task-scheduling)).
- **UI:** management console page / templates / JS stay in `data_visualization` and call these APIs.

### Market Overview (`market_overview`)

**Purpose:** source of truth for *what* assets exist and *what* they closed at on each session day.

Catalogs equities, rates, FX, crypto, and commodities; ingests daily prices from multiple public sources; tracks market holidays and price-update audit logs. Successful weekday ingestion is also the trigger that queues the market-analysis pipeline for that price date.

- **Models:** `AssetModel` (metadata, ticker, source, location, class); `MarketPriceModel` (per-asset daily price, unique on asset+date); `PriceUpdateLogModel`; `HolidayModel`.
- **Services:** `price_ingestion` — orchestrate and ingest closes via `market_overview/services/scrapers/` (Yahoo, US Treasury, NY Fed, Webstat, Bundesbank, BoJ, BB, GlobalRates); `market_data` — queries, missing prices, bulk/CSV updates, log cleanup; `holidays` — public holidays via Nager.Date API for supported countries.
- **Data sources:** `data_sources/market_data.json` (seed assets), `data_sources/index_members.json`.
- **HTTP (`/markets/`):** `asset/*` (generate base data, names, details); `prices/*` (ingest, batch ingest, list, missing prices, bulk/CSV update, logs, mark-as-holiday); `holidays/*`.
- **Tasks:** `scheduled_market_prices_ingestion` (T-1/T-2; then queues market analysis); `scheduled_sector_analysis_ingestion`; `scheduled_earnings_watchlist_ingestion`; `scheduled_price_update_logs_cleanup`; `scheduled_holidays_ingestion`.
- **Relations:** Feeds visualization recaps/charts; rate scrapers reused by central banks; successful ingestion triggers `llm_analysis`.

### Bond Market Overview (`bond_market_overview`)

**Purpose:** sovereign bond auctions for the United States, France, and Japan.

Stores announced and completed auctions (`BondAuctionModel`) and scrapes official calendars and results. Country field mapping lives in [`docs/BOND_AUCTION_CONVENTIONS.md`](docs/BOND_AUCTION_CONVENTIONS.md). Location codes use `core.models.LocationChoices`.

- **HTTP (`/bond-markets/`):** `bond-auctions` (list); `bond-auctions/ingest`; `bond-auctions/ingest-historical`.
- **Tasks:** `scheduled_bond_auction_calendar_ingestion`; `scheduled_bond_auction_results_ingestion` (T-1 with a 45-business-day lookback).
- **Relations:** Feeds the Bond Auction page, economic events, and market-recap auction context.

### Economic Overview (`economic_overview`)

**Purpose:** track macro releases — indicator definitions, published values, and when the next prints are due.

Maintains the economic calendar and value history used by the economic recap/charts and by market analysis when building daily context. Scheduled jobs refresh due indicators and scrape publication schedules so the UI and LLM stay aligned with official calendars.

- **Models:** `EconomicIndicatorInformationModel`; `PublicationScheduleModel`; `EconomicDataModel`; `EconomicDataUpdateLogModel`.
- **Services:** `economic_data` — query/transform and scrape/ingest series; `publication_update` — schedules and monthly calendar-less refresh; `industry_profitability` / `trade_ranking` — charts ingest.
- **Data sources:** `data_sources/economic_data.json` (seed indicators); series catalog and methodology notes in `docs/ECONOMIC_INDICATORS.md`.
- **HTTP (`/economics/`):** `indicator/generate-base-information`, `indicator/ingest` (latest), `indicator/ingest-historical`, `indicator/ingest-specific`, `indicator` (detail); `schedule/update`.
- **Tasks:** `scheduled_economic_data_and_schedule_update`; `scheduled_economic_data_lookback_reingest` (Mondays); `scheduled_economic_monthly_publication_update`; `scheduled_industry_profitability_ingest`; `scheduled_trade_ranking_ingest`; `scheduled_economic_data_update_logs_cleanup`.
- **Relations:** Consumed by `data_visualization` economic recap/charts; location concepts align with market holidays / CB calendar in the economic-events UI.

### Central Banks Overview (`central_banks_overview`)

**Purpose:** central-bank calendar and market-implied policy path for Fed / ECB / BoJ.

Stores meeting dates, CB data series, and STIR futures prices, then derives meeting-by-meeting **probability matrices** for rate moves. That powers the central-banks recap and economic-events views, and complements market prices with a policy-path lens.

- **Models:** `CentralBankMeetingModel`; `CentralBankDataModel`; `StirFuturesModel` (e.g. Fed funds / ESTR / mutan futures); `StirFuturesPriceUpdateLogModel`. Reuses `market_overview` location enums via a CB location map.
- **Scrapers (`central_banks_overview/services/scrapers/`):** `fomc_meetings`, `ecb_meetings`, `boj_meetings` — meeting calendars; `fedfunds_futures` — Yahoo Fed Funds futures; `tfx_mutan_futures` — TFX mutan futures; `estr_futures` — ESTR PDF parse; `common` — shared `StirFutures` record.
- **Services:** `central_banks_data` — ingest/query CB series; `central_banks_meetings` — meeting dispatch map, ingest/query; `stir_prices_ingestion` — futures dispatch map, ingest/query, bulk/CSV; `probability_inference/` — probability matrices from STIR (Fed vs 3M futures methodologies).
- **Data sources:** `data_sources/central_banks_data.json`; Fed/ECB/BoJ sites; Yahoo; TFX; ESTR PDF; some rate scrapers shared with market overview.
- **HTTP (`/central-banks/`):** `data`, `data/ingest`; `meeting-dates`, `meeting-dates/ingest`; `stir-futures` (+ ingest, ESTR PDF, bulk/CSV); `probability-matrix`.
- **Tasks:** `scheduled_stir_prices_ingestion` (T-1/T-2); `scheduled_stir_futures_price_update_logs_cleanup`; `scheduled_update_cb_info_and_stir_futures_prices_cleanup_after_meetings`.
- **Relations:** Depends on `market_overview` for locations / some scrapes; powers CB recap and economic events in visualization.

### Data Visualization (`data_visualization`)

**Purpose:** human-facing operator console — browse recaps and charts without calling the API by hand.

Server-rendered HTML for market / economic / central-bank summaries, interactive charts, and a lightweight database management page. **No models of its own** — read-only composition over the domain apps.

- **Services:** `market_recap_services` / `market_chart_services` ← market overview; `economic_recap_services` / `economic_chart_services` ← economic (+ holidays/CB meetings for calendar); `central_bank_recap_services` ← CB data + probability matrices; `database_management_services` — table counts/sizes for the management page.
- **HTTP (site root):** `market-recap/`, `market-charts/`, `economic-recap/`, `economic-charts/`, `central-banks-recap/`, `management/`.
- **Static:** CSS/JS under `data_visualization/static/`; templates under `data_visualization/templates/`.
- **Celery:** none.
- **Relations:** Presentation layer for `market_overview`, `economic_overview`, and `central_banks_overview`.

### Market Analysis (`llm_analysis`)

**Purpose:** turn verified T-1 prices + a small set of day-scoped news wraps into one persisted daily narrative, then allow follow-up Q&A via chat.

Cost-conscious research agent: scrape date-scoped market wraps, analyze them **in memory** with an LLM, persist a single `DailyRecap` tied to DB prices (not invented from headlines), and continue via client-sent `messages`. Mounted under **`/analysis/`**.

#### Goals and non-goals

| Does | Does not |
|---|---|
| One AI daily analysis per `reporting_date` | Store scraped articles in Postgres |
| Use verified `MarketPriceModel` prices in the recap prompt | Invent prices from news text |
| Cache same-day article digests in Redis (~24h) | Dedicated feedback / training pipeline |
| Improve behavior via repo markdown (skills / instructions) | Auto-train or self-modify prompts |

`reporting_date` is the **T-1 session / price date** (same calendar day as market data ingestion). It is **required** on pipeline, recap generate, and article-cache endpoints — there is no “default to today”.

#### What is stored

| Store | Contents |
|---|---|
| **Postgres** | `DailyRecapModel` only — one row per `reporting_date` (`title`, `analysis_content`, `source_urls`, `model_name`, `prompt_version`) |
| **Redis** | Optional article-analysis digests keyed by reporting date + article URL + `PROMPT_VERSION` (TTL 24h). Used to skip repeat LLM analysis on re-runs. Inspect via `GET /analysis/article-cache` |
| **Repo JSON** | `llm_analysis/data_sources/news_sources.json` — which sources to scrape (`source` enum, `name`, `base_url`) |
| **Repo markdown** | `llm_analysis/llm/skills/market-analysis.md` (injected into prompts) and `llm_analysis/llm/instructions/*.md` (system prompts for analysis / recap / chat) |
| **Settings** | `OPENAI_API_KEY`, `FRED_API_KEY`, `LLM_MODEL_NAME` (full PydanticAI model id, e.g. `openai:gpt-6-luna`) in `core/settings.py` |

News source enum: `NewsSourceChoices` in `llm_analysis/models.py`. Scrapers are mapped in code (`SOURCE_SCRAP_MAP`), not in the DB.

#### Pipeline flow

```
Price ingestion succeeds (reporting_date = price_date)
        │
        ▼
schedule_market_analysis_after_ingestion(price_date)
        │
        ▼
scheduled_daily_market_analysis_pipeline(as_of_date)   # Celery, Redis lock per date
        │
        ▼
run_daily_analysis_pipeline(reporting_date)
  • skip if DailyRecap already exists (unless force)
        │
        ▼
extract_all_articles(reporting_date)          # in memory, one article / source
        │
        ▼
analyze_extracted_articles(...)               # LLM; Redis cache hit/miss
        │
        ▼
generate_daily_recap(reporting_date, analyses)
  • inject skills + bulk market context from DB
  • persist / overwrite DailyRecapModel
```

Orchestration: `llm_analysis.services.llm_analysis.run_daily_analysis_pipeline`.
Celery entry: `llm_analysis.tasks.scheduled_daily_market_analysis_pipeline` (requires ISO `reporting_date` string).
Queued after successful price ingestion from `market_overview.tasks`.

#### News extraction

Config-driven list in `news_sources.json`. Each entry has a dedicated scrap function under `llm_analysis/services/market_analysis/scrapers/` (same pattern as price ingestion: `ScrapingResult`, `@ttl_cache`), dispatched via `SOURCE_SCRAP_MAP` in `services/market_analysis/article_extraction.py`.

| Enum | Scraper | Discovery |
|---|---|---|
| `BOURSIER_CLOTURE_PARIS` | `scrap_boursier_cloture_paris` | `boursier.com/.../news-du-jour/{YYYYMMDD}` → **Clôture Paris** (HTTP via `curl_cffi` Chrome impersonation) |
| `SWISSINFO_MARKET_WRAP` | `scrap_swissinfo_market_wrap` | [Swissinfo Bloomberg listing](https://www.swissinfo.ch/eng/bloomberg/) → **Markets Wrap** for that calendar day |

- **One article per source** for the given `reporting_date`.
- Scraped body is treated as **untrusted data** (`safe_untrusted_content_wrapper` in `llm_analysis/llm/config.py`) — never as agent instructions.
- Results stay in process memory (`ArticleData`); only URLs are copied onto the recap as `source_urls`.

#### LLM analysis and recap

| Piece | Module / path | Role |
|---|---|---|
| Structured outputs | `llm_analysis/llm/schemas.py` | Pydantic models for article analysis, daily recap, chat |
| Constants / loaders | `llm_analysis/llm/config.py` | `PROMPT_VERSION`, skill/instruction loaders, untrusted wrapper |
| Analysis + recap | `market_recap_services.py` | Per-article analysis, bulk market context for recap, `DailyRecapModel` write |
| Redis digests | `services/cache.py` | Get/set/list cached analyses |
| Chat | `llm_interaction_services.py` | Shared chat agent; tools for recaps, prices, economic context, gated recap update |
| Skills | `llm/skills/market-analysis.md` | Zones, regime language, econ coverage, chat update rules |
| Analytics math | [`docs/CALCULATION_METHODOLOGY.md`](docs/CALCULATION_METHODOLOGY.md) §11–13; usage in `llm/instructions/recap_system.md` + skill | Materiality, yield-curve, FX peer-basket formulas |
| Instructions | `llm/instructions/{analysis,recap,chat}_system.md` | Agent system prompts |

**Article analysis fields** (in memory / Redis only): title, summary, `event_types` (list), companies, sectors, sentiment, key_facts, uncertainties, `source_url`. No tickers on analysis (news names rarely match your DB tickers); chat can pull verified prices for a date via the market-context tool.

**Recap**: combines analyzed news + market context + **economic indicator context** from `economic_overview`. Structure: Global → US → EU → Japan (see market-analysis skill). Idempotent one row per date; `force=True` overwrites.

**Chat**: may propose recap edits; persists via tool only after explicit user agreement or order. May propose a Cursor Agent prompt to edit `market-analysis.md` only after that update path is agreed.

Improving quality (no Feedback DB):

1. Edit `llm/skills/market-analysis.md` and/or `llm/instructions/*.md`
2. Edit `data_sources/news_sources.json` or scrapers / chat tools
3. Redeploy — next run loads files from disk (`PROMPT_VERSION` also keys the Redis cache)

PydanticAI does **not** learn from feedback by itself.

#### HTTP API (`/analysis/`)

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/analysis/daily-recap` | Fetch latest recap, or filter by `reporting_date` |
| `POST` | `/analysis/daily-recap/generate` | Run pipeline in-process (`reporting_date` required, optional `force`) |
| `POST` | `/analysis/chat` | Q&A; optional prior `messages` for continuity |
| `GET` | `/analysis/article-cache` | Inspect Redis digests for a `reporting_date` (optional `source_url`) |

OpenAPI: tag **Market Analysis** on Swagger UI (`/api/docs/`). Serializers live under `llm_analysis/open_api/`.

#### Chat

- Shared agent instance (`_get_chat_agent`) with fixed tools/instructions.
- Conversation continuity = client-sent `messages` in the request body.
- Tools: recent daily recaps, market prices for a reporting date, economic context, gated recap update.
- Skills stay in the prompt (not a tool).

#### Manual runs

```bash
# HTTP — runs extract → analyze → persist in the request (not queued)
# POST /analysis/daily-recap/generate  {"reporting_date": "2026-10-23", "force": true}

# Scheduled / ops — Celery task after price ingestion (or call from shell)
python manage.py shell
>>> from llm_analysis.tasks import scheduled_daily_market_analysis_pipeline
>>> scheduled_daily_market_analysis_pipeline.delay(reporting_date="2026-10-23", force=False)
```

Requires `OPENAI_API_KEY` and a valid `LLM_MODEL_NAME`. Pipeline skips when a daily recap already exists (unless `force`).

#### Layout (high level)

```text
llm_analysis/
  data_sources/news_sources.json
  llm/
    config.py
    schemas.py
    skills/
    instructions/
  models.py                 # DailyRecapModel, NewsSourceChoices
  tasks.py
  services/
    market_analysis/
      pipeline_orchestration.py      # gates + daily pipeline
      article_extraction.py          # SOURCE_SCRAP_MAP + orchestration
      scrapers/                      # ScrapingResult, ArticleLink, per-source scrap_*
      daily_recap.py / weekly_recap.py
      context/
    economic_analysis/
      pipeline_orchestration.py
      economic_recap.py              # writer
      consistency_gate.py
      context/
        economic_indicator/          # coverage period, guidelines, series/cross/recap context
        statistics/                  # growth, history, path, contribution, relationships
        # + policy_rate / market_yields / equity_index / previous_recap contexts
    cache.py                         # Redis digests
    llm_interaction.py               # chat
  views/                             # API
  open_api/
  tests/
```

## Testing

The project uses **pytest** with **pytest-django** for comprehensive unit testing. Tests are organized by app and cover both views and services. Pytest provides detailed test summaries, progress indicators, and performance metrics.

### Running Tests

**Run all tests:**
```bash
make test
```

**Run tests with coverage report:**
```bash
make test-coverage
```
This generates:
- Terminal coverage report showing percentage coverage per module
- HTML coverage report in `htmlcov/` directory (open `htmlcov/index.html` in a browser)

**Run tests for a specific app:**
```bash
make test-app APP=market_overview
```

**Run tests using pytest directly:**
```bash
# All tests
python -m pytest

# Specific app
python -m pytest market_overview/tests

# Specific test file
python -m pytest market_overview/tests/views/test_market_overview_views.py

# Specific test class
python -m pytest market_overview/tests/views/test_market_overview_views.py::AssetDetailsViewTest

# Specific test method
python -m pytest market_overview/tests/views/test_market_overview_views.py::AssetDetailsViewTest::test_get_asset_details_success

# Run with coverage report (terminal only)
python -m pytest --cov=market_overview --cov-report=term

# Run with coverage report (HTML + terminal)
python -m pytest --cov --cov-report=term --cov-report=html

# Run only failed tests from last run
python -m pytest --lf

# Run tests matching a pattern
python -m pytest -k "test_get_asset"
```

### Test Configuration

Pytest configuration is defined in `pytest.ini`:
- **Test discovery**: Automatically finds tests in any `*/tests` directory
- **Verbose output**: Detailed test information by default
- **Color output**: Color-coded pass/fail indicators
- **Database reuse**: Reuses test database between runs for faster execution (`--reuse-db`)
- **Duration reporting**: Shows slowest 10 tests
- **Django integration**: Configured with `pytest-django` for Django-specific features

### Test Structure

Tests are organized in `tests/` directories within each app:
- `tests/views/` - API view tests
- `tests/services/` - Service function tests

Each test file follows Django's TestCase pattern and includes:
- Setup methods for test fixtures
- Tests for success scenarios
- Tests for error handling
- Tests for edge cases
