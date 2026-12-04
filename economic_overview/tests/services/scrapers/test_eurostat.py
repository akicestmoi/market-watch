"""Tests for Eurostat Statistics API and publication-schedule scraping."""

import json
from datetime import UTC, date, datetime
from typing import NamedTuple
from unittest.mock import MagicMock, patch

import pandas as pd
from django.test import TestCase
from freezegun import freeze_time
from pandas.testing import assert_frame_equal

from core.testing import MockResponse, load_json_mock
from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)
from economic_overview.services.config.eurostat import (
    EUROSTAT_CORPORATE_GFCF_TICKER,
    EUROSTAT_GG_ASSET_TRANSACTIONS_TICKER,
    EUROSTAT_GG_FINANCING_ACCOUNT_TICKER,
    EUROSTAT_GG_OTHER_LIABILITY_TRANSACTIONS_TICKER,
    EUROSTAT_GG_TAX_REVENUE_TICKER,
    EUROSTAT_GG_TOTAL_LIABILITY_TRANSACTIONS_TICKER,
    EUROSTAT_HH_CONSUMPTION_RATIO_TICKER,
    EUROSTAT_HH_SAVING_RATIO_TICKER,
    EUROSTAT_NET_OPERATING_SURPLUS_TICKER,
    EUROSTAT_PALMA_BOTTOM_DECILE_TICKERS,
    EUROSTAT_PALMA_TICKER,
    EUROSTAT_PALMA_TOP_DECILE_TICKER,
    EUROSTAT_REAL_HH_GDHI_TICKER,
    EurostatQueryParams,
    EurostatTickerParams,
)
from economic_overview.services.scrapers.common import ScrapingResult
from economic_overview.services.scrapers.eurostat.common import (
    EUROSTAT_JSONSTAT_ADAPTER,
    EurostatJsonStatCategory,
    EurostatJsonStatDimension,
    EurostatJsonStatPayload,
    _parse_eurostat_period_label,
    parse_eurostat_jsonstat_values,
)
from economic_overview.services.scrapers.eurostat.publication_schedule import (
    _get_eurostat_publication_schedule,
    get_publication_dates_from_eurostat,
)
from economic_overview.services.scrapers.eurostat.series import (
    _build_eurostat_request_params,
    get_data_from_eurostat,
)


class _EurostatTimeValueFields(NamedTuple):
    """Time labels, flat JSON-stat values, and time category for a fixture."""

    time_labels: list[str]
    value_by_flat_index: dict[str, float | int | None]
    time_category: EurostatJsonStatCategory


def _build_time_value_fields(
    values_by_time: dict[str, float],
) -> _EurostatTimeValueFields:
    """Build flat values and the time category for a JSON-stat fixture."""
    time_labels: list[str] = list(values_by_time.keys())
    # Usage of dict: keys are JSON-stat flat indexes; values are numbers.
    value_by_flat_index: dict[str, float | int | None] = {
        str(index): value for index, value in enumerate(values_by_time.values())
    }
    time_category: EurostatJsonStatCategory = EurostatJsonStatCategory(
        index={label: index for index, label in enumerate(time_labels)},
        label={label: label for label in time_labels},
    )
    return _EurostatTimeValueFields(
        time_labels=time_labels,
        value_by_flat_index=value_by_flat_index,
        time_category=time_category,
    )


def _category(*, code: str, label: str | None = None) -> EurostatJsonStatCategory:
    """Build a single-code JSON-stat category."""
    display_label: str = label if label is not None else code
    return EurostatJsonStatCategory(
        index={code: 0},
        label={code: display_label},
    )


def _dimension(*, code: str, label: str | None = None) -> EurostatJsonStatDimension:
    """Build a single-code JSON-stat dimension."""
    return EurostatJsonStatDimension(
        category=_category(code=code, label=label),
    )


def _build_nasq_nf_tr_payload(
    *,
    na_item: str,
    direct: str,
    values_by_time: dict[str, float],
    sector: str = "S14_S15",
    s_adj: str = "SCA",
    geo: str = "FR",
) -> EurostatJsonStatPayload:
    """Build a minimal nasq_10_nf_tr JSON-stat payload for tests."""
    time_value_fields: _EurostatTimeValueFields = _build_time_value_fields(
        values_by_time=values_by_time
    )
    time_labels: list[str] = time_value_fields.time_labels
    value_by_flat_index: dict[str, float | int | None] = (
        time_value_fields.value_by_flat_index
    )
    time_category: EurostatJsonStatCategory = time_value_fields.time_category
    # Usage of dict: keys are dynamic dimension ids.
    dimensions: dict[str, EurostatJsonStatDimension] = {
        "freq": _dimension(code="Q", label="Quarterly"),
        "unit": _dimension(code="CP_MEUR", label="Current prices, million euro"),
        "direct": _dimension(code=direct),
        "sector": _dimension(code=sector),
        "na_item": _dimension(code=na_item),
        "s_adj": _dimension(code=s_adj),
        "geo": _dimension(code=geo),
        "time": EurostatJsonStatDimension(category=time_category),
    }
    return EurostatJsonStatPayload(
        id=["freq", "unit", "direct", "sector", "na_item", "s_adj", "geo", "time"],
        size=[1, 1, 1, 1, 1, 1, 1, len(time_labels)],
        value=value_by_flat_index,
        dimension=dimensions,
    )


