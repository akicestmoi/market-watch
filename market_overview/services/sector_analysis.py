"""Index members, subsector moves, and investment-strategy classification."""

import json
import logging
import os
import tempfile
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import NamedTuple, NotRequired, Protocol, TypedDict

from dateutil.relativedelta import relativedelta
from django.db.models import QuerySet
from pydantic import TypeAdapter, ValidationError

from core.models import LocationChoices
from core.services.cache import bump_all_versioned_redis_caches
from market_overview.models.common import EquityIndexChoices
from market_overview.models.sector_analysis import (
    IndexMemberModel,
    IndexSubsectorDailyMoveModel,
)
from market_overview.services.config import (
    EQUITY_INDEX_BY_LOCATION,
    INDEX_MEMBERS_JSON,
    INVESTMENT_STRATEGY_BY_SECTOR,
    INVESTMENT_STRATEGY_BY_SUBSECTOR,
    NIKKEI_SECTORS_FORCED_TO_OTHER_ON_SECTOR_FALLBACK,
    EquitySectorChoices,
    EquitySubsectorChoices,
    InvestmentStrategyChoices,
)
from market_overview.services.scrapers.sector_weights.cac import (
    get_cac_weights_from_whichindex,
)
from market_overview.services.scrapers.sector_weights.ivv import (
    get_spx_weights_from_ivv,
)
from market_overview.services.scrapers.sector_weights.nikkei import (
    get_nikkei_weights_from_official_csv,
)
from market_overview.services.scrapers.yahoo import (
    get_yahoo_finance_daily_returns_for_date_range,
)

logger: logging.Logger = logging.getLogger(name=__name__)


class _WeightScraper(Protocol):
    """Callable that scrapes index constituent weights as ticker → percent."""

    # Usage of dict: keys are runtime-derived strings; values match the annotated value type.
    def __call__(self) -> dict[str, float]:
        """Return constituent weights keyed by ticker."""
        ...


# Usage of dict: equity index -> weight scraper returning ticker->weight percent.
WEIGHT_SCRAP_MAP: dict[EquityIndexChoices, _WeightScraper] = {
    EquityIndexChoices.SPX: get_spx_weights_from_ivv,
    EquityIndexChoices.CAC40: get_cac_weights_from_whichindex,
    EquityIndexChoices.NIKKEI225: get_nikkei_weights_from_official_csv,
}


class IndexMember(TypedDict):
    """One equity-index constituent used by sector analysis."""

    company: str
    ticker: str
    sector: EquitySectorChoices
    subsector: EquitySubsectorChoices
    equity_index: EquityIndexChoices
    entry_date: NotRequired[date | None]
    exit_date: NotRequired[date | None]


class IndexMembersCleanupResult(TypedDict):
    """Summary of the monthly exited index-member cleanup."""

    deleted_tickers: list[str]
    regenerated_members: int


_INDEX_MEMBERS_JSON_ADAPTER: TypeAdapter[list[IndexMember]] = TypeAdapter[
    list[IndexMember]
](type=list[IndexMember])


def _get_index_member_from_model(
    *,
    stored_index_member: IndexMemberModel,
) -> IndexMember:
    """Build one TypedDict index member from a stored index member."""
    return IndexMember(
        company=stored_index_member.company,
        ticker=stored_index_member.ticker,
        sector=EquitySectorChoices(value=stored_index_member.sector),
        subsector=EquitySubsectorChoices(value=stored_index_member.subsector),
        equity_index=EquityIndexChoices(value=stored_index_member.equity_index),
        entry_date=stored_index_member.entry_date,
        exit_date=stored_index_member.exit_date,
    )


def does_index_member_apply_on_date(
    *,
    index_member: IndexMember,
    as_of: date,
) -> bool:
    """True when the name is active on 'as_of' (entry day in, exit day out)."""
    entry_date: date | None = index_member.get("entry_date")
    exit_date: date | None = index_member.get("exit_date")
    if entry_date is not None and as_of < entry_date:
        return False
    if exit_date is not None and as_of >= exit_date:
        return False
    return True


def list_active_index_members(
    *,
    index_members: list[IndexMember],
    as_of: date,
) -> list[IndexMember]:
    """Keep index members that apply on 'as_of'."""
    return [
        index_member
        for index_member in index_members
        if does_index_member_apply_on_date(
            index_member=index_member,
            as_of=as_of,
        )
    ]


