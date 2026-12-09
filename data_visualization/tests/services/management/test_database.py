"""Tests for database management console helpers."""

from unittest.mock import MagicMock, Mock, patch

from django.test import TestCase

from data_visualization.services.management.database import (
    DatabaseTableInfo,
    _format_model_name,
    _format_table_size,
    get_database_information,
)
from market_overview.models.market_prices import AssetModel, MarketPriceModel


class TestDatabaseManagementServices(TestCase):
    """Test cases for database management services functions."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.asset: AssetModel = AssetModel.objects.create(
            short_name="TEST",
            full_name="Test Asset",
            asset_id=1,
            asset_class="EQUITY_INDEX",
            asset_type="EQUITY_INDEX",
        )
        MarketPriceModel.objects.create(
            asset=self.asset,
            date="2024-01-15",
            price=100.0,
        )

    def test_format_simple_model_name(self) -> None:
        """
        GIVEN a simple model name with Model suffix
        WHEN _format_model_name is called
        THEN it should remove Model and format correctly
        """
        mock_model: Mock = Mock()
        mock_model.__name__ = "AssetModel"

        result: str = _format_model_name(model=mock_model)

        assert result == "Asset"

    def test_format_camelcase_model_name(self) -> None:
        """
        GIVEN a camelCase model name
        WHEN _format_model_name is called
        THEN it should split and capitalize correctly
        """
        mock_model: Mock = Mock()
        mock_model.__name__ = "CentralBankDataModel"

        result: str = _format_model_name(model=mock_model)

        assert result == "Central Bank Data"

    def test_format_complex_model_name(self) -> None:
        """
        GIVEN a complex camelCase model name
        WHEN _format_model_name is called
        THEN it should format correctly
        """
        mock_model: Mock = Mock()
        mock_model.__name__ = "EconomicIndicatorInformationModel"

        result: str = _format_model_name(model=mock_model)

        assert result == "Economic Indicator Information"

    def test_format_model_name_without_model_suffix(self) -> None:
        """
        GIVEN a model name without Model suffix
        WHEN _format_model_name is called
        THEN it should still format correctly
        """
        mock_model: Mock = Mock()
        mock_model.__name__ = "SomeClass"

        result: str = _format_model_name(model=mock_model)

        assert result == "Some Class"

    def test_format_single_word_model(self) -> None:
        """
        GIVEN a single word model name that is just "Model"
        WHEN _format_model_name is called
        THEN it should return empty string
        """
        mock_model: Mock = Mock()
        mock_model.__name__ = "Model"

        result: str = _format_model_name(model=mock_model)

        assert result == ""

    def test_format_model_name_with_acronyms(self) -> None:
        """
        GIVEN a model name with acronyms
        WHEN _format_model_name is called
        THEN it should split correctly
        """
        mock_model: Mock = Mock()
        mock_model.__name__ = "APIKeyModel"

        result: str = _format_model_name(model=mock_model)

        assert result == "A P I Key"

    def test_format_real_model_name(self) -> None:
        """
        GIVEN a real model class
        WHEN _format_model_name is called
        THEN it should format correctly
        """
        result: str = _format_model_name(model=AssetModel)

        assert result == "Asset"

    def test_format_market_price_model(self) -> None:
        """
        GIVEN MarketPriceModel class
        WHEN _format_model_name is called
        THEN it should format correctly
        """
        result: str = _format_model_name(model=MarketPriceModel)

        assert result == "Market Price"

    def test_format_size_bytes(self) -> None:
        """
        GIVEN size in bytes
        WHEN _format_table_size is called
        THEN it should return bytes size in the correct format
        """
        assert _format_table_size(size_bytes=0) == "0 bytes"
        assert _format_table_size(size_bytes=512) == "512 bytes"
        assert _format_table_size(size_bytes=1023) == "1023 bytes"
        assert _format_table_size(size_bytes=1024) == "1 kB"
        assert _format_table_size(size_bytes=512 * 1024) == "512 kB"
        assert _format_table_size(size_bytes=1024 * 1024 - 1) == "1024 kB"
        assert _format_table_size(size_bytes=1024 * 1024) == "1.00 MB"
        assert _format_table_size(size_bytes=512 * 1024 * 1024) == "512.00 MB"
        assert _format_table_size(size_bytes=1024 * 1024 * 1024) == "1.00 GB"
        assert _format_table_size(size_bytes=5 * 1024 * 1024 * 1024) == "5.00 GB"
        assert _format_table_size(size_bytes=1024 * 1024 * 1024 * 1024) == "1.00 TB"
        assert _format_table_size(size_bytes=2 * 1024 * 1024 * 1024 * 1024) == "2.00 TB"

    @patch(target="data_visualization.services.management.database.apps")
    @patch(target="data_visualization.services.management.database.connection")
    def test_get_database_information(
        self, mock_connection: MagicMock, mock_apps: MagicMock
    ) -> None:
        """
        GIVEN database tables
        WHEN get_database_information is called
        THEN it should return formatted table information
        """
        mock_asset_model: Mock = Mock()
        mock_asset_model._meta.db_table = "market_overview_assetmodel"
        mock_asset_model.__name__ = "AssetModel"
        mock_asset_model.objects.count.return_value = 5

        mock_price_model: Mock = Mock()
        mock_price_model._meta.db_table = "market_overview_marketpricemodel"
        mock_price_model.__name__ = "MarketPriceModel"
        mock_price_model.objects.count.return_value = 10

        mock_auth_user: Mock = Mock()
        mock_auth_user._meta.db_table = "auth_user"
        mock_auth_user.__name__ = "User"
        mock_auth_user.objects.count.return_value = 3

        mock_django_session: Mock = Mock()
        mock_django_session._meta.db_table = "django_session"
        mock_django_session.__name__ = "Session"
        mock_django_session.objects.count.return_value = 2

        mock_apps.get_models.return_value = [
            mock_asset_model,
            mock_price_model,
            mock_auth_user,
            mock_django_session,
        ]

        # Mock cursor (size lookup is stubbed via _get_table_size below).
        mock_cursor: MagicMock = MagicMock()
        mock_cursor.__enter__ = Mock()
        mock_cursor.__enter__.return_value = mock_cursor
        mock_cursor.__exit__ = Mock()
        mock_cursor.__exit__.return_value = None
        mock_connection.cursor.return_value = mock_cursor

        size_bytes_by_table: dict[str, int] = {
            "market_overview_assetmodel": 524288,
            "market_overview_marketpricemodel": 1048576,
            "auth_user": 262144,
            "django_session": 131072,
        }

        def get_table_size_side_effect(cursor: object, table_name: str) -> int:
            """Return fake table sizes keyed by relation name."""
            del cursor
            return size_bytes_by_table[table_name]

        with patch(
            target="data_visualization.services.management.database._get_table_size",
            side_effect=get_table_size_side_effect,
        ):
            result: list[DatabaseTableInfo] = get_database_information()

        assert result == [
            DatabaseTableInfo(
                name="market_overview_marketpricemodel",
                display_name="Market Price",
                count=10,
                size="1.00 MB",
                size_bytes=1048576,
            ),
            DatabaseTableInfo(
                name="market_overview_assetmodel",
                display_name="Asset",
                count=5,
                size="512 kB",
                size_bytes=524288,
            ),
            DatabaseTableInfo(
                name="admin",
                display_name="Admin",
                count=5,
                size="384 kB",
                size_bytes=393216,
            ),
        ]

    @patch(target="data_visualization.services.management.database.apps")
    @patch(target="data_visualization.services.management.database.connection")
    def test_get_database_information_handles_size_query_exception(
        self, mock_connection: MagicMock, mock_apps: MagicMock
    ) -> None:
        """
        GIVEN a table that raises an exception on size query
        WHEN get_database_information is called
        THEN it should handle gracefully with 0 size
        """
        mock_model: Mock = Mock()
        mock_model._meta.db_table = "test_table"
        mock_model.__name__ = "TestModel"
        mock_model.objects.count.return_value = 1

        mock_apps.get_models.return_value = [mock_model]

        mock_cursor: MagicMock = MagicMock()
        mock_cursor.__enter__ = Mock()
        mock_cursor.__enter__.return_value = mock_cursor
        mock_cursor.__exit__ = Mock()
        mock_cursor.__exit__.return_value = None
        mock_connection.cursor.return_value = mock_cursor

        # Simulate exception on size query
        mock_cursor.execute.side_effect = Exception("Database error")

        result: list[DatabaseTableInfo] = get_database_information()
        assert result == [
            DatabaseTableInfo(
                name="test_table",
                display_name="Test",
                count=1,
                size="0 bytes",
                size_bytes=0,
            )
        ]

    @patch(target="data_visualization.services.management.database.apps")
    @patch(target="data_visualization.services.management.database.connection")
    def test_get_database_information_empty_models(
        self, mock_connection: MagicMock, mock_apps: MagicMock
    ) -> None:
        """
        GIVEN no models
        WHEN get_database_information is called
        THEN empty list is returned
        """
        mock_apps.get_models.return_value = []

        mock_cursor: MagicMock = MagicMock()
        mock_cursor.__enter__ = Mock()
        mock_cursor.__enter__.return_value = mock_cursor
        mock_cursor.__exit__ = Mock()
        mock_cursor.__exit__.return_value = None
        mock_connection.cursor.return_value = mock_cursor

        result: list[DatabaseTableInfo] = get_database_information()

        assert result == []

    @patch(target="data_visualization.services.management.database.apps")
    @patch(target="data_visualization.services.management.database.connection")
    def test_get_database_information_null_fetchone_result(
        self, mock_connection: MagicMock, mock_apps: MagicMock
    ) -> None:
        """
        GIVEN a table where fetchone returns None for size
        WHEN get_database_information is called
        THEN it should handle gracefully with 0 size
        """
        mock_model: Mock = Mock()
        mock_model._meta.db_table = "test_table"
        mock_model.__name__ = "TestModel"
        mock_model.objects.count.return_value = 1

        mock_apps.get_models.return_value = [mock_model]

        mock_cursor: MagicMock = MagicMock()
        mock_cursor.__enter__ = Mock()
        mock_cursor.__enter__.return_value = mock_cursor
        mock_cursor.__exit__ = Mock()
        mock_cursor.__exit__.return_value = None
        mock_connection.cursor.return_value = mock_cursor

        fetchone_mock: Mock = Mock()
        fetchone_mock.return_value = (None, None)
        setattr(mock_cursor, "fetchone", fetchone_mock)

        result: list[DatabaseTableInfo] = get_database_information()
        assert result == [
            DatabaseTableInfo(
                name="test_table",
                display_name="Test",
                count=1,
                size="0 bytes",
                size_bytes=0,
            )
        ]
