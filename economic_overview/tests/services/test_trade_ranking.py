"""Tests for trade ranking ingestion helpers."""

from datetime import date
from unittest.mock import MagicMock, patch

from django.test import TestCase

from core.models import OperationOutcomeChoices
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
)
from economic_overview.models.trade_ranking import (
    TradeBreakdownChoices,
    TradeFlowChoices,
    TradeRankingModel,
    TradeTypeChoices,
)
from economic_overview.services.scrapers.common import (
    ScrapedTradeProductPartnerRanking,
    ScrapedTradeRanking,
    TradeProductCodesByPeriodFlow,
)
from economic_overview.services.trade_ranking import (
    TradeRankingIngestReport,
    TradeRankingLocationResult,
    _list_trade_rankings_from_product_partner_scrape,
    _list_trade_rankings_from_topn_scrape,
    _replace_trade_ranking_product_partner_sets,
    ingest_trade_rankings,
    upsert_trade_rankings,
)


class TestUpsertTradeRankings(TestCase):
    """Replace trade ranking sets from normalized scrape rankings."""

    def test_upsert_trade_rankings_replaces_topn_set(self) -> None:
        """
        GIVEN an existing merchandise ranking for FR import product
        WHEN upsert_trade_rankings writes a new Top list
        THEN only the new product codes remain for that ranking set
        """
        TradeRankingModel.objects.create(
            trade_type=TradeTypeChoices.MERCHANDISE.value,
            location=EconomicDataLocationChoices.FR.value,
            period=date(year=2023, month=1, day=1),
            flow=TradeFlowChoices.IMPORT,
            breakdown=TradeBreakdownChoices.PRODUCT,
            rank=1,
            product_code="27",
            product_label="Old fuels",
            partner_code="",
            partner_label="",
            trade_value=1.0,
            source=EconomicDataSourceChoices.EUROSTAT.value,
        )
        upserted_count: int = upsert_trade_rankings(
            location=EconomicDataLocationChoices.FR,
            trade_rankings=_list_trade_rankings_from_topn_scrape(
                scraped_rankings=[
                    ScrapedTradeRanking(
                        period=date(year=2023, month=1, day=1),
                        flow=TradeFlowChoices.IMPORT,
                        breakdown=TradeBreakdownChoices.PRODUCT,
                        rank=1,
                        item_code="87",
                        item_label="Vehicles",
                        trade_value=100.0,
                    ),
                    ScrapedTradeRanking(
                        period=date(year=2023, month=1, day=1),
                        flow=TradeFlowChoices.IMPORT,
                        breakdown=TradeBreakdownChoices.PRODUCT,
                        rank=2,
                        item_code="84",
                        item_label="Machinery",
                        trade_value=80.0,
                    ),
                ]
            ),
            trade_type=TradeTypeChoices.MERCHANDISE,
        )
        assert upserted_count == 2
        rankings: list[TradeRankingModel] = list(
            TradeRankingModel.objects.filter(
                trade_type=TradeTypeChoices.MERCHANDISE.value,
                location=EconomicDataLocationChoices.FR.value,
                period=date(year=2023, month=1, day=1),
                flow=TradeFlowChoices.IMPORT,
                breakdown=TradeBreakdownChoices.PRODUCT,
            ).order_by("rank")
        )
        assert [
            (ranking.rank, ranking.product_code, ranking.trade_value)
            for ranking in rankings
        ] == [(1, "87", 100.0), (2, "84", 80.0)]

    def test_upsert_trade_rankings_replaces_product_partner_set(self) -> None:
        """
        GIVEN an existing energy partner ranking for FR crude imports
        WHEN upsert_trade_rankings writes a new Top partner list
        THEN only the new partners remain for that product ranking set
        """
        TradeRankingModel.objects.create(
            trade_type=TradeTypeChoices.ENERGY.value,
            location=EconomicDataLocationChoices.FR.value,
            period=date(year=2023, month=1, day=1),
            flow=TradeFlowChoices.IMPORT,
            breakdown=TradeBreakdownChoices.PRODUCT_PARTNER,
            product_code="2709",
            product_label="Crude petroleum",
            partner_code="XX",
            partner_label="Old",
            rank=1,
            trade_value=1.0,
            source=EconomicDataSourceChoices.EUROSTAT.value,
        )
        upserted_count: int = upsert_trade_rankings(
            location=EconomicDataLocationChoices.FR,
            trade_rankings=_list_trade_rankings_from_product_partner_scrape(
                scraped_rankings=[
                    ScrapedTradeProductPartnerRanking(
                        period=date(year=2023, month=1, day=1),
                        flow=TradeFlowChoices.IMPORT,
                        product_code="2709",
                        product_label="Crude petroleum",
                        partner_code="NO",
                        partner_label="Norway",
                        rank=1,
                        trade_value=50.0,
                    )
                ]
            ),
            trade_type=TradeTypeChoices.ENERGY,
        )
        assert upserted_count == 1
        rankings: list[TradeRankingModel] = list(
            TradeRankingModel.objects.filter(
                trade_type=TradeTypeChoices.ENERGY.value,
                location=EconomicDataLocationChoices.FR.value,
                product_code="2709",
            )
        )
        assert [
            (ranking.partner_code, ranking.rank, ranking.trade_value)
            for ranking in rankings
        ] == [("NO", 1, 50.0)]

    def test_replace_trade_ranking_product_partner_sets_clears_empty_scrape(
        self,
    ) -> None:
        """
        GIVEN an existing product×partner ranking set for FR crude imports
        WHEN the expected product has no scraped partners
        THEN that ranking set is cleared
        """
        TradeRankingModel.objects.create(
            trade_type=TradeTypeChoices.ENERGY.value,
            location=EconomicDataLocationChoices.FR.value,
            period=date(year=2023, month=1, day=1),
            flow=TradeFlowChoices.IMPORT,
            breakdown=TradeBreakdownChoices.PRODUCT_PARTNER,
            product_code="2709",
            product_label="Crude petroleum",
            partner_code="XX",
            partner_label="Old",
            rank=1,
            trade_value=1.0,
            source=EconomicDataSourceChoices.EUROSTAT.value,
        )
        upserted_count: int = _replace_trade_ranking_product_partner_sets(
            location=EconomicDataLocationChoices.FR,
            trade_product_codes_by_period_flow=[
                TradeProductCodesByPeriodFlow(
                    period=date(year=2023, month=1, day=1),
                    flow=TradeFlowChoices.IMPORT,
                    product_codes=["2709"],
                )
            ],
            trade_rankings=[],
            trade_type=TradeTypeChoices.ENERGY,
        )
        assert upserted_count == 0
        assert (
            TradeRankingModel.objects.filter(
                trade_type=TradeTypeChoices.ENERGY.value,
                location=EconomicDataLocationChoices.FR.value,
                product_code="2709",
                breakdown=TradeBreakdownChoices.PRODUCT_PARTNER,
            ).count()
            == 0
        )