def _build_ggnfa_payload(
    *,
    na_item: str,
    values_by_time: dict[str, float],
    s_adj: str = "SCA",
    geo: str = "FR",
) -> EurostatJsonStatPayload:
    """Build a minimal gov_10q_ggnfa JSON-stat payload for tests."""
    time_value_fields: _EurostatTimeValueFields = _build_time_value_fields(
        values_by_time=values_by_time
    )
    time_labels: list[str] = time_value_fields.time_labels
    value_by_flat_index: dict[str, float | int | None] = (
        time_value_fields.value_by_flat_index
    )
    time_category: EurostatJsonStatCategory = time_value_fields.time_category
    # Usage of dict: keys are dynamic dimension ids.
    dimensions: dict[str, EurostatJsonStatDimension] = {
        "freq": _dimension(code="Q", label="Quarterly"),
        "unit": _dimension(code="MIO_EUR", label="Million euro"),
        "sector": _dimension(code="S13", label="General government"),
        "na_item": _dimension(code=na_item),
        "s_adj": _dimension(code=s_adj),
        "geo": _dimension(code=geo),
        "time": EurostatJsonStatDimension(category=time_category),
    }
    return EurostatJsonStatPayload(
        id=["freq", "unit", "sector", "na_item", "s_adj", "geo", "time"],
        size=[1, 1, 1, 1, 1, 1, len(time_labels)],
        value=value_by_flat_index,
        dimension=dimensions,
    )


def _build_ggfa_payload(
    *,
    na_item: str,
    values_by_time: dict[str, float],
    geo: str = "FR",
) -> EurostatJsonStatPayload:
    """Build a minimal gov_10q_ggfa LIAB/TRN JSON-stat payload for tests."""
    time_value_fields: _EurostatTimeValueFields = _build_time_value_fields(
        values_by_time=values_by_time
    )
    time_labels: list[str] = time_value_fields.time_labels
    value_by_flat_index: dict[str, float | int | None] = (
        time_value_fields.value_by_flat_index
    )
    time_category: EurostatJsonStatCategory = time_value_fields.time_category
    # Usage of dict: keys are dynamic dimension ids.
    dimensions: dict[str, EurostatJsonStatDimension] = {
        "freq": _dimension(code="Q", label="Quarterly"),
        "na_item": _dimension(code=na_item),
        "finpos": _dimension(code="LIAB", label="Liabilities"),
        "stk_flow": _dimension(code="TRN", label="Transactions"),
        "sector": _dimension(code="S13", label="General government"),
        "sector2": _dimension(code="S1_S2", label="Total"),
        "co_nco": _dimension(code="CO", label="Consolidated"),
        "unit": _dimension(code="MIO_EUR", label="Million euro"),
        "geo": _dimension(code=geo),
        "time": EurostatJsonStatDimension(category=time_category),
    }
    return EurostatJsonStatPayload(
        id=[
            "freq",
            "na_item",
            "finpos",
            "stk_flow",
            "sector",
            "sector2",
            "co_nco",
            "unit",
            "geo",
            "time",
        ],
        size=[1, 1, 1, 1, 1, 1, 1, 1, 1, len(time_labels)],
        value=value_by_flat_index,
        dimension=dimensions,
    )


def _build_namq_payload(
    *,
    unit: str,
    na_item: str,
    values_by_time: dict[str, float],
    sector: str | None = None,
    geo: str = "DE",
) -> EurostatJsonStatPayload:
    """Build a minimal namq_10_* JSON-stat payload for tests."""
    time_value_fields: _EurostatTimeValueFields = _build_time_value_fields(
        values_by_time=values_by_time
    )
    time_labels: list[str] = time_value_fields.time_labels
    value_by_flat_index: dict[str, float | int | None] = (
        time_value_fields.value_by_flat_index
    )
    time_category: EurostatJsonStatCategory = time_value_fields.time_category
    dimension_ids: list[str] = ["freq", "unit", "na_item", "s_adj", "geo", "time"]
    # Usage of dict: keys are dynamic dimension ids.
    dimensions: dict[str, EurostatJsonStatDimension] = {
        "freq": _dimension(code="Q", label="Quarterly"),
        "unit": _dimension(code=unit),
        "na_item": _dimension(code=na_item),
        "s_adj": _dimension(code="SCA", label="Seasonally and calendar adjusted"),
        "geo": _dimension(code=geo),
        "time": EurostatJsonStatDimension(category=time_category),
    }
    if sector is not None:
        dimension_ids.insert(2, "sector")
        dimensions["sector"] = _dimension(code=sector)
    return EurostatJsonStatPayload(
        id=dimension_ids,
        size=[1] * (len(dimension_ids) - 1) + [len(time_labels)],
        value=value_by_flat_index,
        dimension=dimensions,
    )


