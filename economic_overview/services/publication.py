"""Update economic indicator publication schedules."""

import logging
from datetime import datetime
from typing import NamedTuple, Protocol

from django.db.models import QuerySet
from django.utils import timezone

from core.services.concurrency import map_concurrently
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicIndicatorInformationModel,
    IndicatorMeasureTypeChoices,
    PublicationScheduleModeChoices,
    ScheduleSyncStatusChoices,
)
from economic_overview.models.publication import PublicationScheduleModel
from economic_overview.services.config.common import ANNUAL_GDP_GROWTH_TICKER
from economic_overview.services.config.derived_publications import (
    DERIVED_SCHEDULE_CALENDAR_TECHNICAL_NAME_BY_TICKER,
    DERIVED_SCHEDULE_INPUT_TICKERS_BY_LOCATION_AND_TICKER,
    DERIVED_SCHEDULE_INPUT_TICKERS_BY_TICKER,
)
from economic_overview.services.scrapers.banque_de_france import (
    get_publication_dates_from_banque_de_france,
)
from economic_overview.services.scrapers.bea import get_publication_dates_from_bea
from economic_overview.services.scrapers.boj import get_publication_dates_from_boj
from economic_overview.services.scrapers.census import get_publication_dates_from_census
from economic_overview.services.scrapers.conference_board import (
    get_publication_dates_from_conference_board,
)
from economic_overview.services.scrapers.ecb import get_publication_dates_from_ecb
from economic_overview.services.scrapers.eurostat.publication_schedule import (
    get_publication_dates_from_eurostat,
)
from economic_overview.services.scrapers.fred import get_publication_dates_from_fred
from economic_overview.services.scrapers.imf import get_publication_dates_from_imf
from economic_overview.services.scrapers.insee import get_publication_dates_from_insee
from economic_overview.services.scrapers.ism import get_publication_dates_from_ism
from economic_overview.services.scrapers.jp_cabinet_office.publication_schedule import (
    get_publication_dates_from_japan_cabinet_office,
)
from economic_overview.services.scrapers.meti import get_publication_dates_from_meti
from economic_overview.services.scrapers.mlit import get_publication_dates_from_mlit
from economic_overview.services.scrapers.mof import get_publication_dates_from_mof
from economic_overview.services.scrapers.nahb import get_publication_dates_from_nahb
from economic_overview.services.scrapers.oecd import get_publication_dates_from_oecd
from economic_overview.services.scrapers.stat_of_jp import (
    get_publication_dates_from_stat_of_jp,
)
from economic_overview.services.scrapers.trading_economics import (
    get_publication_dates_from_trading_economics,
)
from economic_overview.services.scrapers.univ_michigan import (
    get_publication_dates_from_univ_michigan,
)
from economic_overview.services.scrapers.wid import get_publication_dates_from_wid

logger: logging.Logger = logging.getLogger(name=__name__)


class _PublicationScheduleLookup(NamedTuple):
    """Technical name + location for a source calendar scrape."""

    technical_name: str
    location: EconomicDataLocationChoices


class _PublicationScheduleScraper(Protocol):
    """Callable that scrapes publication datetimes for one economic data source."""

    def __call__(self, lookup: _PublicationScheduleLookup) -> list[datetime]:
        """Return scraped publication datetimes for 'lookup'."""
        ...


