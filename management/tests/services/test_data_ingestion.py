"""Tests for the Market Watch day / historical ingest orchestrator."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

from bond_market_overview.services.bond_auctions import (
    BondAuctionIngestionResult,
    BondAuctionIngestionRunResult,
)
from core.models import OperationOutcomeChoices
from core.services.locks import ResourceLocked
from management.services.data_ingestion import (
    BondAuctionsStepDetail,
    DayIngestRunResult,
    DayIngestStepName,
    DayIngestStepResult,
    EarningsStepDetail,
    EconomicsStepDetail,
    EmptyDayIngestStepDetail,
    HistoricalIngestRunResult,
    SectorAnalysisStepDetail,
    StirStepDetail,
    _StepRunOutcome,
    ingest_bond_auctions_step,
    ingest_market_watch_date_range,
    ingest_market_watch_day,
)


class TestIngestBondAuctionsStep(SimpleTestCase):
    """Unit tests for the bond-auctions day-ingest step."""

    @patch(target="management.services.data_ingestion.ingest_bond_auctions")
    @patch(
        target=(
            "management.services.data_ingestion.get_lookback_start_for_bond_auction_results"
        )
    )
    def test_ingest_bond_auctions_step_uses_results_lookback(
        self,
        mock_lookback_start: MagicMock,
        mock_ingest_bond_auctions: MagicMock,
    ) -> None:
        """
        GIVEN a target date and no auctions still missing results
        WHEN bond auction ingest runs
        THEN it uses the scheduled results lookback and returns SUCCESS
        """
        target_date: date = date(year=2025, month=12, day=15)
        lookback_start: date = date(year=2025, month=10, day=13)
        mock_lookback_start.return_value = lookback_start
        mock_ingest_bond_auctions.return_value = BondAuctionIngestionRunResult(
            start_date=lookback_start.isoformat(),
            end_date=target_date.isoformat(),
            results=[],
        )

        result: _StepRunOutcome = ingest_bond_auctions_step(target_date=target_date)

        assert result == _StepRunOutcome(
            status=OperationOutcomeChoices.SUCCESS,
            detail=BondAuctionsStepDetail(
                start_date="2025-10-13",
                end_date="2025-12-15",
                results=[],
                missing_bond_labels=[],
            ),
        )
        mock_lookback_start.assert_called_once_with(as_of=target_date)
        mock_ingest_bond_auctions.assert_called_once_with(
            start_date=lookback_start,
            end_date=target_date,
        )

    @patch(target="management.services.data_ingestion.ingest_bond_auctions")
    @patch(
        target=(
            "management.services.data_ingestion.get_lookback_start_for_bond_auction_results"
        )
    )
    def test_ingest_bond_auctions_step_partial_when_results_missing(
        self,
        mock_lookback_start: MagicMock,
        mock_ingest_bond_auctions: MagicMock,
    ) -> None:
        """
        GIVEN ingest reports scraped auctions still missing results
        WHEN bond auction ingest runs
        THEN the step returns PARTIAL with those auction labels
        """
        target_date: date = date(year=2025, month=12, day=15)
        lookback_start: date = date(year=2025, month=10, day=13)
        mock_lookback_start.return_value = lookback_start
        location_result: BondAuctionIngestionResult = BondAuctionIngestionResult(
            location="US",
            auctions_upserted=0,
            start_date=lookback_start.isoformat(),
            end_date=target_date.isoformat(),
            missing_bond_labels=["US 2025-11-18 912828ABC"],
        )
        mock_ingest_bond_auctions.return_value = BondAuctionIngestionRunResult(
            start_date=lookback_start.isoformat(),
            end_date=target_date.isoformat(),
            results=[location_result],
        )

        result: _StepRunOutcome = ingest_bond_auctions_step(target_date=target_date)

        assert result == _StepRunOutcome(
            status=OperationOutcomeChoices.PARTIAL,
            detail=BondAuctionsStepDetail(
                start_date="2025-10-13",
                end_date="2025-12-15",
                results=[location_result],
                missing_bond_labels=["US 2025-11-18 912828ABC"],
            ),
        )


class TestIngestMarketWatchDay(SimpleTestCase):
    """Unit tests for 'ingest_market_watch_day' step orchestration."""

    @patch(
        target=(
            "management.services.data_ingestion.record_day_ingest_scheduled_task_runs_and_queue_dependents"
        )
    )
    @patch(target="management.services.data_ingestion.ingest_economics_step")
    @patch(target="management.services.data_ingestion.ingest_bond_auctions_step")
    @patch(target="management.services.data_ingestion.ingest_earnings_step")
    @patch(target="management.services.data_ingestion.ingest_sector_analysis_step")
    @patch(target="management.services.data_ingestion.ingest_stir_step")
    @patch(target="management.services.data_ingestion.ingest_market_prices_step")
    @patch(target="management.services.data_ingestion.acquire_redis_lock")
    def test_ingest_market_watch_day_continues_after_locked_step(
        self,
        mock_acquire_redis_lock: MagicMock,
        mock_market_prices: MagicMock,
        mock_stir: MagicMock,
        mock_sector: MagicMock,
        mock_earnings: MagicMock,
        mock_auctions: MagicMock,
        mock_economics: MagicMock,
        mock_record_scheduled_task_runs: MagicMock,
    ) -> None:
        """
        GIVEN market prices are locked and later steps succeed
        WHEN running day ingest
        THEN prices are skipped, remaining steps still run, and scheduled-task runs record
        """
        mock_record_scheduled_task_runs.return_value = None

        class _LockContext:
            def __enter__(self) -> bool:
                raise ResourceLocked(detail="Market price ingestion is locked.")

            def __exit__(
                self,
                exc_type: type[BaseException] | None,
                exc: BaseException | None,
                traceback: object,
            ) -> None:
                return None

        class _OkLockContext:
            def __enter__(self) -> bool:
                return True

            def __exit__(
                self,
                exc_type: type[BaseException] | None,
                exc: BaseException | None,
                traceback: object,
            ) -> None:
                return None

        lock_call_count: list[int] = [0]

        def _lock_side_effect(**kwargs: object) -> _LockContext | _OkLockContext:
            lock_call_count[0] += 1
            if lock_call_count[0] == 1:
                return _LockContext()
            return _OkLockContext()

        mock_acquire_redis_lock.side_effect = _lock_side_effect
        stir_detail: StirStepDetail = StirStepDetail(scraped_count=0, ingested_count=0)
        sector_detail: SectorAnalysisStepDetail = SectorAnalysisStepDetail(results=[])
        earnings_detail: EarningsStepDetail = EarningsStepDetail(
            as_of="2025-12-15",
            earnings_results_count=0,
            weight_results_count=0,
            tickers_failed=[],
        )
        auctions_detail: BondAuctionsStepDetail = BondAuctionsStepDetail(
            start_date="2025-12-15",
            end_date="2025-12-15",
            results=[],
            missing_bond_labels=[],
        )
        economics_detail: EconomicsStepDetail = EconomicsStepDetail(
            updated_indicators=[],
            indicator_not_updated=[],
            schedule_not_updated=[],
        )
        mock_stir.return_value = _StepRunOutcome(
            status=OperationOutcomeChoices.SUCCESS,
            detail=stir_detail,
        )
        mock_sector.return_value = _StepRunOutcome(
            status=OperationOutcomeChoices.SUCCESS,
            detail=sector_detail,
        )
        mock_earnings.return_value = _StepRunOutcome(
            status=OperationOutcomeChoices.SUCCESS,
            detail=earnings_detail,
        )
        mock_auctions.return_value = _StepRunOutcome(
            status=OperationOutcomeChoices.SUCCESS,
            detail=auctions_detail,
        )
        mock_economics.return_value = _StepRunOutcome(
            status=OperationOutcomeChoices.SUCCESS,
            detail=economics_detail,
        )

        result: DayIngestRunResult = ingest_market_watch_day(
            target_date=date(year=2025, month=12, day=15)
        )

        assert result == DayIngestRunResult(
            date="2025-12-15",
            steps=[
                DayIngestStepResult(
                    name=DayIngestStepName.MARKET_PRICES,
                    status=OperationOutcomeChoices.SKIPPED,
                    detail=EmptyDayIngestStepDetail(),
                    error="Market price ingestion is locked.",
                ),
                DayIngestStepResult(
                    name=DayIngestStepName.STIR,
                    status=OperationOutcomeChoices.SUCCESS,
                    detail=stir_detail,
                    error=None,
                ),
                DayIngestStepResult(
                    name=DayIngestStepName.SECTOR_ANALYSIS,
                    status=OperationOutcomeChoices.SUCCESS,
                    detail=sector_detail,
                    error=None,
                ),
                DayIngestStepResult(
                    name=DayIngestStepName.EARNINGS,
                    status=OperationOutcomeChoices.SUCCESS,
                    detail=earnings_detail,
                    error=None,
                ),
                DayIngestStepResult(
                    name=DayIngestStepName.BOND_AUCTIONS,
                    status=OperationOutcomeChoices.SUCCESS,
                    detail=auctions_detail,
                    error=None,
                ),
                DayIngestStepResult(
                    name=DayIngestStepName.ECONOMICS,
                    status=OperationOutcomeChoices.SUCCESS,
                    detail=economics_detail,
                    error=None,
                ),
            ],
        )
        assert mock_market_prices.call_count == 0
        assert mock_stir.call_count == 1
        assert mock_sector.call_count == 1
        assert mock_earnings.call_count == 1
        assert mock_auctions.call_count == 1
        assert mock_economics.call_count == 1
        assert mock_record_scheduled_task_runs.call_count == 6


class TestIngestMarketWatchDateRange(SimpleTestCase):
    """Unit tests for calendar-day historical ingest."""

    @patch(target="management.services.data_ingestion.ingest_market_watch_day")
    def test_ingest_market_watch_date_range_loops_calendar_days(
        self, mock_day_ingest: MagicMock
    ) -> None:
        """
        GIVEN an inclusive three-day window including a weekend day
        WHEN running historical ingest
        THEN every calendar day is ingested once and returned in order
        """
        mock_day_ingest.side_effect = [
            DayIngestRunResult(date="2025-12-13", steps=[]),
            DayIngestRunResult(date="2025-12-14", steps=[]),
            DayIngestRunResult(date="2025-12-15", steps=[]),
        ]

        result: HistoricalIngestRunResult = ingest_market_watch_date_range(
            start_date=date(year=2025, month=12, day=13),
            end_date=date(year=2025, month=12, day=15),
        )

        assert result == HistoricalIngestRunResult(
            start_date="2025-12-13",
            end_date="2025-12-15",
            days=[
                DayIngestRunResult(date="2025-12-13", steps=[]),
                DayIngestRunResult(date="2025-12-14", steps=[]),
                DayIngestRunResult(date="2025-12-15", steps=[]),
            ],
        )
        assert mock_day_ingest.call_count == 3
        assert [
            call.kwargs["target_date"] for call in mock_day_ingest.call_args_list
        ] == [
            date(year=2025, month=12, day=13),
            date(year=2025, month=12, day=14),
            date(year=2025, month=12, day=15),
        ]

    def test_ingest_market_watch_date_range_rejects_inverted_window(self) -> None:
        """
        GIVEN end_date before start_date
        WHEN running historical ingest
        THEN ValueError is raised
        """
        with self.assertRaises(expected_exception=ValueError):
            ingest_market_watch_date_range(
                start_date=date(year=2025, month=12, day=15),
                end_date=date(year=2025, month=12, day=14),
            )