def seed_index_members_from_json() -> int:
    """Upsert every entry from 'index_members.json' into Postgres.

    Returns how many index members were written. Does not delete exited or
    removed names — monthly cleanup owns deletions. After the first seed, edit
    the database (or re-run this seed) rather than reading the JSON at ingest.
    """
    with open(INDEX_MEMBERS_JSON) as index_members_file:
        try:
            index_members: list[IndexMember] = (
                _INDEX_MEMBERS_JSON_ADAPTER.validate_python(
                    json.load(fp=index_members_file),
                )
            )
        except ValidationError as exc:
            raise ValueError(f"Invalid index_members.json: {exc}") from exc

    for index_member in index_members:
        IndexMemberModel.objects.update_or_create(
            equity_index=index_member["equity_index"],
            ticker=index_member["ticker"],
            defaults={
                "company": index_member["company"],
                "sector": index_member["sector"].value,
                "subsector": index_member["subsector"].value,
                "entry_date": index_member.get("entry_date"),
                "exit_date": index_member.get("exit_date"),
            },
        )
    return len(index_members)


class _IndexMemberJsonEntry(TypedDict):
    """One index-member object as written to 'index_members.json'."""

    company: str
    ticker: str
    sector: str
    subsector: str
    equity_index: str
    entry_date: str | None
    exit_date: str | None


def write_index_members_json(
    *,
    index_members: list[IndexMember],
) -> None:
    """Rewrite 'index_members.json' from index members in the given order.

    Writes via a same-directory temp file and 'os.replace' so a failed write
    does not leave a truncated JSON file.
    """
    payload: list[_IndexMemberJsonEntry] = []
    for index_member in index_members:
        entry_date: date | None = index_member.get("entry_date")
        exit_date: date | None = index_member.get("exit_date")
        payload.append(
            _IndexMemberJsonEntry(
                company=index_member["company"],
                ticker=index_member["ticker"],
                sector=index_member["sector"].value,
                subsector=index_member["subsector"].value,
                equity_index=index_member["equity_index"].value,
                entry_date=(None if entry_date is None else entry_date.isoformat()),
                exit_date=None if exit_date is None else exit_date.isoformat(),
            )
        )
    json_path: Path = Path(INDEX_MEMBERS_JSON)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=json_path.parent,
        prefix=f".{json_path.name}.",
        suffix=".tmp",
        delete=False,
    ) as temp_file:
        json.dump(obj=payload, fp=temp_file, indent=2)
        temp_file.write("\n")
        temp_path: str = temp_file.name
    os.replace(src=temp_path, dst=json_path)


def _get_ordered_index_member_index(
    *,
    ordered_entries: list[IndexMember],
    equity_index: EquityIndexChoices,
    ticker: str,
) -> int:
    """Return the index of the matching entry, or raise if it is missing."""
    for index, index_member in enumerate(ordered_entries):
        if (
            index_member["ticker"] == ticker
            and index_member["equity_index"] == equity_index
        ):
            return index
    raise ValueError(
        f"Exited index member {ticker!r} for equity index "
        f"{equity_index.value!r} is missing from ordered entries."
    )


def _swap_exited_index_members_with_entrants(
    *,
    ordered_entries: list[IndexMember],
    exited_entries: list[IndexMember],
) -> None:
    """Swap each exited name with a same-day entrant in 'ordered_entries'."""
    paired_entrant_tickers: set[str] = set()
    for exited_entry in exited_entries:
        exited_exit_date: date | None = exited_entry.get("exit_date")
        if exited_exit_date is None:
            continue
        exited_index: int = _get_ordered_index_member_index(
            ordered_entries=ordered_entries,
            equity_index=exited_entry["equity_index"],
            ticker=exited_entry["ticker"],
        )
        entrant_index: int | None = None
        for candidate_index, candidate_entry in enumerate(ordered_entries):
            if candidate_entry["ticker"] in paired_entrant_tickers:
                continue
            if candidate_entry["equity_index"] != exited_entry["equity_index"]:
                continue
            if candidate_entry.get("entry_date") != exited_exit_date:
                continue
            if candidate_entry.get("exit_date") is not None:
                continue
            entrant_index = candidate_index
            paired_entrant_tickers.add(candidate_entry["ticker"])
            break
        if entrant_index is not None:
            (
                ordered_entries[exited_index],
                ordered_entries[entrant_index],
            ) = (
                ordered_entries[entrant_index],
                ordered_entries[exited_index],
            )


