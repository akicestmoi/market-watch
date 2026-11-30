"""Build, cache, and compare central-bank probability matrix payloads."""

import logging
from datetime import date, datetime
from typing import NamedTuple

import central_banks_overview.services.central_banks_meetings as central_banks_meetings
import central_banks_overview.services.stir_prices_ingestion as stir_prices_ingestion
from central_banks_overview.models import CentralBankChoices, StirFuturesModel
from central_banks_overview.services.cache import (
    build_probability_matrix_cache_fingerprint,
    get_cached_probability_matrix,
    set_cached_probability_matrix,
)
from central_banks_overview.services.central_banks_meetings import (
    CentralBankMeetingDates,
)
from central_banks_overview.services.config import (
    TARGET_RATE_SHORT_NAME_BY_CENTRAL_BANK,
)
from central_banks_overview.services.probability_inference.base_abstract_matrix import (
    ProbabilityMatrixBaseService,
)
from central_banks_overview.services.probability_inference.common import (
    CentralBankProbabilityMatrix,
    ProbabilitiesByStep,
)
from central_banks_overview.services.probability_inference.fed_funds_futures import (
    FedFundsFuturesProbabilityMatrixService,
)
from central_banks_overview.services.probability_inference.three_month_futures import (
    EstrFuturesProbabilityMatrixService,
    MutanFuturesProbabilityMatrixService,
)
from market_overview.models.market_prices import MarketPriceModel

logger: logging.Logger = logging.getLogger(name=__name__)
type _MeetingDatesByCentralBank = dict[CentralBankChoices, list[datetime]]
type _FuturePricesByCentralBank = dict[CentralBankChoices, list[StirFuturesModel]]
type _PreviousProbabilitiesByStepAndDate = dict[int, dict[date, float]]
type _ProbabilityByMeetingDate = dict[date, float]


def get_central_bank_effective_rate(
    central_bank: CentralBankChoices, target_date: date
) -> float | None:
    """Return the overnight effective rate for 'central_bank' on 'target_date'.

    Returns None when the market price is missing or has a null price (common
    for holidays and T+1 publication lag). Callers should then use
    'get_fall_back_rate'.
    """
    short_name: str = TARGET_RATE_SHORT_NAME_BY_CENTRAL_BANK[central_bank]
    market_price: MarketPriceModel | None = MarketPriceModel.objects.filter(
        date=target_date, asset__short_name=short_name
    ).first()
    if market_price is None or not isinstance(market_price.price, (int, float)):
        return None
    return float(market_price.price)


def get_fall_back_rate(central_bank: CentralBankChoices, target_date: date) -> float:
    """Get fall back rate for a central bank (last non-None price)."""
    short_name: str = TARGET_RATE_SHORT_NAME_BY_CENTRAL_BANK[central_bank]
    last_price: MarketPriceModel | None = (
        MarketPriceModel.objects.filter(
            asset__short_name=short_name,
            date__lte=target_date,
            price__isnull=False,
        )
        .order_by("-date")
        .first()
    )
    if last_price is None or not isinstance(last_price.price, (int, float)):
        raise ValueError(f"No rates found before {target_date} for {central_bank}")
    price: float = float(last_price.price)
    return price


def _convert_meeting_date_to_calendar_date(meeting_date: date | datetime) -> date:
    """Return a calendar date from a meeting date value that may be datetime."""
    return meeting_date.date() if isinstance(meeting_date, datetime) else meeting_date


def _build_previous_probabilities_by_step_and_date(
    previous_prob_matrix: list[ProbabilitiesByStep], previous_meeting_dates: list[date]
) -> _PreviousProbabilitiesByStepAndDate:
    """Index previous matrix probabilities by rate step and meeting date."""
    previous_by_step_and_date: _PreviousProbabilitiesByStepAndDate = {}
    for entry in previous_prob_matrix:
        rate_step: int = entry["expected_rate_step"]
        probabilities_by_meeting_date: _ProbabilityByMeetingDate = {}
        previous_by_step_and_date[rate_step] = probabilities_by_meeting_date
        for meeting_idx, prob in enumerate(entry["probabilities"]):
            if meeting_idx < len(previous_meeting_dates):
                meeting_date_as_date: date = _convert_meeting_date_to_calendar_date(
                    meeting_date=previous_meeting_dates[meeting_idx]
                )
                probabilities_by_meeting_date[meeting_date_as_date] = prob
    return previous_by_step_and_date


def _compute_probability_differences_for_rate_step(
    current_entry: ProbabilitiesByStep,
    current_meeting_dates: list[date],
    previous_probs_map: _ProbabilityByMeetingDate,
) -> ProbabilitiesByStep:
    """Compute per-meeting probability deltas for one expected rate step."""
    differences: list[float] = []
    for meeting_idx, current_prob in enumerate(current_entry["probabilities"]):
        if meeting_idx < len(current_meeting_dates):
            meeting_date_as_date: date = _convert_meeting_date_to_calendar_date(
                meeting_date=current_meeting_dates[meeting_idx]
            )
            previous_prob: float = previous_probs_map.get(meeting_date_as_date, 0.0)
            difference: float = round(number=current_prob - previous_prob, ndigits=8)
            differences.append(difference)
    return ProbabilitiesByStep(
        expected_rate_step=current_entry["expected_rate_step"],
        probabilities=differences,
    )


