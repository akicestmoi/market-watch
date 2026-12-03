"""Static paths and ids for scheduled / delayed Celery task tracking."""

from enum import StrEnum
from pathlib import Path

SCHEDULED_TASKS_JSON: Path = (
    Path(__file__).resolve().parent.parent.parent
    / "data_sources"
    / "scheduled_tasks.json"
)


class DayIngestStepName(StrEnum):
    """Ordered steps in the Market Watch ingest bundle."""

    MARKET_PRICES = "market_prices"
    STIR = "stir"
    SECTOR_ANALYSIS = "sector_analysis"
    EARNINGS = "earnings"
    BOND_AUCTIONS = "bond_auctions"
    ECONOMICS = "economics"


# Morning T-1 event ids (day-ingest records these; morning analysis depends_on).
# Keep in sync with scheduled_tasks.json.
DAY_INGEST_EVENT_ID_BY_STEP_NAME: dict[DayIngestStepName, int] = {
    DayIngestStepName.MARKET_PRICES: 1,
    DayIngestStepName.STIR: 3,
    DayIngestStepName.BOND_AUCTIONS: 6,
    DayIngestStepName.SECTOR_ANALYSIS: 8,
    DayIngestStepName.EARNINGS: 10,
    DayIngestStepName.ECONOMICS: 13,
}

DEPENDENT_QUEUE_REDIS_KEY_TTL_SECONDS: int = 7 * 24 * 60 * 60