def cleanup_exited_index_members(*, as_of: date) -> IndexMembersCleanupResult:
    """Delete names whose exit is older than one month, then regenerate JSON.

    Pairs each deleted exit with an unused entrant on the same equity index and
    exit/entry calendar day, swaps their places in the regenerated JSON order,
    then deletes the exited index members.
    """
    cutoff_date: date = as_of - relativedelta(months=1)
    ordered_entries: list[IndexMember] = [
        _get_index_member_from_model(stored_index_member=stored_index_member)
        for stored_index_member in IndexMemberModel.objects.order_by("id")
    ]
    exited_entries: list[IndexMember] = []
    for index_member in ordered_entries:
        exit_date: date | None = index_member.get("exit_date")
        if exit_date is not None and exit_date < cutoff_date:
            exited_entries.append(index_member)
    _swap_exited_index_members_with_entrants(
        ordered_entries=ordered_entries,
        exited_entries=exited_entries,
    )
    deleted_tickers: list[str] = [
        index_member["ticker"] for index_member in exited_entries
    ]
    # Usage of tuple: each key is (equity_index, ticker) for one exited member.
    deleted_member_keys: set[tuple[EquityIndexChoices, str]] = {
        (index_member["equity_index"], index_member["ticker"])
        for index_member in exited_entries
    }
    remaining_entries: list[IndexMember] = [
        index_member
        for index_member in ordered_entries
        if (
            index_member["equity_index"],
            index_member["ticker"],
        )
        not in deleted_member_keys
    ]
    # Write JSON before deleting members so a failed rewrite leaves Postgres intact.
    write_index_members_json(index_members=remaining_entries)
    IndexMemberModel.objects.filter(
        exit_date__isnull=False,
        exit_date__lt=cutoff_date,
    ).delete()
    return IndexMembersCleanupResult(
        deleted_tickers=deleted_tickers,
        regenerated_members=len(remaining_entries),
    )


def list_index_members(
    equity_index: EquityIndexChoices | None = None,
) -> list[IndexMember]:
    """Load index members from Postgres, optionally filtered by equity index."""
    index_members_query: QuerySet[IndexMemberModel] = (
        IndexMemberModel.objects.all().order_by(
            "equity_index", "sector", "subsector", "company"
        )
    )
    if equity_index is not None:
        index_members_query = index_members_query.filter(equity_index=equity_index)
    index_members: list[IndexMember] = [
        _get_index_member_from_model(stored_index_member=stored_index_member)
        for stored_index_member in index_members_query
    ]
    if not index_members:
        raise ValueError(
            "Index members table is empty. "
            "POST /markets/sector-analysis/generate-base-index-members first."
        )
    return index_members


def get_investment_strategy_for_equity_activity(
    *,
    sector: EquitySectorChoices,
    subsector: EquitySubsectorChoices,
    equity_index: EquityIndexChoices,
) -> InvestmentStrategyChoices:
    """
    Classify one equity activity into Cyclical / Sensitive / Defensive / Other.

    Prefer the subsector map. When the subsector is unmapped, fall back to the
    sector map. Nikkei Materials and Technology stay Other on that fallback.
    Both 'sector' and 'subsector' are required.
    """
    subsector_strategy: InvestmentStrategyChoices | None = (
        INVESTMENT_STRATEGY_BY_SUBSECTOR.get(subsector)
    )
    if (
        subsector_strategy is not None
        and subsector_strategy is not InvestmentStrategyChoices.OTHER
    ):
        return subsector_strategy
    if (
        equity_index is EquityIndexChoices.NIKKEI225
        and sector in NIKKEI_SECTORS_FORCED_TO_OTHER_ON_SECTOR_FALLBACK
    ):
        return InvestmentStrategyChoices.OTHER
    return INVESTMENT_STRATEGY_BY_SECTOR.get(
        sector,
        InvestmentStrategyChoices.OTHER,
    )


