"""Monthly calendar-less economic indicator refresh."""

import logging
from datetime import date
from typing import TypedDict

from django.db.models import QuerySet

from core.models import OperationOutcomeChoices
from core.services.calendar import get_local_today
from economic_overview.models.economic_indicators import (
    EconomicIndicatorInformationModel,
    PublicationScheduleModeChoices,
)
from economic_overview.services.economic_data.ingest import ingest_economic_data

logger: logging.Logger = logging.getLogger(name=__name__)


def _get_monthly_update_indicators() -> QuerySet[EconomicIndicatorInformationModel]:
    """Return non-hidden indicators tagged for monthly calendar-less updates."""
    return EconomicIndicatorInformationModel.objects.filter(
        publication_schedule_mode=PublicationScheduleModeChoices.MONTHLY_UPDATE,
        is_hidden=False,
    ).order_by("id")


class MonthlyUpdateIndicatorResult(TypedDict):
    """Per-indicator result from a monthly publication-update run."""

    name: str
    status: OperationOutcomeChoices


class MonthlyUpdateReport(TypedDict):
    """Summary returned by the monthly publication-update Celery task."""

    as_of: str
    status: OperationOutcomeChoices
    message: str
    checked: int
    updated: list[str]
    failed: list[str]
    results: list[MonthlyUpdateIndicatorResult]


def _build_monthly_update_skip_report(reference_date: date) -> MonthlyUpdateReport:
    """Return the skip report when the run is not on calendar day 1."""
    message: str = (
        f"Skipped: {reference_date.isoformat()} is not the first calendar day "
        f"of the month."
    )
    logger.info(msg=message)
    return MonthlyUpdateReport(
        as_of=reference_date.isoformat(),
        status=OperationOutcomeChoices.SKIPPED,
        message=message,
        checked=0,
        updated=[],
        failed=[],
        results=[],
    )


def _build_monthly_update_report_from_ingest(
    *,
    reference_date: date,
    indicators: list[EconomicIndicatorInformationModel],
    not_updated: set[str],
) -> MonthlyUpdateReport:
    """Assemble the monthly update report from ingest success and failure names."""
    results: list[MonthlyUpdateIndicatorResult] = []
    updated: list[str] = []
    failed: list[str] = []
    for indicator in indicators:
        if indicator.full_name in not_updated:
            failed.append(indicator.full_name)
            results.append(
                MonthlyUpdateIndicatorResult(
                    name=indicator.full_name,
                    status=OperationOutcomeChoices.ERROR,
                )
            )
        else:
            updated.append(indicator.full_name)
            results.append(
                MonthlyUpdateIndicatorResult(
                    name=indicator.full_name,
                    status=OperationOutcomeChoices.SUCCESS,
                )
            )
    message: str = (
        f"Checked {len(indicators)} indicator(s): "
        f"{len(updated)} updated, {len(failed)} failed."
    )
    logger.info(msg=message)
    return MonthlyUpdateReport(
        as_of=reference_date.isoformat(),
        status=(
            OperationOutcomeChoices.PARTIAL
            if failed
            else OperationOutcomeChoices.SUCCESS
        ),
        message=message,
        checked=len(indicators),
        updated=updated,
        failed=failed,
        results=results,
    )


def run_monthly_publication_update(
    *,
    as_of: date | None = None,
    force: bool = False,
) -> MonthlyUpdateReport:
    """Update indicators tagged for monthly calendar-less refresh.

    Normally only runs on calendar day 1. Pass 'force=True' to run on any day
    (manual runs and tests).
    """
    reference_date: date = as_of if as_of is not None else get_local_today()
    if not force and reference_date.day != 1:
        return _build_monthly_update_skip_report(reference_date=reference_date)

    indicators: list[EconomicIndicatorInformationModel] = list(
        _get_monthly_update_indicators()
    )
    not_updated: set[str] = set(
        ingest_economic_data(
            indicators=indicators,
            use_frequency_lookback=False,
        )
    )
    return _build_monthly_update_report_from_ingest(
        reference_date=reference_date,
        indicators=indicators,
        not_updated=not_updated,
    )
