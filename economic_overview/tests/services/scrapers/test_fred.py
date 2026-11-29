"""Tests for FRED series and publication-schedule scraping."""

from datetime import UTC, date, datetime
from typing import cast
from unittest.mock import MagicMock, patch

from django.test import TestCase, override_settings
from freezegun import freeze_time

from core.testing import MockResponse, load_json_mock
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from economic_overview.services.scrapers.common import ScrapingResult
from economic_overview.services.scrapers.fred import (
    get_data_from_fred,
    get_publication_dates_from_fred,
)


class TestFredDataIngestion(TestCase):
    """Tests for FRED series/observations scraping helpers."""

    MOCK_FRED_OBSERVATIONS_SUCCESS: dict[str, object] | list[object] = load_json_mock(
        file_path="economic_overview/tests/mock_web_data/fred/data/success.json"
    )

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        get_data_from_fred.cache_clear()

    @override_settings(FRED_API_KEY="")
    def test_get_data_from_fred_missing_api_key(self) -> None:
        """
        GIVEN FRED_API_KEY is empty
        WHEN getting FRED data
        THEN a configuration-error ScrapingResult is returned
        """
        result: list[ScrapingResult] = get_data_from_fred(ticker="CPIAUCSL")
        assert result == [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="FRED_API_KEY is not configured.",
            )
        ]

    @override_settings(FRED_API_KEY="test-fred-key")
    @patch(target="economic_overview.services.scrapers.fred.requests.get")
    def test_get_data_from_fred_success_no_target_period(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN a successful FRED series/observations response
        WHEN getting data without target period
        THEN values are returned newest-first and missing values are skipped
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            json_data=self.MOCK_FRED_OBSERVATIONS_SUCCESS,
        )

        result: list[ScrapingResult] = get_data_from_fred(
            ticker="CPIAUCSL",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=9, day=1), data_value=324.1, comment=""
            ),
            ScrapingResult(
                period=date(year=2026, month=8, day=1), data_value=323.0, comment=""
            ),
        ]

    @override_settings(FRED_API_KEY="test-fred-key")
    @patch(target="economic_overview.services.scrapers.fred.requests.get")
    def test_get_data_from_fred_filters_target_period(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN FRED returns several months
        WHEN requesting a specific YYYY-MM period
        THEN only that period is returned
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            json_data=self.MOCK_FRED_OBSERVATIONS_SUCCESS,
        )

        result: list[ScrapingResult] = get_data_from_fred(
            ticker="CPIAUCSL",
            target_period="2026-08",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=8, day=1), data_value=323.0, comment=""
            )
        ]

    @override_settings(FRED_API_KEY="test-fred-key")
    @patch(target="economic_overview.services.scrapers.fred.requests.get")
    def test_get_data_from_fred_http_error(self, mock_get: MagicMock) -> None:
        """
        GIVEN an HTTP error from the FRED API
        WHEN getting data
        THEN a single error ScrapingResult is returned
        """
        mock_get.return_value = MockResponse(status_code=400, content=b"Bad Request")

        result: list[ScrapingResult] = get_data_from_fred(ticker="CPIAUCSL")
        assert result == [
            ScrapingResult(period=None, data_value=None, comment="Bad Request")
        ]

    @override_settings(FRED_API_KEY="test-fred-key")
    @patch(target="economic_overview.services.scrapers.fred.requests.get")
    def test_get_data_from_fred_quarterly_budget_balance_filters_period(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN quarterly FRED government net-lending values
        WHEN requesting a specific quarter
        THEN only the matching period value is returned
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            json_data={
                "observations": [
                    {"date": "2026-04-01", "value": "-1234.5"},
                    {"date": "2026-01-01", "value": "-1100.0"},
                    {"date": "2025-10-01", "value": "."},
                ]
            },
        )

        result: list[ScrapingResult] = get_data_from_fred(
            ticker="AD01RC1Q027SBEA",
            target_period="2026-Q1",
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=1, day=1), data_value=-1100.0, comment=""
            )
        ]

    @override_settings(FRED_API_KEY="test-fred-key")
    @patch(target="economic_overview.services.scrapers.fred.requests.get")
    def test_get_data_from_fred_hh_consumption_ratio(self, mock_get: MagicMock) -> None:
        """
        GIVEN PCE and DSPI observation responses
        WHEN scraping hh_consumption_ratio
        THEN period values are PCE / DSPI × 100
        """
        mock_get.side_effect = [
            MockResponse(
                status_code=200,
                json_data={
                    "observations": [
                        {"date": "2026-09-01", "value": "22000.0"},
                        {"date": "2026-08-01", "value": "21000.0"},
                    ]
                },
            ),
            MockResponse(
                status_code=200,
                json_data={
                    "observations": [
                        {"date": "2026-09-01", "value": "25000.0"},
                        {"date": "2026-08-01", "value": "24000.0"},
                    ]
                },
            ),
        ]

        result: list[ScrapingResult] = get_data_from_fred(
            ticker="hh_consumption_ratio",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=9, day=1),
                data_value=100.0 * 22000.0 / 25000.0,
                comment="",
            ),
            ScrapingResult(
                period=date(year=2026, month=8, day=1),
                data_value=100.0 * 21000.0 / 24000.0,
                comment="",
            ),
        ]
        assert mock_get.call_count == 2

    @override_settings(FRED_API_KEY="test-fred-key")
    @patch(target="economic_overview.services.scrapers.fred.requests.get")
    def test_get_data_from_fred_gg_debt_securities_loans(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN Z.1 debt-securities and loans observation responses
        WHEN scraping gg_debt_securities_loans
        THEN period values are the sum of both components
        """
        mock_get.side_effect = [
            MockResponse(
                status_code=200,
                json_data={
                    "observations": [
                        {"date": "2026-04-01", "value": "30000000"},
                        {"date": "2026-01-01", "value": "29000000"},
                    ]
                },
            ),
            MockResponse(
                status_code=200,
                json_data={
                    "observations": [
                        {"date": "2026-04-01", "value": "4000000"},
                        {"date": "2026-01-01", "value": "3900000"},
                    ]
                },
            ),
        ]

        result: list[ScrapingResult] = get_data_from_fred(
            ticker="gg_debt_securities_loans",
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=4, day=1),
                data_value=34000000.0,
                comment="",
            ),
            ScrapingResult(
                period=date(year=2026, month=1, day=1),
                data_value=32900000.0,
                comment="",
            ),
        ]
        assert mock_get.call_count == 2

    @override_settings(FRED_API_KEY="test-fred-key")
    @patch(target="economic_overview.services.scrapers.fred.requests.get")
    def test_get_data_from_fred_gross_capital_share(self, mock_get: MagicMock) -> None:
        """
        GIVEN Z.1 NOS, CFC, and GVA observation responses
        WHEN scraping gross_capital_share
        THEN period values are (NOS + CFC) / GVA × 100
        """
        mock_get.side_effect = [
            MockResponse(
                status_code=200,
                json_data={
                    "observations": [
                        {"date": "2026-04-01", "value": "900.0"},
                        {"date": "2026-01-01", "value": "800.0"},
                    ]
                },
            ),
            MockResponse(
                status_code=200,
                json_data={
                    "observations": [
                        {"date": "2026-04-01", "value": "600.0"},
                        {"date": "2026-01-01", "value": "500.0"},
                    ]
                },
            ),
            MockResponse(
                status_code=200,
                json_data={
                    "observations": [
                        {"date": "2026-04-01", "value": "4000.0"},
                        {"date": "2026-01-01", "value": "3900.0"},
                    ]
                },
            ),
        ]

        result: list[ScrapingResult] = get_data_from_fred(
            ticker="gross_capital_share",
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=4, day=1),
                data_value=100.0 * (900.0 + 600.0) / 4000.0,
                comment="",
            ),
            ScrapingResult(
                period=date(year=2026, month=1, day=1),
                data_value=100.0 * (800.0 + 500.0) / 3900.0,
                comment="",
            ),
        ]
        assert mock_get.call_count == 3

    @override_settings(FRED_API_KEY="test-fred-key")
    @patch(target="economic_overview.services.scrapers.fred.requests.get")
    def test_get_data_from_fred_gg_other_revenue(self, mock_get: MagicMock) -> None:
        """
        GIVEN GRECPT, current tax receipts, and social-contribution responses
        WHEN scraping gg_other_revenue
        THEN values are receipts − taxes − contributions on periods all three share
        """
        observations_by_series_id: dict[str, list[dict[str, str]]] = {
            "GRECPT": [
                {"date": "2026-04-01", "value": "9275.0"},
                {"date": "2026-01-01", "value": "9105.0"},
            ],
            "W054RC1Q027SBEA": [
                {"date": "2026-04-01", "value": "6607.5"},
                {"date": "2026-01-01", "value": "6459.5"},
            ],
            "W782RC1Q027SBEA": [
                {"date": "2026-07-01", "value": "2109.0"},
                {"date": "2026-04-01", "value": "2093.0"},
                {"date": "2026-01-01", "value": "2075.0"},
            ],
        }

        def _fred_get_side_effect(
            url: str,
            params: dict[str, str],
            timeout: float,
        ) -> MockResponse:
            return MockResponse(
                status_code=200,
                json_data={
                    "observations": observations_by_series_id[params["series_id"]]
                },
            )

        mock_get.side_effect = _fred_get_side_effect

        result: list[ScrapingResult] = get_data_from_fred(
            ticker="gg_other_revenue",
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=4, day=1),
                data_value=9275.0 - 6607.5 - 2093.0,
                comment="",
            ),
            ScrapingResult(
                period=date(year=2026, month=1, day=1),
                data_value=9105.0 - 6459.5 - 2075.0,
                comment="",
            ),
        ]
        assert mock_get.call_count == 3

    @override_settings(FRED_API_KEY="test-fred-key")
    @patch(target="economic_overview.services.scrapers.fred.requests.get")
    def test_get_data_from_fred_z1_gg_financing_account(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN Z.1 S.13 total liability and total asset transactions in millions
        WHEN scraping z1_gg_financing_account
        THEN values are liabilities − assets, scaled to billions
        """
        observations_by_series_id: dict[str, list[dict[str, str]]] = {
            "BOGZ1FA374190005Q": [
                {"date": "2026-04-01", "value": "2084000"},
                {"date": "2026-01-01", "value": "3622000"},
            ],
            "BOGZ1FA374090005Q": [
                {"date": "2026-04-01", "value": "272000"},
                {"date": "2026-01-01", "value": "642000"},
            ],
        }

        def _fred_get_side_effect(
            url: str,
            params: dict[str, str],
            timeout: float,
        ) -> MockResponse:
            return MockResponse(
                status_code=200,
                json_data={
                    "observations": observations_by_series_id[params["series_id"]]
                },
            )

        mock_get.side_effect = _fred_get_side_effect

        result: list[ScrapingResult] = get_data_from_fred(
            ticker="z1_gg_financing_account",
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=4, day=1),
                data_value=2084000 * 0.001 - 272000 * 0.001,
                comment="",
            ),
            ScrapingResult(
                period=date(year=2026, month=1, day=1),
                data_value=3622000 * 0.001 - 642000 * 0.001,
                comment="",
            ),
        ]
        assert mock_get.call_count == 2

    @override_settings(FRED_API_KEY="test-fred-key")
    @patch(target="economic_overview.services.scrapers.fred.requests.get")
    def test_get_data_from_fred_z1_gg_other_liability_transactions(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN Z.1 S.13 total liability, debt-security, and loan transactions
        WHEN scraping z1_gg_other_liability_transactions for 2026-Q2
        THEN the value is liabilities − securities − loans, scaled to billions
        """
        observations_by_series_id: dict[str, list[dict[str, str]]] = {
            "BOGZ1FA374190005Q": [
                {"date": "2026-04-01", "value": "2084000"},
                {"date": "2026-01-01", "value": "3622000"},
            ],
            "BOGZ1FA374122005Q": [
                {"date": "2026-04-01", "value": "1705000"},
                {"date": "2026-01-01", "value": "2324000"},
            ],
            "BOGZ1FA374123005Q": [
                {"date": "2026-04-01", "value": "144000"},
                {"date": "2026-01-01", "value": "124000"},
            ],
        }

        def _fred_get_side_effect(
            url: str,
            params: dict[str, str],
            timeout: float,
        ) -> MockResponse:
            return MockResponse(
                status_code=200,
                json_data={
                    "observations": observations_by_series_id[params["series_id"]]
                },
            )

        mock_get.side_effect = _fred_get_side_effect

        result: list[ScrapingResult] = get_data_from_fred(
            ticker="z1_gg_other_liability_transactions",
            target_period="2026-Q2",
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=4, day=1),
                data_value=2084000 * 0.001 - 1705000 * 0.001 - 144000 * 0.001,
                comment="",
            )
        ]
        assert mock_get.call_count == 3

    @override_settings(FRED_API_KEY="test-fred-key")
    @patch(target="economic_overview.services.scrapers.fred.requests.get")
    def test_get_data_from_fred_derived_series_unsupported_frequency(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN a quarterly-only derived general-government ticker
        WHEN requesting it at monthly frequency
        THEN an unsupported-frequency error result is returned without HTTP calls
        """
        result: list[ScrapingResult] = get_data_from_fred(
            ticker="gg_other_revenue",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        )
        assert result == [
            ScrapingResult(
                period=None,
                data_value=None,
                comment=(
                    "Unsupported frequency for FRED derived series gg_other_revenue: "
                    f"{EconomicPublicationFrequencyChoices.MONTHLY}"
                ),
            )
        ]
        mock_get.assert_not_called()


class TestFredPublicationScheduleScraping(TestCase):
    """Tests for FRED publication schedule scraping."""

    MOCK_FRED_RELEASE_DATES_SUCCESS: dict[str, object] | list[object] = load_json_mock(
        file_path="economic_overview/tests/mock_web_data/fred/schedule/success.json"
    )

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        get_publication_dates_from_fred.cache_clear()

    @override_settings(FRED_API_KEY="test-fred-key")
    @patch(target="economic_overview.services.scrapers.fred.requests.get")
    @freeze_time(time_to_freeze="2026-11-01")
    def test_get_publication_dates_from_fred_success(self, mock_get: MagicMock) -> None:
        """
        GIVEN FRED release dates including past and future CPI releases
        WHEN getting publication dates for Consumer Price Index
        THEN the next two future dates are returned
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            json_data=self.MOCK_FRED_RELEASE_DATES_SUCCESS,
        )
        result: list[datetime] = get_publication_dates_from_fred(
            name="Consumer Price Index"
        )
        # CPI is release 10 at the official 08:30 America/New_York clock.
        assert result == [
            datetime(year=2026, month=11, day=13, hour=13, minute=30, tzinfo=UTC),
            datetime(year=2026, month=12, day=10, hour=13, minute=30, tzinfo=UTC),
        ]
        request_params: dict[str, object] = cast(
            typ=dict[str, object],
            val=mock_get.call_args.kwargs["params"],
        )
        assert request_params["release_id"] == 10
        assert "realtime_start" in request_params

    @override_settings(FRED_API_KEY="test-fred-key")
    def test_get_publication_dates_from_fred_unknown_technical_name(self) -> None:
        """
        GIVEN a technical_name with no FRED release_id mapping
        WHEN getting publication dates
        THEN an empty list is returned
        """
        result: list[datetime] = get_publication_dates_from_fred(
            name="Unknown FRED release"
        )
        assert result == []