class SubsectorTopMover(TypedDict):
    """One company among the top contributors inside a subsector day."""

    company: str
    ticker: str
    weight: float
    daily_return: float
    contribution: float


_SUBSECTOR_TOP_MOVERS_ADAPTER: TypeAdapter[list[SubsectorTopMover]] = TypeAdapter[
    list[SubsectorTopMover]
](type=list[SubsectorTopMover])


class _SingleNameDayInput(NamedTuple):
    """One name's weight and day return used when building a subsector bucket."""

    company: str
    ticker: str
    sector: EquitySectorChoices
    subsector: EquitySubsectorChoices
    weight: float
    daily_return: float


class _SingleNameDayJoinResult(NamedTuple):
    """Joined day inputs plus tickers that had no weight or no day return."""

    day_inputs: list[_SingleNameDayInput]
    names_missing_weight: list[str]
    names_missing_return: list[str]


class _SubsectorDayAggregate(NamedTuple):
    """Aggregated weight, return, contribution, and top names for one subsector."""

    sector: EquitySectorChoices
    subsector: EquitySubsectorChoices
    weight: float
    daily_return: float
    contribution: float
    top_movers: list[SubsectorTopMover]


_TOP_MOVER_COUNT: int = 3


class SectorAnalysisIngestionResult(TypedDict):
    """Summary of one scheduled or manual sector-analysis ingestion run."""

    date: str
    equity_index: EquityIndexChoices
    subsectors_upserted: int
    names_missing_weight: list[str]
    names_missing_return: list[str]


def _list_single_name_day_inputs(
    index_members: list[IndexMember],
    # Usage of dict: keys are index constituent ticker symbols; values are weights.
    weights_by_ticker: dict[str, float],
    # Usage of dict: keys are ticker symbols; values are daily return percentages.
    daily_returns_by_ticker: dict[str, float],
) -> _SingleNameDayJoinResult:
    """Join index members with weights and returns, and report missing tickers."""
    # Usage of dict: ticker keys in the weight and day-return maps passed in.
    day_inputs: list[_SingleNameDayInput] = []
    names_missing_weight: list[str] = []
    names_missing_return: list[str] = []
    for index_member in index_members:
        ticker: str = index_member["ticker"]
        weight: float | None = weights_by_ticker.get(ticker)
        if weight is None:
            names_missing_weight.append(ticker)
            continue
        daily_return: float | None = daily_returns_by_ticker.get(ticker)
        if daily_return is None:
            names_missing_return.append(ticker)
            continue
        day_inputs.append(
            _SingleNameDayInput(
                company=index_member["company"],
                ticker=ticker,
                sector=index_member["sector"],
                subsector=index_member["subsector"],
                weight=weight,
                daily_return=daily_return,
            )
        )
    return _SingleNameDayJoinResult(
        day_inputs=day_inputs,
        names_missing_weight=names_missing_weight,
        names_missing_return=names_missing_return,
    )


def _list_top_movers_for_bucket(
    bucket_inputs: list[_SingleNameDayInput],
) -> list[SubsectorTopMover]:
    """Return up to three names with the largest absolute index contribution."""
    top_movers: list[SubsectorTopMover] = [
        SubsectorTopMover(
            company=day_input.company,
            ticker=day_input.ticker,
            weight=day_input.weight,
            daily_return=day_input.daily_return,
            contribution=(day_input.weight / 100.0) * day_input.daily_return,
        )
        for day_input in bucket_inputs
    ]
    top_movers.sort(
        key=lambda top_mover: (
            -abs(top_mover["contribution"]),
            top_mover["company"],
        ),
    )
    # Sorted by absolute contribution, so the first entries are the top movers.
    return top_movers[:_TOP_MOVER_COUNT]