PUBLICATION_SOURCE_MAP: dict[
    EconomicDataSourceChoices,
    _PublicationScheduleScraper,
] = {
    EconomicDataSourceChoices.INSEE: (
        lambda lookup: get_publication_dates_from_insee(name=lookup.technical_name)
    ),
    EconomicDataSourceChoices.EUROSTAT: (
        lambda lookup: get_publication_dates_from_eurostat(name=lookup.technical_name)
    ),
    EconomicDataSourceChoices.FRED: (
        lambda lookup: get_publication_dates_from_fred(name=lookup.technical_name)
    ),
    EconomicDataSourceChoices.UNIV_MICHIGAN: (
        lambda lookup: get_publication_dates_from_univ_michigan(_=lookup.technical_name)
    ),
    EconomicDataSourceChoices.JP_CABINET_OFFICE: (
        lambda lookup: get_publication_dates_from_japan_cabinet_office(
            name=lookup.technical_name
        )
    ),
    EconomicDataSourceChoices.STAT_OF_JP: (
        lambda lookup: get_publication_dates_from_stat_of_jp(name=lookup.technical_name)
    ),
    EconomicDataSourceChoices.MLIT: (
        lambda lookup: get_publication_dates_from_mlit(_=lookup.technical_name)
    ),
    EconomicDataSourceChoices.METI: (
        lambda lookup: get_publication_dates_from_meti(name=lookup.technical_name)
    ),
    EconomicDataSourceChoices.BOJ: (
        lambda lookup: get_publication_dates_from_boj(name=lookup.technical_name)
    ),
    EconomicDataSourceChoices.MOF: (
        lambda lookup: get_publication_dates_from_mof(name=lookup.technical_name)
    ),
    EconomicDataSourceChoices.ECB: (
        lambda lookup: get_publication_dates_from_ecb(_=lookup.technical_name)
    ),
    EconomicDataSourceChoices.IMF: (
        lambda lookup: get_publication_dates_from_imf(name=lookup.technical_name)
    ),
    EconomicDataSourceChoices.OECD: (
        lambda lookup: get_publication_dates_from_oecd(name=lookup.technical_name)
    ),
    EconomicDataSourceChoices.BANQUE_DE_FRANCE: (
        lambda lookup: get_publication_dates_from_banque_de_france(
            name=lookup.technical_name
        )
    ),
    EconomicDataSourceChoices.BEA: (
        lambda lookup: get_publication_dates_from_bea(name=lookup.technical_name)
    ),
    EconomicDataSourceChoices.NAHB: (
        lambda lookup: get_publication_dates_from_nahb(_=lookup.technical_name)
    ),
    EconomicDataSourceChoices.ISM: (
        lambda lookup: get_publication_dates_from_ism(name=lookup.technical_name)
    ),
    EconomicDataSourceChoices.CONFERENCE_BOARD: (
        lambda lookup: get_publication_dates_from_conference_board(
            _=lookup.technical_name
        )
    ),
    EconomicDataSourceChoices.CENSUS: (
        lambda lookup: get_publication_dates_from_census(name=lookup.technical_name)
    ),
    EconomicDataSourceChoices.TRADING_ECONOMICS: (
        lambda lookup: get_publication_dates_from_trading_economics(
            name=lookup.technical_name,
            location=lookup.location,
        )
    ),
    EconomicDataSourceChoices.WID: (
        lambda lookup: get_publication_dates_from_wid(_=lookup.technical_name)
    ),
}


def _list_derived_schedule_input_tickers(
    indicator: EconomicIndicatorInformationModel,
) -> list[str]:
    """Return same-location input tickers that gate a derived indicator's schedule."""
    if indicator.ticker == ANNUAL_GDP_GROWTH_TICKER:
        real_gdp: EconomicIndicatorInformationModel | None = (
            EconomicIndicatorInformationModel.objects.filter(
                location=indicator.location,
                series_label="Real GDP",
                is_hidden=False,
            )
            .order_by("id")
            .first()
        )
        return [real_gdp.ticker] if real_gdp is not None else []
    # Same ticker can mean different inputs per location (e.g. US vs JP debt ratio).
    location_inputs: list[str] | None = (
        DERIVED_SCHEDULE_INPUT_TICKERS_BY_LOCATION_AND_TICKER.get(
            indicator.location, {}
        ).get(indicator.ticker)
    )
    if location_inputs is not None:
        return list(location_inputs)
    return list(DERIVED_SCHEDULE_INPUT_TICKERS_BY_TICKER.get(indicator.ticker, []))


def _get_derived_publication_dates_from_inputs(
    indicator: EconomicIndicatorInformationModel,
) -> list[datetime]:
    """Build upcoming derived slots as the max (latest) among input schedules.

    A derived value is only available once every input for that period has
    landed, so each schedule slot uses the latest input release time.
    """
    input_tickers: list[str] = _list_derived_schedule_input_tickers(indicator=indicator)
    if not input_tickers:
        return []

    input_schedules: list[PublicationScheduleModel] = list(
        PublicationScheduleModel.objects.filter(
            indicator__location=indicator.location,
            indicator__ticker__in=input_tickers,
        )
        .select_related("indicator")
        .order_by("indicator_id")
    )
    # Usage of dict: one schedule per input ticker (duplicates share a ticker).
    input_schedule_by_ticker: dict[str, PublicationScheduleModel] = {}
    for input_schedule in input_schedules:
        input_schedule_by_ticker.setdefault(
            input_schedule.indicator.ticker, input_schedule
        )
    if set(input_schedule_by_ticker) != set(input_tickers):
        logger.warning(
            msg="Derived schedule inputs incomplete for "
            f"{indicator.full_name}: need {input_tickers}",
        )
        return []

    current_candidates: list[datetime] = []
    next_candidates: list[datetime] = []
    for input_ticker in input_tickers:
        input_schedule: PublicationScheduleModel = input_schedule_by_ticker[
            input_ticker
        ]
        if input_schedule.current_publication_date is not None:
            current_candidates.append(input_schedule.current_publication_date)
        if input_schedule.next_publication_date is not None:
            next_candidates.append(input_schedule.next_publication_date)

    # Require a current slot from every input before publishing a derived current.
    if len(current_candidates) != len(input_tickers):
        return []

    upcoming: list[datetime] = [max(current_candidates)]
    if len(next_candidates) == len(input_tickers):
        upcoming.append(max(next_candidates))
    upcoming.sort()
    return upcoming


