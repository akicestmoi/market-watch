"""Build central-bank recap payloads for the visualization UI."""

import logging
from datetime import date, datetime
from typing import NamedTuple, TypedDict

from pydantic import TypeAdapter

from central_banks_overview.models import CentralBankChoices
from central_banks_overview.services.central_banks_data import get_central_bank_data
from central_banks_overview.services.central_banks_meetings import (
    get_central_bank_next_meeting_date,
)
from central_banks_overview.services.probability_inference.common import (
    CentralBankProbabilityMatrix,
    ProbabilitiesByStep,
)
from central_banks_overview.services.probability_inference.output_probability_matrix import (
    calculate_probability_changes,
    get_central_bank_effective_rate,
    get_central_bank_probability_matrices,
    get_fall_back_rate,
)
from core.models import LocationChoices
from core.services.calculations.time_series import (
    ValueChangeType,
    calculate_value_change,
)
from core.services.calendar import convert_to_display_timezone
from data_visualization.services.cache import (
    VisualizationPageCacheName,
    get_cached_visualization_page,
    set_cached_visualization_page,
)
from data_visualization.services.economic_recap.display_modes import (
    get_lookback_period_for_mode_change,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataModel,
    EconomicDataSubcategoryChoices,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class CentralBankRecapFigure(TypedDict):
    """Central bank data item."""

    label: str
    value: str


class CentralBankRecapPagePayload(TypedDict):
    """One central bank block in the central banks recap template context."""

    display_name: str
    data: list[CentralBankRecapFigure]
    probability_matrix: CentralBankProbabilityMatrix | None
    probability_change_matrix: CentralBankProbabilityMatrix | None


class CentralBanksRecapCachedPayload(TypedDict):
    """Redis-serializable central banks recap page data without error messages."""

    # Usage of dict: keys are CentralBankChoices wire codes; values are one bank's page block.
    central_banks_data: dict[str, CentralBankRecapPagePayload]


class CentralBanksRecapPageResult(NamedTuple):
    """Live or cached central banks recap page payload plus validation errors."""

    payload: CentralBanksRecapCachedPayload
    # Usage of dict: keys are form field names or '{bank}_*' scrape error keys.
    errors: dict[str, str]


_CENTRAL_BANKS_RECAP_PAGE_ADAPTER: TypeAdapter[CentralBanksRecapCachedPayload] = (
    TypeAdapter[CentralBanksRecapCachedPayload](type=CentralBanksRecapCachedPayload)
)


class _InflationRateValue(TypedDict):
    """Latest YoY inflation rate and the period it refers to."""

    yoy_pct: float
    period: date


def _format_inflation_rate_display(
    inflation_rate: _InflationRateValue | None,
) -> str:
    """Format YoY inflation as '0.9 % (Sep 26)', or '-' when unavailable."""
    if inflation_rate is None:
        return "-"
    period: date = inflation_rate["period"]
    return (
        f"{inflation_rate['yoy_pct']:.1f} % "
        f"({period.strftime(format='%b')} {period.strftime(format='%y')})"
    )


def _get_latest_yoy_inflation_rate(
    location: LocationChoices,
) -> _InflationRateValue | None:
    """Compute latest monthly YoY % from stored inflation index levels.

    Needs the latest value and the same calendar month one year earlier.
    """
    indicator: EconomicIndicatorInformationModel | None = (
        EconomicIndicatorInformationModel.objects.filter(
            location=location,
            category=EconomicDataCategoryChoices.HOUSEHOLD,
            subcategory=EconomicDataSubcategoryChoices.PRICES,
            series_label="Consumer Price Index",
        ).first()
    )
    if indicator is None:
        return None
    if indicator.frequency != EconomicPublicationFrequencyChoices.MONTHLY.value:
        return None

    latest: EconomicDataModel | None = (
        EconomicDataModel.objects.filter(
            indicator=indicator,
            period__isnull=False,
            data_value__isnull=False,
        )
        .order_by("-period")
        .first()
    )
    if latest is None or latest.period is None or latest.data_value is None:
        return None

    prior_period: date | None = get_lookback_period_for_mode_change(
        period=latest.period,
        frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        mode=IndicatorDisplayModeChoices.ANNUAL,
    )
    if prior_period is None:
        return None
    prior_economic_data: EconomicDataModel | None = EconomicDataModel.objects.filter(
        indicator=indicator,
        period=prior_period,
        data_value__isnull=False,
    ).first()
    if prior_economic_data is None or prior_economic_data.data_value is None:
        return None

    yoy_pct: float | None = calculate_value_change(
        current=latest.data_value,
        previous=prior_economic_data.data_value,
        value_change_type=ValueChangeType.PERCENT,
    )
    if yoy_pct is None:
        return None
    return _InflationRateValue(yoy_pct=yoy_pct, period=latest.period)


def _format_central_bank_next_meeting_figure_value(
    next_meeting_date: datetime | None,
) -> str:
    """Format the next meeting date for recap display, or 'N/A' when unknown."""
    if next_meeting_date is None:
        return "N/A"
    return convert_to_display_timezone(value=next_meeting_date).strftime(
        format="%Y-%m-%d"
    )


def _list_central_bank_recap_inflation_figures(
    central_bank: CentralBankChoices,
) -> list[CentralBankRecapFigure]:
    """Return location-specific YoY inflation recap figures for one central bank."""
    inflation_figures: list[CentralBankRecapFigure]
    match central_bank:
        case CentralBankChoices.FRB:
            us_inflation: str = _format_inflation_rate_display(
                inflation_rate=_get_latest_yoy_inflation_rate(
                    location=LocationChoices.US
                )
            )
            inflation_figures = [
                CentralBankRecapFigure(label="US Inflation Rate", value=us_inflation),
            ]
        case CentralBankChoices.BOJ:
            japan_inflation: str = _format_inflation_rate_display(
                inflation_rate=_get_latest_yoy_inflation_rate(
                    location=LocationChoices.JP
                )
            )
            inflation_figures = [
                CentralBankRecapFigure(
                    label="Japan Inflation Rate", value=japan_inflation
                ),
            ]
        case CentralBankChoices.ECB:
            france_inflation: str = _format_inflation_rate_display(
                inflation_rate=_get_latest_yoy_inflation_rate(
                    location=LocationChoices.FR
                )
            )
            eurozone_inflation: str = _format_inflation_rate_display(
                inflation_rate=_get_latest_yoy_inflation_rate(
                    location=LocationChoices.EU
                )
            )
            inflation_figures = [
                CentralBankRecapFigure(
                    label="France Inflation Rate", value=france_inflation
                ),
                CentralBankRecapFigure(
                    label="Eurozone Inflation Rate", value=eurozone_inflation
                ),
            ]
    return inflation_figures


def list_central_bank_recap_figures(
    central_bank: CentralBankChoices, reference_date: date
) -> list[CentralBankRecapFigure]:
    """Return rate / next-meeting summary figures for one central bank.

    'Next Meeting' always uses the Market Watch as-of date.
    """
    effective_rate: float | None = get_central_bank_effective_rate(
        central_bank=central_bank,
        target_date=reference_date,
    )
    if effective_rate is None:
        logger.warning(
            msg=(
                f"No effective rate found for {central_bank} on {reference_date}. "
                "Using fall back rate."
            ),
        )
        effective_rate = get_fall_back_rate(
            central_bank=central_bank,
            target_date=reference_date,
        )
    next_meeting_figure_value: str = _format_central_bank_next_meeting_figure_value(
        next_meeting_date=get_central_bank_next_meeting_date(
            central_bank=central_bank,
        )
    )
    key_rate_figures: list[CentralBankRecapFigure] = [
        CentralBankRecapFigure(
            label=key_rate.full_name,
            value=(f"{key_rate.value} %" if key_rate.value is not None else "N/A"),
        )
        for key_rate in get_central_bank_data(
            central_banks=[central_bank], last_value=True
        )
    ]

    base_data: list[CentralBankRecapFigure] = [
        CentralBankRecapFigure(
            label="Effective Rate",
            value=f"{effective_rate} %",
        ),
        *key_rate_figures,
        CentralBankRecapFigure(label="Next Meeting", value=next_meeting_figure_value),
    ]
    return base_data + _list_central_bank_recap_inflation_figures(
        central_bank=central_bank
    )


def get_formatted_probability_matrix_for_central_bank(
    central_bank: CentralBankChoices,
    reference_date: date,
    meeting_dates_override: list[datetime] | None = None,
) -> CentralBankProbabilityMatrix | None:
    """Get formatted probability matrix for a central bank."""
    meeting_dates_override_dict: dict[CentralBankChoices, list[datetime]] = (
        {central_bank: meeting_dates_override} if meeting_dates_override else {}
    )

    cb_probability_matrices: list[CentralBankProbabilityMatrix] = (
        get_central_bank_probability_matrices(
            target_date=reference_date,
            central_banks=[central_bank],
            meeting_dates_override=meeting_dates_override_dict,
        )
    )
    for prob_matrix in cb_probability_matrices:
        if prob_matrix["central_bank"] == central_bank:
            probability_matrix: list[ProbabilitiesByStep] = prob_matrix[
                "probability_matrix"
            ]
            is_empty: bool = not probability_matrix or all(
                not entry.get("probabilities", []) for entry in probability_matrix
            )
            if is_empty:
                return CentralBankProbabilityMatrix(
                    central_bank=prob_matrix["central_bank"],
                    meeting_dates=prob_matrix["meeting_dates"],
                    probability_matrix=[],
                )
            sorted_probability_matrix: list[ProbabilitiesByStep] = sorted(
                probability_matrix,
                key=lambda step: step["expected_rate_step"],
            )
            return CentralBankProbabilityMatrix(
                central_bank=prob_matrix["central_bank"],
                meeting_dates=prob_matrix["meeting_dates"],
                probability_matrix=sorted_probability_matrix,
            )


def _recalculate_previous_probability_matrix(
    central_bank: CentralBankChoices,
    previous_date: date,
    meeting_dates_override: list[date],
) -> CentralBankProbabilityMatrix | None:
    """Recalculate previous probability matrix using meeting dates override."""
    meeting_dates_as_datetime: list[datetime] = [
        datetime.combine(date=meeting_date, time=datetime.min.time())
        for meeting_date in meeting_dates_override
    ]
    return get_formatted_probability_matrix_for_central_bank(
        central_bank=central_bank,
        reference_date=previous_date,
        meeting_dates_override=meeting_dates_as_datetime,
    )


def _align_previous_probability_matrix_for_changes(
    *,
    probability_matrix: CentralBankProbabilityMatrix,
    previous_probability_matrix: CentralBankProbabilityMatrix | None,
    previous_date: date | None,
) -> CentralBankProbabilityMatrix | None:
    """Recalculate the previous matrix on current meeting dates when possible."""
    # Recalculate previous matrix using current meeting dates to ensure alignment.
    # This handles cases where meeting dates change after a meeting occurs.
    current_meeting_dates: list[date] = probability_matrix["meeting_dates"]
    central_bank: CentralBankChoices = probability_matrix["central_bank"]
    if previous_date and current_meeting_dates:
        return _recalculate_previous_probability_matrix(
            central_bank=central_bank,
            previous_date=previous_date,
            meeting_dates_override=current_meeting_dates,
        )
    return previous_probability_matrix


def _is_probability_matrix_steps_empty(
    probability_matrix: CentralBankProbabilityMatrix,
) -> bool:
    """Return whether a formatted probability matrix has no probability steps."""
    steps: list[ProbabilitiesByStep] = probability_matrix.get("probability_matrix", [])
    return not steps


def get_formatted_probability_matrix_changes(
    probability_matrix: CentralBankProbabilityMatrix | None,
    previous_probability_matrix: CentralBankProbabilityMatrix | None,
    previous_date: date | None = None,
) -> CentralBankProbabilityMatrix | None:
    """Get formatted probability change matrix.

    When comparing matrices, the previous probability matrix is recalculated
    using the current meeting dates to ensure proper alignment, especially
    when a meeting has occurred and the meeting dates list has changed.

    The 'previous_probability_matrix' may have old meeting dates,
    in which case we need to recalculate it using the 'previous_date'.
    """
    if not probability_matrix or not previous_probability_matrix:
        return None

    current_is_empty: bool = _is_probability_matrix_steps_empty(
        probability_matrix=probability_matrix
    )
    previous_is_empty: bool = _is_probability_matrix_steps_empty(
        probability_matrix=previous_probability_matrix
    )

    previous_probability_matrix = _align_previous_probability_matrix_for_changes(
        probability_matrix=probability_matrix,
        previous_probability_matrix=previous_probability_matrix,
        previous_date=previous_date,
    )

    if not previous_probability_matrix:
        return None

    if current_is_empty or previous_is_empty:
        return CentralBankProbabilityMatrix(
            central_bank=probability_matrix["central_bank"],
            meeting_dates=probability_matrix["meeting_dates"],
            probability_matrix=[],
        )

    probability_change_matrix: CentralBankProbabilityMatrix = (
        calculate_probability_changes(
            probability_matrix=probability_matrix,
            previous_probability_matrix=previous_probability_matrix,
        )
    )
    # Sort by expected_rate_step in ascending order
    sorted_probability_change_matrix: list[ProbabilitiesByStep] = sorted(
        probability_change_matrix["probability_matrix"],
        key=lambda step: step["expected_rate_step"],
    )
    return CentralBankProbabilityMatrix(
        central_bank=probability_change_matrix["central_bank"],
        meeting_dates=probability_change_matrix["meeting_dates"],
        probability_matrix=sorted_probability_change_matrix,
    )


def _get_central_bank_recap_page_payload(
    central_bank: CentralBankChoices,
    reference_date: date,
    previous_date: date,
    # Usage of dict: keys are form field names or '{bank}_*' scrape error keys.
    errors: dict[str, str],
) -> CentralBankRecapPagePayload:
    """Load recap figures and probability matrices for one central bank."""
    central_bank_recap_figures: list[CentralBankRecapFigure] = []
    probability_matrix: CentralBankProbabilityMatrix | None = None
    probability_change_matrix: CentralBankProbabilityMatrix | None = None

    try:
        central_bank_recap_figures = list_central_bank_recap_figures(
            central_bank=central_bank, reference_date=reference_date
        )
    except Exception as exc:
        errors[f"{central_bank.value}_data_item"] = (
            f"Error getting central bank data item for {central_bank.label}: {exc}"
        )

    try:
        probability_matrix = get_formatted_probability_matrix_for_central_bank(
            central_bank=central_bank, reference_date=reference_date
        )
    except Exception as exc:
        errors[f"{central_bank.value}_probability_matrix"] = (
            f"Error getting probability matrix for {central_bank.label}: {exc}"
        )

    try:
        previous_probability_matrix: CentralBankProbabilityMatrix | None = (
            get_formatted_probability_matrix_for_central_bank(
                central_bank=central_bank, reference_date=previous_date
            )
        )
        probability_change_matrix = get_formatted_probability_matrix_changes(
            probability_matrix=probability_matrix,
            previous_probability_matrix=previous_probability_matrix,
            previous_date=previous_date,
        )
    except Exception as exc:
        errors[f"{central_bank.value}_probability_change_matrix"] = (
            f"Error getting probability change matrix for {central_bank.label}: {exc}"
        )

    return CentralBankRecapPagePayload(
        display_name=str(central_bank.label),
        data=central_bank_recap_figures,
        probability_matrix=probability_matrix,
        probability_change_matrix=probability_change_matrix,
    )


def _build_central_banks_recap_cached_payload(
    *,
    reference_date: date,
    previous_date: date,
    # Usage of dict: keys are form field names or '{bank}_*' scrape error keys.
    errors: dict[str, str],
) -> CentralBanksRecapCachedPayload:
    """Build the central banks recap page payload for every configured bank."""
    # Usage of dict: keys are CentralBankChoices wire codes; values are page blocks.
    central_banks_data: dict[str, CentralBankRecapPagePayload] = {}
    for central_bank in CentralBankChoices.ordered():
        central_banks_data[central_bank.value] = _get_central_bank_recap_page_payload(
            central_bank=central_bank,
            reference_date=reference_date,
            previous_date=previous_date,
            errors=errors,
        )
    return CentralBanksRecapCachedPayload(central_banks_data=central_banks_data)


def get_central_banks_recap_page_payload(
    *,
    reference_date: date,
    previous_date: date,
) -> CentralBanksRecapPageResult:
    """Return a Redis-cached central banks recap page payload and live build errors."""
    fingerprint: str = f"{reference_date.isoformat()}|{previous_date.isoformat()}"
    cached_payload: CentralBanksRecapCachedPayload | None = (
        get_cached_visualization_page(
            cache_name=VisualizationPageCacheName.CENTRAL_BANKS_RECAP_PAGE,
            fingerprint=fingerprint,
            adapter=_CENTRAL_BANKS_RECAP_PAGE_ADAPTER,
        )
    )
    if cached_payload is not None:
        return CentralBanksRecapPageResult(payload=cached_payload, errors={})

    # Usage of dict: keys are form field names or '{bank}_*' scrape error keys.
    errors: dict[str, str] = {}
    payload: CentralBanksRecapCachedPayload = _build_central_banks_recap_cached_payload(
        reference_date=reference_date,
        previous_date=previous_date,
        errors=errors,
    )
    set_cached_visualization_page(
        cache_name=VisualizationPageCacheName.CENTRAL_BANKS_RECAP_PAGE,
        fingerprint=fingerprint,
        payload=payload,
    )
    return CentralBanksRecapPageResult(payload=payload, errors=errors)
