"""Tests for ESTR PDF scraper."""

from datetime import date

import pytest
from django.test import TestCase
from freezegun import freeze_time

from central_banks_overview.models import (
    CentralBankChoices,
    StirFuturesNameChoices,
    StirFuturesSourceChoices,
)
from central_banks_overview.services.scrapers.common import StirFutures
from central_banks_overview.services.scrapers.estr_futures import (
    _EstrReferenceDates,
    _get_third_wednesday_of_month,
    calculate_estr_reference_dates,
    extract_estr_prices_from_pdf,
)
from core.testing import read_file_content


class TestEstrFuturesPricesIngestion(TestCase):
    """Test cases for ingestion functions related to estr futures."""

    MOCK_ESTR_PDF_SUCCESS: bytes = read_file_content(
        file_path="central_banks_overview/tests/mock_web_data/estr_stir_futures/success.pdf"
    )

    def test_get_third_wednesday_of_month(self) -> None:
        """
        GIVEN a specific month and year
        WHEN getting the third Wednesday
        THEN the correct date is returned
        """
        result: date = _get_third_wednesday_of_month(year=2024, month=1)
        assert result == date(year=2024, month=1, day=17)

    def test_get_third_wednesday_of_month_when_first_day_is_wednesday(self) -> None:
        """
        GIVEN a month where the first day is a Wednesday
        WHEN getting the third Wednesday
        THEN the correct date is returned (21st day)
        """
        result: date = _get_third_wednesday_of_month(
            year=2024, month=5
        )  # May 1, 2024 is Wednesday
        assert result == date(year=2024, month=5, day=15)

    def test_calculate_estr_reference_dates_valid_maturity(self) -> None:
        """
        GIVEN a valid maturity string "24.03"
        WHEN calculating ESTR reference dates
        THEN correct first and last accrual dates are returned
        """
        result: _EstrReferenceDates = calculate_estr_reference_dates(maturity="24.03")
        assert result == _EstrReferenceDates(
            # Third Wednesday of March 2024
            start=date(year=2024, month=3, day=20),
            # Business day prior to third Wednesday of June 2024 (June 19);
            # June 18, 2024 is a Tuesday (BDay(1) before June 19)
            end=date(year=2024, month=6, day=18),
        )

    def test_calculate_estr_reference_dates_invalid_format(self) -> None:
        """
        GIVEN an invalid maturity format
        WHEN calculating ESTR reference dates
        THEN a ValueError is raised
        """
        with pytest.raises(ValueError, match="Invalid maturity format"):
            calculate_estr_reference_dates(maturity="invalid")

    def test_calculate_estr_reference_dates_invalid_month(self) -> None:
        """
        GIVEN a maturity with invalid month
        WHEN calculating ESTR reference dates
        THEN a ValueError is raised
        """
        with pytest.raises(ValueError, match="Invalid month"):
            calculate_estr_reference_dates(maturity="24.13")

    def test_calculate_estr_reference_dates_missing_dot(self) -> None:
        """
        GIVEN a maturity without a dot separator
        WHEN calculating ESTR reference dates
        THEN a ValueError is raised
        """
        with pytest.raises(ValueError, match="Invalid maturity format"):
            calculate_estr_reference_dates(maturity="2403")

    @freeze_time(time_to_freeze="2025-12-14 12:00:00")
    def test_extract_estr_prices_from_pdf_success(self) -> None:
        """
        GIVEN a valid ESTR PDF file
        WHEN extracting ESTR prices from PDF
        THEN list of StirFutures is returned
        """
        target_date: date = date(year=2024, month=1, day=15)
        result: list[StirFutures] = extract_estr_prices_from_pdf(
            pdf_file=self.MOCK_ESTR_PDF_SUCCESS, price_date=target_date
        )

        assert result == [
            StirFutures(
                central_bank=CentralBankChoices.ECB,
                short_name=StirFuturesNameChoices.ESTR3M,
                full_name="3 Month ESTR Futures",
                maturity="25.09",
                first_accrual_date=date(year=2025, month=9, day=17),
                last_accrual_date=date(year=2025, month=12, day=16),
                date=date(year=2024, month=1, day=15),
                price=98.07,
                source=StirFuturesSourceChoices.PDF,
                comment="Prices extracted from PDF file.",
            ),
            StirFutures(
                central_bank=CentralBankChoices.ECB,
                comment="Prices extracted from PDF file.",
                date=date(year=2024, month=1, day=15),
                first_accrual_date=date(year=2025, month=12, day=17),
                full_name="3 Month ESTR Futures",
                last_accrual_date=date(year=2026, month=3, day=17),
                maturity="25.12",
                price=98.0675,
                short_name=StirFuturesNameChoices.ESTR3M,
                source=StirFuturesSourceChoices.PDF,
            ),
            StirFutures(
                central_bank=CentralBankChoices.ECB,
                comment="Prices extracted from PDF file.",
                date=date(year=2024, month=1, day=15),
                first_accrual_date=date(year=2026, month=3, day=18),
                full_name="3 Month ESTR Futures",
                last_accrual_date=date(year=2026, month=6, day=16),
                maturity="26.03",
                price=98.0875,
                short_name=StirFuturesNameChoices.ESTR3M,
                source=StirFuturesSourceChoices.PDF,
            ),
            StirFutures(
                central_bank=CentralBankChoices.ECB,
                comment="Prices extracted from PDF file.",
                date=date(year=2024, month=1, day=15),
                first_accrual_date=date(year=2026, month=6, day=17),
                full_name="3 Month ESTR Futures",
                last_accrual_date=date(year=2026, month=9, day=15),
                maturity="26.06",
                price=98.1125,
                short_name=StirFuturesNameChoices.ESTR3M,
                source=StirFuturesSourceChoices.PDF,
            ),
            StirFutures(
                central_bank=CentralBankChoices.ECB,
                comment="Prices extracted from PDF file.",
                date=date(year=2024, month=1, day=15),
                first_accrual_date=date(year=2026, month=9, day=16),
                full_name="3 Month ESTR Futures",
                last_accrual_date=date(year=2026, month=12, day=15),
                maturity="26.09",
                price=98.1025,
                short_name=StirFuturesNameChoices.ESTR3M,
                source=StirFuturesSourceChoices.PDF,
            ),
            StirFutures(
                central_bank=CentralBankChoices.ECB,
                comment="Prices extracted from PDF file.",
                date=date(year=2024, month=1, day=15),
                first_accrual_date=date(year=2026, month=12, day=16),
                full_name="3 Month ESTR Futures",
                last_accrual_date=date(year=2027, month=3, day=16),
                maturity="26.12",
                price=98.0575,
                short_name=StirFuturesNameChoices.ESTR3M,
                source=StirFuturesSourceChoices.PDF,
            ),
            StirFutures(
                central_bank=CentralBankChoices.ECB,
                comment="Prices extracted from PDF file.",
                date=date(year=2024, month=1, day=15),
                first_accrual_date=date(year=2027, month=3, day=17),
                full_name="3 Month ESTR Futures",
                last_accrual_date=date(year=2027, month=6, day=15),
                maturity="27.03",
                price=97.9975,
                short_name=StirFuturesNameChoices.ESTR3M,
                source=StirFuturesSourceChoices.PDF,
            ),
            StirFutures(
                central_bank=CentralBankChoices.ECB,
                comment="Prices extracted from PDF file.",
                date=date(year=2024, month=1, day=15),
                first_accrual_date=date(year=2027, month=6, day=16),
                full_name="3 Month ESTR Futures",
                last_accrual_date=date(year=2027, month=9, day=14),
                maturity="27.06",
                price=97.935,
                short_name=StirFuturesNameChoices.ESTR3M,
                source=StirFuturesSourceChoices.PDF,
            ),
            StirFutures(
                central_bank=CentralBankChoices.ECB,
                comment="Prices extracted from PDF file.",
                date=date(year=2024, month=1, day=15),
                first_accrual_date=date(year=2027, month=9, day=15),
                full_name="3 Month ESTR Futures",
                last_accrual_date=date(year=2027, month=12, day=14),
                maturity="27.09",
                price=97.8725,
                short_name=StirFuturesNameChoices.ESTR3M,
                source=StirFuturesSourceChoices.PDF,
            ),
            StirFutures(
                central_bank=CentralBankChoices.ECB,
                comment="Prices extracted from PDF file.",
                date=date(year=2024, month=1, day=15),
                first_accrual_date=date(year=2027, month=12, day=15),
                full_name="3 Month ESTR Futures",
                last_accrual_date=date(year=2028, month=3, day=14),
                maturity="27.12",
                price=97.81,
                short_name=StirFuturesNameChoices.ESTR3M,
                source=StirFuturesSourceChoices.PDF,
            ),
            StirFutures(
                central_bank=CentralBankChoices.ECB,
                comment="Prices extracted from PDF file.",
                date=date(year=2024, month=1, day=15),
                first_accrual_date=date(year=2028, month=3, day=15),
                full_name="3 Month ESTR Futures",
                last_accrual_date=date(year=2028, month=6, day=20),
                maturity="28.03",
                price=97.7475,
                short_name=StirFuturesNameChoices.ESTR3M,
                source=StirFuturesSourceChoices.PDF,
            ),
            StirFutures(
                central_bank=CentralBankChoices.ECB,
                comment="Prices extracted from PDF file.",
                date=date(year=2024, month=1, day=15),
                first_accrual_date=date(year=2028, month=6, day=21),
                full_name="3 Month ESTR Futures",
                last_accrual_date=date(year=2028, month=9, day=19),
                maturity="28.06",
                price=97.6875,
                short_name=StirFuturesNameChoices.ESTR3M,
                source=StirFuturesSourceChoices.PDF,
            ),
            StirFutures(
                central_bank=CentralBankChoices.ECB,
                comment="Prices extracted from PDF file.",
                date=date(year=2024, month=1, day=15),
                first_accrual_date=date(year=2028, month=9, day=20),
                full_name="3 Month ESTR Futures",
                last_accrual_date=date(year=2028, month=12, day=19),
                maturity="28.09",
                price=97.63,
                short_name=StirFuturesNameChoices.ESTR3M,
                source=StirFuturesSourceChoices.PDF,
            ),
        ]

    def test_extract_estr_prices_from_pdf_invalid_pdf(self) -> None:
        """
        GIVEN an invalid PDF file
        WHEN extracting ESTR prices from PDF
        THEN a ValueError is raised
        """
        invalid_pdf: bytes = b"Not a valid PDF"
        target_date: date = date(year=2024, month=1, day=15)

        with pytest.raises(ValueError, match="Failed to parse PDF"):
            extract_estr_prices_from_pdf(pdf_file=invalid_pdf, price_date=target_date)

    def test_extract_estr_prices_from_pdf_no_valid_rows(self) -> None:
        """
        GIVEN a PDF with no valid ESTR prices
        WHEN extracting ESTR prices from PDF
        THEN an empty list is returned
        """
        # Create a minimal PDF that will parse but has no ER3 data
        # Using a simple PDF structure that pdfplumber can parse
        # but won't contain ER3 prices
        pdf_content: bytes = (
            b"%PDF-1.4\n"
            b"1 0 obj\n<<\n/Type /Catalog\n/Pages 2 0 R\n>>\nendobj\n"
            b"2 0 obj\n<<\n/Type /Pages\n/Kids [3 0 R]\n/Count 1\n>>\nendobj\n"
            b"3 0 obj\n<<\n/Type /Page\n/Parent 2 0 R\n/MediaBox [0 0 612 792]\n"
            b"/Contents 4 0 R\n>>\nendobj\n"
            b"4 0 obj\n<<\n/Length 44\n>>\nstream\nBT /F1 12 Tf "
            b"100 700 Td (No ER3 data) Tj ET\nendstream\nendobj\n"
            b"xref\n0 5\n0000000000 65535 f \n0000000009 00000 n \n"
            b"0000000058 00000 n \n0000000115 00000 n \n0000000206 00000 n \n"
            b"trailer\n<<\n/Size 5\n/Root 1 0 R\n>>\nstartxref\n290\n%%EOF"
        )

        target_date: date = date(year=2024, month=1, day=15)
        result: list[StirFutures] = extract_estr_prices_from_pdf(
            pdf_file=pdf_content, price_date=target_date
        )

        assert result == []
