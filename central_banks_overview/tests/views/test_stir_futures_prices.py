"""Tests for STIR futures prices API views."""

import csv
from datetime import date
from io import StringIO
from typing import TypedDict
from unittest.mock import MagicMock, patch

from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from central_banks_overview.models import (
    CentralBankChoices,
    StirFuturesModel,
    StirFuturesNameChoices,
    StirFuturesSourceChoices,
)
from central_banks_overview.services.scrapers.common import StirFutures
from core.views import (
    _ErrorResponseBody,
    _ErrorResponseDetail,
)


class _StirFuturesCsvRecord(TypedDict):
    """One CSV row used by bulk-update-from-CSV view tests."""

    date: str
    short_name: str
    maturity: str
    price: str
    logs: str


class TestStirFuturesViews(APITestCase):
    """Test cases for STIR Futures API Views."""

    INGEST_URL: str = "/ingest"
    INGEST_ESTR_PDF_URL: str = "/ingest-estr-pdf"

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/central-banks/stir-futures"
        self.test_date: date = date(year=2024, month=1, day=15)
        self.test_date_2: date = date(year=2024, month=2, day=15)

        # Create FRB futures prices
        self.frb_future_1: StirFuturesModel = StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="24.01",
            first_accrual_date=date(year=2024, month=1, day=1),
            last_accrual_date=date(year=2024, month=1, day=31),
            date=self.test_date,
            price=95.25,
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )

        # Create ECB futures prices
        self.ecb_future_1: StirFuturesModel = StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.ECB,
            short_name=StirFuturesNameChoices.ESTR3M,
            full_name="3 Month ESTR Futures",
            maturity="24.03",
            first_accrual_date=date(year=2024, month=3, day=1),
            last_accrual_date=date(year=2024, month=3, day=31),
            date=self.test_date,
            price=96.50,
            source=StirFuturesSourceChoices.TFX,
            comment="",
        )

    @patch(
        "central_banks_overview.views.stir_futures_prices.extract_all_stir_futures_prices"
    )
    @patch(
        "central_banks_overview.views.stir_futures_prices.ingest_stir_futures_prices"
    )
    def test_ingest_stir_futures_prices_success(
        self, mock_ingest: MagicMock, mock_extract: MagicMock
    ) -> None:
        """
        GIVEN valid date for STIR futures ingestion
        WHEN ingesting STIR futures prices
        THEN the prices are successfully ingested
        """
        mock_extract.return_value = [
            {
                "central_bank": CentralBankChoices.FRB,
                "short_name": StirFuturesNameChoices.FF1M,
                "full_name": "1 Month Fed Funds STIR Futures",
                "maturity": "24.01",
                "first_accrual_date": date(year=2024, month=1, day=1),
                "last_accrual_date": date(year=2024, month=1, day=31),
                "date": self.test_date,
                "price": 95.25,
                "source": StirFuturesSourceChoices.YAHOO,
                "comment": "",
            }
        ]
        mock_ingest.return_value = [
            {
                "short_name": StirFuturesNameChoices.FF1M,
                "maturity": "24.01",
            }
        ]

        payload: dict[str, str] = {
            "date": self.test_date.isoformat(),
        }
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_URL}",
            data=payload,
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "STIR Futures prices successfully ingested",
            "status": "success",
            "date": self.test_date.isoformat(),
            "stir_futures_updated": [
                f"{StirFuturesNameChoices.FF1M.value}.24.01",
            ],
            "scraped_count": 1,
            "ingested_count": 1,
        }
        mock_extract.assert_called_once_with(price_date=self.test_date)
        mock_ingest.assert_called_once()

    @patch(
        "central_banks_overview.views.stir_futures_prices.extract_all_stir_futures_prices"
    )
    @patch(
        "central_banks_overview.views.stir_futures_prices.ingest_stir_futures_prices"
    )
    def test_ingest_stir_futures_prices_empty_result(
        self, mock_ingest: MagicMock, mock_extract: MagicMock
    ) -> None:
        """
        GIVEN date with no STIR futures prices available
        WHEN ingesting STIR futures prices
        THEN an empty list is returned
        """
        mock_extract.return_value = []
        mock_ingest.return_value = []

        payload: dict[str, str] = {
            "date": self.test_date.isoformat(),
        }
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_URL}",
            data=payload,
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "STIR Futures prices successfully ingested",
            "status": "success",
            "date": self.test_date.isoformat(),
            "stir_futures_updated": [],
            "scraped_count": 0,
            "ingested_count": 0,
        }

    def test_ingest_stir_futures_prices_missing_date(self) -> None:
        """
        GIVEN request without date
        WHEN ingesting STIR futures prices
        THEN a validation error is returned
        """
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_URL}", data={}
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {"date": ["This field is required."]},
        }

    @patch(
        "central_banks_overview.views.stir_futures_prices.extract_estr_prices_from_pdf"
    )
    @patch(
        "central_banks_overview.views.stir_futures_prices.ingest_stir_futures_prices"
    )
    def test_ingest_estr_prices_via_pdf_success(
        self, mock_ingest: MagicMock, mock_extract: MagicMock
    ) -> None:
        """
        GIVEN valid PDF file and date
        WHEN ingesting ESTR prices via PDF
        THEN the prices are successfully ingested
        """
        mock_extract.return_value = [
            {
                "central_bank": CentralBankChoices.ECB,
                "short_name": StirFuturesNameChoices.ESTR3M,
                "full_name": "3 Month ESTR Futures",
                "maturity": "24.03",
                "first_accrual_date": date(year=2024, month=3, day=1),
                "last_accrual_date": date(year=2024, month=3, day=31),
                "date": self.test_date,
                "price": 96.50,
                "source": StirFuturesSourceChoices.PDF,
                "comment": "",
            }
        ]
        mock_ingest.return_value = [
            {
                "short_name": StirFuturesNameChoices.ESTR3M,
                "maturity": "24.03",
            }
        ]

        pdf_file: SimpleUploadedFile = SimpleUploadedFile(
            name="test.pdf",
            content=b"fake pdf content",
            content_type="application/pdf",
        )
        payload: dict[str, str | SimpleUploadedFile] = {
            "pdf_file": pdf_file,
            "date": self.test_date.isoformat(),
        }
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_ESTR_PDF_URL}",
            data=payload,
            format="multipart",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.json() == {
            "message": "STIR Futures prices successfully ingested",
            "status": "success",
            "date": self.test_date.isoformat(),
            "stir_futures_updated": [
                f"{StirFuturesNameChoices.ESTR3M.value}.24.03",
            ],
            "scraped_count": 1,
            "ingested_count": 1,
        }
        mock_extract.assert_called_once()
        mock_ingest.assert_called_once()

    def test_ingest_estr_prices_via_pdf_missing_file(self) -> None:
        """
        GIVEN request without PDF file
        WHEN ingesting ESTR prices via PDF
        THEN a validation error is returned
        """
        payload: dict[str, str] = {
            "date": self.test_date.isoformat(),
        }
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_ESTR_PDF_URL}",
            data=payload,
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {"pdf_file": ["No file was submitted."]},
        }

    def test_ingest_estr_prices_via_pdf_missing_date(self) -> None:
        """
        GIVEN request without date
        WHEN ingesting ESTR prices via PDF
        THEN a validation error is returned
        """
        pdf_file: SimpleUploadedFile = SimpleUploadedFile(
            name="test.pdf",
            content=b"fake pdf content",
            content_type="application/pdf",
        )
        payload: dict[str, SimpleUploadedFile] = {
            "pdf_file": pdf_file,
        }
        response: Response = self.client.post(
            path=f"{self.base_url}{self.INGEST_ESTR_PDF_URL}",
            data=payload,
            format="multipart",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {"date": ["This field is required."]},
        }

    def test_list_stir_futures_prices_with_date(self) -> None:
        """
        GIVEN futures prices for a specific date
        WHEN listing STIR futures prices with date parameter
        THEN the correct futures prices for that date are returned
        """
        params: dict[str, str] = {
            "date": self.test_date.isoformat(),
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "id": self.ecb_future_1.pk,
                "central_bank": CentralBankChoices.ECB.value,
                "full_name": "3 Month ESTR Futures",
                "maturity": "24.03",
                "first_accrual_date": date(year=2024, month=3, day=1).isoformat(),
                "last_accrual_date": date(year=2024, month=3, day=31).isoformat(),
                "date": self.test_date.isoformat(),
                "price": 96.50,
                "source": StirFuturesSourceChoices.TFX.value,
                "comment": "",
            },
            {
                "id": self.frb_future_1.pk,
                "central_bank": CentralBankChoices.FRB.value,
                "full_name": "1 Month Fed Funds STIR Futures",
                "maturity": "24.01",
                "first_accrual_date": date(year=2024, month=1, day=1).isoformat(),
                "last_accrual_date": date(year=2024, month=1, day=31).isoformat(),
                "date": self.test_date.isoformat(),
                "price": 95.25,
                "source": StirFuturesSourceChoices.YAHOO.value,
                "comment": "",
            },
        ]

    def test_list_stir_futures_prices_with_central_banks_filter(self) -> None:
        """
        GIVEN futures prices for multiple central banks
        WHEN listing STIR futures prices with central_banks filter
        THEN only futures prices for specified central banks are returned
        """
        params: dict[str, str] = {
            "date": self.test_date.isoformat(),
            "central_banks": CentralBankChoices.FRB.value,
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "id": self.frb_future_1.pk,
                "central_bank": CentralBankChoices.FRB.value,
                "full_name": "1 Month Fed Funds STIR Futures",
                "maturity": "24.01",
                "first_accrual_date": date(year=2024, month=1, day=1).isoformat(),
                "last_accrual_date": date(year=2024, month=1, day=31).isoformat(),
                "date": self.test_date.isoformat(),
                "price": 95.25,
                "source": StirFuturesSourceChoices.YAHOO.value,
                "comment": "",
            },
        ]

    def test_list_stir_futures_prices_empty(self) -> None:
        """
        GIVEN no futures prices for a date
        WHEN listing STIR futures prices for that date
        THEN an empty list is returned
        """
        params: dict[str, str] = {
            "date": date(year=2025, month=1, day=1).isoformat(),
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == []

    def test_list_stir_futures_prices_with_none_price(self) -> None:
        """
        GIVEN futures price with None value
        WHEN listing STIR futures prices
        THEN the futures with None price is still returned
        """
        boj_future: StirFuturesModel = StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.BOJ,
            short_name=StirFuturesNameChoices.MUTAN3M,
            full_name="3 Month Mutan STIR Futures",
            maturity="24.04",
            first_accrual_date=date(year=2024, month=4, day=1),
            last_accrual_date=date(year=2024, month=4, day=30),
            date=self.test_date,
            price=None,
            source=StirFuturesSourceChoices.TFX,
            comment="No price available",
        )

        params: dict[str, str] = {
            "date": self.test_date.isoformat(),
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "id": boj_future.pk,
                "central_bank": CentralBankChoices.BOJ.value,
                "full_name": "3 Month Mutan STIR Futures",
                "maturity": "24.04",
                "first_accrual_date": date(year=2024, month=4, day=1).isoformat(),
                "last_accrual_date": date(year=2024, month=4, day=30).isoformat(),
                "date": self.test_date.isoformat(),
                "price": None,
                "source": StirFuturesSourceChoices.TFX.value,
                "comment": "No price available",
            },
            {
                "id": self.ecb_future_1.pk,
                "central_bank": CentralBankChoices.ECB.value,
                "full_name": "3 Month ESTR Futures",
                "maturity": "24.03",
                "first_accrual_date": date(year=2024, month=3, day=1).isoformat(),
                "last_accrual_date": date(year=2024, month=3, day=31).isoformat(),
                "date": self.test_date.isoformat(),
                "price": 96.50,
                "source": StirFuturesSourceChoices.TFX.value,
                "comment": "",
            },
            {
                "id": self.frb_future_1.pk,
                "central_bank": CentralBankChoices.FRB.value,
                "full_name": "1 Month Fed Funds STIR Futures",
                "maturity": "24.01",
                "first_accrual_date": date(year=2024, month=1, day=1).isoformat(),
                "last_accrual_date": date(year=2024, month=1, day=31).isoformat(),
                "date": self.test_date.isoformat(),
                "price": 95.25,
                "source": StirFuturesSourceChoices.YAHOO.value,
                "comment": "",
            },
        ]


