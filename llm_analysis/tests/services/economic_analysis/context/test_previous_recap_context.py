"""Tests for economic-recap narrative continuity."""

from django.test import TestCase

from core.models import LocationChoices
from llm_analysis.models import EconomicRecapHorizonChoices, EconomicRecapModel
from llm_analysis.services.economic_analysis.context.previous_recap_context import (
    PreviousEconomicRecapContext,
    list_previous_economic_recap_context,
)


def _save_recap(
    *,
    horizon: str,
    year: int,
    quarter: int | None,
    title: str,
    overview: str,
) -> None:
    """Store one recap whose overview is the narrative the next run should see."""
    EconomicRecapModel.objects.create(
        location=LocationChoices.US,
        horizon=horizon,
        year=year,
        quarter=quarter,
        title=title,
        analysis={
            "overview": {"subtitle": "", "summary": overview, "themes": []},
            "risks": {"subtitle": "", "summary": "", "themes": []},
        },
        model_name="test",
        prompt_version="test",
    )


class EconomicRecapContinuityTests(TestCase):
    """Prior recaps are narrative memory for the next period."""

    def test_quarterly_recap_reads_the_previous_quarter(self) -> None:
        """
        GIVEN a saved 2025 Q2 recap and a saved 2025 Q3 recap
        WHEN continuity is loaded for 2025 Q3
        THEN only the Q2 narrative is returned
        """
        _save_recap(
            horizon=EconomicRecapHorizonChoices.QUARTERLY,
            year=2025,
            quarter=2,
            title="Second quarter",
            overview="Demand was firm.",
        )
        _save_recap(
            horizon=EconomicRecapHorizonChoices.QUARTERLY,
            year=2025,
            quarter=3,
            title="Third quarter",
            overview="This quarter is not prior context.",
        )
        context: list[PreviousEconomicRecapContext] = (
            list_previous_economic_recap_context(
                location=LocationChoices.US,
                horizon=EconomicRecapHorizonChoices.QUARTERLY,
                year=2025,
                quarter=3,
            )
        )
        assert context == [
            PreviousEconomicRecapContext(
                horizon=EconomicRecapHorizonChoices.QUARTERLY,
                year=2025,
                quarter=2,
                title="Second quarter",
                overview="Demand was firm.",
            )
        ]

    def test_annual_recap_reads_last_year_and_this_years_quarters(self) -> None:
        """
        GIVEN last year's recap and this year's second quarter
        WHEN continuity is loaded for this year
        THEN both narratives are returned and this year's own annual recap is not
        """
        _save_recap(
            horizon=EconomicRecapHorizonChoices.ANNUAL,
            year=2024,
            quarter=None,
            title="2024",
            overview="Last year expanded.",
        )
        _save_recap(
            horizon=EconomicRecapHorizonChoices.QUARTERLY,
            year=2025,
            quarter=2,
            title="2025 Q2",
            overview="The second quarter slowed.",
        )
        _save_recap(
            horizon=EconomicRecapHorizonChoices.ANNUAL,
            year=2025,
            quarter=None,
            title="2025",
            overview="This year is the report being written.",
        )
        context: list[PreviousEconomicRecapContext] = (
            list_previous_economic_recap_context(
                location=LocationChoices.US,
                horizon=EconomicRecapHorizonChoices.ANNUAL,
                year=2025,
                quarter=None,
            )
        )
        assert context == [
            PreviousEconomicRecapContext(
                horizon=EconomicRecapHorizonChoices.ANNUAL,
                year=2024,
                quarter=None,
                title="2024",
                overview="Last year expanded.",
            ),
            PreviousEconomicRecapContext(
                horizon=EconomicRecapHorizonChoices.QUARTERLY,
                year=2025,
                quarter=2,
                title="2025 Q2",
                overview="The second quarter slowed.",
            ),
        ]

    def test_list_previous_economic_recap_context_reads_overview_without_subtitle(
        self,
    ) -> None:
        """
        GIVEN a saved quarterly recap whose overview JSON has no subtitle
        WHEN continuity is loaded for the next quarter
        THEN summary and theme prose are still returned
        """
        EconomicRecapModel.objects.create(
            location=LocationChoices.US,
            horizon=EconomicRecapHorizonChoices.QUARTERLY,
            year=2025,
            quarter=1,
            title="First quarter",
            analysis={
                "overview": {
                    "summary": "Demand was firm.",
                    "themes": [{"content": "Jobs held up."}],
                },
                "risks": {"summary": "", "themes": []},
            },
            model_name="test",
            prompt_version="test",
        )
        context: list[PreviousEconomicRecapContext] = (
            list_previous_economic_recap_context(
                location=LocationChoices.US,
                horizon=EconomicRecapHorizonChoices.QUARTERLY,
                year=2025,
                quarter=2,
            )
        )
        assert context == [
            PreviousEconomicRecapContext(
                horizon=EconomicRecapHorizonChoices.QUARTERLY,
                year=2025,
                quarter=1,
                title="First quarter",
                overview="Demand was firm.\nJobs held up.",
            )
        ]
