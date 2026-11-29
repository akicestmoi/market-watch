"""Tests for sector-analysis catalog aggregation and ingestion."""

from datetime import date
from unittest.mock import MagicMock, Mock, mock_open, patch

from django.test import TestCase

from market_overview.models.common import EquityIndexChoices
from market_overview.models.sector_analysis import (
    IndexSubsectorDailyMoveModel,
    SingleNameModel,
)
from market_overview.services.sector_analysis import (
    SectorAnalysisIngestionResult,
    SingleNameCatalogEntry,
    SubsectorTopMover,
    _aggregate_subsector_day_moves,
    _SingleNameDayInput,
    _SubsectorDayAggregate,
    ingest_equity_index_subsector_daily_moves,
    ingest_equity_index_subsector_daily_moves_for_date_range,
    list_single_name_catalog_entries,
    seed_single_name_catalog_from_json,
)


class TestAggregateSubsectorDayMoves(TestCase):
    """Test cases for '_aggregate_subsector_day_moves'."""

    def test_aggregate_subsector_day_moves(self) -> None:
        """
        GIVEN two names in one subsector and one name in another
        WHEN '_aggregate_subsector_day_moves' is called
        THEN weight, return, contribution, and top movers match the formulas
        """
        day_inputs: list[_SingleNameDayInput] = [
            _SingleNameDayInput(
                company="Soft A",
                ticker="SA",
                sector="Technology",
                subsector="Software",
                weight=10.0,
                daily_return=2.0,
            ),
            _SingleNameDayInput(
                company="Soft B",
                ticker="SB",
                sector="Technology",
                subsector="Software",
                weight=30.0,
                daily_return=-1.0,
            ),
            _SingleNameDayInput(
                company="Bank A",
                ticker="BA",
                sector="Financials",
                subsector="Banks",
                weight=20.0,
                daily_return=1.5,
            ),
        ]

        result: list[_SubsectorDayAggregate] = _aggregate_subsector_day_moves(
            day_inputs=day_inputs
        )

        assert [
            _SubsectorDayAggregate(
                sector=item.sector,
                subsector=item.subsector,
                weight=round(number=item.weight, ndigits=6),
                daily_return=round(number=item.daily_return, ndigits=6),
                contribution=round(number=item.contribution, ndigits=6),
                top_movers=[
                    SubsectorTopMover(
                        company=mover["company"],
                        ticker=mover["ticker"],
                        weight=round(number=mover["weight"], ndigits=6),
                        daily_return=round(number=mover["daily_return"], ndigits=6),
                        contribution=round(number=mover["contribution"], ndigits=6),
                    )
                    for mover in item.top_movers
                ],
            )
            for item in result
        ] == [
            _SubsectorDayAggregate(
                sector="Financials",
                subsector="Banks",
                weight=20.0,
                daily_return=1.5,
                contribution=0.3,
                top_movers=[
                    SubsectorTopMover(
                        company="Bank A",
                        ticker="BA",
                        weight=20.0,
                        daily_return=1.5,
                        contribution=0.3,
                    )
                ],
            ),
            _SubsectorDayAggregate(
                sector="Technology",
                subsector="Software",
                weight=40.0,
                daily_return=-0.25,
                contribution=-0.1,
                top_movers=[
                    SubsectorTopMover(
                        company="Soft B",
                        ticker="SB",
                        weight=30.0,
                        daily_return=-1.0,
                        contribution=-0.3,
                    ),
                    SubsectorTopMover(
                        company="Soft A",
                        ticker="SA",
                        weight=10.0,
                        daily_return=2.0,
                        contribution=0.2,
                    ),
                ],
            ),
        ]