def calculate_probability_changes(
    probability_matrix: CentralBankProbabilityMatrix,
    previous_probability_matrix: CentralBankProbabilityMatrix,
) -> CentralBankProbabilityMatrix:
    """Calculate probability change matrix.

    Aligns probabilities by meeting dates to handle cases where meeting dates
    change between the current and previous matrices (e.g., after a meeting
    occurs).
    """
    current_meeting_dates: list[date] = probability_matrix["meeting_dates"]
    previous_meeting_dates: list[date] = previous_probability_matrix["meeting_dates"]
    current_prob_matrix: list[ProbabilitiesByStep] = probability_matrix.get(
        "probability_matrix", []
    )
    previous_prob_matrix: list[ProbabilitiesByStep] = previous_probability_matrix.get(
        "probability_matrix", []
    )
    if not current_prob_matrix or not previous_prob_matrix:
        return CentralBankProbabilityMatrix(
            central_bank=probability_matrix["central_bank"],
            meeting_dates=probability_matrix["meeting_dates"],
            probability_matrix=[],
        )
    previous_by_step_and_date: _PreviousProbabilitiesByStepAndDate = (
        _build_previous_probabilities_by_step_and_date(
            previous_prob_matrix=previous_prob_matrix,
            previous_meeting_dates=previous_meeting_dates,
        )
    )
    probability_change_matrix: list[ProbabilitiesByStep] = [
        _compute_probability_differences_for_rate_step(
            current_entry=current_entry,
            current_meeting_dates=current_meeting_dates,
            previous_probs_map=previous_by_step_and_date.get(
                current_entry["expected_rate_step"], {}
            ),
        )
        for current_entry in current_prob_matrix
    ]
    return CentralBankProbabilityMatrix(
        central_bank=probability_matrix["central_bank"],
        meeting_dates=probability_matrix["meeting_dates"],
        probability_matrix=probability_change_matrix,
    )


def _run_central_bank_probability_matrix_calculation(
    central_bank: CentralBankChoices,
    initial_base_rate: float,
    future_prices: list[StirFuturesModel],
    meeting_dates: list[datetime],
) -> ProbabilityMatrixBaseService:
    """Run the bank-specific probability matrix calculation service."""
    calculation_service: ProbabilityMatrixBaseService
    match central_bank:
        case CentralBankChoices.FRB:
            calculation_service = FedFundsFuturesProbabilityMatrixService(
                initial_base_rate=initial_base_rate,
                future_prices=future_prices,
                meeting_dates=meeting_dates,
            )
        case CentralBankChoices.ECB:
            calculation_service = EstrFuturesProbabilityMatrixService(
                initial_base_rate=initial_base_rate,
                future_prices=future_prices,
                meeting_dates=meeting_dates,
            )
        case CentralBankChoices.BOJ:
            calculation_service = MutanFuturesProbabilityMatrixService(
                initial_base_rate=initial_base_rate,
                future_prices=future_prices,
                meeting_dates=meeting_dates,
            )
    calculation_service.generate_probability_matrix()
    return calculation_service


class _MeetingAndFuturePricesLookups(NamedTuple):
    """Per-central-bank meeting dates and futures prices for one inference run."""

    meeting_dates_lookup: _MeetingDatesByCentralBank
    future_prices_lookup: _FuturePricesByCentralBank


def _build_meeting_and_future_prices_lookups(
    central_banks_to_process: list[CentralBankChoices],
    all_meeting_dates: list[central_banks_meetings.CentralBankMeetingDates],
    all_future_prices: list[StirFuturesModel],
    meeting_dates_override: _MeetingDatesByCentralBank,
) -> _MeetingAndFuturePricesLookups:
    """Build per-central-bank meeting-date and futures-price lookups."""
    meeting_dates_lookup: _MeetingDatesByCentralBank = {
        meeting_data["central_bank"]: meeting_data["meeting_dates"]
        for meeting_data in all_meeting_dates
    }
    if meeting_dates_override:
        for central_bank, meeting_dates in meeting_dates_override.items():
            meeting_dates_lookup[central_bank] = meeting_dates
    future_prices_lookup: _FuturePricesByCentralBank = {
        central_bank: [
            future_price
            for future_price in all_future_prices
            if future_price.central_bank == central_bank.value
        ]
        for central_bank in central_banks_to_process
    }
    return _MeetingAndFuturePricesLookups(
        meeting_dates_lookup=meeting_dates_lookup,
        future_prices_lookup=future_prices_lookup,
    )