class TestIngestTradeRankings(TestCase):
    """Gate trade ingest on calendar day 1 unless forced."""

    @patch(
        target="economic_overview.services.trade_ranking._scrape_trade_rankings_location"
    )
    def test_ingest_trade_rankings_skips_outside_first_of_month(
        self, mock_scrape_location: MagicMock
    ) -> None:
        """
        GIVEN a mid-month as_of date
        WHEN ingest_trade_rankings runs without force
        THEN the run is skipped and no location scrape is called
        """
        report: TradeRankingIngestReport = ingest_trade_rankings(
            trade_type=TradeTypeChoices.MERCHANDISE,
            as_of=date(year=2025, month=11, day=4),
        )
        assert report == TradeRankingIngestReport(
            as_of="2025-11-04",
            status=OperationOutcomeChoices.SKIPPED,
            message=("Skipped: 2025-11-04 is not the first calendar day of the month."),
            results=[],
        )
        mock_scrape_location.assert_not_called()

    @patch(
        target="economic_overview.services.trade_ranking._upsert_scraped_trade_ranking"
    )
    @patch(
        target="economic_overview.services.trade_ranking._scrape_trade_rankings_location"
    )
    def test_ingest_trade_rankings_runs_on_first_of_month(
        self,
        mock_scrape_location: MagicMock,
        mock_apply_scrape: MagicMock,
    ) -> None:
        """
        GIVEN the first calendar day of the month
        WHEN ingest_trade_rankings runs for one trade type
        THEN each trade location is scraped concurrently then upserted
        """
        mock_scrape_location.return_value = MagicMock()
        mock_apply_scrape.return_value = TradeRankingLocationResult(
            location=EconomicDataLocationChoices.FR,
            trade_type=TradeTypeChoices.MERCHANDISE,
            status=OperationOutcomeChoices.SUCCESS,
            upserted_count=1,
            message="ok",
        )
        report: TradeRankingIngestReport = ingest_trade_rankings(
            trade_type=TradeTypeChoices.MERCHANDISE,
            as_of=date(year=2025, month=11, day=1),
        )
        assert report == TradeRankingIngestReport(
            as_of="2025-11-01",
            status=OperationOutcomeChoices.SUCCESS,
            message="Merchandise trade ranking ingest: 3 location(s) updated, 0 failed.",
            results=[
                TradeRankingLocationResult(
                    location=EconomicDataLocationChoices.FR,
                    trade_type=TradeTypeChoices.MERCHANDISE,
                    status=OperationOutcomeChoices.SUCCESS,
                    upserted_count=1,
                    message="ok",
                ),
                TradeRankingLocationResult(
                    location=EconomicDataLocationChoices.FR,
                    trade_type=TradeTypeChoices.MERCHANDISE,
                    status=OperationOutcomeChoices.SUCCESS,
                    upserted_count=1,
                    message="ok",
                ),
                TradeRankingLocationResult(
                    location=EconomicDataLocationChoices.FR,
                    trade_type=TradeTypeChoices.MERCHANDISE,
                    status=OperationOutcomeChoices.SUCCESS,
                    upserted_count=1,
                    message="ok",
                ),
            ],
        )
        assert mock_scrape_location.call_count == 3
        assert mock_apply_scrape.call_count == 3

    @patch(
        target="economic_overview.services.trade_ranking._upsert_scraped_trade_ranking"
    )
    @patch(
        target="economic_overview.services.trade_ranking._scrape_trade_rankings_location"
    )
    def test_ingest_trade_rankings_partial_when_any_location_fails(
        self,
        mock_scrape_location: MagicMock,
        mock_apply_scrape: MagicMock,
    ) -> None:
        """
        GIVEN one location succeeds and another fails
        WHEN ingest_trade_rankings aggregates the run
        THEN the overall status is partial
        """
        mock_scrape_location.return_value = MagicMock()
        mock_apply_scrape.side_effect = [
            TradeRankingLocationResult(
                location=EconomicDataLocationChoices.US,
                trade_type=TradeTypeChoices.MERCHANDISE,
                status=OperationOutcomeChoices.SUCCESS,
                upserted_count=2,
                message="ok",
            ),
            TradeRankingLocationResult(
                location=EconomicDataLocationChoices.FR,
                trade_type=TradeTypeChoices.MERCHANDISE,
                status=OperationOutcomeChoices.ERROR,
                upserted_count=0,
                message="scrape error",
            ),
            TradeRankingLocationResult(
                location=EconomicDataLocationChoices.JP,
                trade_type=TradeTypeChoices.MERCHANDISE,
                status=OperationOutcomeChoices.SUCCESS,
                upserted_count=1,
                message="ok",
            ),
        ]
        report: TradeRankingIngestReport = ingest_trade_rankings(
            trade_type=TradeTypeChoices.MERCHANDISE,
            as_of=date(year=2025, month=11, day=1),
        )
        assert report == TradeRankingIngestReport(
            as_of="2025-11-01",
            status=OperationOutcomeChoices.PARTIAL,
            message="Merchandise trade ranking ingest: 2 location(s) updated, 1 failed.",
            results=[
                TradeRankingLocationResult(
                    location=EconomicDataLocationChoices.US,
                    trade_type=TradeTypeChoices.MERCHANDISE,
                    status=OperationOutcomeChoices.SUCCESS,
                    upserted_count=2,
                    message="ok",
                ),
                TradeRankingLocationResult(
                    location=EconomicDataLocationChoices.FR,
                    trade_type=TradeTypeChoices.MERCHANDISE,
                    status=OperationOutcomeChoices.ERROR,
                    upserted_count=0,
                    message="scrape error",
                ),
                TradeRankingLocationResult(
                    location=EconomicDataLocationChoices.JP,
                    trade_type=TradeTypeChoices.MERCHANDISE,
                    status=OperationOutcomeChoices.SUCCESS,
                    upserted_count=1,
                    message="ok",
                ),
            ],
        )
