"""Tests for shared ORM helpers in 'core.services.orm'."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

import pytest
from django.db import IntegrityError
from django.db.models import QuerySet
from django.test import TestCase
from freezegun import freeze_time
from rest_framework.exceptions import NotFound

from core.services.orm import (
    convert_query_to_dictionary_list,
    update_with_logs,
    upsert_with_logs,
)
from core.testing import parse_query_for_testing
from market_overview.models.market_prices import (
    AssetClassChoices,
    AssetModel,
    AssetTypeChoices,
    MarketPriceModel,
    PriceUpdateLogModel,
)

FREEZE_TIME: datetime = datetime(
    year=2025, month=12, day=15, hour=0, minute=0, second=0, tzinfo=UTC
)


class TestUpdateWithLogs(TestCase):
    """Test cases for update_with_logs function."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.asset: AssetModel = AssetModel.objects.create(
            short_name="TEST",
            full_name="Test Asset",
            asset_id=1,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        self.market_price: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset,
            date="2025-12-15",
            price=100.0,
        )

    def test_update_with_logs_success_with_changes(self) -> None:
        """
        GIVEN a model instance with updates
        WHEN update_with_logs is called with logging_on_fields
        THEN the model should be updated and a log entry should be created
        """
        PriceUpdateLogModel.fk_name = "market_price"
        updates: dict[str, object] = {"price": 150.0, "logs": "Initial log."}
        logging_on_fields: list[str] = ["price"]

        result: MarketPriceModel = update_with_logs(
            model_to_update=self.market_price,
            log_model=PriceUpdateLogModel,
            updates=updates,
            logging_on_fields=logging_on_fields,
            none_skip_fields=[],
            enable_none_updates=True,
        )

        assert result.price == 150.0
        price_update_logs: QuerySet[PriceUpdateLogModel] = (
            PriceUpdateLogModel.objects.all()
        )
        assert parse_query_for_testing(queryset=price_update_logs) == [
            {
                "market_price_id": self.market_price.pk,
                "logs": "Initial log. Updated price from 100.0 to 150.0.",
            }
        ]

    def test_update_with_logs_no_changes(self) -> None:
        """
        GIVEN a model instance with no actual changes
        WHEN update_with_logs is called
        THEN the model should not be updated and no log should be created
        """
        PriceUpdateLogModel.fk_name = "market_price"
        updates: dict[str, object] = {"price": 100.0, "logs": "No change log"}
        logging_on_fields: list[str] = ["price"]

        result: MarketPriceModel = update_with_logs(
            model_to_update=self.market_price,
            log_model=PriceUpdateLogModel,
            updates=updates,
            logging_on_fields=logging_on_fields,
            none_skip_fields=[],
            enable_none_updates=True,
        )

        assert result.price == 100.0
        assert PriceUpdateLogModel.objects.count() == 0

    def test_update_with_logs_none_skip_fields(self) -> None:
        """
        GIVEN a model instance with none_skip_fields
        WHEN update_with_logs is called with None value for a skip field
        THEN the update should be skipped if existing value is not None
        """
        PriceUpdateLogModel.fk_name = "market_price"
        self.market_price.price = 100.0
        self.market_price.save()
        updates: dict[str, object] = {"price": None, "logs": "Skip log"}
        none_skip_fields: list[str] = ["price"]

        result: MarketPriceModel = update_with_logs(
            model_to_update=self.market_price,
            log_model=PriceUpdateLogModel,
            updates=updates,
            logging_on_fields=[],
            none_skip_fields=none_skip_fields,
            enable_none_updates=False,
        )

        assert result.price == 100.0  # Should remain unchanged
        assert PriceUpdateLogModel.objects.count() == 0

    def test_update_with_logs_enable_none_updates(self) -> None:
        """
        GIVEN a model instance with enable_none_updates=True
        WHEN update_with_logs is called with None value
        THEN the update should be applied
        """
        PriceUpdateLogModel.fk_name = "market_price"
        updates: dict[str, object] = {"price": None, "logs": "None update log."}
        logging_on_fields: list[str] = ["price"]

        result: MarketPriceModel = update_with_logs(
            model_to_update=self.market_price,
            log_model=PriceUpdateLogModel,
            updates=updates,
            logging_on_fields=logging_on_fields,
            none_skip_fields=[],
            enable_none_updates=True,
        )

        assert result.price is None
        price_update_logs: QuerySet[PriceUpdateLogModel] = (
            PriceUpdateLogModel.objects.all()
        )
        assert parse_query_for_testing(queryset=price_update_logs) == [
            {
                "market_price_id": self.market_price.pk,
                "logs": "None update log. Updated price from 100.0 to None.",
            }
        ]

    def test_update_with_logs_missing_required_parameters(self) -> None:
        """
        GIVEN update_with_logs is called without required parameters
        WHEN neither none_skip_fields nor enable_none_updates is provided
        THEN a ValueError should be raised
        """
        updates: dict[str, object] = {"price": 150.0}

        with pytest.raises(ValueError) as exc_info:
            update_with_logs(
                model_to_update=self.market_price,
                log_model=PriceUpdateLogModel,
                updates=updates,
                logging_on_fields=[],
                none_skip_fields=[],
                enable_none_updates=False,
            )

        assert "Need to specify fields to skip or enable none updates" in str(
            exc_info.value
        )

    def test_update_with_logs_invalid_skip_fields(self) -> None:
        """
        GIVEN update_with_logs is called with invalid skip fields
        WHEN none_skip_fields contains fields not in the model
        THEN a ValueError should be raised
        """
        updates: dict[str, object] = {"price": 150.0}
        none_skip_fields: list[str] = ["invalid_field"]

        with pytest.raises(ValueError) as exc_info:
            update_with_logs(
                model_to_update=self.market_price,
                log_model=PriceUpdateLogModel,
                updates=updates,
                logging_on_fields=[],
                none_skip_fields=none_skip_fields,
                enable_none_updates=False,
            )

        assert "Fields to skip must be in model" in str(exc_info.value)