class TestBulkUpdateStirFuturesViews(APITestCase):
    """Test cases for Bulk Update STIR Futures API Views."""

    BULK_UPDATE_URL: str = "/bulk-update"
    CSV_BULK_UPDATE_URL: str = "/bulk-update-from-csv"

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/central-banks/stir-futures"
        self.test_date: date = date(year=2024, month=1, day=15)

        # Create futures to update
        self.frb_future: StirFuturesModel = StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="24.01",
            first_accrual_date=date(year=2024, month=1, day=1),
            last_accrual_date=date(year=2024, month=1, day=31),
            date=self.test_date,
            price=95.0,
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )

    def _create_csv_file(
        self, records: list[_StirFuturesCsvRecord]
    ) -> SimpleUploadedFile:
        """Helper to create a CSV file from price records."""
        output: StringIO = StringIO()
        writer: csv.DictWriter[str] = csv.DictWriter(
            f=output,
            fieldnames=["date", "short_name", "maturity", "price", "logs"],
        )
        writer.writeheader()
        writer.writerows(rowdicts=records)
        output.seek(0)
        csv_content: str = output.getvalue()
        return SimpleUploadedFile(
            name="test.csv",
            content=csv_content.encode(encoding="utf-8"),
            content_type="text/csv",
        )

    def test_bulk_update_stir_futures_prices_success(self) -> None:
        """
        GIVEN valid bulk update request
        WHEN bulk updating STIR futures prices
        THEN the prices are successfully updated
        """
        payload: list[dict[str, str | float]] = [
            {
                "date": self.test_date.isoformat(),
                "short_name": StirFuturesNameChoices.FF1M.value,
                "maturity": "24.01",
                "price": 95.50,
                "logs": "Test update",
            },
        ]
        response: Response = self.client.patch(
            path=f"{self.base_url}{self.BULK_UPDATE_URL}",
            data=payload,
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "id": self.frb_future.pk,
                "central_bank": CentralBankChoices.FRB.value,
                "full_name": "1 Month Fed Funds STIR Futures",
                "maturity": "24.01",
                "first_accrual_date": date(year=2024, month=1, day=1).isoformat(),
                "last_accrual_date": date(year=2024, month=1, day=31).isoformat(),
                "date": self.test_date.isoformat(),
                "price": 95.50,
                "source": StirFuturesSourceChoices.YAHOO.value,
                "comment": "Test update",
            },
        ]
        self.frb_future.refresh_from_db()
        assert self.frb_future.convert_to_dict() == StirFutures(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="24.01",
            first_accrual_date=date(year=2024, month=1, day=1),
            last_accrual_date=date(year=2024, month=1, day=31),
            date=self.test_date,
            price=95.50,
            source=StirFuturesSourceChoices.YAHOO,
            comment="Test update",
        )

    def test_bulk_update_stir_futures_prices_empty_list(self) -> None:
        """
        GIVEN empty list of updates
        WHEN bulk updating STIR futures prices
        THEN an empty list is returned
        """
        response: Response = self.client.patch(
            path=f"{self.base_url}{self.BULK_UPDATE_URL}",
            data=[],
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == []

    def test_bulk_update_stir_futures_prices_multiple_updates(self) -> None:
        """
        GIVEN multiple updates
        WHEN bulk updating STIR futures prices
        THEN all prices are updated
        """
        # Create another future
        ecb_future: StirFuturesModel = StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.ECB,
            short_name=StirFuturesNameChoices.ESTR3M,
            full_name="3 Month ESTR Futures",
            maturity="24.03",
            first_accrual_date=date(year=2024, month=3, day=1),
            last_accrual_date=date(year=2024, month=3, day=31),
            date=self.test_date,
            price=96.0,
            source=StirFuturesSourceChoices.TFX,
            comment="",
        )

        payload: list[dict[str, str | float]] = [
            {
                "date": self.test_date.isoformat(),
                "short_name": StirFuturesNameChoices.FF1M.value,
                "maturity": "24.01",
                "price": 95.75,
                "logs": "Update 1",
            },
            {
                "date": self.test_date.isoformat(),
                "short_name": StirFuturesNameChoices.ESTR3M.value,
                "maturity": "24.03",
                "price": 96.25,
                "logs": "Update 2",
            },
        ]
        response: Response = self.client.patch(
            path=f"{self.base_url}{self.BULK_UPDATE_URL}",
            data=payload,
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "id": self.frb_future.pk,
                "central_bank": CentralBankChoices.FRB.value,
                "full_name": "1 Month Fed Funds STIR Futures",
                "maturity": "24.01",
                "first_accrual_date": date(year=2024, month=1, day=1).isoformat(),
                "last_accrual_date": date(year=2024, month=1, day=31).isoformat(),
                "date": self.test_date.isoformat(),
                "price": 95.75,
                "source": StirFuturesSourceChoices.YAHOO.value,
                "comment": "Update 1",
            },
            {
                "id": ecb_future.pk,
                "central_bank": CentralBankChoices.ECB.value,
                "full_name": "3 Month ESTR Futures",
                "maturity": "24.03",
                "first_accrual_date": date(year=2024, month=3, day=1).isoformat(),
                "last_accrual_date": date(year=2024, month=3, day=31).isoformat(),
                "date": self.test_date.isoformat(),
                "price": 96.25,
                "source": StirFuturesSourceChoices.TFX.value,
                "comment": "Update 2",
            },
        ]
        self.frb_future.refresh_from_db()
        ecb_future.refresh_from_db()
        assert self.frb_future.convert_to_dict() == StirFutures(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="24.01",
            first_accrual_date=date(year=2024, month=1, day=1),
            last_accrual_date=date(year=2024, month=1, day=31),
            date=self.test_date,
            price=95.75,
            source=StirFuturesSourceChoices.YAHOO,
            comment="Update 1",
        )
        assert ecb_future.convert_to_dict() == StirFutures(
            central_bank=CentralBankChoices.ECB,
            short_name=StirFuturesNameChoices.ESTR3M,
            full_name="3 Month ESTR Futures",
            maturity="24.03",
            first_accrual_date=date(year=2024, month=3, day=1),
            last_accrual_date=date(year=2024, month=3, day=31),
            date=self.test_date,
            price=96.25,
            source=StirFuturesSourceChoices.TFX,
            comment="Update 2",
        )

    def test_bulk_update_from_csv_success(self) -> None:
        """
        GIVEN valid CSV file with updates
        WHEN bulk updating STIR futures prices from CSV
        THEN the prices are successfully updated
        """
        csv_file: SimpleUploadedFile = self._create_csv_file(
            records=[
                {
                    "date": self.test_date.isoformat(),
                    "short_name": StirFuturesNameChoices.FF1M.value,
                    "maturity": "24.01",
                    "price": "95.50",
                    "logs": "CSV update",
                }
            ]
        )
        response: Response = self.client.post(
            path=f"{self.base_url}{self.CSV_BULK_UPDATE_URL}",
            data={"csv_file": csv_file},
            format="multipart",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "id": self.frb_future.pk,
                "central_bank": CentralBankChoices.FRB.value,
                "full_name": "1 Month Fed Funds STIR Futures",
                "maturity": "24.01",
                "first_accrual_date": date(year=2024, month=1, day=1).isoformat(),
                "last_accrual_date": date(year=2024, month=1, day=31).isoformat(),
                "date": self.test_date.isoformat(),
                "price": 95.50,
                "source": StirFuturesSourceChoices.YAHOO.value,
                "comment": "CSV update",
            },
        ]
        self.frb_future.refresh_from_db()
        assert self.frb_future.convert_to_dict() == StirFutures(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="24.01",
            first_accrual_date=date(year=2024, month=1, day=1),
            last_accrual_date=date(year=2024, month=1, day=31),
            date=self.test_date,
            price=95.50,
            source=StirFuturesSourceChoices.YAHOO,
            comment="CSV update",
        )

    def test_bulk_update_from_csv_multiple_rows(self) -> None:
        """
        GIVEN a CSV file with multiple price records
        WHEN bulk updating STIR futures prices from CSV
        THEN all prices are updated
        """
        # Create another future
        ecb_future: StirFuturesModel = StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.ECB,
            short_name=StirFuturesNameChoices.ESTR3M,
            full_name="3 Month ESTR Futures",
            maturity="24.03",
            first_accrual_date=date(year=2024, month=3, day=1),
            last_accrual_date=date(year=2024, month=3, day=31),
            date=self.test_date,
            price=96.0,
            source=StirFuturesSourceChoices.TFX,
            comment="",
        )

        csv_file: SimpleUploadedFile = self._create_csv_file(
            records=[
                {
                    "date": self.test_date.isoformat(),
                    "short_name": StirFuturesNameChoices.FF1M.value,
                    "maturity": "24.01",
                    "price": "95.75",
                    "logs": "Update 1",
                },
                {
                    "date": self.test_date.isoformat(),
                    "short_name": StirFuturesNameChoices.ESTR3M.value,
                    "maturity": "24.03",
                    "price": "96.25",
                    "logs": "Update 2",
                },
            ]
        )

        response: Response = self.client.post(
            path=f"{self.base_url}{self.CSV_BULK_UPDATE_URL}",
            data={"csv_file": csv_file},
            format="multipart",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "id": self.frb_future.pk,
                "central_bank": CentralBankChoices.FRB.value,
                "full_name": "1 Month Fed Funds STIR Futures",
                "maturity": "24.01",
                "first_accrual_date": date(year=2024, month=1, day=1).isoformat(),
                "last_accrual_date": date(year=2024, month=1, day=31).isoformat(),
                "date": self.test_date.isoformat(),
                "price": 95.75,
                "source": StirFuturesSourceChoices.YAHOO.value,
                "comment": "Update 1",
            },
            {
                "id": ecb_future.pk,
                "central_bank": CentralBankChoices.ECB.value,
                "full_name": "3 Month ESTR Futures",
                "maturity": "24.03",
                "first_accrual_date": date(year=2024, month=3, day=1).isoformat(),
                "last_accrual_date": date(year=2024, month=3, day=31).isoformat(),
                "date": self.test_date.isoformat(),
                "price": 96.25,
                "source": StirFuturesSourceChoices.TFX.value,
                "comment": "Update 2",
            },
        ]
        self.frb_future.refresh_from_db()
        ecb_future.refresh_from_db()
        assert self.frb_future.convert_to_dict() == StirFutures(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="24.01",
            first_accrual_date=date(year=2024, month=1, day=1),
            last_accrual_date=date(year=2024, month=1, day=31),
            date=self.test_date,
            price=95.75,
            source=StirFuturesSourceChoices.YAHOO,
            comment="Update 1",
        )
        assert ecb_future.convert_to_dict() == StirFutures(
            central_bank=CentralBankChoices.ECB,
            short_name=StirFuturesNameChoices.ESTR3M,
            full_name="3 Month ESTR Futures",
            maturity="24.03",
            first_accrual_date=date(year=2024, month=3, day=1),
            last_accrual_date=date(year=2024, month=3, day=31),
            date=self.test_date,
            price=96.25,
            source=StirFuturesSourceChoices.TFX,
            comment="Update 2",
        )

    def test_bulk_update_from_csv_missing_columns(self) -> None:
        """
        GIVEN CSV file with missing required columns
        WHEN bulk updating STIR futures prices from CSV
        THEN an error is returned
        """
        # Create CSV with missing columns
        output: StringIO = StringIO()
        writer: csv.DictWriter[str] = csv.DictWriter(
            f=output, fieldnames=["date", "short_name"]
        )
        writer.writeheader()
        writer.writerow(
            rowdict={
                "date": self.test_date.isoformat(),
                "short_name": StirFuturesNameChoices.FF1M,
            }
        )
        output.seek(0)
        csv_content: str = output.getvalue()
        csv_file: SimpleUploadedFile = SimpleUploadedFile(
            name="test.csv",
            content=csv_content.encode(encoding="utf-8"),
            content_type="text/csv",
        )

        response: Response = self.client.post(
            path=f"{self.base_url}{self.CSV_BULK_UPDATE_URL}",
            data={"csv_file": csv_file},
            format="multipart",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == _ErrorResponseBody(
            error="Value",
            message="Invalid request data. Please check your input.",
            status_code=400,
            detail=_ErrorResponseDetail(
                exception=(
                    "CSV file must have the following columns: logs, maturity, price."
                ),
            ),
        )

    def test_bulk_update_from_csv_missing_file(self) -> None:
        """
        GIVEN request without CSV file
        WHEN bulk updating STIR futures prices from CSV
        THEN a validation error is returned
        """
        response: Response = self.client.post(
            path=f"{self.base_url}{self.CSV_BULK_UPDATE_URL}",
            data={},
            format="multipart",
        )
        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {"csv_file": ["No file was submitted."]},
        }