def _does_indicator_use_derived_publication_schedule(
    indicator: EconomicIndicatorInformationModel,
) -> bool:
    """Return True when this indicator's release slots come from input schedules."""
    return indicator.measure_type == IndicatorMeasureTypeChoices.DERIVED.value or (
        indicator.ticker in DERIVED_SCHEDULE_INPUT_TICKERS_BY_TICKER
        or indicator.ticker == ANNUAL_GDP_GROWTH_TICKER
        or indicator.ticker
        in DERIVED_SCHEDULE_INPUT_TICKERS_BY_LOCATION_AND_TICKER.get(
            indicator.location, {}
        )
        or indicator.ticker in DERIVED_SCHEDULE_CALENDAR_TECHNICAL_NAME_BY_TICKER
    )


def _fetch_upcoming_publication_dates_for_indicator(
    indicator: EconomicIndicatorInformationModel,
) -> list[datetime]:
    """Scrape upcoming publication datetimes for one indicator."""
    if _does_indicator_use_derived_publication_schedule(
        indicator=indicator
    ) and _list_derived_schedule_input_tickers(indicator=indicator):
        derived_dates: list[datetime] = _get_derived_publication_dates_from_inputs(
            indicator=indicator
        )
        if derived_dates:
            return derived_dates
    publication_function: _PublicationScheduleScraper | None = (
        PUBLICATION_SOURCE_MAP.get(EconomicDataSourceChoices(value=indicator.source))
    )
    if not publication_function:
        raise ValueError(
            f"Publication function not found for indicator: {indicator.full_name}"
        )
    calendar_technical_name: str = (
        DERIVED_SCHEDULE_CALENDAR_TECHNICAL_NAME_BY_TICKER.get(indicator.ticker)
        or indicator.technical_name
    )
    return publication_function(
        _PublicationScheduleLookup(
            technical_name=calendar_technical_name,
            location=EconomicDataLocationChoices(value=indicator.location),
        )
    )


def _set_schedule_sync_status(
    *,
    indicator: EconomicIndicatorInformationModel,
    schedule_sync_status: ScheduleSyncStatusChoices,
) -> None:
    """Persist 'schedule_sync_status' when it differs from the stored value."""
    if indicator.schedule_sync_status == schedule_sync_status.value:
        return
    indicator.schedule_sync_status = schedule_sync_status.value
    indicator.save(update_fields=["schedule_sync_status"])


def _roll_publication_schedule_forward(
    publication_schedule: PublicationScheduleModel,
    next_publication_dates: list[datetime],
) -> None:
    """Roll previous / current / next slots forward from scraped upcoming dates."""
    publication_schedule.previous_publication_date = (
        publication_schedule.current_publication_date
    )
    # Upcoming dates are earliest-first; index 0 becomes the new current.
    publication_schedule.current_publication_date = next_publication_dates[0]
    # Index 1 is the following slot (next), when the source returned more than one date.
    publication_schedule.next_publication_date = (
        next_publication_dates[1] if len(next_publication_dates) > 1 else None
    )
    publication_schedule.save()
    _set_schedule_sync_status(
        indicator=publication_schedule.indicator,
        schedule_sync_status=ScheduleSyncStatusChoices.SYNCED,
    )


class _PublicationScheduleScrapeTarget(NamedTuple):
    """Publication schedule that needs a calendar scrape before rolling forward."""

    indicator: EconomicIndicatorInformationModel
    publication_schedule: PublicationScheduleModel


class _PublicationScheduleScrapeBatch(NamedTuple):
    """Schedules to scrape and indicator names skipped without a scrape."""

    scrape_targets: list[_PublicationScheduleScrapeTarget]
    schedules_not_updated: list[str]


