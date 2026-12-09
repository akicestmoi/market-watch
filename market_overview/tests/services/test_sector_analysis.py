"""Tests for sector-analysis members, ingestion, and strategy classification."""

from datetime import date
from unittest.mock import MagicMock, Mock, mock_open, patch

from django.test import SimpleTestCase, TestCase

from market_overview.models.common import EquityIndexChoices
from market_overview.models.sector_analysis import (
    IndexMemberModel,
    IndexSubsectorDailyMoveModel,
)
from market_overview.services.config import (
    EquitySectorChoices,
    EquitySubsectorChoices,
    InvestmentStrategyChoices,
)
from market_overview.services.sector_analysis import (
    IndexMember,
    IndexMembersCleanupResult,
    SectorAnalysisIngestionResult,
    SubsectorDailyMove,
    SubsectorTopMover,
    _aggregate_subsector_day_moves,
    _get_ordered_index_member_index,
    _get_subsector_daily_move,
    _SingleNameDayInput,
    _SubsectorDayAggregate,
    cleanup_exited_index_members,
    get_investment_strategy_for_equity_activity,
    ingest_equity_index_subsector_daily_moves,
    ingest_equity_index_subsector_daily_moves_for_date_range,
    list_active_index_members,
    list_index_members,
    seed_index_members_from_json,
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
                sector=EquitySectorChoices.TECHNOLOGY,
                subsector=EquitySubsectorChoices.SOFTWARE,
                weight=10.0,
                daily_return=2.0,
            ),
            _SingleNameDayInput(
                company="Soft B",
                ticker="SB",
                sector=EquitySectorChoices.TECHNOLOGY,
                subsector=EquitySubsectorChoices.SOFTWARE,
                weight=30.0,
                daily_return=-1.0,
            ),
            _SingleNameDayInput(
                company="Bank A",
                ticker="BA",
                sector=EquitySectorChoices.FINANCIALS,
                subsector=EquitySubsectorChoices.BANKING,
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
                sector=EquitySectorChoices.FINANCIALS,
                subsector=EquitySubsectorChoices.BANKING,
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
                sector=EquitySectorChoices.TECHNOLOGY,
                subsector=EquitySubsectorChoices.SOFTWARE,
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
    @patch(target="market_overview.services.sector_analysis.list_index_members")
    def test_ingest_equity_index_subsector_daily_moves(
        self,
        mock_list_index_members: MagicMock,
        mock_weight_scrap_map: MagicMock,
        mock_returns: MagicMock,
    ) -> None:
        """
        GIVEN index members with weights and Yahoo returns
        WHEN ingest_equity_index_subsector_daily_moves runs for SPX
        THEN subsector moves and top movers are upserted
        """
        mock_list_index_members.return_value = [
            IndexMember(
                company="Apple",
                ticker="AAPL",
                sector=EquitySectorChoices.INFORMATION_TECHNOLOGY,
                subsector=EquitySubsectorChoices.TECHNOLOGY_HARDWARE_STORAGE_AND_PERIPHERALS,
                equity_index=EquityIndexChoices.SPX,
            ),
            IndexMember(
                company="Missing Weight Co",
                ticker="MISS",
                sector=EquitySectorChoices.FINANCIALS,
                subsector=EquitySubsectorChoices.BANKING,
                equity_index=EquityIndexChoices.SPX,
            ),
            IndexMember(
                company="Missing Return Co",
                ticker="NR",
                sector=EquitySectorChoices.ENERGY,
                subsector=EquitySubsectorChoices.INTEGRATED_OIL_AND_GAS,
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
            _get_subsector_daily_move(subsector_move=subsector_move)
            for subsector_move in stored
        ] == [
            SubsectorDailyMove(
                date="2026-11-18",
                equity_index=EquityIndexChoices.SPX,
                sector=EquitySectorChoices.INFORMATION_TECHNOLOGY,
                subsector=EquitySubsectorChoices.TECHNOLOGY_HARDWARE_STORAGE_AND_PERIPHERALS,
                weight=8.0,
                daily_return=1.25,
                contribution=0.1,
                top_movers=[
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
    @patch(target="market_overview.services.sector_analysis.list_index_members")
    def test_ingest_equity_index_subsector_daily_moves_for_date_range(
        self,
        mock_list_index_members: MagicMock,
        mock_weight_scrap_map: MagicMock,
        mock_returns: MagicMock,
    ) -> None:
        """
        GIVEN Yahoo returns for two trading days
        WHEN ingest_equity_index_subsector_daily_moves_for_date_range runs
        THEN one subsector move is upserted per day
        """
        mock_list_index_members.return_value = [
            IndexMember(
                company="Apple",
                ticker="AAPL",
                sector=EquitySectorChoices.INFORMATION_TECHNOLOGY,
                subsector=EquitySubsectorChoices.TECHNOLOGY_HARDWARE_STORAGE_AND_PERIPHERALS,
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


class TestIndexMembers(TestCase):
    """Test cases for the Postgres index members."""

    @patch(
        target="market_overview.services.sector_analysis.open",
        new_callable=mock_open,
    )
    @patch(target="market_overview.services.sector_analysis.json.load")
    def test_seed_index_members_from_json(
        self, mock_json_load: MagicMock, _mock_open: MagicMock
    ) -> None:
        """
        GIVEN a valid index_members.json payload with entry/exit dates
        WHEN seed_index_members_from_json runs
        THEN index members are upserted including dates and the count is returned
        """
        mock_json_load.return_value = [
            {
                "company": "Apple",
                "ticker": "AAPL",
                "sector": "Information Technology",
                "subsector": "Technology Hardware, Storage & Peripherals",
                "equity_index": "SPX",
            },
            {
                "company": "SharkNinja",
                "ticker": "SN",
                "sector": "Consumer Discretionary",
                "subsector": "Household Appliances",
                "equity_index": "SPX",
                "entry_date": "2026-12-02",
                "exit_date": None,
            },
            {
                "company": "Accor SA",
                "ticker": "AC.PA",
                "sector": "Consumer Discretionary",
                "subsector": "Hotels",
                "equity_index": "CAC40",
            },
        ]

        index_member_count: int = seed_index_members_from_json()

        assert index_member_count == 3
        assert list(
            IndexMemberModel.objects.order_by("equity_index", "ticker").values(
                "company",
                "ticker",
                "sector",
                "subsector",
                "equity_index",
                "entry_date",
                "exit_date",
            )
        ) == [
            {
                "company": "Accor SA",
                "ticker": "AC.PA",
                "sector": "Consumer Discretionary",
                "subsector": "Hotels",
                "equity_index": EquityIndexChoices.CAC40,
                "entry_date": None,
                "exit_date": None,
            },
            {
                "company": "Apple",
                "ticker": "AAPL",
                "sector": "Information Technology",
                "subsector": "Technology Hardware, Storage & Peripherals",
                "equity_index": EquityIndexChoices.SPX,
                "entry_date": None,
                "exit_date": None,
            },
            {
                "company": "SharkNinja",
                "ticker": "SN",
                "sector": "Consumer Discretionary",
                "subsector": "Household Appliances",
                "equity_index": EquityIndexChoices.SPX,
                "entry_date": date(year=2026, month=12, day=2),
                "exit_date": None,
            },
        ]

    def test_list_index_members_from_database(self) -> None:
        """
        GIVEN index members stored in Postgres
        WHEN list_index_members is filtered to SPX
        THEN only that equity index is returned
        """
        IndexMemberModel.objects.create(
            company="Apple",
            ticker="AAPL",
            sector=EquitySectorChoices.INFORMATION_TECHNOLOGY,
            subsector=EquitySubsectorChoices.TECHNOLOGY_HARDWARE_STORAGE_AND_PERIPHERALS,
            equity_index=EquityIndexChoices.SPX,
        )
        IndexMemberModel.objects.create(
            company="Accor SA",
            ticker="AC.PA",
            sector=EquitySectorChoices.CONSUMER_DISCRETIONARY,
            subsector=EquitySubsectorChoices.HOTELS,
            equity_index=EquityIndexChoices.CAC40,
        )

        index_members: list[IndexMember] = list_index_members(
            equity_index=EquityIndexChoices.SPX
        )

        assert index_members == [
            IndexMember(
                company="Apple",
                ticker="AAPL",
                sector=EquitySectorChoices.INFORMATION_TECHNOLOGY,
                subsector=EquitySubsectorChoices.TECHNOLOGY_HARDWARE_STORAGE_AND_PERIPHERALS,
                equity_index=EquityIndexChoices.SPX,
                entry_date=None,
                exit_date=None,
            )
        ]

    def test_list_active_index_members_honors_entry_and_exit(
        self,
    ) -> None:
        """
        GIVEN index members with entry and exit dates
        WHEN list_active_index_members is filtered to a day
        THEN only names active that day are kept (entry inclusive, exit exclusive)
        """
        index_members: list[IndexMember] = [
            IndexMember(
                company="AES Corporation",
                ticker="AES",
                sector=EquitySectorChoices.UTILITIES,
                subsector=EquitySubsectorChoices.INDEPENDENT_POWER_PRODUCERS_AND_ENERGY_TRADERS,
                equity_index=EquityIndexChoices.SPX,
                entry_date=None,
                exit_date=date(year=2026, month=12, day=2),
            ),
            IndexMember(
                company="SharkNinja",
                ticker="SN",
                sector=EquitySectorChoices.CONSUMER_DISCRETIONARY,
                subsector=EquitySubsectorChoices.HOUSEHOLD_APPLIANCES,
                equity_index=EquityIndexChoices.SPX,
                entry_date=date(year=2026, month=12, day=2),
                exit_date=None,
            ),
        ]
        # AES is still active the day before its exit; SN has not entered yet.
        assert list_active_index_members(
            index_members=index_members,
            as_of=date(year=2026, month=12, day=1),
        ) == [index_members[0]]
        # Exit day drops AES; SN starts that day, so only the entrant applies.
        assert list_active_index_members(
            index_members=index_members,
            as_of=date(year=2026, month=12, day=2),
        ) == [index_members[1]]
        # After the swap day, only the entrant remains active.
        assert list_active_index_members(
            index_members=index_members,
            as_of=date(year=2026, month=12, day=3),
        ) == [index_members[1]]

    def test_get_ordered_index_member_index_missing_raises(self) -> None:
        """
        GIVEN ordered entries that do not include the requested ticker
        WHEN _get_ordered_index_member_index looks it up
        THEN a ValueError names the missing ticker and equity index
        """
        ordered_entries: list[IndexMember] = [
            IndexMember(
                company="SharkNinja",
                ticker="SN",
                sector=EquitySectorChoices.CONSUMER_DISCRETIONARY,
                subsector=EquitySubsectorChoices.HOUSEHOLD_APPLIANCES,
                equity_index=EquityIndexChoices.SPX,
                entry_date=date(year=2026, month=12, day=2),
                exit_date=None,
            ),
        ]
        with self.assertRaises(expected_exception=ValueError) as raised:
            _get_ordered_index_member_index(
                ordered_entries=ordered_entries,
                equity_index=EquityIndexChoices.SPX,
                ticker="AES",
            )
        assert str(object=raised.exception) == (
            "Exited index member 'AES' for equity index 'SPX' is missing "
            "from ordered entries."
        )

    @patch(target=("market_overview.services.sector_analysis.write_index_members_json"))
    def test_cleanup_exited_index_members_swaps_and_deletes(
        self,
        mock_write_json: MagicMock,
    ) -> None:
        """
        GIVEN an exited name older than one month and a same-day entrant
        WHEN cleanup_exited_index_members runs
        THEN the exited ticker is deleted and JSON is regenerated with the swap
        """
        IndexMemberModel.objects.create(
            company="AES Corporation",
            ticker="AES",
            sector=EquitySectorChoices.UTILITIES,
            subsector=EquitySubsectorChoices.INDEPENDENT_POWER_PRODUCERS_AND_ENERGY_TRADERS,
            equity_index=EquityIndexChoices.SPX,
            exit_date=date(year=2026, month=11, day=1),
        )
        IndexMemberModel.objects.create(
            company="SharkNinja",
            ticker="SN",
            sector=EquitySectorChoices.CONSUMER_DISCRETIONARY,
            subsector=EquitySubsectorChoices.HOUSEHOLD_APPLIANCES,
            equity_index=EquityIndexChoices.SPX,
            entry_date=date(year=2026, month=11, day=1),
        )
        IndexMemberModel.objects.create(
            company="Apple",
            ticker="AAPL",
            sector=EquitySectorChoices.INFORMATION_TECHNOLOGY,
            subsector=EquitySubsectorChoices.TECHNOLOGY_HARDWARE_STORAGE_AND_PERIPHERALS,
            equity_index=EquityIndexChoices.SPX,
        )

        cleanup_result: IndexMembersCleanupResult = cleanup_exited_index_members(
            as_of=date(year=2026, month=12, day=15)
        )

        assert cleanup_result == IndexMembersCleanupResult(
            deleted_tickers=["AES"],
            regenerated_members=2,
        )
        assert IndexMemberModel.objects.filter(ticker="AES").exists() is False
        assert IndexMemberModel.objects.filter(ticker="SN").exists() is True
        regenerated_members: list[IndexMember] = mock_write_json.call_args.kwargs[
            "index_members"
        ]
        assert regenerated_members == [
            IndexMember(
                company="SharkNinja",
                ticker="SN",
                sector=EquitySectorChoices.CONSUMER_DISCRETIONARY,
                subsector=EquitySubsectorChoices.HOUSEHOLD_APPLIANCES,
                equity_index=EquityIndexChoices.SPX,
                entry_date=date(year=2026, month=11, day=1),
                exit_date=None,
            ),
            IndexMember(
                company="Apple",
                ticker="AAPL",
                sector=EquitySectorChoices.INFORMATION_TECHNOLOGY,
                subsector=EquitySubsectorChoices.TECHNOLOGY_HARDWARE_STORAGE_AND_PERIPHERALS,
                equity_index=EquityIndexChoices.SPX,
                entry_date=None,
                exit_date=None,
            ),
        ]

    @patch(target=("market_overview.services.sector_analysis.write_index_members_json"))
    def test_cleanup_exited_index_members_write_failure_keeps_index_members(
        self,
        mock_write_json: MagicMock,
    ) -> None:
        """
        GIVEN cleanup would delete an exited name
        WHEN JSON rewrite fails before the delete
        THEN the Postgres index member is left intact
        """
        IndexMemberModel.objects.create(
            company="AES Corporation",
            ticker="AES",
            sector=EquitySectorChoices.UTILITIES,
            subsector=EquitySubsectorChoices.INDEPENDENT_POWER_PRODUCERS_AND_ENERGY_TRADERS,
            equity_index=EquityIndexChoices.SPX,
            exit_date=date(year=2026, month=11, day=1),
        )
        mock_write_json.side_effect = OSError("disk full")

        with self.assertRaises(expected_exception=OSError):
            cleanup_exited_index_members(as_of=date(year=2026, month=12, day=15))

        assert IndexMemberModel.objects.filter(ticker="AES").exists() is True

    @patch(target=("market_overview.services.sector_analysis.write_index_members_json"))
    def test_cleanup_exited_index_members_filters_by_equity_index_and_ticker(
        self,
        mock_write_json: MagicMock,
    ) -> None:
        """
        GIVEN the same ticker on two equity indexes, one exited
        WHEN cleanup_exited_index_members runs
        THEN only the exited (equity_index, ticker) pair is dropped from JSON
        """
        IndexMemberModel.objects.create(
            company="AES Corporation",
            ticker="AES",
            sector=EquitySectorChoices.UTILITIES,
            subsector=EquitySubsectorChoices.INDEPENDENT_POWER_PRODUCERS_AND_ENERGY_TRADERS,
            equity_index=EquityIndexChoices.SPX,
            exit_date=date(year=2026, month=11, day=1),
        )
        IndexMemberModel.objects.create(
            company="AES Corporation",
            ticker="AES",
            sector=EquitySectorChoices.UTILITIES,
            subsector=EquitySubsectorChoices.INDEPENDENT_POWER_PRODUCERS_AND_ENERGY_TRADERS,
            equity_index=EquityIndexChoices.CAC40,
        )

        cleanup_exited_index_members(as_of=date(year=2026, month=12, day=15))

        regenerated_members: list[IndexMember] = mock_write_json.call_args.kwargs[
            "index_members"
        ]
        assert [
            (entry["equity_index"], entry["ticker"]) for entry in regenerated_members
        ] == [(EquityIndexChoices.CAC40, "AES")]
        assert (
            IndexMemberModel.objects.filter(
                equity_index=EquityIndexChoices.SPX,
                ticker="AES",
            ).exists()
            is False
        )
        assert (
            IndexMemberModel.objects.filter(
                equity_index=EquityIndexChoices.CAC40,
                ticker="AES",
            ).exists()
            is True
        )

    def test_list_index_members_empty_raises(self) -> None:
        """
        GIVEN an empty index members table
        WHEN list_index_members is called
        THEN a ValueError asks to seed index members first
        """
        with self.assertRaises(expected_exception=ValueError) as raised:
            list_index_members()
        assert "generate-base-index-members" in str(raised.exception)


class TestGetInvestmentStrategyForEquityActivity(SimpleTestCase):
    """Test cases for 'get_investment_strategy_for_equity_activity'."""

    def test_get_investment_strategy_prefers_subsector(self) -> None:
        """
        GIVEN a Communication Services telecom subsector
        WHEN classifying the activity
        THEN Defensive comes from the subsector, not sector Other
        """
        result: InvestmentStrategyChoices = get_investment_strategy_for_equity_activity(
            sector=EquitySectorChoices.COMMUNICATION_SERVICES,
            subsector=EquitySubsectorChoices.WIRELESS_TELECOMMUNICATION_SERVICES,
            equity_index=EquityIndexChoices.SPX,
        )

        assert result is InvestmentStrategyChoices.DEFENSIVE

    def test_get_investment_strategy_falls_back_to_sector(self) -> None:
        """
        GIVEN an unmapped Consumer Staples subsector
        WHEN classifying the activity
        THEN the sector fallback returns Defensive
        """
        result: InvestmentStrategyChoices = get_investment_strategy_for_equity_activity(
            sector=EquitySectorChoices.CONSUMER_STAPLES,
            subsector=EquitySubsectorChoices.INFORMATION_AND_COMMUNICATIONS,
            equity_index=EquityIndexChoices.SPX,
        )

        assert result is InvestmentStrategyChoices.DEFENSIVE

    def test_get_investment_strategy_nikkei_materials_fallback_is_other(
        self,
    ) -> None:
        """
        GIVEN an unmapped Nikkei Materials subsector
        WHEN classifying the activity
        THEN Other is returned because Materials is heterogeneous on Nikkei
        """
        result: InvestmentStrategyChoices = get_investment_strategy_for_equity_activity(
            sector=EquitySectorChoices.MATERIALS,
            subsector=EquitySubsectorChoices.INFORMATION_AND_COMMUNICATIONS,
            equity_index=EquityIndexChoices.NIKKEI225,
        )

        assert result is InvestmentStrategyChoices.OTHER

    def test_get_investment_strategy_nikkei_materials_subsector_still_classifies_from_map(
        self,
    ) -> None:
        """
        GIVEN Nikkei Materials Petroleum
        WHEN classifying the activity
        THEN Sensitive comes from the subsector before the Nikkei sector exception
        """
        result: InvestmentStrategyChoices = get_investment_strategy_for_equity_activity(
            sector=EquitySectorChoices.MATERIALS,
            subsector=EquitySubsectorChoices.PETROLEUM,
            equity_index=EquityIndexChoices.NIKKEI225,
        )

        assert result is InvestmentStrategyChoices.SENSITIVE

    def test_get_investment_strategy_spx_materials_fallback_is_cyclical(
        self,
    ) -> None:
        """
        GIVEN an unmapped SPX Materials subsector
        WHEN classifying the activity
        THEN Cyclical comes from the sector fallback
        """
        result: InvestmentStrategyChoices = get_investment_strategy_for_equity_activity(
            sector=EquitySectorChoices.MATERIALS,
            subsector=EquitySubsectorChoices.INFORMATION_AND_COMMUNICATIONS,
            equity_index=EquityIndexChoices.SPX,
        )

        assert result is InvestmentStrategyChoices.CYCLICAL

    def test_get_investment_strategy_final_other(self) -> None:
        """
        GIVEN Consumer Goods with an unmapped subsector
        WHEN classifying the activity
        THEN Other is returned from the sector fallback
        """
        result: InvestmentStrategyChoices = get_investment_strategy_for_equity_activity(
            sector=EquitySectorChoices.CONSUMER_GOODS,
            subsector=EquitySubsectorChoices.INFORMATION_AND_COMMUNICATIONS,
            equity_index=EquityIndexChoices.NIKKEI225,
        )

        assert result is InvestmentStrategyChoices.OTHER

    def test_get_investment_strategy_nikkei_electric_power_is_defensive(
        self,
    ) -> None:
        """
        GIVEN Nikkei Electric Power under Transportation and Utilities
        WHEN classifying the activity
        THEN Defensive comes from the subsector despite the sector Other map
        """
        result: InvestmentStrategyChoices = get_investment_strategy_for_equity_activity(
            sector=EquitySectorChoices.TRANSPORTATION_AND_UTILITIES,
            subsector=EquitySubsectorChoices.ELECTRIC_POWER,
            equity_index=EquityIndexChoices.NIKKEI225,
        )

        assert result is InvestmentStrategyChoices.DEFENSIVE

    def test_get_investment_strategy_nikkei_technology_fallback_is_other(
        self,
    ) -> None:
        """
        GIVEN an unmapped Nikkei Technology subsector
        WHEN classifying the activity
        THEN Other is returned because Technology is heterogeneous on Nikkei
        """
        result: InvestmentStrategyChoices = get_investment_strategy_for_equity_activity(
            sector=EquitySectorChoices.TECHNOLOGY,
            subsector=EquitySubsectorChoices.INFORMATION_AND_COMMUNICATIONS,
            equity_index=EquityIndexChoices.NIKKEI225,
        )

        assert result is InvestmentStrategyChoices.OTHER

    def test_get_investment_strategy_rejects_unknown_sector_label(self) -> None:
        """
        GIVEN a sector string that is not an EquitySectorChoices member
        WHEN converting to the sector enum
        THEN ValueError is raised
        """
        with self.assertRaises(expected_exception=ValueError):
            EquitySectorChoices("Not A Real Sector")