def _aggregate_subsector_day_moves(
    day_inputs: list[_SingleNameDayInput],
) -> list[_SubsectorDayAggregate]:
    """
    Aggregate single-name day inputs into subsector weight, return, and
    contribution.
    """
    # Usage of dict: keys are (sector, subsector); values are name inputs in that
    # bucket.
    # Usage of tuple: each key is the sector and subsector for that bucket.
    inputs_by_bucket: dict[
        tuple[EquitySectorChoices, EquitySubsectorChoices], list[_SingleNameDayInput]
    ] = defaultdict(list)
    for day_input in day_inputs:
        inputs_by_bucket[(day_input.sector, day_input.subsector)].append(day_input)

    aggregates: list[_SubsectorDayAggregate] = []
    for (sector, subsector), bucket_inputs in sorted(
        inputs_by_bucket.items(),
        key=lambda item: (item[0][0].value, item[0][1].value),
    ):
        weight: float = sum(day_input.weight for day_input in bucket_inputs)
        if weight == 0:
            raise ValueError(
                f"Subsector {sector.value!r}/{subsector.value!r} has zero total weight."
            )
        weighted_return_sum: float = sum(
            day_input.weight * day_input.daily_return for day_input in bucket_inputs
        )
        daily_return: float = weighted_return_sum / weight
        contribution: float = sum(
            (day_input.weight / 100.0) * day_input.daily_return
            for day_input in bucket_inputs
        )
        aggregates.append(
            _SubsectorDayAggregate(
                sector=sector,
                subsector=subsector,
                weight=weight,
                daily_return=daily_return,
                contribution=contribution,
                top_movers=_list_top_movers_for_bucket(bucket_inputs=bucket_inputs),
            )
        )
    return aggregates


def _save_subsector_day_aggregates(
    equity_index: EquityIndexChoices,
    target_date: date,
    aggregates: list[_SubsectorDayAggregate],
) -> int:
    """Save subsector day moves for one equity index and date."""
    subsector_moves: list[IndexSubsectorDailyMoveModel] = [
        IndexSubsectorDailyMoveModel(
            date=target_date,
            equity_index=equity_index.value,
            sector=aggregate.sector.value,
            subsector=aggregate.subsector.value,
            weight=aggregate.weight,
            daily_return=aggregate.daily_return,
            contribution=aggregate.contribution,
            top_movers=aggregate.top_movers,
        )
        for aggregate in aggregates
    ]
    IndexSubsectorDailyMoveModel.objects.bulk_create(
        objs=subsector_moves,
        update_conflicts=True,
        unique_fields=["equity_index", "date", "sector", "subsector"],
        update_fields=["weight", "daily_return", "contribution", "top_movers"],
    )
    return len(subsector_moves)


def _ingest_equity_index_subsector_daily_moves_from_inputs(
    equity_index: EquityIndexChoices,
    target_date: date,
    index_members: list[IndexMember],
    # Usage of dict: keys are index constituent ticker symbols; values are weights.
    weights_by_ticker: dict[str, float],
    # Usage of dict: keys are ticker symbols; values are daily return percentages.
    daily_returns_by_ticker: dict[str, float],
) -> SectorAnalysisIngestionResult | None:
    """
    Aggregate and save one equity-index day from already scraped weights and
    returns.
    """
    join_result: _SingleNameDayJoinResult = _list_single_name_day_inputs(
        index_members=index_members,
        weights_by_ticker=weights_by_ticker,
        daily_returns_by_ticker=daily_returns_by_ticker,
    )
    if not join_result.day_inputs:
        return None
    aggregates: list[_SubsectorDayAggregate] = _aggregate_subsector_day_moves(
        day_inputs=join_result.day_inputs
    )
    subsectors_saved: int = _save_subsector_day_aggregates(
        equity_index=equity_index,
        target_date=target_date,
        aggregates=aggregates,
    )
    return SectorAnalysisIngestionResult(
        date=target_date.isoformat(),
        equity_index=equity_index,
        subsectors_upserted=subsectors_saved,
        names_missing_weight=join_result.names_missing_weight,
        names_missing_return=join_result.names_missing_return,
    )


def get_lock_key_for_sector_analysis_ingestion(
    start_date: date,
    end_date: date | None = None,
) -> str:
    """Return the Redis lock key for sector-analysis ingestion over a date window."""
    window_end: date = end_date or start_date
    return (
        "lock:sector_analysis_ingestion:"
        f"{start_date.isoformat()}:{window_end.isoformat()}"
    )