class TestEurostatDataIngestion(TestCase):
    """Tests for Eurostat Statistics API scraping helpers."""

    MOCK_EUROSTAT_HICP_SUCCESS: dict[str, object] | list[object] = load_json_mock(
        file_path="economic_overview/tests/mock_web_data/eurostat/data/success.json"
    )

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        get_data_from_eurostat.cache_clear()

    def testparse_eurostat_jsonstat_values(self) -> None:
        """
        GIVEN a Eurostat JSON-stat HICP fixture
        WHEN parsing values
        THEN periods and index levels are returned newest-first
        """
        payload: EurostatJsonStatPayload = EUROSTAT_JSONSTAT_ADAPTER.validate_python(
            self.MOCK_EUROSTAT_HICP_SUCCESS,
        )
        result: list[ScrapingResult] = parse_eurostat_jsonstat_values(payload=payload)
        assert len(result) == 141
        # Newest observation in the HICP fixture.
        assert result[0] == ScrapingResult(
            period=date(year=2026, month=9, day=1),
            data_value=104.31,
            comment="",
        )
        # Oldest observation in the HICP fixture.
        assert result[-1] == ScrapingResult(
            period=date(year=2015, month=1, day=1),
            data_value=76.3,
            comment="",
        )

    @patch(target="economic_overview.services.scrapers.eurostat.series.requests.get")
    def test_get_data_from_eurostat_success_no_target_period(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN a successful Eurostat JSON-stat response
        WHEN getting data without target period
        THEN all values are returned with the latest first
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            json_data=self.MOCK_EUROSTAT_HICP_SUCCESS,
        )
        result: list[ScrapingResult] = get_data_from_eurostat(
            ticker="prc_hicp_minr",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
            location="EU",
        )
        assert len(result) == 141
        # Newest observation in the HICP fixture.
        assert result[0] == ScrapingResult(
            period=date(year=2026, month=9, day=1),
            data_value=104.31,
            comment="",
        )
        # Oldest observation in the HICP fixture.
        assert result[-1] == ScrapingResult(
            period=date(year=2015, month=1, day=1),
            data_value=76.3,
            comment="",
        )

    @patch(target="economic_overview.services.scrapers.eurostat.series.requests.get")
    def test_get_data_from_eurostat_filters_target_period(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN Eurostat returns several months
        WHEN requesting a specific YYYY-MM period
        THEN only that period is returned
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            json_data=self.MOCK_EUROSTAT_HICP_SUCCESS,
        )
        result: list[ScrapingResult] = get_data_from_eurostat(
            ticker="prc_hicp_minr",
            target_period="2024-09",
            frequency=EconomicPublicationFrequencyChoices.MONTHLY,
            location="EU",
        )
        assert result == [
            ScrapingResult(
                period=date(year=2024, month=9, day=1),
                data_value=98.33,
                comment="",
            )
        ]

    @patch(target="economic_overview.services.scrapers.eurostat.series.requests.get")
    def test_get_data_from_eurostat_http_error(self, mock_get: MagicMock) -> None:
        """
        GIVEN an HTTP error from the Eurostat Statistics API
        WHEN getting data
        THEN a single error ScrapingResult is returned
        """
        mock_get.return_value = MockResponse(
            status_code=404,
            content=b"Not Found",
        )
        result: list[ScrapingResult] = get_data_from_eurostat(
            ticker="prc_hicp_minr", location="EU"
        )
        assert result == [
            ScrapingResult(period=None, data_value=None, comment="Not Found")
        ]

    @patch(target="economic_overview.services.scrapers.eurostat.series.requests.get")
    def test_get_data_from_eurostat_unknown_ticker(self, mock_get: MagicMock) -> None:
        """
        GIVEN a configured series ID with no Eurostat template
        WHEN getting data
        THEN an unsupported-ticker ScrapingResult is returned without calling the API
        """
        result: list[ScrapingResult] = get_data_from_eurostat(
            ticker="prc_hicp_midx", location="EU"
        )
        assert result == [
            ScrapingResult(
                period=None,
                data_value=None,
                comment="Unsupported Eurostat ticker: prc_hicp_midx",
            )
        ]
        mock_get.assert_not_called()

    def test_parse_eurostat_period_label_annual(self) -> None:
        """
        GIVEN an annual Eurostat time label
        WHEN parsing the period
        THEN January 1 of that year is returned
        """
        assert _parse_eurostat_period_label(period_label="2024") == date(
            year=2024, month=1, day=1
        )

    def test_parse_eurostat_period_label_quarterly(self) -> None:
        """
        GIVEN a quarterly Eurostat time label
        WHEN parsing the period
        THEN the first month of that quarter is returned
        """
        assert _parse_eurostat_period_label(period_label="2024-Q2") == date(
            year=2024, month=4, day=1
        )

    def test_parse_eurostat_period_label_monthly(self) -> None:
        """
        GIVEN a monthly Eurostat time label
        WHEN parsing the period
        THEN the first day of that month is returned
        """
        assert _parse_eurostat_period_label(period_label="2024-09") == date(
            year=2024, month=9, day=1
        )

    def test_build_eurostat_request_params_country_geo(self) -> None:
        """
        GIVEN a gov_10q_ggnfa series and a country location
        WHEN resolving request params
        THEN geo is the country code
        """
        assert _build_eurostat_request_params(
            series_id="gov_10q_ggnfa_balance", location="DE"
        ) == EurostatTickerParams(
            dataset="gov_10q_ggnfa",
            params=EurostatQueryParams(
                freq="Q",
                sinceTimePeriod="2010-Q1",
                unit="MIO_EUR",
                na_item="B9",
                sector="S13",
                s_adj="NSA",
                geo="DE",
            ),
        )

    def test_build_eurostat_request_params_eu_geo(self) -> None:
        """
        GIVEN an HICP series and the EU location
        WHEN resolving request params
        THEN geo is the euro-area code EA21
        """
        assert _build_eurostat_request_params(
            series_id="prc_hicp_minr", location="EU"
        ) == EurostatTickerParams(
            dataset="prc_hicp_minr",
            params=EurostatQueryParams(
                freq="M",
                sinceTimePeriod="2015-01",
                unit="I25",
                coicop18="TOTAL",
                geo="EA21",
            ),
        )

    def test_build_eurostat_request_params_hicp_country_geo(self) -> None:
        """
        GIVEN an HICP series and a country location
        WHEN resolving request params
        THEN geo is the country code
        """
        assert _build_eurostat_request_params(
            series_id="prc_hicp_minr", location="DE"
        ) == EurostatTickerParams(
            dataset="prc_hicp_minr",
            params=EurostatQueryParams(
                freq="M",
                sinceTimePeriod="2015-01",
                unit="I25",
                coicop18="TOTAL",
                geo="DE",
            ),
        )

    def test_build_eurostat_request_params_core_hicp_eu_geo(self) -> None:
        """
        GIVEN the core HICP series and the EU location
        WHEN resolving request params
        THEN geo is EA21 and coicop18 is TOT_X_NRG_FOOD
        """
        assert _build_eurostat_request_params(
            series_id="prc_hicp_minr_x_nrg_food", location="EU"
        ) == EurostatTickerParams(
            dataset="prc_hicp_minr",
            params=EurostatQueryParams(
                freq="M",
                sinceTimePeriod="2010-01",
                unit="I25",
                coicop18="TOT_X_NRG_FOOD",
                geo="EA21",
            ),
        )

    def test_build_eurostat_request_params_ppi_eu_geo(self) -> None:
        """
        GIVEN the domestic PPI series and the EU location
        WHEN resolving request params
        THEN geo is EA21
        """
        assert _build_eurostat_request_params(
            series_id="sts_inppd_m", location="EU"
        ) == EurostatTickerParams(
            dataset="sts_inppd_m",
            params=EurostatQueryParams(
                freq="M",
                sinceTimePeriod="2010-01",
                unit="I21",
                indic_bt="PRC_PRR_DOM",
                nace_r2="B-E36",
                s_adj="NSA",
                geo="EA21",
            ),
        )

    def test_build_eurostat_request_params_unknown_series(self) -> None:
        """
        GIVEN an unknown Eurostat series ID
        WHEN resolving request params
        THEN None is returned
        """
        assert (
            _build_eurostat_request_params(series_id="unknown_series", location="DE")
            is None
        )

    @patch(target="economic_overview.services.scrapers.eurostat.series.requests.get")
    def test_get_data_from_eurostat_quarterly_budget_balance(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN a quarterly gov_10q_ggnfa B.9 million-euro JSON-stat payload
        WHEN scraping with QUARTERLY frequency
        THEN quarterly net-lending values are returned newest-first
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            json_data=_build_ggnfa_payload(
                na_item="B9",
                values_by_time={
                    "2025-Q2": -154321.0,
                    "2025-Q3": -160000.0,
                    "2025-Q4": -148500.0,
                },
                s_adj="NSA",
                geo="DE",
            ),
        )
        result: list[ScrapingResult] = get_data_from_eurostat(
            ticker="gov_10q_ggnfa_balance",
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            location="DE",
        )
        assert result == [
            ScrapingResult(
                period=date(year=2025, month=10, day=1),
                data_value=-148500.0,
                comment="",
            ),
            ScrapingResult(
                period=date(year=2025, month=7, day=1),
                data_value=-160000.0,
                comment="",
            ),
            ScrapingResult(
                period=date(year=2025, month=4, day=1),
                data_value=-154321.0,
                comment="",
            ),
        ]

    @patch(target="economic_overview.services.scrapers.eurostat.series.requests.get")
    def test_get_data_from_eurostat_corporate_gfcf_sums_sectors(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN S.11 and S.12 nasq_10_nf_tr GFCF responses
        WHEN scraping the corporate GFCF composite ticker
        THEN period values are the sum of both sectors
        """
        mock_get.side_effect = [
            MockResponse(
                status_code=200,
                json_data=_build_nasq_nf_tr_payload(
                    na_item="P51G",
                    direct="PAID",
                    sector="S11",
                    s_adj="NSA",
                    values_by_time={"2024-Q1": 100.0, "2024-Q2": 110.0},
                ),
            ),
            MockResponse(
                status_code=200,
                json_data=_build_nasq_nf_tr_payload(
                    na_item="P51G",
                    direct="PAID",
                    sector="S12",
                    s_adj="NSA",
                    values_by_time={"2024-Q1": 20.0, "2024-Q2": 25.0},
                ),
            ),
        ]
        result: list[ScrapingResult] = get_data_from_eurostat(
            ticker=EUROSTAT_CORPORATE_GFCF_TICKER,
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            location="FR",
        )
        assert result == [
            ScrapingResult(
                period=date(year=2024, month=4, day=1), data_value=135.0, comment=""
            ),
            ScrapingResult(
                period=date(year=2024, month=1, day=1), data_value=120.0, comment=""
            ),
        ]
        assert mock_get.call_count == 2

    @patch(target="economic_overview.services.scrapers.eurostat.series.requests.get")
    def test_get_data_from_eurostat_net_operating_surplus(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN S.11 B2A3G and P51C NSA responses
        WHEN scraping nasq_10_nf_tr_nos
        THEN shared periods keep gross minus CFC newest-first
        """
        mock_get.side_effect = [
            MockResponse(
                status_code=200,
                json_data=_build_nasq_nf_tr_payload(
                    na_item="B2A3G",
                    direct="PAID",
                    sector="S11",
                    s_adj="NSA",
                    values_by_time={"2024-Q1": 100.0, "2024-Q2": 120.0},
                ),
            ),
            MockResponse(
                status_code=200,
                json_data=_build_nasq_nf_tr_payload(
                    na_item="P51C",
                    direct="PAID",
                    sector="S11",
                    s_adj="NSA",
                    values_by_time={"2024-Q1": 40.0, "2024-Q2": 50.0},
                ),
            ),
        ]
        result: list[ScrapingResult] = get_data_from_eurostat(
            ticker=EUROSTAT_NET_OPERATING_SURPLUS_TICKER,
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            location="FR",
        )
        assert result == [
            ScrapingResult(
                period=date(year=2024, month=4, day=1), data_value=70.0, comment=""
            ),
            ScrapingResult(
                period=date(year=2024, month=1, day=1), data_value=60.0, comment=""
            ),
        ]
        assert mock_get.call_count == 2

    @patch(target="economic_overview.services.scrapers.eurostat.series.requests.get")
    def test_get_data_from_eurostat_real_hh_gdhi_deflates(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN B6G current-price and P31 PD20 responses for Germany
        WHEN scraping the real household GDHI composite ticker
        THEN period values are B6G divided by PD20/100
        """
        mock_get.side_effect = [
            MockResponse(
                status_code=200,
                json_data=_build_namq_payload(
                    unit="CP_MEUR",
                    na_item="B6G",
                    sector="S14_S15",
                    values_by_time={"2024-Q1": 200.0, "2024-Q2": 250.0},
                ),
            ),
            MockResponse(
                status_code=200,
                json_data=_build_namq_payload(
                    unit="PD20_EUR",
                    na_item="P31_S14_S15",
                    values_by_time={"2024-Q1": 100.0, "2024-Q2": 125.0},
                ),
            ),
        ]
        result: list[ScrapingResult] = get_data_from_eurostat(
            ticker=EUROSTAT_REAL_HH_GDHI_TICKER,
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            location="DE",
        )
        assert result == [
            ScrapingResult(
                period=date(year=2024, month=4, day=1), data_value=200.0, comment=""
            ),
            ScrapingResult(
                period=date(year=2024, month=1, day=1), data_value=200.0, comment=""
            ),
        ]
        assert mock_get.call_count == 2

    @patch(target="economic_overview.services.scrapers.eurostat.series.requests.get")
    def test_get_data_from_eurostat_hh_saving_ratio_uses_b6g_plus_d8(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN B8G, B6G, and D8 responses for France
        WHEN scraping the household saving-ratio composite ticker
        THEN period values are B8G / (B6G + D8) × 100
        """
        mock_get.side_effect = [
            MockResponse(
                status_code=200,
                json_data=_build_nasq_nf_tr_payload(
                    na_item="B8G",
                    direct="RECV",
                    values_by_time={"2024-Q1": 80.0, "2024-Q2": 90.0},
                ),
            ),
            MockResponse(
                status_code=200,
                json_data=_build_nasq_nf_tr_payload(
                    na_item="B6G",
                    direct="RECV",
                    values_by_time={"2024-Q1": 400.0, "2024-Q2": 450.0},
                ),
            ),
            MockResponse(
                status_code=200,
                json_data=_build_nasq_nf_tr_payload(
                    na_item="D8",
                    direct="RECV",
                    values_by_time={"2024-Q1": 10.0, "2024-Q2": 15.0},
                ),
            ),
        ]
        result: list[ScrapingResult] = get_data_from_eurostat(
            ticker=EUROSTAT_HH_SAVING_RATIO_TICKER,
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            location="FR",
        )
        assert result == [
            ScrapingResult(
                period=date(year=2024, month=4, day=1),
                data_value=100.0 * 90.0 / (450.0 + 15.0),
                comment="",
            ),
            ScrapingResult(
                period=date(year=2024, month=1, day=1),
                data_value=100.0 * 80.0 / (400.0 + 10.0),
                comment="",
            ),
        ]
        assert mock_get.call_count == 3

    @patch(target="economic_overview.services.scrapers.eurostat.series.requests.get")
    def test_get_data_from_eurostat_hh_consumption_ratio_uses_p31_over_b6g_plus_d8(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN P31, B6G, and D8 responses for France
        WHEN scraping the household consumption-ratio composite ticker
        THEN period values are P31 / (B6G + D8) × 100
        """
        mock_get.side_effect = [
            MockResponse(
                status_code=200,
                json_data=_build_nasq_nf_tr_payload(
                    na_item="P31",
                    direct="PAID",
                    values_by_time={"2024-Q1": 330.0, "2024-Q2": 375.0},
                ),
            ),
            MockResponse(
                status_code=200,
                json_data=_build_nasq_nf_tr_payload(
                    na_item="B6G",
                    direct="RECV",
                    values_by_time={"2024-Q1": 400.0, "2024-Q2": 450.0},
                ),
            ),
            MockResponse(
                status_code=200,
                json_data=_build_nasq_nf_tr_payload(
                    na_item="D8",
                    direct="RECV",
                    values_by_time={"2024-Q1": 10.0, "2024-Q2": 15.0},
                ),
            ),
        ]
        result: list[ScrapingResult] = get_data_from_eurostat(
            ticker=EUROSTAT_HH_CONSUMPTION_RATIO_TICKER,
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            location="FR",
        )
        assert result == [
            ScrapingResult(
                period=date(year=2024, month=4, day=1),
                data_value=100.0 * 375.0 / (450.0 + 15.0),
                comment="",
            ),
            ScrapingResult(
                period=date(year=2024, month=1, day=1),
                data_value=100.0 * 330.0 / (400.0 + 10.0),
                comment="",
            ),
        ]
        assert mock_get.call_count == 3

    @patch(target="economic_overview.services.scrapers.eurostat.series.requests.get")
    def test_get_data_from_eurostat_government_tax_revenue_sca(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN Eurostat SCA D2REC / D5REC / D91REC payloads
        WHEN getting gov_10q_ggnfa_taxes_sca
        THEN tax revenue equals the sum of the three components by quarter
        """
        mock_get.side_effect = [
            MockResponse(
                status_code=200,
                json_data=_build_ggnfa_payload(
                    na_item="D2REC",
                    values_by_time={"2024-Q1": 100.0, "2024-Q2": 110.0},
                ),
            ),
            MockResponse(
                status_code=200,
                json_data=_build_ggnfa_payload(
                    na_item="D5REC",
                    values_by_time={"2024-Q1": 40.0, "2024-Q2": 45.0},
                ),
            ),
            MockResponse(
                status_code=200,
                json_data=_build_ggnfa_payload(
                    na_item="D91REC",
                    values_by_time={"2024-Q1": 5.0, "2024-Q2": 6.0},
                ),
            ),
        ]
        result: list[ScrapingResult] = get_data_from_eurostat(
            ticker=EUROSTAT_GG_TAX_REVENUE_TICKER,
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            location="FR",
        )
        assert result == [
            ScrapingResult(
                period=date(year=2024, month=4, day=1), data_value=161.0, comment=""
            ),
            ScrapingResult(
                period=date(year=2024, month=1, day=1), data_value=145.0, comment=""
            ),
        ]
        assert mock_get.call_count == 3

    @patch(target="economic_overview.services.scrapers.eurostat.series.requests.get")
    def test_get_data_from_eurostat_other_liability_transactions(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN Eurostat F / F3 / F4 LIAB TRN payloads
        WHEN getting gov_10q_ggfa_other_liab_trn
        THEN other liabilities equal F minus F3 minus F4 by quarter
        """
        mock_get.side_effect = [
            MockResponse(
                status_code=200,
                json_data=_build_ggfa_payload(
                    na_item="F",
                    values_by_time={"2024-Q1": 100.0, "2024-Q2": 120.0},
                ),
            ),
            MockResponse(
                status_code=200,
                json_data=_build_ggfa_payload(
                    na_item="F3",
                    values_by_time={"2024-Q1": 60.0, "2024-Q2": 70.0},
                ),
            ),
            MockResponse(
                status_code=200,
                json_data=_build_ggfa_payload(
                    na_item="F4",
                    values_by_time={"2024-Q1": 10.0, "2024-Q2": 15.0},
                ),
            ),
        ]
        result: list[ScrapingResult] = get_data_from_eurostat(
            ticker=EUROSTAT_GG_OTHER_LIABILITY_TRANSACTIONS_TICKER,
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            location="FR",
        )
        assert result == [
            ScrapingResult(
                period=date(year=2024, month=4, day=1), data_value=35.0, comment=""
            ),
            ScrapingResult(
                period=date(year=2024, month=1, day=1), data_value=30.0, comment=""
            ),
        ]
        assert mock_get.call_count == 3

    @patch(
        target="economic_overview.services.scrapers.eurostat.series.get_data_from_eurostat"
    )
    def test_get_data_from_eurostat_financing_account(
        self, mock_get_data_from_eurostat: MagicMock
    ) -> None:
        """
        GIVEN F LIAB and F ASS series for shared quarters
        WHEN getting gg_financing_account
        THEN net financing equals liabilities minus assets by quarter
        """

        def _side_effect(
            ticker: str,
            target_period: str | None = None,
            frequency: EconomicPublicationFrequencyChoices | None = None,
            location: str = "",
        ) -> list[ScrapingResult]:
            # Usage of dict: maps financing-account input tickers to scrape series.
            series_by_ticker: dict[str, list[ScrapingResult]] = {
                EUROSTAT_GG_TOTAL_LIABILITY_TRANSACTIONS_TICKER: [
                    ScrapingResult(
                        period=date(year=2024, month=4, day=1),
                        data_value=120.0,
                        comment="",
                    ),
                    ScrapingResult(
                        period=date(year=2024, month=1, day=1),
                        data_value=100.0,
                        comment="",
                    ),
                ],
                EUROSTAT_GG_ASSET_TRANSACTIONS_TICKER: [
                    ScrapingResult(
                        period=date(year=2024, month=4, day=1),
                        data_value=45.0,
                        comment="",
                    ),
                    ScrapingResult(
                        period=date(year=2024, month=1, day=1),
                        data_value=40.0,
                        comment="",
                    ),
                ],
            }
            return series_by_ticker[ticker]

        mock_get_data_from_eurostat.side_effect = _side_effect
        result: list[ScrapingResult] = get_data_from_eurostat.__wrapped__(
            ticker=EUROSTAT_GG_FINANCING_ACCOUNT_TICKER,
            frequency=EconomicPublicationFrequencyChoices.QUARTERLY,
            location="FR",
        )
        assert result == [
            ScrapingResult(
                period=date(year=2024, month=4, day=1), data_value=75.0, comment=""
            ),
            ScrapingResult(
                period=date(year=2024, month=1, day=1), data_value=60.0, comment=""
            ),
        ]

    @patch(
        target="economic_overview.services.scrapers.eurostat.series.get_data_from_eurostat"
    )
    def test_get_data_from_eurostat_palma_ratio(
        self, mock_get_data_from_eurostat: MagicMock
    ) -> None:
        """
        GIVEN ilc_di01 D10 and D1–D4 SHARE series for one country
        WHEN scraping ilc_di01_palma
        THEN shared years keep D10 / (D1+D2+D3+D4)
        """
        # Bottom four decile tickers used by the Palma composite.
        bottom_d1_ticker: str = EUROSTAT_PALMA_BOTTOM_DECILE_TICKERS[0]
        bottom_d2_ticker: str = EUROSTAT_PALMA_BOTTOM_DECILE_TICKERS[1]
        bottom_d3_ticker: str = EUROSTAT_PALMA_BOTTOM_DECILE_TICKERS[2]
        bottom_d4_ticker: str = EUROSTAT_PALMA_BOTTOM_DECILE_TICKERS[3]
        # Usage of dict: maps Palma input tickers to annual SHARE scraping results.
        share_series_by_ticker: dict[str, list[ScrapingResult]] = {
            EUROSTAT_PALMA_TOP_DECILE_TICKER: [
                ScrapingResult(
                    period=date(year=2024, month=1, day=1), data_value=24.6, comment=""
                ),
                ScrapingResult(
                    period=date(year=2023, month=1, day=1), data_value=24.0, comment=""
                ),
            ],
            bottom_d1_ticker: [
                ScrapingResult(
                    period=date(year=2024, month=1, day=1), data_value=3.1, comment=""
                ),
                ScrapingResult(
                    period=date(year=2023, month=1, day=1), data_value=3.0, comment=""
                ),
            ],
            bottom_d2_ticker: [
                ScrapingResult(
                    period=date(year=2024, month=1, day=1), data_value=5.3, comment=""
                ),
                ScrapingResult(
                    period=date(year=2023, month=1, day=1), data_value=5.2, comment=""
                ),
            ],
            bottom_d3_ticker: [
                ScrapingResult(
                    period=date(year=2024, month=1, day=1), data_value=6.8, comment=""
                ),
                ScrapingResult(
                    period=date(year=2023, month=1, day=1), data_value=6.7, comment=""
                ),
            ],
            bottom_d4_ticker: [
                ScrapingResult(
                    period=date(year=2024, month=1, day=1), data_value=8.0, comment=""
                ),
                ScrapingResult(
                    period=date(year=2023, month=1, day=1), data_value=7.9, comment=""
                ),
            ],
        }

        def _side_effect(
            ticker: str,
            target_period: str | None = None,
            frequency: EconomicPublicationFrequencyChoices | None = None,
            location: str = "",
        ) -> list[ScrapingResult]:
            return share_series_by_ticker[ticker]

        mock_get_data_from_eurostat.side_effect = _side_effect
        result: list[ScrapingResult] = get_data_from_eurostat.__wrapped__(
            ticker=EUROSTAT_PALMA_TICKER,
            frequency=EconomicPublicationFrequencyChoices.ANNUAL,
            location="FR",
        )
        assert result == [
            ScrapingResult(
                period=date(year=2024, month=1, day=1),
                data_value=24.6 / (3.1 + 5.3 + 6.8 + 8.0),
                comment="",
            ),
            ScrapingResult(
                period=date(year=2023, month=1, day=1),
                data_value=24.0 / (3.0 + 5.2 + 6.7 + 7.9),
                comment="",
            ),
        ]


_CALENDAR_REQUESTS_GET = (
    "economic_overview.services.scrapers.eurostat.publication_schedule.requests.get"
)


class TestEurostatPublicationScheduleScraping(TestCase):
    """Tests for Eurostat publication schedule scraping."""

    MOCK_EUROSTAT_PUBLICATION_SCHEDULE_SUCCESS: dict[str, object] | list[object] = (
        load_json_mock(
            file_path=(
                "economic_overview/tests/mock_web_data/eurostat/schedule/success.json"
            )
        )
    )

    def tearDown(self) -> None:
        """Clear cache after each test to prevent state leakage between tests."""
        _get_eurostat_publication_schedule.cache_clear()
        get_publication_dates_from_eurostat.cache_clear()

    @patch(target=_CALENDAR_REQUESTS_GET)
    def test_get_eurostat_publication_schedule_success(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN a successful Eurostat eventsJson response
        WHEN getting the publication schedule
        THEN the schedule DataFrame is returned sorted by date
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            content=json.dumps(
                obj=self.MOCK_EUROSTAT_PUBLICATION_SCHEDULE_SUCCESS
            ).encode(),
        )
        result: pd.DataFrame = _get_eurostat_publication_schedule()
        expected: pd.DataFrame = pd.DataFrame(
            data={
                "name": [
                    "Flash estimate inflation euro area",
                    "Unemployment",
                    "Inflation (HICP)",
                    "Inflation (HICP)",
                ],
                "publication_date": pd.to_datetime(
                    arg=[
                        "2026-10-30T11:00:00+00:00",
                        "2026-11-03T11:00:00+00:00",
                        "2026-11-17T11:00:00+00:00",
                        "2026-12-17T11:00:00+00:00",
                    ],
                    utc=True,
                ),
            },
        )
        assert_frame_equal(left=result, right=expected)

    @patch(target=_CALENDAR_REQUESTS_GET)
    def test_get_eurostat_publication_schedule_http_error(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN an HTTP error response from Eurostat eventsJson
        WHEN getting the publication schedule
        THEN an empty DataFrame is returned
        """
        mock_get.return_value = MockResponse(status_code=404, content=b"Not Found")
        result: pd.DataFrame = _get_eurostat_publication_schedule()
        assert isinstance(result, pd.DataFrame)
        assert result.empty

    @patch(target=_CALENDAR_REQUESTS_GET)
    def test_get_eurostat_publication_schedule_invalid_json(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN a non-list Eurostat eventsJson payload
        WHEN getting the publication schedule
        THEN an empty DataFrame is returned
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            content=json.dumps(obj={"events": []}).encode(),
        )
        result: pd.DataFrame = _get_eurostat_publication_schedule()
        assert isinstance(result, pd.DataFrame)
        assert result.empty

    @patch(target=_CALENDAR_REQUESTS_GET)
    @freeze_time(time_to_freeze="2026-11-01")
    def test_get_publication_dates_from_eurostat_success(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN a publication schedule with matching calendar title
        WHEN getting publication dates for that indicator
        THEN the first two Inflation (HICP) dates are returned
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            content=json.dumps(
                obj=self.MOCK_EUROSTAT_PUBLICATION_SCHEDULE_SUCCESS
            ).encode(),
        )
        result: list[datetime] = get_publication_dates_from_eurostat(
            name="Inflation (HICP)"
        )
        assert result == [
            datetime(year=2026, month=11, day=17, hour=11, minute=0, tzinfo=UTC),
            datetime(year=2026, month=12, day=17, hour=11, minute=0, tzinfo=UTC),
        ]

    @patch(target=_CALENDAR_REQUESTS_GET)
    def test_get_publication_dates_from_eurostat_not_found(
        self, mock_get: MagicMock
    ) -> None:
        """
        GIVEN a publication schedule without matching calendar title
        WHEN getting publication dates for that indicator
        THEN an empty list is returned
        """
        mock_get.return_value = MockResponse(
            status_code=200,
            content=json.dumps(
                obj=self.MOCK_EUROSTAT_PUBLICATION_SCHEDULE_SUCCESS
            ).encode(),
        )
        result: list[datetime] = get_publication_dates_from_eurostat(
            name="Unknown release"
        )
        assert result == []
