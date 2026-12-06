// Management API Endpoint Configuration
const ENDPOINTS = {
  quickActions: {
    "Common Operations": [
      {
        name: "Ingest All Data",
        description:
          "Ingest everything for one trading / publication day: market prices, STIR, sector analysis, earnings, bond auctions, and economic releases due that day.",
        help: "Uses the Market Watch as-of date by default. Each step reports success, skipped (locked), or error; remaining steps still run.",
        method: "POST",
        path: "/management/ingest",
        body: [
          { name: "date", type: "date", required: true },
        ],
        query: null,
      },
      {
        name: "Ingest Market Prices",
        description: "Ingest market prices gathered from various sources for a specific date.",
        method: "POST",
        path: "/markets/prices/ingest",
        body: [
          { name: "date", type: "date", required: true },
        ],
        query: null,
      },
      {
        name: "Ingest Sector Analysis",
        description:
          "Scrape single-name closes and index weights, then store sector / subsector day moves for one trading day (SPX, CAC 40, Nikkei 225).",
        help: "Set Date for the trading day. Equity Index can be left empty to ingest all three indexes. Seed index members from Sector Analysis endpoints first if they are empty.",
        method: "POST",
        path: "/markets/sector-analysis/ingest",
        body: [
          { name: "date", type: "date", required: true },
          {
            name: "equity_index",
            type: "select",
            options: ["SPX", "CAC40", "NIKKEI225"],
            required: false,
          },
        ],
        query: null,
      },
      {
        name: "Ingest Bond Auctions",
        description:
          "Scrape official US / FR / JP auction calendars and results for one auction day, then upsert stored auctions.",
        help: "Set Date for the auction day (Market Watch as-of by default). Location can be left empty to ingest all three countries.",
        method: "POST",
        path: "/bond-markets/bond-auctions/ingest",
        body: [
          { name: "date", type: "date", required: true },
          {
            name: "location",
            type: "select",
            options: MAIN_COVERAGE_LOCATION_OPTIONS,
            required: false,
          },
        ],
        query: null,
      },
      {
        name: "Ingest Economic Data",
        description:
          "Ingest indicators whose publication schedule falls on the given calendar day, then optionally roll those schedules.",
        help: "Use the Market Watch as-of / release day. Update Schedule can be left ticked to roll schedules after ingest.",
        method: "POST",
        path: "/economics/indicator/ingest-for-day",
        body: [
          { name: "date", type: "date", required: true },
          { name: "update_schedule", type: "checkbox", required: false },
        ],
        query: null,
      },
      {
        name: "Get Assets Without Prices",
        description: "List assets that are missing a price in the selected window.",
        help: "Dates can be left empty for the default lookback, or either bound can be set to narrow the window. Include Holidays can be ticked to keep holiday rows.",
        method: "GET",
        path: "/markets/prices/get-assets-without-prices",
        body: null,
        query: [
          { name: "start_date", type: "date", required: false },
          { name: "end_date", type: "date", required: false },
          { name: "include_holidays", type: "checkbox", required: false },
        ],
      },
      {
        name: "Ingest Missing Prices",
        description:
          "List assets still missing a price, then scrape only those. Holiday rows are left alone.",
        help: "Leave both dates empty to cover every missing price, or set one or both bounds to limit the window.",
        method: "POST",
        path: "/markets/prices/ingest-missing",
        body: [
          { name: "start_date", type: "date", required: false },
          { name: "end_date", type: "date", required: false },
        ],
        query: null,
      },
      {
        name: "List Not Synced Economic Indicators",
        description:
          "List economic indicators (including hidden) whose release calendar is still marked not synced.",
        help: "Use after a partial schedule roll to see which calendars still need a successful upcoming date.",
        method: "GET",
        path: "/economics/indicator/schedules-not-synced",
        body: null,
        query: null,
      },
      {
        name: "Sync Indicators",
        description:
          "List indicators whose release calendar is still not synced, then roll only those.",
        help: "Leave both dates empty to sync every not-synced indicator. Set one or both dates to keep indicators whose current or next publication date falls in that window.",
        method: "POST",
        path: "/economics/indicator/sync-not-synced",
        body: [
          { name: "start_date", type: "date", required: false },
          { name: "end_date", type: "date", required: false },
        ],
        query: null,
      },
      {
        name: "Ingest STIR Futures Prices",
        description: "Ingest STIR futures prices for a date.",
        method: "POST",
        path: "/central-banks/stir-futures/ingest",
        body: [
          { name: "date", type: "date", required: true },
        ],
        query: null,
      },
      {
        name: "Ingest ESTR Price via PDF",
        description: "Ingest an ESTR futures print from an uploaded PDF.",
        method: "POST",
        path: "/central-banks/stir-futures/ingest-estr-pdf",
        body: [
          { name: "pdf_file", type: "file", required: true },
          { name: "date", type: "date", required: true },
        ],
        query: null,
      },
      {
        name: "Mark As Holiday",
        description: "Mark market prices as holiday for the given assets and dates. Sets comment to Bank holiday and price to null.",
        method: "POST",
        path: "/markets/prices/mark-as-holiday",
        bodyAsList: true,
        body: [
          { name: "data", type: "json", required: true, example: "[{\"short_name\": \"EURUSD\", \"date\": \"\"}]" },
        ],
        query: null,
      },
    ],
  },
  management: {
    Cache: [
      {
        name: "Bump All Caches",
        description:
          "Invalidate every version-stamped Redis cache (economic display, sector analysis, bond market, earnings watchlist, probability matrix).",
        help: "Increments each cache version and deletes payload keys. Use after manual DB fixes or when pages look stale. Ingest already bumps the matching cache per write.",
        method: "POST",
        path: "/management/cache/bump",
        body: null,
        query: null,
      },
    ],
    Ingest: [
      {
        name: "Ingest All Data",
        description:
          "Ingest everything for one trading / publication day: market prices, STIR, sector analysis, earnings, bond auctions, and economic releases due that day.",
        help: "Uses the Market Watch as-of date by default. Each step reports success, skipped (locked), or error; remaining steps still run. Finished steps update scheduled-task runs so dependents (market analysis) can queue.",
        method: "POST",
        path: "/management/ingest",
        body: [
          { name: "date", type: "date", required: true },
        ],
        query: null,
      },
      {
        name: "Ingest All Data (Historical)",
        description:
          "Queue the full Market Watch ingest bundle for every calendar day from start_date through end_date inclusive.",
        help: "Runs asynchronously on Celery (returns 202 + request_id). The Management console polls GET /management/delayed-jobs/<request_id>/ with exponential backoff and shows the result in a popup. Each day uses the same per-step locks as single-day ingest and records scheduled-task runs so dependents can queue.",
        method: "POST",
        path: "/management/ingest-historical",
        pollDelayedJob: true,
        body: [
          { name: "start_date", type: "date", required: true },
          { name: "end_date", type: "date", required: true },
        ],
        query: null,
      },
    ],
    "Delayed Jobs": [
      {
        name: "Get Delayed Job Status",
        description:
          "Poll one operator delayed job by request_id until it leaves pending.",
        help: "Returns 202 while pending; 200 with status success or failed when finished. Prefer the automatic poller on historical ingest rather than calling this by hand.",
        method: "GET",
        path: "/management/delayed-jobs/{request_id}/",
        body: null,
        query: [
          { name: "request_id", type: "text", required: true, pathParam: true },
        ],
      },
    ],
    "Scheduled Tasks": [
      {
        name: "Generate Base Scheduled Task",
        description:
          "Upsert ScheduledTaskEvent rows from management/data_sources/scheduled_tasks.json.",
        help: "Run after editing scheduled_tasks.json (and after migrate) so the Tasks panel and dependency barrier use the new slots. Same idea as Generate Base Assets Data.",
        method: "POST",
        path: "/management/scheduled-tasks/generate-base",
        body: null,
        query: null,
      },
      {
        name: "List Scheduled Task Runs",
        description:
          "List stored ScheduledTaskRun records started on a Paris run date.",
        help: "When date is omitted, uses today's Paris calendar day. Optional event_id limits the list to one scheduled-task slot. The Tasks panel UI assembles slots separately; this endpoint is the DB run list only.",
        method: "GET",
        path: "/management/scheduled-task-runs",
        body: null,
        query: [
          { name: "date", type: "date", required: false },
          { name: "event_id", type: "number", required: false },
        ],
      },
      {
        name: "Run Scheduled Task",
        description:
          "Enqueue one scheduled-task slot so the worker runs it again.",
        help: "Clock-scheduled slots use their stored as-of lag. A slot that waits on other tasks needs reporting_date (the as-of those tasks already used). The Tasks panel Trigger button sends the same body.",
        method: "POST",
        path: "/management/scheduled-tasks/run",
        body: [
          { name: "event_id", type: "number", required: true },
          { name: "reporting_date", type: "date", required: false },
        ],
        query: null,
      },
    ],
  },
  marketData: {
    Asset: [
      {
        name: "Generate Base Assets Data",
        description: "Generate base assets data from the catalog JSON.",
        method: "POST",
        path: "/markets/asset/generate-base-assets-data",
        body: null,
        query: null,
      },
      {
        name: "Get Asset Names",
        description: "List asset short names stored in the database.",
        help: "Filters can be left empty to list all assets, or any dropdowns can be filled to narrow the list.",
        method: "GET",
        path: "/markets/asset/get-asset-names",
        body: null,
        query: [
          { name: "asset_class", type: "select", options: ASSET_CLASS_OPTIONS, required: false },
          { name: "asset_type", type: "select", options: ASSET_TYPE_OPTIONS, required: false },
          { name: "location", type: "select", options: LOCATION_OPTIONS, required: false },
          { name: "source", type: "select", options: PRICE_SOURCE_OPTIONS, required: false },
        ],
      },
      {
        name: "Get Asset Details",
        description: "Fetch one asset by short name.",
        method: "GET",
        path: "/markets/asset",
        body: null,
        query: [
          { name: "short_name", type: "select", optionsFrom: "assetShortNames", required: true },
        ],
      },
      {
        name: "Delete Asset",
        description: "Delete one asset by short name.",
        method: "DELETE",
        path: "/markets/asset",
        body: null,
        query: [
          { name: "short_name", type: "select", optionsFrom: "assetShortNames", required: true },
        ],
      },
    ],
    Prices: [
      {
        name: "Batch Ingest Market Prices",
        description: "Ingest historical prices for specific assets over target periods.",
        method: "POST",
        path: "/markets/prices/batch-ingest",
        bodyAsList: true,
        body: [
          { name: "data", type: "json", required: true, example: "[{\"short_name\": \"EURUSD\", \"start_date\": \"2024-01-01\", \"end_date\": \"2024-01-31\"}]" },
        ],
        query: null,
      },
      {
        name: "Get Market Price",
        description: "Get the market price for one asset on one date.",
        method: "GET",
        path: "/markets/prices",
        body: null,
        query: [
          { name: "date", type: "date", required: true },
          { name: "short_name", type: "select", optionsFrom: "assetShortNames", required: true },
        ],
      },
      {
        name: "List All Market Prices",
        description: "List every stored market price for a date.",
        method: "GET",
        path: "/markets/prices/list-all",
        body: null,
        query: [
          { name: "date", type: "date", required: true },
        ],
      },
      {
        name: "Bulk Update Assets Prices",
        description: "Manually patch prices for one or more assets. Logs is optional free text on each row.",
        method: "PATCH",
        path: "/markets/prices/bulk-update",
        bodyAsList: true,
        body: [
          { name: "data", type: "json", required: true, example: "[{\"short_name\": \"EURUSD\", \"date\": \"2024-01-01\", \"price\": 1.10, \"logs\": \"Manual update\"}]" },
        ],
        query: null,
      },
      {
        name: "Bulk Update Assets Prices from CSV",
        description: "Bulk update asset prices from an uploaded CSV file.",
        method: "POST",
        path: "/markets/prices/bulk-update-from-csv",
        body: [
          { name: "csv_file", type: "file", required: true },
        ],
        query: null,
      },
      {
        name: "Get Price Update Logs",
        description: "Inspect price update logs.",
        help: "Filters can be left empty for all logs, or Price Date and/or Short Name can be set to narrow the search.",
        method: "GET",
        path: "/markets/prices/get-price-update-logs",
        body: null,
        query: [
          { name: "price_date", type: "date", required: false },
          { name: "short_name", type: "select", optionsFrom: "assetShortNames", required: false },
        ],
      },
      {
        name: "Delete Market Prices",
        description: "Delete market prices by IDs.",
        help: "A comma-separated Ids list can be used for the prices to delete.",
        method: "DELETE",
        path: "/markets/prices",
        body: null,
        query: [
          { name: "ids", type: "text", required: false, placeholder: "Comma-separated IDs" },
        ],
      },
    ],
    Holiday: [
      {
        name: "Ingest Holidays",
        description: "Ingest holidays from configured sources.",
        help: "Filters can be left empty for the default ingest, or Date and/or Location can be set to restrict the scrape.",
        method: "POST",
        path: "/markets/holidays/ingest",
        body: [
          { name: "date", type: "date", required: false },
          { name: "location", type: "select", options: MAIN_COVERAGE_LOCATION_OPTIONS, required: false },
        ],
        query: null,
      },
      {
        name: "Get Holidays",
        description: "List stored holidays.",
        help: "Filters can be left empty to list all holidays, or Location, Year, and/or Months (comma-separated 1-12) can be set to narrow the list.",
        method: "GET",
        path: "/markets/holidays",
        body: null,
        query: [
          { name: "location", type: "select", options: MAIN_COVERAGE_LOCATION_OPTIONS, required: false },
          { name: "year", type: "number", required: false },
          {
            name: "months",
            type: "text",
            required: false,
            placeholder: "Comma-separated months (1-12)",
          },
        ],
      },
      {
        name: "Delete Holidays",
        description: "Delete holidays before a given date.",
        method: "DELETE",
        path: "/markets/holidays",
        body: null,
        query: [{ name: "date", type: "date", required: true }],
      },
    ],
    "Sector Analysis": [
      {
        name: "Get Sector Analysis",
        description:
          "Return stored subsector weight, return, contribution, and top movers for one US / FR / JP region on a trading day.",
        method: "GET",
        path: "/markets/sector-analysis",
        body: null,
        query: [
          { name: "date", type: "date", required: true },
          {
            name: "location",
            type: "select",
            options: MAIN_COVERAGE_LOCATION_OPTIONS,
            required: true,
          },
        ],
      },
      {
        name: "Generate Base Index Members",
        description:
          "Seed the Postgres index members from index_members.json (run once, then own the members in the DB).",
        method: "POST",
        path: "/markets/sector-analysis/generate-base-index-members",
        body: null,
        query: null,
      },
      {
        name: "Ingest Sector Analysis",
        description:
          "Scrape single-name closes and index weights, then store sector / subsector day moves for one trading day (SPX, CAC 40, Nikkei 225).",
        help: "Set Date for the trading day. Equity Index can be left empty to ingest all three indexes. Requires the index members to be seeded first.",
        method: "POST",
        path: "/markets/sector-analysis/ingest",
        body: [
          { name: "date", type: "date", required: true },
          {
            name: "equity_index",
            type: "select",
            options: ["SPX", "CAC40", "NIKKEI225"],
            required: false,
          },
        ],
        query: null,
      },
      {
        name: "Ingest Historical Sector Analysis",
        description:
          "Scrape single-name closes and index weights, then store sector / subsector day moves for every trading day in the window (SPX, CAC 40, Nikkei 225).",
        help: "Set Start Date and End Date for the inclusive window. Equity Index can be left empty to ingest all three indexes. Requires the index members to be seeded first.",
        method: "POST",
        path: "/markets/sector-analysis/ingest-historical",
        body: [
          { name: "start_date", type: "date", required: true },
          { name: "end_date", type: "date", required: true },
          {
            name: "equity_index",
            type: "select",
            options: ["SPX", "CAC40", "NIKKEI225"],
            required: false,
          },
        ],
        query: null,
      },
      {
        name: "Get Earnings Watchlist",
        description:
          "Return stored upcoming, current, and previous earnings for watchlist companies in one region, sorted by weight.",
        method: "GET",
        path: "/markets/earnings",
        body: null,
        query: [
          {
            name: "location",
            type: "select",
            options: MAIN_COVERAGE_LOCATION_OPTIONS,
            required: true,
          },
        ],
      },
      {
        name: "Ingest Earnings Watchlist",
        description:
          "Update upcoming / current / previous with T+1 roll, then refresh index weights.",
        help: "Equity Index can be left empty to ingest all three indexes.",
        method: "POST",
        path: "/markets/earnings/ingest",
        body: [
          {
            name: "equity_index",
            type: "select",
            options: ["SPX", "CAC40", "NIKKEI225"],
            required: false,
          },
        ],
        query: null,
      },
      {
        name: "Refresh Earnings Watchlist",
        description:
          "Update Yahoo upcoming estimates and index weights without rolling current/previous earnings.",
        help: "As Of can be left empty for the market-watch as-of date. Equity Index can be left empty to refresh all three indexes.",
        method: "POST",
        path: "/markets/earnings/refresh",
        body: [
          { name: "as_of", type: "date", required: false },
          {
            name: "equity_index",
            type: "select",
            options: ["SPX", "CAC40", "NIKKEI225"],
            required: false,
          },
        ],
        query: null,
      },
    ],
  },
  bondMarket: {
    "Bond Auctions": [
      {
        name: "Get Bond Auctions",
        description:
          "Return stored US / FR / JP bond auctions. Filter by location and an optional inclusive auction-date window.",
        method: "GET",
        path: "/bond-markets/bond-auctions",
        body: null,
        query: [
          {
            name: "location",
            type: "select",
            options: MAIN_COVERAGE_LOCATION_OPTIONS,
            required: false,
          },
          { name: "start_date", type: "date", required: false },
          { name: "end_date", type: "date", required: false },
        ],
      },
      {
        name: "Ingest Bond Auctions",
        description:
          "Scrape official US / FR / JP auction calendars and results for one auction day, then upsert stored auctions.",
        help: "Set Date for the auction day (Market Watch as-of by default). Location can be left empty to ingest all three countries.",
        method: "POST",
        path: "/bond-markets/bond-auctions/ingest",
        body: [
          { name: "date", type: "date", required: true },
          {
            name: "location",
            type: "select",
            options: MAIN_COVERAGE_LOCATION_OPTIONS,
            required: false,
          },
        ],
        query: null,
      },
      {
        name: "Ingest Historical Bond Auctions",
        description:
          "Scrape official US / FR / JP auction calendars and results over an inclusive auction-date window, then upsert stored auctions.",
        help: "Set Start Date and End Date for the inclusive window. Location can be left empty to ingest all three countries.",
        method: "POST",
        path: "/bond-markets/bond-auctions/ingest-historical",
        body: [
          { name: "start_date", type: "date", required: true },
          { name: "end_date", type: "date", required: true },
          {
            name: "location",
            type: "select",
            options: MAIN_COVERAGE_LOCATION_OPTIONS,
            required: false,
          },
        ],
        query: null,
      },
    ],
    "Bond Holders": [
      {
        name: "Get Bond Holders",
        description:
          "Return stored sovereign-debt holder amounts. Filter by location, instrument type, and an optional inclusive reference-date window.",
        method: "GET",
        path: "/bond-markets/bond-holders",
        body: null,
        query: [
          {
            name: "location",
            type: "select",
            options: MAIN_COVERAGE_LOCATION_OPTIONS,
            required: false,
          },
          {
            name: "instrument_type",
            type: "select",
            options: ["ALL", "BILL", "BOND"],
            required: false,
          },
          { name: "start_date", type: "date", required: false },
          { name: "end_date", type: "date", required: false },
        ],
      },
      {
        name: "Ingest Bond Holders",
        description:
          "Scrape official holder stocks for the quarter that contains the given date, then upsert them.",
        help: "Set Date inside the quarter to refresh. Location can be left empty to ingest all three countries.",
        method: "POST",
        path: "/bond-markets/bond-holders/ingest",
        body: [
          { name: "date", type: "date", required: true },
          {
            name: "location",
            type: "select",
            options: MAIN_COVERAGE_LOCATION_OPTIONS,
            required: false,
          },
        ],
        query: null,
      },
      {
        name: "Ingest Historical Bond Holders",
        description:
          "Scrape official holder stocks whose quarter-end falls in the inclusive window, then upsert them. Start Date 2000-01-01 backfills from 2000-Q1.",
        help: "Set Start Date and End Date. Location can be left empty to ingest all three countries.",
        method: "POST",
        path: "/bond-markets/bond-holders/ingest-historical",
        body: [
          { name: "start_date", type: "date", required: true },
          { name: "end_date", type: "date", required: true },
          {
            name: "location",
            type: "select",
            options: MAIN_COVERAGE_LOCATION_OPTIONS,
            required: false,
          },
        ],
        query: null,
      },
    ],
  },
  economicData: {
    Data: [
      {
        name: "Generate Base Economic Indicator Information",
        description: "Generate base economic indicator information from the catalog JSON.",
        method: "POST",
        path: "/economics/indicator/generate-base-information",
        body: null,
        query: null,
      },
      {
        name: "Ingest Latest Economic Data",
        description: "Ingest the latest value for every seeded economic indicator.",
        help: "Update Schedule can be left unchecked to skip schedule refresh, or ticked to also roll publication schedules after ingest.",
        method: "POST",
        path: "/economics/indicator/ingest",
        body: [
          { name: "update_schedule", type: "checkbox", required: false },
        ],
        query: null,
      },
      {
        name: "Ingest Economic Data",
        description:
          "Ingest indicators whose publication schedule falls on the given calendar day, then optionally roll those schedules.",
        help: "Use the Market Watch as-of / release day. Update Schedule defaults to on when omitted.",
        method: "POST",
        path: "/economics/indicator/ingest-for-day",
        body: [
          { name: "date", type: "date", required: true },
          { name: "update_schedule", type: "checkbox", required: false },
        ],
        query: null,
      },
      {
        name: "Ingest Historical Economic Data",
        description: "Ingest every available value whose period falls in the date window.",
        help: "Indicators can be left empty to ingest all indicators, or one or more names can be selected to restrict the run.",
        method: "POST",
        path: "/economics/indicator/ingest-historical",
        body: [
          { name: "start_date", type: "date", required: true },
          { name: "end_date", type: "date", required: true },
          {
            name: "indicators",
            type: "multiselect",
            optionsFrom: "indicatorNames",
            serialize: "json",
            required: false,
          },
        ],
        query: null,
      },
      {
        name: "Ingest Specific Economic Data",
        description: "Ingest specific periods for chosen indicators. Each row needs an indicator_name plus a periods list (e.g. 2024-01).",
        method: "POST",
        path: "/economics/indicator/ingest-specific",
        bodyAsList: true,
        body: [
          { name: "data", type: "json", required: true, example: "[{\"indicator_name\": \"France Consumer Confidence\", \"periods\": [\"2024-01\", \"2024-02\"]}]" },
        ],
        query: null,
      },
      {
        name: "Get Economic Data",
        description: "Fetch stored economic data points.",
        help: "Indicator Names can be left empty to get all indicators. A Period (e.g. 2024-01) can optionally be added to filter further.",
        method: "GET",
        path: "/economics/indicator",
        body: null,
        query: [
          {
            name: "indicator_names",
            type: "multiselect",
            optionsFrom: "indicatorNames",
            serialize: "repeat",
            required: false,
          },
          { name: "period", type: "text", required: false },
        ],
      },
      {
        name: "Get Economic Data Update Logs",
        description: "Inspect economic data update logs.",
        help: "Filters can be left empty for all logs, or Period and/or Ticker can be set to narrow the search.",
        method: "GET",
        path: "/economics/indicator/get-data-update-logs",
        body: null,
        query: [
          { name: "period", type: "date", required: false },
          { name: "ticker", type: "text", required: false, placeholder: "Indicator ticker" },
        ],
      },
      {
        name: "Delete Economic Data",
        description: "Delete economic data by IDs.",
        method: "DELETE",
        path: "/economics/indicator",
        body: null,
        query: [
          { name: "ids", type: "text", required: true, placeholder: "Comma-separated IDs" },
        ],
      },
    ],
    Schedule: [
      {
        name: "Update Publication Schedule",
        description: "Refresh publication schedules from source calendars.",
        help: "Indicator Names can be left empty to update every indicator, or one or more names can be selected to refresh only those schedules.",
        method: "POST",
        path: "/economics/schedule/update",
        body: [
          {
            name: "indicator_names",
            type: "multiselect",
            optionsFrom: "indicatorNames",
            serialize: "json",
            required: false,
          },
        ],
        query: null,
      },
      {
        name: "Run Monthly Publication Update",
        description:
          "Refresh indicators without an official release calendar (monthly update mode).",
        method: "POST",
        path: "/economics/indicator/monthly-publication-update",
        body: null,
        query: null,
      },
    ],
    "Industry Profitability": [
      {
        name: "Ingest Industry Profitability",
        description:
          "Scrape and upsert annual industry profitability tables for US, FR, and JP.",
        method: "POST",
        path: "/economics/industry-profitability/ingest",
        body: null,
        query: null,
      },
    ],
    "Trade Rankings": [
      {
        name: "Ingest Trade Rankings",
        description:
          "Scrape and upsert annual Top-N product and partner rankings plus product×partner cells for US, FR, and JP.",
        help: "Trade Type can be left empty to ingest both merchandise and energy. Full History can be left unchecked to refresh only recent years, or ticked to scrape the full kept history window.",
        method: "POST",
        path: "/economics/trade-rankings/ingest",
        body: [
          {
            name: "trade_type",
            type: "select",
            options: ["MERCHANDISE", "ENERGY"],
            required: false,
          },
          { name: "full_history", type: "checkbox", required: false },
        ],
        query: null,
      },
    ],
  },
  centralBankData: {
    Data: [
      {
        name: "List Central Bank Data",
        description: "List key-rate prints for one or more central banks.",
        help: "Central Banks can be left empty to list all central banks. A Date can optionally be set. Last Value can be ticked to keep only the latest print per series.",
        method: "GET",
        path: "/central-banks/data",
        body: null,
        query: [
          {
            name: "central_banks",
            type: "multiselect",
            optionsFrom: "centralBanks",
            serialize: "csv",
            required: false,
          },
          { name: "date", type: "date", required: false },
          { name: "last_value", type: "checkbox", required: false },
        ],
      },
      {
        name: "Ingest Central Bank Data",
        description: "Ingest key rates for chosen central banks and dates.",
        method: "POST",
        path: "/central-banks/data/ingest",
        bodyAsList: true,
        body: [
          { name: "data", type: "json", required: true, example: "[{\"central_bank\": \"FRB\", \"date\": \"2024-01-01\"}]" },
        ],
        query: null,
      },
      {
        name: "Delete Central Bank Data",
        description: "Delete central bank data using optional filters.",
        help: "At least one filter is required: date range, Central Banks, and/or Ids.",
        method: "DELETE",
        path: "/central-banks/data",
        body: null,
        query: [
          { name: "start_date", type: "date", required: false },
          { name: "end_date", type: "date", required: false },
          {
            name: "central_banks",
            type: "multiselect",
            optionsFrom: "centralBanks",
            serialize: "csv",
            required: false,
          },
          { name: "ids", type: "text", required: false, placeholder: "Comma-separated IDs" },
        ],
      },
    ],
    "STIR Futures Prices": [
      {
        name: "List STIR Futures Prices",
        description: "List STIR futures prices.",
        help: "Central Banks can be left empty to list all central banks. A Date can optionally be set.",
        method: "GET",
        path: "/central-banks/stir-futures",
        body: null,
        query: [
          {
            name: "central_banks",
            type: "multiselect",
            optionsFrom: "centralBanks",
            serialize: "csv",
            required: false,
          },
          { name: "date", type: "date", required: false },
        ],
      },
      {
        name: "Bulk Update STIR Futures Prices",
        description: "Manually patch STIR futures prices. Logs is optional on each row.",
        method: "PATCH",
        path: "/central-banks/stir-futures/bulk-update",
        bodyAsList: true,
        body: [
          {
            name: "data",
            type: "json",
            required: true,
            example: "[{\"date\": \"2024-01-01\", \"short_name\": \"ESTR3M\", \"maturity\": \"2024-03\", \"price\": 95.5, \"logs\": \"Manual update\"}]",
            nestedSelectOptions: { short_name: "stirFuturesShortNames" },
          },
        ],
        query: null,
      },
      {
        name: "Bulk Update STIR Futures Prices from CSV",
        description: "Bulk update STIR futures prices from an uploaded CSV.",
        method: "POST",
        path: "/central-banks/stir-futures/bulk-update-from-csv",
        body: [
          { name: "csv_file", type: "file", required: true },
        ],
        query: null,
      },
      {
        name: "Get Central Bank Probability Matrix",
        description: "Build the rate-path probability matrix for a date.",
        help: "Central Banks can be left empty to get all central banks, or specific ones can be selected.",
        method: "GET",
        path: "/central-banks/probability-matrix",
        body: null,
        query: [
          {
            name: "central_banks",
            type: "multiselect",
            optionsFrom: "centralBanks",
            serialize: "csv",
            required: false,
          },
          { name: "date", type: "date", required: true },
        ],
      },
      {
        name: "Delete STIR Futures Prices",
        description: "Delete STIR futures prices using optional filters.",
        help: "At least one filter is required: date range, Central Banks, and/or Ids.",
        method: "DELETE",
        path: "/central-banks/stir-futures",
        body: null,
        query: [
          { name: "start_date", type: "date", required: false },
          { name: "end_date", type: "date", required: false },
          {
            name: "central_banks",
            type: "multiselect",
            optionsFrom: "centralBanks",
            serialize: "csv",
            required: false,
          },
          { name: "ids", type: "text", required: false, placeholder: "Comma-separated IDs" },
        ],
      },
    ],
    "Meeting Dates": [
      {
        name: "Get Central Bank Meeting Dates",
        description: "List upcoming / retained meeting dates.",
        help: "Central Banks can be left empty to get all central banks, or specific ones can be selected.",
        method: "GET",
        path: "/central-banks/meeting-dates",
        body: null,
        query: [
          {
            name: "central_banks",
            type: "multiselect",
            optionsFrom: "centralBanks",
            serialize: "csv",
            required: false,
          },
        ],
      },
      {
        name: "Ingest Central Bank Meeting Dates",
        description: "Ingest meeting dates for all central banks.",
        method: "POST",
        path: "/central-banks/meeting-dates/ingest",
        body: null,
        query: null,
      },
    ],
  },
  marketAnalysis: {
    Recap: [
      {
        name: "Get Daily Recap",
        description: "Fetch the AI-generated financial news recap.",
        help: "Reporting Date can be left empty to load the latest saved recap, or a date can be set to fetch that reporting day.",
        method: "GET",
        path: "/analysis/daily-recap",
        body: null,
        query: [
          { name: "reporting_date", type: "date", required: false },
        ],
      },
      {
        name: "Generate Daily Recap",
        description: "Queue the daily recap pipeline on Celery and return 202 with a request_id.",
        help: "Force can be left unchecked to skip when a recap already exists, or ticked to regenerate anyway. On Friday, also attempts a weekly recap after the daily succeeds. If a matching job is already pending, returns that request_id with already_running true. Poll GET /management/delayed-jobs/<request_id>/ until the job leaves pending.",
        method: "POST",
        path: "/analysis/daily-recap/generate",
        pollDelayedJob: true,
        body: [
          { name: "reporting_date", type: "date", required: true },
          { name: "force", type: "checkbox", required: false },
        ],
        query: null,
      },
      {
        name: "Get Weekly Recap",
        description: "Fetch the AI-generated weekly market recap for the week ending on week_friday.",
        help: "week_friday must be a Friday. Unlocks on the calendar Saturday after that Friday. Returns 409 with missing session dates when daily recaps are incomplete.",
        method: "GET",
        path: "/analysis/weekly-recap",
        body: null,
        query: [
          { name: "week_friday", type: "date", required: true },
        ],
      },
      {
        name: "Generate Weekly Recap",
        description: "Queue the weekly market recap for the Mon–Fri week ending on week_friday.",
        help: "Requires a daily recap for every Mon–Fri session unless US, France, and Japan are all on holiday that day. If a matching job is already pending, returns that request_id with already_running true. Poll GET /management/delayed-jobs/<request_id>/ until the job leaves pending.",
        method: "POST",
        path: "/analysis/weekly-recap/generate",
        pollDelayedJob: true,
        body: [
          { name: "week_friday", type: "date", required: true },
        ],
        query: null,
      },
      {
        name: "Get Economic Recap",
        description: "Fetch a saved quarterly or yearly economic recap for the United States, France, or Japan.",
        help: "Leave year empty to load the newest saved recap for that country and horizon. Set year, and quarter when the horizon is quarterly, to load that period.",
        method: "GET",
        path: "/analysis/economic-recap",
        body: null,
        query: [
          {
            name: "location",
            type: "select",
            options: MAIN_COVERAGE_LOCATION_OPTIONS,
            required: true,
          },
          {
            name: "horizon",
            type: "select",
            options: ["quarterly", "yearly"],
            required: true,
          },
          { name: "year", type: "number", required: false },
          { name: "quarter", type: "number", required: false },
        ],
      },
      {
        name: "Generate Economic Recap",
        description: "Queue the economic recap for one finished quarter or year.",
        help: "Quarter is required for a quarterly recap and must be empty for a yearly recap. A period that has not ended is rejected. If a matching job is already pending, returns that request_id with already_running true. Poll GET /management/delayed-jobs/<request_id>/ until the job leaves pending.",
        method: "POST",
        path: "/analysis/economic-recap/generate",
        pollDelayedJob: true,
        body: [
          {
            name: "location",
            type: "select",
            options: MAIN_COVERAGE_LOCATION_OPTIONS,
            required: true,
          },
          {
            name: "horizon",
            type: "select",
            options: ["quarterly", "yearly"],
            required: true,
          },
          { name: "year", type: "number", required: true },
          { name: "quarter", type: "number", required: false },
        ],
        query: null,
      },
    ],
    "Cache & Chat": [
      {
        name: "Extract Article",
        description: "Scrape catalog news wraps for a reporting date.",
        help: "Source and Region can be left empty to scrape everything. Source can be set to limit to that source (all its regions), Region to limit to that region across sources, or both together.",
        method: "GET",
        path: "/analysis/article",
        body: null,
        query: [
          { name: "reporting_date", type: "date", required: true },
          {
            name: "source",
            type: "select",
            options: [
              "SWISSINFO_MARKET_WRAP",
              "THE_EDGE_GLOBAL_MARKETS",
              "CNBC_STOCK_MARKET_DAILY_RECAP",
              "NEWSQUAWK_US_MARKET_WRAP",
              "TBS_US_MARKETS",
              "BOURSIER_CLOTURE_PARIS",
              "ZONEBOURSE",
              "BOURSORAMA",
              "TOKYO_CLOSING_BELL",
              "TBS_JAPAN_MARKETS",
            ],
            required: false,
          },
          {
            name: "region",
            type: "select",
            options: ["GLOBAL", "US", "EU", "FR", "JP"],
            required: false,
          },
        ],
      },
      {
        name: "Article Analysis Cache",
        description: "Inspect same-day Redis-cached article digests (24h TTL).",
        help: "Filters can be left empty for the default listing. Reporting Date can be set to scope by day, and/or Source URL to inspect one cached article.",
        method: "GET",
        path: "/analysis/article-cache",
        body: null,
        query: [
          { name: "reporting_date", type: "date", required: false },
          { name: "source_url", type: "text", required: false },
        ],
      },
      {
        name: "Market Analysis Chat",
        description: "Q&A with the market-analysis agent. Prior turns are not collected in this form — send a standalone question.",
        method: "POST",
        path: "/analysis/chat",
        body: [
          { name: "question", type: "text", required: true },
        ],
        query: null,
      },
    ],
  },
};

