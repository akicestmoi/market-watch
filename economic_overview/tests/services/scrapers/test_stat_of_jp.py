"""Tests for the e-Stat Statistics Dashboard scraper."""

import io
from datetime import date, datetime
from io import BytesIO
from unittest.mock import MagicMock, patch
from zoneinfo import ZoneInfo

import openpyxl
from django.test import TestCase
from freezegun import freeze_time
from openpyxl.worksheet.worksheet import Worksheet

from core.testing import MockResponse, load_json_mock
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from economic_overview.services.config.japan_economics import (
    FIES_GINI_TICKER,
    FIES_PALMA_TICKER,
)
from economic_overview.services.scrapers.common import (
    ScrapingResult,
    calculate_equal_group_gini,
    calculate_palma_from_decile_means,
)
from economic_overview.services.scrapers.stat_of_jp import (
    _extract_fies_decile_means_from_xlsx,
    _get_publication_dates_from_estat_title_keywords,
    get_data_from_stat_of_jp,
)


class TestStatOfJpDataIngestion(TestCase):
    """Tests for e-Stat Statistics Dashboard scraping."""

    MOCK_STAT_OF_JP_SUCCESS: dict[str, object] | list[object] = load_json_mock(
        file_path="economic_overview/tests/mock_web_data/stat_of_jp/data/success.json"
    )

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        get_data_from_stat_of_jp.cache_clear()

    @patch(target="economic_overview.services.scrapers.stat_of_jp.requests.get")
    def test_get_data_from_stat_of_jp_success(self, mock_get: MagicMock) -> None:
        """
        GIVEN a successful e-Stat Dashboard CPI response
        WHEN getting data without target period
        THEN monthly index levels are returned newest-first
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            json_data=self.MOCK_STAT_OF_JP_SUCCESS,
        )

        result: list[ScrapingResult] = get_data_from_stat_of_jp(
            ticker="0703010601010090000",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        )
        assert result[0] == ScrapingResult(
            period=date(year=2026, month=9, day=1), data_value=102.2, comment=""
        )
        assert len(result) == 3

    @patch(target="economic_overview.services.scrapers.stat_of_jp.requests.get")
    def test_get_data_from_stat_of_jp_unknown_ticker(self, mock_get: MagicMock) -> None:
        """
        GIVEN a configured series ID not in STAT_OF_JP_SERIES_BY_TICKER
        WHEN getting data
        THEN an unsupported-ticker ScrapingResult is returned without calling the API
        """
        result: list[ScrapingResult] = get_data_from_stat_of_jp(
            ticker="0000000000000000000"
        )
        assert result == [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="Unsupported STAT_OF_JP ticker: 0000000000000000000",
            )
        ]
        mock_get.assert_not_called()

    @patch(target="economic_overview.services.scrapers.stat_of_jp.requests.get")
    def test_get_data_from_stat_of_jp_applies_value_scale(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN employed-persons levels published in 10 thousand persons
        WHEN scraping the Employment Level ticker
        THEN values are scaled to thousands
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            json_data={
                "GET_STATS": {
                    "STATISTICAL_DATA": {
                        "DATA_INF": {
                            "DATA_OBJ": [
                                {
                                    "VALUE": {
                                        "@time": "20260900",
                                        "$": "6868",
                                    }
                                }
                            ]
                        }
                    }
                }
            },
        )

        result: list[ScrapingResult] = get_data_from_stat_of_jp(
            ticker="0301010000010010010",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=9, day=1), data_value=68680.0, comment=""
            )
        ]

    @patch(target="economic_overview.services.scrapers.stat_of_jp.requests.get")
    def test_get_data_from_stat_of_jp_core_cpi_excl_food_and_energy(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN e-Stat core-core CPI index levels
        WHEN scraping 0703010601010090040
        THEN monthly index levels are returned newest-first
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            json_data={
                "GET_STATS": {
                    "STATISTICAL_DATA": {
                        "DATA_INF": {
                            "DATA_OBJ": [
                                {
                                    "VALUE": {
                                        "@time": "20260900",
                                        "$": "102.8",
                                    }
                                },
                                {
                                    "VALUE": {
                                        "@time": "20260800",
                                        "$": "102.5",
                                    }
                                },
                            ]
                        }
                    }
                }
            },
        )

        result: list[ScrapingResult] = get_data_from_stat_of_jp(
            ticker="0703010601010090040",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=9, day=1), data_value=102.8, comment=""
            ),
            ScrapingResult(
                period=date(year=2026, month=8, day=1), data_value=102.5, comment=""
            ),
        ]

    def test_calculate_equal_group_gini_and_palma_from_decile_means(self) -> None:
        """
        GIVEN FIES-style equal-decile yearly-income means
        WHEN computing Gini and Palma
        THEN the discrete equal-group formulas match the expected values
        """
        decile_means: list[float] = [
            124.0,
            204.0,
            270.0,
            333.0,
            400.0,
            486.0,
            588.0,
            716.0,
            890.0,
            1384.0,
        ]
        assert (
            calculate_equal_group_gini(group_means=decile_means) == 0.35631139944392953
        )
        assert (
            calculate_palma_from_decile_means(decile_means=decile_means)
            == 1.4865735767991408
        )

    def test_extract_fies_decile_means_from_xlsx(self) -> None:
        """
        GIVEN a minimal FIES-like Table 3 workbook with yearly-income deciles
        WHEN extracting yearly-income decile means
        THEN the ten equal-decile means are returned in order
        """
        workbook: openpyxl.Workbook = openpyxl.Workbook()
        worksheet: Worksheet | None = workbook.active
        assert worksheet is not None
        worksheet.title = "総"
        worksheet.cell(row=20, column=8, value="年間収入(万円)")
        decile_means: list[float] = [
            124.0,
            204.0,
            270.0,
            333.0,
            400.0,
            486.0,
            588.0,
            716.0,
            890.0,
            1384.0,
        ]
        for column_offset, decile_mean in enumerate(decile_means):
            worksheet.cell(row=20, column=23 + column_offset, value=decile_mean)
        workbook_buffer: BytesIO = io.BytesIO()
        workbook.save(filename=workbook_buffer)
        assert _extract_fies_decile_means_from_xlsx(
            workbook_bytes=workbook_buffer.getvalue()
        ) == (decile_means)

    @patch(
        target="economic_overview.services.scrapers.stat_of_jp._fetch_fies_decile_means_for_year"
    )
    def test_get_data_from_stat_of_jp_fies_gini_and_palma(
        self, mock_fetch_fies_decile_means_for_year: MagicMock
    ) -> None:
        """
        GIVEN one year of FIES decile means
        WHEN scraping fies_gini and fies_palma
        THEN derived annual points are returned on the 0–100 / raw Palma scales
        """
        decile_means: list[float] = [
            124.0,
            204.0,
            270.0,
            333.0,
            400.0,
            486.0,
            588.0,
            716.0,
            890.0,
            1384.0,
        ]

        def _means_for_year(year: int) -> list[float] | None:
            if year == 2025:
                return decile_means
            return None

        mock_fetch_fies_decile_means_for_year.side_effect = _means_for_year
        gini_series: list[ScrapingResult] = get_data_from_stat_of_jp(
            ticker=FIES_GINI_TICKER,
            frequency=EconomicPublicationFrequencyChoices.ANNUAL,
        )
        palma_series: list[ScrapingResult] = get_data_from_stat_of_jp(
            ticker=FIES_PALMA_TICKER,
            frequency=EconomicPublicationFrequencyChoices.ANNUAL,
        )
        assert gini_series == [
            ScrapingResult(
                period=date(year=2025, month=1, day=1),
                data_value=35.631139944392956,
                comment="",
            )
        ]
        assert palma_series == [
            ScrapingResult(
                period=date(year=2025, month=1, day=1),
                data_value=1.4865735767991408,
                comment="",
            )
        ]


class TestEstatPublicationRevisionSlots(TestCase):
    """Tests for keeping 改訂 days alongside preferred 速報 calendar slots."""

    @freeze_time(time_to_freeze="2026-01-01")
    @patch(
        target=(
            "economic_overview.services.scrapers.stat_of_jp."
            "_list_estat_release_calendar_events"
        )
    )
    def test_get_publication_dates_from_estat_keeps_revision_with_prefer(
        self, mock_list_events: MagicMock
    ) -> None:
        """
        GIVEN e-Stat titles with preferred 速報 and a 改訂 slot
        WHEN resolving publication dates with prefer_keywords
        THEN both the preferred and revised days are returned
        """
        tokyo: ZoneInfo = ZoneInfo(key="Asia/Tokyo")
        mock_list_events.return_value = [
            (
                datetime(year=2026, month=2, day=10, hour=14, minute=0, tzinfo=tokyo),
                "鉱工業生産・出荷・在庫指数 速報",
            ),
            (
                datetime(year=2026, month=2, day=20, hour=14, minute=0, tzinfo=tokyo),
                "鉱工業生産・出荷・在庫指数 改訂",
            ),
            (
                datetime(year=2026, month=2, day=15, hour=14, minute=0, tzinfo=tokyo),
                "鉱工業生産・出荷・在庫指数 出荷内訳",
            ),
        ]
        result: list[datetime] = _get_publication_dates_from_estat_title_keywords(
            title_keywords=["鉱工業生産・出荷・在庫指数"],
            prefer_keywords=["速報"],
            exclude_keywords=["出荷内訳"],
        )
        assert result == [
            datetime(
                year=2026,
                month=2,
                day=10,
                hour=5,
                minute=0,
                tzinfo=ZoneInfo(key="UTC"),
            ),
            datetime(
                year=2026,
                month=2,
                day=20,
                hour=5,
                minute=0,
                tzinfo=ZoneInfo(key="UTC"),
            ),
        ]
