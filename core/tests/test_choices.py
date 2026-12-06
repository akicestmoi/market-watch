"""Tests for shared TextChoices label helpers on core.models."""

from django.test import SimpleTestCase

from central_banks_overview.models import CentralBankChoices
from core.models import (
    LocationChoices,
    get_choice_from_label,
    get_choice_labels,
)
from economic_overview.models.economic_indicators import EconomicDataCategoryChoices
from market_overview.models.market_prices import AssetClassChoices


class TestChoiceLabelHelpers(SimpleTestCase):
    """Tests for get_choice_from_label / get_choice_labels and Choices wrappers."""

    def test_choice_from_label_resolves_members(self) -> None:
        """
        GIVEN display labels for several Choices enums
        WHEN get_choice_from_label (or Choices.from_label) is called
        THEN the matching members are returned
        """
        assert (
            get_choice_from_label(choices=LocationChoices, label="United States")
            == LocationChoices.US
        )
        assert LocationChoices.from_label(label="Japan") == LocationChoices.JP
        assert LocationChoices.from_label(label="Germany") == LocationChoices.DE
        assert LocationChoices.from_label(label="France") == LocationChoices.FR
        assert (
            AssetClassChoices.from_label(label="Equity Index")
            == AssetClassChoices.EQUITY_INDEX
        )
        assert (
            AssetClassChoices.from_label(label="Interest Rates")
            == AssetClassChoices.RATES
        )
        assert (
            EconomicDataCategoryChoices.from_label(label="Household")
            == EconomicDataCategoryChoices.HOUSEHOLD
        )
        assert (
            CentralBankChoices.from_label(label="Federal Reserve (FRB)")
            == CentralBankChoices.FRB
        )

    def test_choice_from_label_unknown_raises(self) -> None:
        """
        GIVEN a label that is not a choice display label
        WHEN get_choice_from_label is called
        THEN ValueError is raised
        """
        with self.assertRaises(ValueError):
            get_choice_from_label(choices=LocationChoices, label="Atlantis")

    def test_choice_labels_respects_ordered(self) -> None:
        """
        GIVEN Choices with an ordered() classmethod
        WHEN get_choice_labels / get_labels is called
        THEN labels follow that order
        """
        assert get_choice_labels(choices=LocationChoices) == [
            "United States",
            "Europe",
            "France",
            "Japan",
            "Germany",
            "Spain",
            "Italy",
        ]
        assert LocationChoices.get_main_coverage_values() == ["US", "FR", "JP"]
        assert [str(member.label) for member in LocationChoices.main_coverage()] == [
            "United States",
            "France",
            "Japan",
        ]
        assert LocationChoices.get_labels() == [
            "United States",
            "Europe",
            "France",
            "Japan",
            "Germany",
            "Spain",
            "Italy",
        ]
        assert CentralBankChoices.get_labels() == [
            "Federal Reserve (FRB)",
            "European Central Bank (ECB)",
            "Bank of Japan (BOJ)",
        ]