def _list_publication_schedule_scrape_targets(
    indicators: list[EconomicIndicatorInformationModel],
) -> _PublicationScheduleScrapeBatch:
    """Pick schedules that need a scrape; return those targets and skip names."""
    scrape_targets: list[_PublicationScheduleScrapeTarget] = []
    schedules_not_updated: list[str] = []
    for indicator in indicators:
        logger.info(
            msg=f"Updating publication schedule for indicator: {indicator.full_name}"
        )
        if (
            indicator.publication_schedule_mode
            == PublicationScheduleModeChoices.MONTHLY_UPDATE.value
        ):
            logger.info(
                "Skipping calendar scrape for monthly-update indicator: %s",
                indicator.full_name,
            )
            _set_schedule_sync_status(
                indicator=indicator,
                schedule_sync_status=ScheduleSyncStatusChoices.NOT_SCHEDULED,
            )
            continue
        publication_schedule, _created = PublicationScheduleModel.objects.get_or_create(
            indicator=indicator
        )
        if (
            publication_schedule.current_publication_date
            and publication_schedule.current_publication_date > timezone.now()
        ):
            logger.info(
                msg=f"Current publication date for indicator: {
                    indicator.full_name
                } is not reached. Skipping update.",
            )
            _set_schedule_sync_status(
                indicator=indicator,
                schedule_sync_status=ScheduleSyncStatusChoices.SYNCED,
            )
            schedules_not_updated.append(indicator.full_name)
            continue
        scrape_targets.append(
            _PublicationScheduleScrapeTarget(
                indicator=indicator,
                publication_schedule=publication_schedule,
            )
        )
    return _PublicationScheduleScrapeBatch(
        scrape_targets=scrape_targets,
        schedules_not_updated=schedules_not_updated,
    )


def _fetch_upcoming_publication_dates_for_target(
    scrape_target: _PublicationScheduleScrapeTarget,
) -> list[datetime] | None:
    """Scrape upcoming dates for one prepared schedule target.

    Returns None when the scrape raises so the caller can mark the indicator as
    not updated without aborting the batch.
    """
    try:
        return _fetch_upcoming_publication_dates_for_indicator(
            indicator=scrape_target.indicator
        )
    except Exception:
        logger.exception(
            "Failed to update publication schedule for indicator: %s",
            scrape_target.indicator.full_name,
        )
        return None


def _update_publication_schedules_for_indicators(
    indicators: list[EconomicIndicatorInformationModel],
) -> list[str]:
    """Scrape calendar dates concurrently, then roll schedules on this thread."""
    scrape_batch: _PublicationScheduleScrapeBatch = (
        _list_publication_schedule_scrape_targets(indicators=indicators)
    )
    scrape_targets: list[_PublicationScheduleScrapeTarget] = scrape_batch.scrape_targets
    schedules_not_updated: list[str] = scrape_batch.schedules_not_updated
    scraped_publication_dates: list[list[datetime] | None] = map_concurrently(
        function=_fetch_upcoming_publication_dates_for_target,
        items=scrape_targets,
    )
    for scrape_target, next_publication_dates in zip(
        scrape_targets, scraped_publication_dates, strict=True
    ):
        if next_publication_dates is None:
            _set_schedule_sync_status(
                indicator=scrape_target.indicator,
                schedule_sync_status=ScheduleSyncStatusChoices.NOT_SYNCED,
            )
            schedules_not_updated.append(scrape_target.indicator.full_name)
            continue
        if not next_publication_dates:
            logger.warning(
                msg=f"No publication dates found for indicator: {
                    scrape_target.indicator.full_name
                }",
            )
            _set_schedule_sync_status(
                indicator=scrape_target.indicator,
                schedule_sync_status=ScheduleSyncStatusChoices.NOT_SYNCED,
            )
            schedules_not_updated.append(scrape_target.indicator.full_name)
            continue
        _roll_publication_schedule_forward(
            publication_schedule=scrape_target.publication_schedule,
            next_publication_dates=next_publication_dates,
        )
    return schedules_not_updated


def update_publication_schedules(
    indicators: (
        list[EconomicIndicatorInformationModel]
        | QuerySet[EconomicIndicatorInformationModel]
    ),
) -> list[str]:
    """Update publication schedules.

    Returns names of indicators whose schedules were skipped or failed.
    One indicator failure does not abort the rest of the batch.
    Derived indicators are updated after sourced ones so input schedules exist.
    """
    indicator_list: list[EconomicIndicatorInformationModel] = list(indicators)
    sourced_indicators: list[EconomicIndicatorInformationModel] = [
        indicator
        for indicator in indicator_list
        if not _does_indicator_use_derived_publication_schedule(indicator=indicator)
    ]
    derived_indicators: list[EconomicIndicatorInformationModel] = [
        indicator
        for indicator in indicator_list
        if _does_indicator_use_derived_publication_schedule(indicator=indicator)
    ]
    sourced_schedules_not_updated: list[str] = (
        _update_publication_schedules_for_indicators(indicators=sourced_indicators)
    )
    derived_schedules_not_updated: list[str] = (
        _update_publication_schedules_for_indicators(indicators=derived_indicators)
    )
    return sourced_schedules_not_updated + derived_schedules_not_updated