def ingest_equity_index_subsector_daily_moves(
    equity_index: EquityIndexChoices,
    target_date: date,
) -> SectorAnalysisIngestionResult:
    """Scrape weights and returns, aggregate subsectors, and save one equity index."""
    results: list[SectorAnalysisIngestionResult] = (
        ingest_equity_index_subsector_daily_moves_for_date_range(
            equity_index=equity_index,
            start_date=target_date,
            end_date=target_date,
        )
    )
    if not results:
        raise ValueError(
            f"No usable single-name day inputs for {equity_index.value} "
            f"on {target_date.isoformat()}."
        )
    # A one-day window keeps at most one result for this equity index.
    return results[0]


def ingest_equity_index_subsector_daily_moves_for_date_range(
    equity_index: EquityIndexChoices,
    start_date: date,
    end_date: date,
) -> list[SectorAnalysisIngestionResult]:
    """
    Ingest subsector day moves for one equity index across a date window.

    Membership is filtered per trading day via entry/exit dates. Weight proxies
    (IVV / WhichIndex / Nikkei CSV) only expose current holdings, so weights are
    scraped once and reused for every day in the window — historical backfills
    across membership changes use as-of-today weights, not day-of weights. Days
    with no usable Yahoo returns are skipped.
    """
    if end_date < start_date:
        raise ValueError(
            "end_date must be greater than or equal to start_date "
            f"(got {start_date.isoformat()} .. {end_date.isoformat()})."
        )
    index_members: list[IndexMember] = list_index_members(equity_index=equity_index)
    if not index_members:
        raise ValueError(f"No index members for {equity_index.value}.")
    weight_scraper: _WeightScraper = WEIGHT_SCRAP_MAP[equity_index]
    # Usage of dict: keys are index constituent ticker symbols; values are weights.
    weights_by_ticker: dict[str, float] = weight_scraper()
    tickers: list[str] = [index_member["ticker"] for index_member in index_members]
    # Usage of dict: keys are price dates; values are per-ticker return maps.
    returns_by_date: dict[date, dict[str, float]] = (
        get_yahoo_finance_daily_returns_for_date_range(
            tickers=tickers,
            start_date=start_date,
            end_date=end_date,
        )
    )
    results: list[SectorAnalysisIngestionResult] = []
    for trading_date in sorted(returns_by_date):
        active_index_members: list[IndexMember] = list_active_index_members(
            index_members=index_members,
            as_of=trading_date,
        )
        result: SectorAnalysisIngestionResult | None = (
            _ingest_equity_index_subsector_daily_moves_from_inputs(
                equity_index=equity_index,
                target_date=trading_date,
                index_members=active_index_members,
                weights_by_ticker=weights_by_ticker,
                daily_returns_by_ticker=returns_by_date[trading_date],
            )
        )
        if result is not None:
            results.append(result)
    bump_all_versioned_redis_caches()
    return results


def ingest_all_equity_index_subsector_daily_moves(
    target_date: date,
) -> list[SectorAnalysisIngestionResult]:
    """Ingest subsector day moves for every supported equity index on one date."""
    return ingest_all_equity_index_subsector_daily_moves_for_date_range(
        start_date=target_date,
        end_date=target_date,
    )


def ingest_all_equity_index_subsector_daily_moves_for_date_range(
    start_date: date,
    end_date: date,
) -> list[SectorAnalysisIngestionResult]:
    """Ingest subsector day moves for every supported equity index in a window."""
    results: list[SectorAnalysisIngestionResult] = []
    for equity_index in EquityIndexChoices:
        logger.info(
            "Ingesting sector analysis for %s from %s to %s.",
            equity_index.value,
            start_date.isoformat(),
            end_date.isoformat(),
        )
        results.extend(
            ingest_equity_index_subsector_daily_moves_for_date_range(
                equity_index=equity_index,
                start_date=start_date,
                end_date=end_date,
            )
        )
    return results


class SubsectorDailyMove(TypedDict):
    """One stored subsector day move returned by the lookup helpers."""

    date: str
    equity_index: EquityIndexChoices
    sector: EquitySectorChoices
    subsector: EquitySubsectorChoices
    weight: float
    daily_return: float
    contribution: float
    top_movers: list[SubsectorTopMover]


class SubsectorDailyMovesForLocation(TypedDict):
    """Stored subsector day moves for one location on one trading day."""

    location: LocationChoices
    date: str
    equity_index: EquityIndexChoices
    subsectors: list[SubsectorDailyMove]


