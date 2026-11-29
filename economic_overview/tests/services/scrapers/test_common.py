"""Tests for shared scraping-result combination helpers."""

from datetime import date

from django.test import SimpleTestCase

from economic_overview.services.scrapers.common import (
    ScrapingResult,
    deflate_scraping_results_by_period,
    subtract_scraping_results_by_period,
    sum_scraping_results_by_period,
)


class TestScrapingResultCombinators(SimpleTestCase):
    """Period-aligned sum / subtract / deflate helpers used by composite scrapers."""

    def test_sum_scraping_results_by_period(self) -> None:
        """
        GIVEN S.11 and S.12 GFCF series with overlapping periods
        WHEN summing by period
        THEN totals match S.11 + S.12 and stay newest-first
        """
        assert sum_scraping_results_by_period(
            series_list=[
                [
                    ScrapingResult(
                        period=date(year=2024, month=4, day=1),
                        data_value=100.0,
                        comment="",
                    ),
                    ScrapingResult(
                        period=date(year=2024, month=1, day=1),
                        data_value=90.0,
                        comment="",
                    ),
                ],
                [
                    ScrapingResult(
                        period=date(year=2024, month=4, day=1),
                        data_value=20.0,
                        comment="",
                    ),
                    ScrapingResult(
                        period=date(year=2023, month=10, day=1),
                        data_value=15.0,
                        comment="",
                    ),
                ],
            ]
        ) == [
            ScrapingResult(
                period=date(year=2024, month=4, day=1), data_value=120.0, comment=""
            ),
            ScrapingResult(
                period=date(year=2024, month=1, day=1), data_value=90.0, comment=""
            ),
            ScrapingResult(
                period=date(year=2023, month=10, day=1), data_value=15.0, comment=""
            ),
        ]

    def test_subtract_scraping_results_by_period(self) -> None:
        """
        GIVEN export and import series with overlapping periods
        WHEN subtracting imports from exports
        THEN shared periods keep exports minus imports newest-first
        """
        assert subtract_scraping_results_by_period(
            left_series=[
                ScrapingResult(
                    period=date(year=2024, month=4, day=1), data_value=100.0, comment=""
                ),
                ScrapingResult(
                    period=date(year=2024, month=1, day=1), data_value=90.0, comment=""
                ),
            ],
            right_series=[
                ScrapingResult(
                    period=date(year=2024, month=4, day=1), data_value=40.0, comment=""
                ),
                ScrapingResult(
                    period=date(year=2023, month=10, day=1), data_value=10.0, comment=""
                ),
            ],
        ) == [
            ScrapingResult(
                period=date(year=2024, month=4, day=1), data_value=60.0, comment=""
            ),
        ]

    def test_deflate_scraping_results_by_period_index_base_100(self) -> None:
        """
        GIVEN nominal levels and a base-100 price deflator on shared periods
        WHEN deflating with deflator_is_index_base_100
        THEN shared periods keep nominal divided by deflator/100 newest-first
        """
        assert deflate_scraping_results_by_period(
            nominal_series=[
                ScrapingResult(
                    period=date(year=2024, month=4, day=1), data_value=250.0, comment=""
                ),
                ScrapingResult(
                    period=date(year=2024, month=1, day=1), data_value=200.0, comment=""
                ),
            ],
            deflator_series=[
                ScrapingResult(
                    period=date(year=2024, month=4, day=1), data_value=125.0, comment=""
                ),
                ScrapingResult(
                    period=date(year=2023, month=10, day=1),
                    data_value=100.0,
                    comment="",
                ),
            ],
            deflator_is_index_base_100=True,
        ) == [
            ScrapingResult(
                period=date(year=2024, month=4, day=1), data_value=200.0, comment=""
            ),
        ]
