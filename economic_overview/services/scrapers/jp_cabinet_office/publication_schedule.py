"""Cabinet Office publication dates via the e-Stat release calendar."""

from datetime import datetime

from cachetools.func import ttl_cache

from core.services.cache import CACHE_MAXSIZE, CACHE_TTL_SECONDS
from economic_overview.services.scrapers.stat_of_jp import (
    get_publication_dates_from_estat_for_technical_name,
)


@ttl_cache(maxsize=CACHE_MAXSIZE, ttl=CACHE_TTL_SECONDS)
def get_publication_dates_from_japan_cabinet_office(name: str) -> list[datetime]:
    """Get upcoming Cabinet Office dates from the e-Stat release calendar.

    GDP flash, machinery orders, and consumer confidence are listed there.
    SDDS Plus GGO / GGD / COFOG and annual SNA tables have no dated e-Stat
    slots in the lookahead window, so those names still return empty.
    """
    return get_publication_dates_from_estat_for_technical_name(name=name)