class TestIngestEquityIndexSubsectorDailyMoves(TestCase):
    """Test cases for 'ingest_equity_index_subsector_daily_moves'."""

    @patch(
        target="market_overview.services.sector_analysis.get_yahoo_finance_daily_returns_for_date_range"
    )
    @patch(
        target="market_overview.services.sector_analysis.WEIGHT_SCRAP_MAP",
        new_callable=dict,
    )
    @patch(
        target="market_overview.services.sector_analysis.list_single_name_catalog_entries"
    )
    def test_ingest_equity_index_subsector_daily_moves(
        self,
        mock_list_catalog: MagicMock,
        mock_weight_scrap_map: MagicMock,
        mock_returns: MagicMock,
    ) -> None:
        """
        GIVEN catalog names with weights and Yahoo returns
        WHEN ingest_equity_index_subsector_daily_moves runs for SPX
        THEN subsector moves and top movers are upserted
        """
        mock_list_catalog.return_value = [
            SingleNameCatalogEntry(
                company="Apple",
                ticker="AAPL",
                sector="Information Technology",
                subsector="Technology Hardware",
                equity_index=EquityIndexChoices.SPX,
            ),
            SingleNameCatalogEntry(
                company="Missing Weight Co",
                ticker="MISS",
                sector="Financials",
                subsector="Banks",
                equity_index=EquityIndexChoices.SPX,
            ),
            SingleNameCatalogEntry(
                company="Missing Return Co",
                ticker="NR",
                sector="Energy",
                subsector="Oil",
                equity_index=EquityIndexChoices.SPX,
            ),
        ]
        weight_scraper: Mock = Mock()
        weight_scraper.return_value = {"AAPL": 8.0, "NR": 1.0}
        mock_weight_scrap_map[EquityIndexChoices.SPX] = weight_scraper
        mock_returns.return_value = {date(year=2026, month=11, day=18): {"AAPL": 1.25}}

        result: SectorAnalysisIngestionResult = (
            ingest_equity_index_subsector_daily_moves(
                equity_index=EquityIndexChoices.SPX,
                target_date=date(year=2026, month=11, day=18),
            )
        )

        assert result == SectorAnalysisIngestionResult(
            date="2026-11-18",
            equity_index=EquityIndexChoices.SPX,
            subsectors_upserted=1,
            names_missing_weight=["MISS"],
            names_missing_return=["NR"],
        )
        stored: list[IndexSubsectorDailyMoveModel] = list(
            IndexSubsectorDailyMoveModel.objects.all()
        )
        assert [
            (
                row.equity_index,
                row.date.isoformat(),
                row.sector,
                row.subsector,
                row.weight,
                row.daily_return,
                row.contribution,
                row.top_movers,
            )
            for row in stored
        ] == [
            (
                "SPX",
                "2026-11-18",
                "Information Technology",
                "Technology Hardware",
                8.0,
                1.25,
                0.1,
                [
                    SubsectorTopMover(
                        company="Apple",
                        ticker="AAPL",
                        weight=8.0,
                        daily_return=1.25,
                        contribution=0.1,
                    )
                ],
            )
        ]

    @patch(
        target="market_overview.services.sector_analysis.get_yahoo_finance_daily_returns_for_date_range"
    )
    @patch(
        target="market_overview.services.sector_analysis.WEIGHT_SCRAP_MAP",
        new_callable=dict,
    )
    @patch(
        target="market_overview.services.sector_analysis.list_single_name_catalog_entries"
    )
    def test_ingest_equity_index_subsector_daily_moves_for_date_range(
        self,
        mock_list_catalog: MagicMock,
        mock_weight_scrap_map: MagicMock,
        mock_returns: MagicMock,
    ) -> None:
        """
        GIVEN Yahoo returns for two trading days
        WHEN ingest_equity_index_subsector_daily_moves_for_date_range runs
        THEN one subsector move is upserted per day
        """
        mock_list_catalog.return_value = [
            SingleNameCatalogEntry(
                company="Apple",
                ticker="AAPL",
                sector="Information Technology",
                subsector="Technology Hardware",
                equity_index=EquityIndexChoices.SPX,
            ),
        ]
        weight_scraper: Mock = Mock()
        weight_scraper.return_value = {"AAPL": 8.0}
        mock_weight_scrap_map[EquityIndexChoices.SPX] = weight_scraper
        mock_returns.return_value = {
            date(year=2026, month=11, day=17): {"AAPL": 1.0},
            date(year=2026, month=11, day=18): {"AAPL": 2.0},
        }

        result: list[SectorAnalysisIngestionResult] = (
            ingest_equity_index_subsector_daily_moves_for_date_range(
                equity_index=EquityIndexChoices.SPX,
                start_date=date(year=2026, month=11, day=17),
                end_date=date(year=2026, month=11, day=18),
            )
        )

        assert result == [
            SectorAnalysisIngestionResult(
                date="2026-11-17",
                equity_index=EquityIndexChoices.SPX,
                subsectors_upserted=1,
                names_missing_weight=[],
                names_missing_return=[],
            ),
            SectorAnalysisIngestionResult(
                date="2026-11-18",
                equity_index=EquityIndexChoices.SPX,
                subsectors_upserted=1,
                names_missing_weight=[],
                names_missing_return=[],
            ),
        ]
        assert IndexSubsectorDailyMoveModel.objects.count() == 2


