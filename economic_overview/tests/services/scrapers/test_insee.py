"""Tests for INSEE ZIP/CSV economic indicator and publication-schedule scraping."""

import io
import json
import zipfile
from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

import pandas as pd
from django.test import TestCase
from freezegun import freeze_time
from pandas.testing import assert_frame_equal

from core.testing import MockResponse, load_json_mock, read_file_content
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from economic_overview.services.config.insee import INSEE_REAL_RDB_TICKER
from economic_overview.services.scrapers.common import ScrapingResult
from economic_overview.services.scrapers.insee import (
    _build_insee_implicit_deflator_series,
    _get_insee_publication_schedule,
    _parse_insee_period,
    get_data_from_insee,
    get_publication_dates_from_insee,
)


def _create_mock_zip_with_csv(*, csv_name: str, csv_content: str) -> bytes:
    """Build a ZIP archive containing one CSV named 'csv_name'."""
    zip_buffer: io.BytesIO = io.BytesIO()
    with zipfile.ZipFile(
        file=zip_buffer, mode="w", compression=zipfile.ZIP_DEFLATED
    ) as zip_file:
        zip_file.writestr(zinfo_or_arcname=csv_name, data=csv_content)
    return zip_buffer.getvalue()


def _create_quarterly_insee_zip(*, values_by_period: dict[str, float]) -> bytes:
    """Build a valeurs_trimestrielles ZIP from period-label → value pairs."""
    csv_lines: list[str] = ["Libellé;Valeur", "Période;"]
    period_label: str
    data_value: float
    for period_label, data_value in values_by_period.items():
        csv_lines.append(f"{period_label};{data_value}")
    return _create_mock_zip_with_csv(
        csv_name="valeurs_trimestrielles.csv",
        csv_content="\n".join(csv_lines) + "\n",
    )


def _mock_insee_response_for_real_rdb_url(
    url: str, *args: object, **kwargs: object
) -> MockResponse:
    """Return ZIP fixtures for the three series used by the real-RDB composite."""
    content: bytes
    if "011794746" in url and "011794746_real" not in url:
        content = _create_quarterly_insee_zip(
            values_by_period={"2024-T1": 200.0, "2024-T2": 250.0}
        )
    elif "011794863" in url:
        content = _create_quarterly_insee_zip(
            values_by_period={"2024-T1": 100.0, "2024-T2": 125.0}
        )
    elif "011794864" in url:
        content = _create_quarterly_insee_zip(
            values_by_period={"2024-T1": 100.0, "2024-T2": 100.0}
        )
    else:
        raise AssertionError(f"Unexpected INSEE URL: {url}")
    return MockResponse(status_code=200, content=content, text="")