def _compute_probability_matrix_for_central_bank(
    central_bank: CentralBankChoices,
    target_date: date,
    meeting_dates: list[datetime],
    future_prices: list[StirFuturesModel],
    *,
    initial_base_rate: float,
) -> CentralBankProbabilityMatrix:
    """Compute or load from cache the probability matrix for one central bank."""
    cache_fingerprint: str = build_probability_matrix_cache_fingerprint(
        central_bank=central_bank,
        target_date=target_date,
        meeting_dates=meeting_dates,
        initial_base_rate=initial_base_rate,
        future_prices=future_prices,
    )
    cached_probability_matrix: CentralBankProbabilityMatrix | None = (
        get_cached_probability_matrix(fingerprint=cache_fingerprint)
    )
    if cached_probability_matrix is not None:
        logger.info(
            f"Using cached probability matrix for {central_bank} on {target_date}"
        )
        return cached_probability_matrix
    calculation_service: ProbabilityMatrixBaseService = (
        _run_central_bank_probability_matrix_calculation(
            central_bank=central_bank,
            initial_base_rate=initial_base_rate,
            future_prices=future_prices,
            meeting_dates=meeting_dates,
        )
    )
    probability_matrix: list[ProbabilitiesByStep] = (
        calculation_service.probability_matrix
    )
    is_empty: bool = not probability_matrix or all(
        not probabilities_by_step.get("probabilities", [])
        for probabilities_by_step in probability_matrix
    )
    computed_probability_matrix: CentralBankProbabilityMatrix = (
        CentralBankProbabilityMatrix(
            central_bank=central_bank,
            meeting_dates=calculation_service.meetings_in_period,
            probability_matrix=[] if is_empty else probability_matrix,
        )
    )
    set_cached_probability_matrix(
        fingerprint=cache_fingerprint, payload=computed_probability_matrix
    )
    logger.info(f"Successfully generated probability matrix for {central_bank}")
    return computed_probability_matrix


def _get_probability_matrix_for_central_bank_from_lookups(
    central_bank: CentralBankChoices,
    target_date: date,
    meeting_dates_lookup: _MeetingDatesByCentralBank,
    future_prices_lookup: _FuturePricesByCentralBank,
) -> CentralBankProbabilityMatrix:
    """Load rate / meetings / futures, then compute one bank's probability matrix.

    Effective rate is loaded first so missing target-rate prices surface before
    meeting-date / futures checks.
    """
    logger.info(f"Processing probability matrix for {central_bank}")
    initial_base_rate: float | None = get_central_bank_effective_rate(
        central_bank=central_bank, target_date=target_date
    )
    if initial_base_rate is None:
        logger.warning(
            "No effective rate found for %s on %s (short_name=%r). "
            "Using fall back rate.",
            central_bank,
            target_date,
            TARGET_RATE_SHORT_NAME_BY_CENTRAL_BANK[central_bank],
        )
        initial_base_rate = get_fall_back_rate(
            central_bank=central_bank, target_date=target_date
        )
    meeting_dates: list[datetime] | None = meeting_dates_lookup.get(central_bank)
    if not meeting_dates:
        raise ValueError(f"No meeting dates found for {central_bank}.")
    future_prices: list[StirFuturesModel] = future_prices_lookup.get(central_bank, [])
    if not future_prices:
        logger.warning(f"No future prices found for {central_bank} on {target_date}")
    try:
        return _compute_probability_matrix_for_central_bank(
            central_bank=central_bank,
            target_date=target_date,
            meeting_dates=meeting_dates,
            future_prices=future_prices,
            initial_base_rate=initial_base_rate,
        )
    except Exception as e:
        logger.error(
            f"Error generating probability matrix for {central_bank}: {e}",
            exc_info=True,
        )
        raise


def get_central_bank_probability_matrices(
    target_date: date,
    central_banks: list[CentralBankChoices] | None = None,
    meeting_dates_override: _MeetingDatesByCentralBank | None = None,
) -> list[CentralBankProbabilityMatrix]:
    """Get probability matrices for specified central banks."""
    logger.info(f"Getting probability matrices for {central_banks} on {target_date}")
    central_banks_to_process: list[CentralBankChoices] = (
        central_banks if central_banks else list(TARGET_RATE_SHORT_NAME_BY_CENTRAL_BANK)
    )
    all_meeting_dates: list[CentralBankMeetingDates] = (
        central_banks_meetings.get_central_bank_meeting_dates(
            central_banks=central_banks_to_process
        )
    )
    all_future_prices: list[StirFuturesModel] = (
        stir_prices_ingestion.get_futures_prices(
            price_date=target_date, central_banks=central_banks_to_process
        )
    )
    meeting_and_future_prices_lookups: _MeetingAndFuturePricesLookups = (
        _build_meeting_and_future_prices_lookups(
            central_banks_to_process=central_banks_to_process,
            all_meeting_dates=all_meeting_dates,
            all_future_prices=all_future_prices,
            meeting_dates_override=meeting_dates_override or {},
        )
    )
    return [
        _get_probability_matrix_for_central_bank_from_lookups(
            central_bank=central_bank,
            target_date=target_date,
            meeting_dates_lookup=meeting_and_future_prices_lookups.meeting_dates_lookup,
            future_prices_lookup=meeting_and_future_prices_lookups.future_prices_lookup,
        )
        for central_bank in central_banks_to_process
    ]