class TestSingleNameCatalog(TestCase):
    """Test cases for the Postgres single-name catalog."""

    @patch(
        target="market_overview.services.sector_analysis.open",
        new_callable=mock_open,
    )
    @patch(target="market_overview.services.sector_analysis.json.load")
    def test_seed_single_name_catalog_from_json(
        self, mock_json_load: MagicMock, _mock_open: MagicMock
    ) -> None:
        """
        GIVEN a valid single_names.json payload
        WHEN seed_single_name_catalog_from_json runs
        THEN catalog rows are upserted and the entry count is returned
        """
        mock_json_load.return_value = [
            {
                "company": "Apple",
                "ticker": "AAPL",
                "sector": "Information Technology",
                "subsector": "Technology Hardware",
                "equity_index": "SPX",
            },
            {
                "company": "Accor SA",
                "ticker": "AC.PA",
                "sector": "Consumer Discretionary",
                "subsector": "Hotels",
                "equity_index": "CAC40",
            },
        ]

        catalog_entry_count: int = seed_single_name_catalog_from_json()

        assert catalog_entry_count == 2
        assert list(
            SingleNameModel.objects.order_by("equity_index", "ticker").values(
                "company", "ticker", "sector", "subsector", "equity_index"
            )
        ) == [
            SingleNameCatalogEntry(
                company="Accor SA",
                ticker="AC.PA",
                sector="Consumer Discretionary",
                subsector="Hotels",
                equity_index=EquityIndexChoices.CAC40,
            ),
            SingleNameCatalogEntry(
                company="Apple",
                ticker="AAPL",
                sector="Information Technology",
                subsector="Technology Hardware",
                equity_index=EquityIndexChoices.SPX,
            ),
        ]

    def test_list_single_name_catalog_entries_from_database(self) -> None:
        """
        GIVEN catalog rows stored in Postgres
        WHEN list_single_name_catalog_entries is filtered to SPX
        THEN only that equity index is returned
        """
        SingleNameModel.objects.create(
            company="Apple",
            ticker="AAPL",
            sector="Information Technology",
            subsector="Technology Hardware",
            equity_index=EquityIndexChoices.SPX,
        )
        SingleNameModel.objects.create(
            company="Accor SA",
            ticker="AC.PA",
            sector="Consumer Discretionary",
            subsector="Hotels",
            equity_index=EquityIndexChoices.CAC40,
        )

        catalog_entries: list[SingleNameCatalogEntry] = (
            list_single_name_catalog_entries(equity_index=EquityIndexChoices.SPX)
        )

        assert catalog_entries == [
            SingleNameCatalogEntry(
                company="Apple",
                ticker="AAPL",
                sector="Information Technology",
                subsector="Technology Hardware",
                equity_index=EquityIndexChoices.SPX,
            )
        ]

    def test_list_single_name_catalog_entries_empty_raises(self) -> None:
        """
        GIVEN an empty single-name catalog table
        WHEN list_single_name_catalog_entries is called
        THEN a ValueError asks to seed the catalog first
        """
        with self.assertRaises(expected_exception=ValueError) as raised:
            list_single_name_catalog_entries()
        assert "generate-base-catalog" in str(raised.exception)