class TestInseeDataScraping(TestCase):
    """Tests for INSEE ZIP download and valeurs_* CSV parsing."""

    MOCK_INSEE_SUCCESS_ZIP: bytes = read_file_content(
        file_path="economic_overview/tests/mock_web_data/insee/data/success.zip"
    )

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        get_data_from_insee.cache_clear()

    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_get_data_from_insee_success_no_target_period(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN a successful INSEE ZIP response with CSV data
        WHEN getting data without target period
        THEN all values are returned with the latest first
        """
        mock_get.return_value = MockResponse(
            status_code=200, content=self.MOCK_INSEE_SUCCESS_ZIP, text=""
        )
        result: list[ScrapingResult] = get_data_from_insee(ticker="001565530")
        assert len(result) == 587
        # Newest observation in the success.zip fixture.
        assert result[0] == ScrapingResult(
            period=date(year=2025, month=11, day=1),
            data_value=97.6,
            comment="",
        )
        # Oldest observation in the success.zip fixture.
        assert result[-1] == ScrapingResult(
            period=date(year=1977, month=1, day=1),
            data_value=98.8,
            comment="",
        )

    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_get_data_from_insee_success_with_target_period(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN a successful INSEE ZIP response with CSV data
        WHEN getting data with target period
        THEN only that period is returned
        """
        mock_get.return_value = MockResponse(
            status_code=200, content=self.MOCK_INSEE_SUCCESS_ZIP, text=""
        )
        result: list[ScrapingResult] = get_data_from_insee(
            ticker="001565530", target_period="2024-10"
        )
        assert result == [
            ScrapingResult(
                period=date(year=2024, month=10, day=1),
                data_value=97.0,
                comment="",
            )
        ]

    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_get_data_from_insee_http_error(self, mock_get: MagicMock) -> None:
        """
        GIVEN an HTTP error response from INSEE
        WHEN getting data
        THEN a single error ScrapingResult is returned
        """
        mock_get.return_value = MockResponse(status_code=404, content=b"Not Found")
        result: list[ScrapingResult] = get_data_from_insee(ticker="001565530")
        assert result == [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="Not Found",
            )
        ]

    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_get_data_from_insee_invalid_zip(self, mock_get: MagicMock) -> None:
        """
        GIVEN an invalid ZIP file response
        WHEN getting data
        THEN a single error ScrapingResult is returned
        """
        mock_get.return_value = MockResponse(
            status_code=200, content=b"Invalid ZIP content", text=""
        )
        result: list[ScrapingResult] = get_data_from_insee(ticker="001565530")
        assert result == [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="Error reading ZIP content: File is not a zip file",
            )
        ]

    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_get_data_from_insee_no_csv_file(self, mock_get: MagicMock) -> None:
        """
        GIVEN a ZIP file without valeurs_mensuelles CSV
        WHEN getting data
        THEN a single error ScrapingResult is returned
        """
        mock_zip: bytes = _create_mock_zip_with_csv(
            csv_name="other_file.csv", csv_content="data"
        )
        mock_get.return_value = MockResponse(status_code=200, content=mock_zip, text="")
        result: list[ScrapingResult] = get_data_from_insee(ticker="001565530")
        assert result == [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="No 'valeurs_mensuelles' CSV found in archive.",
            )
        ]

    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_get_data_from_insee_invalid_csv_format(self, mock_get: MagicMock) -> None:
        """
        GIVEN a CSV file with invalid format
        WHEN getting data
        THEN a single error ScrapingResult is returned
        """
        csv_content: str = "Invalid;Format\nData;Here\n"
        mock_zip: bytes = _create_mock_zip_with_csv(
            csv_name="valeurs_mensuelles.csv", csv_content=csv_content
        )
        mock_get.return_value = MockResponse(status_code=200, content=mock_zip, text="")
        result: list[ScrapingResult] = get_data_from_insee(ticker="001565530")
        assert result == [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="Data is not in the expected format.",
            )
        ]

    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_get_data_from_insee_no_data_rows(self, mock_get: MagicMock) -> None:
        """
        GIVEN a CSV file with only header rows
        WHEN getting data
        THEN a single error ScrapingResult is returned
        """
        csv_content: str = "Libellé;Valeur\nPériode;2024-01\n"
        mock_zip: bytes = _create_mock_zip_with_csv(
            csv_name="valeurs_mensuelles.csv", csv_content=csv_content
        )
        mock_get.return_value = MockResponse(status_code=200, content=mock_zip, text="")
        result: list[ScrapingResult] = get_data_from_insee(ticker="001565530")
        assert result == [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="No data found.",
            )
        ]

    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_get_data_from_insee_target_period_not_found(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN a CSV file without the target period
        WHEN getting data for that period
        THEN a single error ScrapingResult is returned
        """
        csv_content: str = "Libellé;Valeur\nPériode;2024-01\n2024-01;100.5\n"
        mock_zip: bytes = _create_mock_zip_with_csv(
            csv_name="valeurs_mensuelles.csv", csv_content=csv_content
        )
        mock_get.return_value = MockResponse(status_code=200, content=mock_zip, text="")
        result: list[ScrapingResult] = get_data_from_insee(
            ticker="001565530", target_period="2024-03"
        )
        assert result == [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="Target period not found.",
            )
        ]

    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_get_data_from_insee_invalid_data_value(self, mock_get: MagicMock) -> None:
        """
        GIVEN a CSV file with an unparseable data value
        WHEN getting data without a target period
        THEN unparseable rows are skipped and an empty list is returned
        """
        csv_content: str = "Libellé;Valeur\nPériode;2024-01\n2024-01;invalid\n"
        mock_zip: bytes = _create_mock_zip_with_csv(
            csv_name="valeurs_mensuelles.csv", csv_content=csv_content
        )
        mock_get.return_value = MockResponse(status_code=200, content=mock_zip, text="")
        result: list[ScrapingResult] = get_data_from_insee(ticker="001565530")
        assert result == []

    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_get_data_from_insee_quarterly_success(self, mock_get: MagicMock) -> None:
        """
        GIVEN a successful quarterly INSEE ZIP response
        WHEN getting data with QUARTERLY frequency
        THEN all quarterly values are returned with the latest first
        """
        csv_content: str = (
            "Libellé;Valeur;Codes\nPériode;;\n2026-T2;8.3;A\n2026-T1;8.1;A\n"
        )
        mock_zip: bytes = _create_mock_zip_with_csv(
            csv_name="valeurs_trimestrielles.csv", csv_content=csv_content
        )
        mock_get.return_value = MockResponse(status_code=200, content=mock_zip, text="")
        result: list[ScrapingResult] = get_data_from_insee(
            ticker="001688527",
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=4, day=1), data_value=8.3, comment=""
            ),
            ScrapingResult(
                period=date(year=2026, month=1, day=1), data_value=8.1, comment=""
            ),
        ]

    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_get_data_from_insee_quarterly_with_target_period(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN a quarterly INSEE ZIP response
        WHEN getting data for a specific YYYY-Tn period
        THEN only that quarter is returned
        """
        csv_content: str = (
            "Libellé;Valeur;Codes\nPériode;;\n2026-T2;8.3;A\n2026-T1;8.1;A\n"
        )
        mock_zip: bytes = _create_mock_zip_with_csv(
            csv_name="valeurs_trimestrielles.csv", csv_content=csv_content
        )
        mock_get.return_value = MockResponse(status_code=200, content=mock_zip, text="")
        result: list[ScrapingResult] = get_data_from_insee(
            ticker="001688527",
            target_period="2026-T1",
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        )
        assert result == [
            ScrapingResult(
                period=date(year=2026, month=1, day=1),
                data_value=8.1,
                comment="",
            )
        ]

    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_get_data_from_insee_quarterly_no_csv_file(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN a ZIP without valeurs_trimestrielles when frequency is quarterly
        WHEN getting data
        THEN a single error ScrapingResult is returned
        """
        mock_zip: bytes = _create_mock_zip_with_csv(
            csv_name="valeurs_mensuelles.csv",
            csv_content="Libellé;Valeur\nPériode;\n2024-01;100.0\n",
        )
        mock_get.return_value = MockResponse(status_code=200, content=mock_zip, text="")
        result: list[ScrapingResult] = get_data_from_insee(
            ticker="001688527",
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        )
        assert result == [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="No 'valeurs_trimestrielles' CSV found in archive.",
            )
        ]

    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_get_data_from_insee_returns_all_economic_data(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN a monthly INSEE ZIP with several periods
        WHEN getting data without a target period
        THEN every parseable economic data row is returned newest-first
        """
        csv_content: str = (
            "Libellé;Valeur\n"
            "Période;\n"
            "2024-03;103.0\n"
            "2024-02;102.0\n"
            "2024-01;101.0\n"
            "2023-12;100.0\n"
        )
        mock_zip: bytes = _create_mock_zip_with_csv(
            csv_name="valeurs_mensuelles.csv", csv_content=csv_content
        )
        mock_get.return_value = MockResponse(status_code=200, content=mock_zip, text="")
        result: list[ScrapingResult] = get_data_from_insee(
            ticker="001565530",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
        )
        assert result == [
            ScrapingResult(
                period=date(year=2024, month=3, day=1), data_value=103.0, comment=""
            ),
            ScrapingResult(
                period=date(year=2024, month=2, day=1), data_value=102.0, comment=""
            ),
            ScrapingResult(
                period=date(year=2024, month=1, day=1), data_value=101.0, comment=""
            ),
            ScrapingResult(
                period=date(year=2023, month=12, day=1), data_value=100.0, comment=""
            ),
        ]

    def test_build_insee_implicit_deflator_series(self) -> None:
        """
        GIVEN household P3 current-price and chained-volume series
        WHEN building the implicit deflator
        THEN shared periods keep current price divided by chained volume
        """
        assert _build_insee_implicit_deflator_series(
            current_price_series=[
                ScrapingResult(
                    period=date(year=2024, month=4, day=1), data_value=125.0, comment=""
                ),
                ScrapingResult(
                    period=date(year=2024, month=1, day=1), data_value=100.0, comment=""
                ),
            ],
            chained_volume_series=[
                ScrapingResult(
                    period=date(year=2024, month=4, day=1), data_value=100.0, comment=""
                ),
                ScrapingResult(
                    period=date(year=2023, month=10, day=1), data_value=90.0, comment=""
                ),
            ],
        ) == [
            ScrapingResult(
                period=date(year=2024, month=4, day=1), data_value=1.25, comment=""
            ),
        ]

    @patch(target="economic_overview.services.scrapers.insee.requests.get")
    def test_get_data_from_insee_real_rdb_deflates(self, mock_get: MagicMock) -> None:
        """
        GIVEN nominal RDB and household P3 current-price / chained-volume ZIPs
        WHEN scraping the real RDB composite ticker
        THEN period values are RDB divided by the P3 CP/CLV deflator
        """
        mock_get.side_effect = _mock_insee_response_for_real_rdb_url
        result: list[ScrapingResult] = get_data_from_insee(
            ticker=INSEE_REAL_RDB_TICKER,
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        )
        assert result == [
            ScrapingResult(
                period=date(year=2024, month=4, day=1), data_value=200.0, comment=""
            ),
            ScrapingResult(
                period=date(year=2024, month=1, day=1), data_value=200.0, comment=""
            ),
        ]
        assert mock_get.call_count == 3


class TestParseInseePeriod(TestCase):
    """Tests for INSEE period-label parsing."""

    def test_parse_monthly_period(self) -> None:
        """
        GIVEN a YYYY-MM monthly period string
        WHEN _parse_insee_period is called with MONTHLY frequency
        THEN the first day of that month is returned
        """
        assert _parse_insee_period(
            period_str="2024-10", frequency=EconomicPublicationFrequencyChoices.MONTHLY
        ) == date(year=2024, month=10, day=1)

    def test_parse_quarterly_period_french_format(self) -> None:
        """
        GIVEN a French T-quarter period string
        WHEN _parse_insee_period is called with QUARTERLY frequency
        THEN the first day of that quarter is returned
        """
        assert _parse_insee_period(
            period_str="2026-T2",
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        ) == date(year=2026, month=4, day=1)

    def test_parse_quarterly_period_sdmx_format(self) -> None:
        """
        GIVEN an SDMX Q-quarter period string
        WHEN _parse_insee_period is called with QUARTERLY frequency
        THEN the first day of that quarter is returned
        """
        assert _parse_insee_period(
            period_str="2026-Q1",
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
        ) == date(year=2026, month=1, day=1)

    def test_parse_annual_period(self) -> None:
        """
        GIVEN a YYYY annual period string
        WHEN _parse_insee_period is called with ANNUAL frequency
        THEN January 1 of that year is returned
        """
        assert _parse_insee_period(
            period_str="2025", frequency=EconomicPublicationFrequencyChoices.ANNUAL
        ) == date(year=2025, month=1, day=1)

    def test_parse_invalid_quarterly_period(self) -> None:
        """
        GIVEN a monthly-format string for quarterly frequency
        WHEN _parse_insee_period is called with QUARTERLY frequency
        THEN a ValueError is raised
        """
        with self.assertRaises(expected_exception=ValueError):
            _parse_insee_period(
                period_str="2026-05",
                frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            )


class TestInseePublicationScheduleScraping(TestCase):
    """Tests for INSEE publication schedule scraping."""

    MOCK_INSEE_PUBLICATION_SCHEDULE_SUCCESS: dict[str, object] | list[object] = (
        load_json_mock(
            file_path="economic_overview/tests/mock_web_data/insee/schedule/success.json"
        )
    )

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        _get_insee_publication_schedule.cache_clear()
        get_publication_dates_from_insee.cache_clear()

    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    def test_get_insee_publication_schedule_success(self, mock_post: MagicMock) -> None:
        """
        GIVEN a successful INSEE publication schedule API response
        WHEN getting the publication schedule
        THEN the schedule DataFrame is returned
        """
        mock_post.return_value = MockResponse(
            status_code=200,
            content=json.dumps(
                obj=self.MOCK_INSEE_PUBLICATION_SCHEDULE_SUCCESS
            ).encode(),
        )
        result: pd.DataFrame = _get_insee_publication_schedule()
        expected: pd.DataFrame = pd.DataFrame(
            data={
                "name": [
                    "Foreign trade results",
                    (
                        "Résultats du commerce extérieur - Importations et "
                        "exportations de biens"
                    ),
                    "Official International reserves",
                    "Réserves officielles de change",
                    "Balance of payments",
                    "Balance des paiements",
                    "Foreign trade results",
                    (
                        "Résultats du commerce extérieur - Importations et "
                        "exportations de biens"
                    ),
                ],
                "publication_date": pd.to_datetime(
                    arg=[
                        "2025-12-05T07:45:00.000+00:00",
                        "2025-12-05T07:45:00.000+00:00",
                        "2025-12-05T07:45:00.000+00:00",
                        "2025-12-05T07:45:00.000+00:00",
                        "2025-12-05T07:45:00.000+00:00",
                        "2025-12-05T07:45:00.000+00:00",
                        "2026-03-10T07:45:00.000+00:00",
                        "2026-03-10T07:45:00.000+00:00",
                    ],
                    utc=True,
                ),
            },
        )
        assert_frame_equal(left=result, right=expected)

    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    def test_get_insee_publication_schedule_http_error(
        self, mock_post: MagicMock
    ) -> None:
        """
        GIVEN an HTTP error response from INSEE API
        WHEN getting the publication schedule
        THEN an empty DataFrame is returned
        """
        mock_post.return_value = MockResponse(status_code=404, content=b"Not Found")
        result: pd.DataFrame = _get_insee_publication_schedule()
        assert isinstance(result, pd.DataFrame)
        assert result.empty

    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    def test_get_insee_publication_schedule_empty_documents(
        self, mock_post: MagicMock
    ) -> None:
        """
        GIVEN an INSEE API response with empty documents
        WHEN getting the publication schedule
        THEN an empty DataFrame is returned
        """
        mock_data: dict[str, list[object]] = {"documents": []}
        mock_post.return_value = MockResponse(
            status_code=200, content=json.dumps(obj=mock_data).encode()
        )
        result: pd.DataFrame = _get_insee_publication_schedule()
        assert isinstance(result, pd.DataFrame)
        assert result.empty

    @freeze_time(time_to_freeze="2025-11-01")
    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    def test_get_publication_dates_from_insee_success(
        self, mock_post: MagicMock
    ) -> None:
        """
        GIVEN a publication schedule with matching indicator name
        WHEN getting publication dates for that indicator
        THEN the first two upcoming publication dates are returned
        """
        mock_post.return_value = MockResponse(
            status_code=200,
            content=json.dumps(
                obj=self.MOCK_INSEE_PUBLICATION_SCHEDULE_SUCCESS
            ).encode(),
        )
        result: list[datetime] = get_publication_dates_from_insee(
            name="Foreign trade results"
        )
        assert result == [
            datetime(year=2025, month=12, day=5, hour=7, minute=45, tzinfo=UTC),
            datetime(year=2026, month=3, day=10, hour=7, minute=45, tzinfo=UTC),
        ]

    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    def test_get_publication_dates_from_insee_not_found(
        self, mock_post: MagicMock
    ) -> None:
        """
        GIVEN a publication schedule without matching indicator name
        WHEN getting publication dates for that indicator
        THEN an empty list is returned
        """
        mock_post.return_value = MockResponse(
            status_code=200,
            content=json.dumps(
                obj=self.MOCK_INSEE_PUBLICATION_SCHEDULE_SUCCESS
            ).encode(),
        )
        result: list[datetime] = get_publication_dates_from_insee(name="Test Indicator")
        assert result == []

    @patch(target="economic_overview.services.scrapers.insee.requests.post")
    def test_get_publication_dates_from_insee_empty_schedule(
        self, mock_post: MagicMock
    ) -> None:
        """
        GIVEN an empty publication schedule
        WHEN getting publication dates
        THEN an empty list is returned
        """
        mock_data: dict[str, list[object]] = {"documents": []}
        mock_post.return_value = MockResponse(
            status_code=200, content=json.dumps(obj=mock_data).encode()
        )
        result: list[datetime] = get_publication_dates_from_insee(name="Test Indicator")
        assert result == []
