"""Prior daily recaps injected as narrative memory for generation and chat."""

from datetime import date, timedelta
from typing import TypedDict

from django.db.models import QuerySet

from market_analysis.models import DailyRecapModel
from market_analysis.services.config import (
    PREVIOUS_RECAP_LIMIT,
    PREVIOUS_RECAP_LOOKBACK_DAYS,
)


class PreviousRecapContextEntry(TypedDict):
    """One prior daily recap used as narrative memory (not verified fact)."""

    reporting_date: str
    title: str
    main_summary: str
    us_summary: str
    eur_summary: str
    jp_summary: str
    additional_summary: str


def list_previous_daily_recaps(
    *,
    end_date: date,
    lookback_days: int = PREVIOUS_RECAP_LOOKBACK_DAYS,
    limit: int = PREVIOUS_RECAP_LIMIT,
    exclusive_end: bool = True,
) -> QuerySet[DailyRecapModel]:
    """
    Return recent daily recaps ending at 'end_date'.

    When 'exclusive_end' is True (generation), only dates strictly before
    'end_date' are returned. When False (chat), 'end_date' is included.
    """
    start_date: date = end_date - timedelta(days=lookback_days)
    daily_recaps: QuerySet[DailyRecapModel] = DailyRecapModel.objects.filter(
        reporting_date__gte=start_date,
    )
    if exclusive_end:
        daily_recaps = daily_recaps.filter(reporting_date__lt=end_date)
    else:
        daily_recaps = daily_recaps.filter(reporting_date__lte=end_date)
    return daily_recaps.order_by("-reporting_date")[:limit]


def list_previous_recap_context(
    *,
    before_date: date,
    lookback_days: int = PREVIOUS_RECAP_LOOKBACK_DAYS,
    limit: int = PREVIOUS_RECAP_LIMIT,
) -> list[PreviousRecapContextEntry]:
    """
    Return recent daily recaps strictly before 'before_date'.

    Used as narrative memory for continuity — not authoritative market facts.
    """
    return [
        PreviousRecapContextEntry(
            reporting_date=recap.reporting_date.isoformat(),
            title=recap.title,
            main_summary=recap.main_summary,
            us_summary=recap.us_summary,
            eur_summary=recap.eur_summary,
            jp_summary=recap.jp_summary,
            additional_summary=recap.additional_summary,
        )
        for recap in list_previous_daily_recaps(
            end_date=before_date,
            lookback_days=lookback_days,
            limit=limit,
            exclusive_end=True,
        )
    ]