def _list_validated_subsector_top_movers(
    subsector_move: IndexSubsectorDailyMoveModel,
) -> list[SubsectorTopMover]:
    """Validate the stored 'top_movers' JSON on one subsector move."""
    if subsector_move.top_movers is None:
        raise ValueError(
            "Stored top movers are missing for "
            f"{subsector_move.equity_index} "
            f"{subsector_move.sector}/{subsector_move.subsector} "
            f"on {subsector_move.date.isoformat()}."
        )
    validated_top_movers: list[SubsectorTopMover] = (
        _SUBSECTOR_TOP_MOVERS_ADAPTER.validate_python(subsector_move.top_movers)
    )
    return [
        SubsectorTopMover(
            company=top_mover["company"],
            ticker=top_mover["ticker"],
            weight=top_mover["weight"],
            daily_return=top_mover["daily_return"],
            contribution=top_mover["contribution"],
        )
        for top_mover in validated_top_movers
    ]


def _get_subsector_daily_move(
    subsector_move: IndexSubsectorDailyMoveModel,
) -> SubsectorDailyMove:
    """Map one stored subsector move into the lookup payload."""
    return SubsectorDailyMove(
        date=subsector_move.date.isoformat(),
        equity_index=EquityIndexChoices(value=subsector_move.equity_index),
        sector=EquitySectorChoices(value=subsector_move.sector),
        subsector=EquitySubsectorChoices(value=subsector_move.subsector),
        weight=subsector_move.weight,
        daily_return=subsector_move.daily_return,
        contribution=subsector_move.contribution,
        top_movers=_list_validated_subsector_top_movers(subsector_move=subsector_move),
    )


def _list_stored_subsector_daily_moves(
    equity_index: EquityIndexChoices,
    start_date: date,
    end_date: date,
) -> list[SubsectorDailyMove]:
    """
    Map stored subsector moves for one equity index across an inclusive date
    window.
    """
    subsector_moves: QuerySet[IndexSubsectorDailyMoveModel] = (
        IndexSubsectorDailyMoveModel.objects.filter(
            equity_index=equity_index.value,
            date__gte=start_date,
            date__lte=end_date,
        ).order_by("date", "sector", "subsector")
    )
    return [
        _get_subsector_daily_move(subsector_move=subsector_move)
        for subsector_move in subsector_moves
    ]


def list_subsector_daily_moves_for_equity_index_on_date(
    equity_index: EquityIndexChoices,
    target_date: date,
) -> list[SubsectorDailyMove]:
    """Return stored subsector day moves for one equity index on one date."""
    return _list_stored_subsector_daily_moves(
        equity_index=equity_index, start_date=target_date, end_date=target_date
    )


def list_subsector_daily_moves_for_equity_index_in_date_range(
    equity_index: EquityIndexChoices,
    start_date: date,
    end_date: date,
) -> list[SubsectorDailyMove]:
    """
    Return stored subsector day moves for one equity index from start through end
    inclusive.
    """
    return _list_stored_subsector_daily_moves(
        equity_index=equity_index, start_date=start_date, end_date=end_date
    )


def list_subsector_daily_moves_for_location_on_date(
    location: LocationChoices,
    target_date: date,
) -> SubsectorDailyMovesForLocation:
    """Return stored subsector day moves for one location's equity index on one date."""
    equity_index: EquityIndexChoices | None = EQUITY_INDEX_BY_LOCATION.get(location)
    if equity_index is None:
        raise ValueError(f"No equity index mapped for location {location.value}.")
    return SubsectorDailyMovesForLocation(
        location=location,
        date=target_date.isoformat(),
        equity_index=equity_index,
        subsectors=list_subsector_daily_moves_for_equity_index_on_date(
            equity_index=equity_index,
            target_date=target_date,
        ),
    )


def get_latest_sector_analysis_date(
    location: LocationChoices,
) -> date | None:
    """Return the latest stored subsector move date for this location's equity index."""
    equity_index: EquityIndexChoices | None = EQUITY_INDEX_BY_LOCATION.get(location)
    if equity_index is None:
        raise ValueError(f"No equity index mapped for location {location.value}.")
    latest_move_date: date | None = (
        IndexSubsectorDailyMoveModel.objects.filter(equity_index=equity_index.value)
        .order_by("-date")
        .values_list("date", flat=True)
        .first()
    )
    return latest_move_date