class TestUpsertWithLogs(TestCase):
    """Test cases for upsert_with_logs function."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.asset: AssetModel = AssetModel.objects.create(
            short_name="TEST",
            full_name="Test Asset",
            asset_id=1,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        self.market_price: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset,
            date="2025-12-15",
            price=100.0,
        )

    def test_upsert_with_logs_update_existing(self) -> None:
        """
        GIVEN an existing model instance
        WHEN upsert_with_logs is called with matching lookup_kwargs
        THEN the instance should be updated with logs
        """
        PriceUpdateLogModel.fk_name = "market_price"
        lookup_kwargs: dict[str, object] = {
            "asset": self.asset,
            "date": date(year=2025, month=12, day=15),
        }
        updates: dict[str, object] = {"price": 150.0, "logs": "Update log."}
        logging_on_fields: list[str] = ["price"]

        result: MarketPriceModel = upsert_with_logs(
            model=MarketPriceModel,
            log_model=PriceUpdateLogModel,
            lookup_kwargs=lookup_kwargs,
            updates=updates,
            logging_on_fields=logging_on_fields,
            none_skip_fields=[],
            enable_none_updates=True,
        )

        assert result.price == 150.0
        price_update_logs: QuerySet[PriceUpdateLogModel] = (
            PriceUpdateLogModel.objects.all()
        )
        assert parse_query_for_testing(queryset=price_update_logs) == [
            {
                "market_price_id": self.market_price.pk,
                "logs": "Update log. Updated price from 100.0 to 150.0.",
            }
        ]

    def test_upsert_with_logs_create_new(self) -> None:
        """
        GIVEN a non-existent model instance
        WHEN upsert_with_logs is called with non-matching lookup_kwargs
        THEN a new instance should be created
        """
        lookup_kwargs: dict[str, object] = {
            "asset": self.asset,
            "date": date(year=2025, month=12, day=16),
        }
        updates: dict[str, object] = {"price": 200.0, "logs": "Create log."}

        previous_price_in_db: dict[str, object] = {
            "asset_id": 1,
            "asset_short_name": "TEST",
            "comment": "",
            "date": date(year=2025, month=12, day=15),
            "price": 100.0,
        }
        market_prices: QuerySet[MarketPriceModel] = MarketPriceModel.objects.all()
        assert parse_query_for_testing(queryset=market_prices) == [previous_price_in_db]

        created_price: MarketPriceModel = upsert_with_logs(
            model=MarketPriceModel,
            log_model=PriceUpdateLogModel,
            lookup_kwargs=lookup_kwargs,
            updates=updates,
            logging_on_fields=[],
            none_skip_fields=[],
            enable_none_updates=True,
        )
        assert created_price.price == 200.0
        new_price_in_db: dict[str, object] = {
            "asset_id": 1,
            "asset_short_name": "TEST",
            "comment": "",
            "date": date(year=2025, month=12, day=16),
            "price": 200.0,
        }
        market_prices = MarketPriceModel.objects.all()
        assert parse_query_for_testing(queryset=market_prices) == [
            previous_price_in_db,
            new_price_in_db,
        ]
        # No log should be created for new instances
        assert PriceUpdateLogModel.objects.count() == 0

    @patch.object(MarketPriceModel.objects, "create")
    @patch.object(MarketPriceModel.objects, "get")
    def test_upsert_with_logs_cancels_after_integrity_error(
        self, mock_get: MagicMock, mock_create: MagicMock
    ) -> None:
        """
        GIVEN a concurrent create already inserted the market price
        WHEN upsert_with_logs hits IntegrityError on create
        THEN it should return the existing market price without updating it
        """
        lookup_kwargs: dict[str, object] = {
            "asset": self.asset,
            "date": date(year=2025, month=12, day=16),
        }
        updates: dict[str, object] = {"price": 200.0, "logs": "Raced create."}
        # Avoid MarketPriceModel.objects.create — it is patched on this test.
        raced: MarketPriceModel = MarketPriceModel(
            asset=self.asset,
            date=date(year=2025, month=12, day=16),
            price=150.0,
        )
        raced.save()
        mock_get.side_effect = [
            NotFound(detail="No MarketPriceModel found matching lookup"),
            raced,
        ]
        mock_create.side_effect = IntegrityError("unique_market_price_per_asset_date")

        result: MarketPriceModel = upsert_with_logs(
            model=MarketPriceModel,
            log_model=PriceUpdateLogModel,
            lookup_kwargs=lookup_kwargs,
            updates=updates,
            logging_on_fields=["price"],
            none_skip_fields=[],
            enable_none_updates=True,
        )

        assert result.pk == raced.pk
        raced.refresh_from_db()
        assert raced.price == 150.0
        assert PriceUpdateLogModel.objects.count() == 0


@freeze_time(time_to_freeze=FREEZE_TIME)
class TestConvertQueryToDictionaryList(TestCase):
    """Test cases for convert_query_to_dictionary_list function."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.asset: AssetModel = AssetModel.objects.create(
            short_name="TEST",
            full_name="Test Asset",
            asset_id=1,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )
        self.asset2: AssetModel = AssetModel.objects.create(
            short_name="TEST2",
            full_name="Test Asset 2",
            asset_id=2,
            asset_class=AssetClassChoices.EQUITY_INDEX,
            asset_type=AssetTypeChoices.EQUITY_INDEX,
        )

    def test_convert_query_to_dictionary_list_default(self) -> None:
        """
        GIVEN a QuerySet
        WHEN convert_query_to_dictionary_list is called with default parameters
        THEN a list of dictionaries should be returned with auto fields removed
        """
        queryset: QuerySet[AssetModel] = AssetModel.objects.all()
        result: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=queryset
        )
        assert result == [
            {
                "asset_class": "EQUITY_INDEX",
                "asset_id": 1,
                "asset_type": "EQUITY_INDEX",
                "full_name": "Test Asset",
                "location": None,
                "maturity": None,
                "short_name": "TEST",
                "source": "",
                "ticker": "",
            },
            {
                "asset_class": "EQUITY_INDEX",
                "asset_id": 2,
                "asset_type": "EQUITY_INDEX",
                "full_name": "Test Asset 2",
                "location": None,
                "maturity": None,
                "short_name": "TEST2",
                "source": "",
                "ticker": "",
            },
        ]

    def test_convert_query_to_dictionary_list_keep_auto_fields(self) -> None:
        """
        GIVEN a QuerySet
        WHEN convert_query_to_dictionary_list is called with remove_auto_fields=False
        THEN auto fields should be included in the result
        """
        queryset: QuerySet[AssetModel] = AssetModel.objects.all()
        result: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=queryset,
            remove_auto_fields=False,
        )

        assert result == [
            {
                "asset_class": "EQUITY_INDEX",
                "asset_id": 1,
                "asset_type": "EQUITY_INDEX",
                "full_name": "Test Asset",
                "location": None,
                "maturity": None,
                "short_name": "TEST",
                "source": "",
                "ticker": "",
                "date_added": FREEZE_TIME,
                "last_modified": FREEZE_TIME,
            },
            {
                "asset_class": "EQUITY_INDEX",
                "asset_id": 2,
                "asset_type": "EQUITY_INDEX",
                "full_name": "Test Asset 2",
                "location": None,
                "maturity": None,
                "short_name": "TEST2",
                "source": "",
                "ticker": "",
                "date_added": FREEZE_TIME,
                "last_modified": FREEZE_TIME,
            },
        ]

    def test_convert_query_to_dictionary_list_remove_foreign_key(self) -> None:
        """
        GIVEN a QuerySet with foreign key relationships
        WHEN convert_query_to_dictionary_list is called with remove_foreign_key=True
        THEN foreign key ID fields should be removed
        """
        market_price: MarketPriceModel = MarketPriceModel.objects.create(
            asset=self.asset,
            date="2025-12-15",
            price=100.0,
        )
        queryset: QuerySet[MarketPriceModel] = MarketPriceModel.objects.filter(
            pk=market_price.pk
        )
        result_without_removal: list[dict[str, object]] = (
            convert_query_to_dictionary_list(
                queryset=queryset,
                remove_foreign_key=False,
            )
        )
        assert result_without_removal == [
            {
                "asset_id": 1,
                "asset_short_name": "TEST",
                "comment": "",
                "date": date(year=2025, month=12, day=15),
                "price": 100.0,
            }
        ]

        result_with_removal: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=queryset,
            remove_foreign_key=True,
        )
        assert result_with_removal == [
            {
                "comment": "",
                "date": date(year=2025, month=12, day=15),
                "price": 100.0,
            }
        ]

    def test_convert_query_to_dictionary_list_remove_specific_fields(self) -> None:
        """
        GIVEN a QuerySet
        WHEN convert_query_to_dictionary_list is called with remove_specific_fields
        THEN specified fields should be removed
        """
        queryset: QuerySet[AssetModel] = AssetModel.objects.order_by("asset_id")
        result: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=queryset,
            remove_specific_fields=["short_name", "full_name"],
        )
        assert result == [
            {
                "asset_class": "EQUITY_INDEX",
                "asset_id": 1,
                "asset_type": "EQUITY_INDEX",
                "location": None,
                "maturity": None,
                "source": "",
                "ticker": "",
            },
            {
                "asset_class": "EQUITY_INDEX",
                "asset_id": 2,
                "asset_type": "EQUITY_INDEX",
                "location": None,
                "maturity": None,
                "source": "",
                "ticker": "",
            },
        ]

    def test_convert_query_to_dictionary_list_empty_queryset(self) -> None:
        """
        GIVEN an empty QuerySet
        WHEN convert_query_to_dictionary_list is called
        THEN an empty list should be returned
        """
        queryset: QuerySet[AssetModel] = AssetModel.objects.filter(
            short_name="NONEXISTENT"
        )
        result: list[dict[str, object]] = convert_query_to_dictionary_list(
            queryset=queryset
        )

        assert result == []
