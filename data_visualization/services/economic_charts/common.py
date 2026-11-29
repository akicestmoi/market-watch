"""Shared types and catalog rules used across economic_charts modules."""

from typing import NamedTuple

from data_visualization.services.config import (
    BUDGET_COMPOSITION_PARENT_SERIES_LABEL,
    ECONOMIC_SUBCATEGORIES_BY_CATEGORY,
    GDP_COMPOSITION_PARENT_SERIES_LABEL,
    GDP_TREND_ONLY_SERIES_LABELS,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataSubcategoryChoices,
    EconomicIndicatorInformationModel,
    IndicatorExpansionRelationChoices,
)


class CategorySubcategoryPair(NamedTuple):
    """One charts pair: a category and the subcategory under it."""

    category: EconomicDataCategoryChoices
    subcategory: EconomicDataSubcategoryChoices


def list_category_subcategory_pairs() -> list[CategorySubcategoryPair]:
    """Return every configured category and subcategory chart slot, in display order."""
    category_subcategory_pairs: list[CategorySubcategoryPair] = []
    for category in EconomicDataCategoryChoices.ordered():
        for subcategory in ECONOMIC_SUBCATEGORIES_BY_CATEGORY[category]:
            category_subcategory_pairs.append(
                CategorySubcategoryPair(category=category, subcategory=subcategory)
            )
    return category_subcategory_pairs


def is_composition_owned_series(
    indicator: EconomicIndicatorInformationModel,
) -> bool:
    """Return whether this series belongs on a composition card, not slot charts."""
    if (
        indicator.expansion_relation
        == IndicatorExpansionRelationChoices.COMPONENT.value
        and indicator.parent_series_label == BUDGET_COMPOSITION_PARENT_SERIES_LABEL
    ):
        return True
    if indicator.category != EconomicDataCategoryChoices.MACROECONOMICS.value:
        return False
    if indicator.subcategory != EconomicDataSubcategoryChoices.GROWTH.value:
        return False
    if (
        indicator.expansion_relation
        == IndicatorExpansionRelationChoices.COMPONENT.value
        and indicator.parent_series_label == GDP_COMPOSITION_PARENT_SERIES_LABEL
    ):
        return True
    return indicator.series_label in GDP_TREND_ONLY_SERIES_LABELS