class TestDeleteStirFuturesPricesView(APITestCase):
    """Test cases for Delete STIR Futures Prices View."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/central-banks/stir-futures"
        self.date1: date = date(year=2025, month=1, day=15)
        self.date2: date = date(year=2025, month=2, day=15)
        self.date3: date = date(year=2025, month=3, day=15)

        # Create STIR futures prices
        self.future1: StirFuturesModel = StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="25.01",
            first_accrual_date=date(year=2025, month=1, day=1),
            last_accrual_date=date(year=2025, month=1, day=31),
            date=self.date1,
            price=95.25,
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )
        self.future2: StirFuturesModel = StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="25.02",
            first_accrual_date=date(year=2025, month=2, day=1),
            last_accrual_date=date(year=2025, month=2, day=28),
            date=self.date2,
            price=95.50,
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )
        self.future3: StirFuturesModel = StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.FRB,
            short_name=StirFuturesNameChoices.FF1M,
            full_name="1 Month Fed Funds STIR Futures",
            maturity="25.03",
            first_accrual_date=date(year=2025, month=3, day=1),
            last_accrual_date=date(year=2025, month=3, day=31),
            date=self.date3,
            price=95.75,
            source=StirFuturesSourceChoices.YAHOO,
            comment="",
        )
        self.future4: StirFuturesModel = StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.ECB,
            short_name=StirFuturesNameChoices.ESTR3M,
            full_name="3 Month ESTR Futures",
            maturity="25.01",
            first_accrual_date=date(year=2025, month=1, day=1),
            last_accrual_date=date(year=2025, month=3, day=31),
            date=self.date1,
            price=96.50,
            source=StirFuturesSourceChoices.TFX,
            comment="",
        )
        self.future5: StirFuturesModel = StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.ECB,
            short_name=StirFuturesNameChoices.ESTR3M,
            full_name="3 Month ESTR Futures",
            maturity="25.02",
            first_accrual_date=date(year=2025, month=2, day=1),
            last_accrual_date=date(year=2025, month=4, day=30),
            date=self.date2,
            price=96.75,
            source=StirFuturesSourceChoices.TFX,
            comment="",
        )

    def test_delete_stir_futures_prices_no_ids(self) -> None:
        """
        GIVEN no ids provided
        WHEN deleting STIR futures prices
        THEN no prices are deleted and deleted_count is 0
        """
        response: Response = self.client.delete(path=f"{self.base_url}")

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "STIR futures prices successfully deleted.",
            "deleted_count": 0,
        }
        assert StirFuturesModel.objects.count() == 5

    def test_delete_stir_futures_prices_no_matching_ids(self) -> None:
        """
        GIVEN a delete request with non-existent IDs
        WHEN deleting STIR futures prices
        THEN 0 records are deleted and success response is returned
        """
        response: Response = self.client.delete(
            path=f"{self.base_url}?ids=999999,999998"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "STIR futures prices successfully deleted.",
            "deleted_count": 0,
        }
        assert StirFuturesModel.objects.count() == 5

    def test_delete_stir_futures_prices_by_ids(self) -> None:
        """
        GIVEN existing STIR futures prices
        WHEN deleting by IDs
        THEN the specified prices are deleted
        """
        response: Response = self.client.delete(
            path=f"{self.base_url}?ids={self.future1.pk},{self.future2.pk}",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "STIR futures prices successfully deleted.",
            "deleted_count": 2,
        }
        assert not StirFuturesModel.objects.filter(pk=self.future1.pk).exists()
        assert not StirFuturesModel.objects.filter(pk=self.future2.pk).exists()

    def test_delete_stir_futures_prices_ids_with_other_parameters(self) -> None:
        """
        GIVEN IDs and other parameters
        WHEN deleting STIR futures prices
        THEN data matching ids is deleted (other params ignored)
        """
        response: Response = self.client.delete(
            path=f"{self.base_url}?ids={self.future1.pk},{self.future2.pk}&start_date=2024-01-01",
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == {
            "message": "STIR futures prices successfully deleted.",
            "deleted_count": 2,
        }
        assert not StirFuturesModel.objects.filter(pk=self.future1.pk).exists()
        assert not StirFuturesModel.objects.filter(pk=self.future2.pk).exists()
