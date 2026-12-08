"""Tests for the economic-recap number check and writer."""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from django.test import TestCase

from llm_analysis.llm.schemas import (
    EconomicRecapClosingOutput,
    EconomicRecapOverviewOutput,
    EconomicRecapOverviewThemeOutput,
    EconomicRecapPillarOutput,
    EconomicRecapThemeOutput,
)
from llm_analysis.models import (
    EconomicRecapModel,
    EconomicRecapPillarChoices,
    EconomicRecapPillarModel,
)
from llm_analysis.services.economic_analysis.consistency_gate import (
    ProseNumberGap,
    list_unbacked_prose_gaps,
    list_unbacked_prose_numbers,
)
from llm_analysis.services.economic_analysis.context.economic_indicator.economic_recap_context import (
    EconomicRecapContext,
)
from llm_analysis.services.economic_analysis.context.previous_recap_context import (
    PreviousEconomicRecapContext,
)
from llm_analysis.services.economic_analysis.economic_recap import (
    EconomicRecapNumberError,
    EconomicRecapPillarReport,
    _get_closing_content_hash,
    _get_saved_closing,
    _get_saved_pillar_report,
    _get_step_content_hash,
    _join_closing_prose,
    _join_pillar_prose,
    _MainEconomicRecapPillars,
    delete_economic_recap_pillar_drafts_older_than,
)
from llm_analysis.services.economic_analysis.pipeline_orchestration import (
    generate_economic_recap,
)


@patch(
    target=(
        "llm_analysis.services.economic_analysis.economic_recap."
        "list_previous_economic_recap_context"
    )
)
def test_get_closing_content_hash_changes_when_pillar_reports_change(
    mock_list_previous_economic_recap_context: MagicMock,
) -> None:
    """
    GIVEN the same recap context and two pillar packs that differ only in macro
    WHEN _get_closing_content_hash runs for each pack
    THEN the hashes differ
    """
    mock_list_previous_economic_recap_context.return_value = []
    recap_context: EconomicRecapContext = EconomicRecapContext(
        location="US",
        horizon="quarterly",
        year=2025,
        quarter=3,
        cutoff="2025-09-30",
        vintage_note="Latest stored vintage.",
        series=[],
        cross_series=[],
        policy_rates=[],
        market_yields=[],
    )
    shared_pillar: EconomicRecapPillarReport = EconomicRecapPillarReport(
        subtitle="Steady.",
        summary="Steady.",
        themes=[],
    )
    first_pillars: _MainEconomicRecapPillars = _MainEconomicRecapPillars(
        macro=EconomicRecapPillarReport(
            subtitle="Macro soft.",
            summary="Macro soft.",
            themes=[],
        ),
        households=shared_pillar,
        businesses=shared_pillar,
        government=shared_pillar,
    )
    second_pillars: _MainEconomicRecapPillars = _MainEconomicRecapPillars(
        macro=EconomicRecapPillarReport(
            subtitle="Macro firm.",
            summary="Macro firm.",
            themes=[],
        ),
        households=shared_pillar,
        businesses=shared_pillar,
        government=shared_pillar,
    )
    assert _get_closing_content_hash(
        recap_context=recap_context,
        main_pillars=first_pillars,
    ) != _get_closing_content_hash(
        recap_context=recap_context,
        main_pillars=second_pillars,
    )


@patch(
    target=(
        "llm_analysis.services.economic_analysis.economic_recap."
        "list_previous_economic_recap_context"
    )
)
def test_get_step_content_hash_changes_when_prior_recaps_change(
    mock_list_previous_economic_recap_context: MagicMock,
) -> None:
    """
    GIVEN the same evidence pack and two different prior-recap continuity payloads
    WHEN _get_step_content_hash runs for each payload
    THEN the hashes differ
    """
    recap_context: EconomicRecapContext = EconomicRecapContext(
        location="US",
        horizon="quarterly",
        year=2025,
        quarter=3,
        cutoff="2025-09-30",
        vintage_note="Latest stored vintage.",
        series=[],
        cross_series=[],
        policy_rates=[],
        market_yields=[],
    )
    mock_list_previous_economic_recap_context.return_value = []
    empty_continuity_hash: str = _get_step_content_hash(
        pillar="macro",
        recap_context=recap_context,
    )
    mock_list_previous_economic_recap_context.return_value = [
        PreviousEconomicRecapContext(
            horizon="quarterly",
            year=2025,
            quarter=2,
            title="Prior quarter",
            overview="Demand held up.",
        )
    ]
    with_prior_recap_hash: str = _get_step_content_hash(
        pillar="macro",
        recap_context=recap_context,
    )
    assert empty_continuity_hash != with_prior_recap_hash


def test_join_pillar_prose_includes_theme_subtitles() -> None:
    """
    GIVEN a pillar output whose only unbacked figure sits in a theme subtitle
    WHEN the joined prose is checked against empty context
    THEN that figure is reported as unbacked
    """
    gaps: list[ProseNumberGap] = list_unbacked_prose_gaps(
        prose=_join_pillar_prose(
            output=EconomicRecapPillarOutput(
                subtitle="Activity held up.",
                summary="Activity held up without quoting a level.",
                themes=[
                    EconomicRecapThemeOutput(
                        subtitle="Growth near 99.9",
                        content="Activity held up without quoting a level.",
                    )
                ],
            )
        ),
        context_text="{}",
    )
    assert gaps == [
        ProseNumberGap(token="99.9", closest=None, difference=None),
    ]


def test_join_closing_prose_includes_theme_subtitles() -> None:
    """
    GIVEN a closing output whose only unbacked figure sits in an overview theme subtitle
    WHEN the joined prose is checked against empty context
    THEN that figure is reported as unbacked
    """
    gaps: list[ProseNumberGap] = list_unbacked_prose_gaps(
        prose=_join_closing_prose(
            output=EconomicRecapClosingOutput(
                title="Steady quarter",
                overview=EconomicRecapOverviewOutput(
                    subtitle="Expansion continued.",
                    summary="Demand held up while imbalances stayed contained.",
                    themes=[
                        EconomicRecapOverviewThemeOutput(
                            subtitle="Policy rate near 5.25",
                            content="Private demand carried the expansion.",
                        )
                    ],
                ),
                risks=EconomicRecapPillarOutput(
                    subtitle="Softening remains possible.",
                    summary="A softer path remains possible if demand cools.",
                    themes=[
                        EconomicRecapThemeOutput(
                            subtitle="Demand soft patch",
                            content="A softer path remains possible.",
                        )
                    ],
                ),
            )
        ),
        context_text="{}",
    )
    assert gaps == [
        ProseNumberGap(token="5.25", closest=None, difference=None),
    ]


def test_number_check_accepts_equivalent_rounding_and_survey_thresholds() -> None:
    """
    GIVEN context that contains 2.5 and prose that uses 2.50, 50, and 99
    WHEN the number check runs
    THEN 2.50 and the PMI threshold pass and 99 does not
    """
    unbacked: list[str] = list_unbacked_prose_numbers(
        prose="The index was 2.50, the PMI sat at 50, and a side figure was 99.",
        context_text='{"value": 2.5}',
    )
    assert unbacked == ["99"]


def test_number_check_accepts_context_rounded_to_quoted_places() -> None:
    """
    GIVEN context figures with extra precision
    WHEN prose quotes those figures rounded to fewer places
    THEN the rounded figures are treated as backed
    """
    unbacked: list[str] = list_unbacked_prose_numbers(
        prose="Core was 4.88, the ratio was 0.3588, and a side figure was 99.",
        context_text='{"core": 4.876, "ratio": 0.358812}',
    )
    assert unbacked == ["99"]


def test_number_gap_reports_closest_context_figure() -> None:
    """
    GIVEN prose that quotes 0.05 when the context has 0.07
    WHEN the gap check runs
    THEN the result names 0.07 and the difference
    """
    gaps: list[ProseNumberGap] = list_unbacked_prose_gaps(
        prose="The ratio was 0.05.",
        context_text='{"ratio": 0.07}',
    )
    assert gaps == [
        ProseNumberGap(token="0.05", closest="0.07", difference="-0.02"),
    ]


def test_number_check_joins_thousands_separators() -> None:
    """
    GIVEN prose that writes 284,130 and 1,820.747 with English grouping commas
    WHEN the number check runs
    THEN those figures match 284130 and 1820.747 in the context
    """
    unbacked: list[str] = list_unbacked_prose_numbers(
        prose="Debt rose 284,130 and corporate debt was 1,820.747.",
        context_text='{"debt_change": 284130.0, "corporate_debt": 1820.747}',
    )
    assert unbacked == []


def test_number_check_accepts_a_decline_written_as_a_magnitude() -> None:
    """
    GIVEN context whose year-earlier change is -4.88
    WHEN prose states that decline as 4.88
    THEN the magnitude is backed and an unrelated 9.5 is not
    """
    unbacked: list[str] = list_unbacked_prose_numbers(
        prose="Net exports fell 4.88 billion, and a side figure was 9.5.",
        context_text='{"net_exports_change": -4.88}',
    )
    assert unbacked == ["9.5"]


def test_number_check_accepts_near_context_figures() -> None:
    """
    GIVEN prose that paraphrases context within the nearness slack
    WHEN the number check runs
    THEN those figures pass and a far figure does not
    """
    unbacked: list[str] = list_unbacked_prose_numbers(
        prose="Ratios were 0.0667 and 0.4095; the level was 991; a side figure was 42.",
        context_text='{"a": 0.0669, "b": 0.4083, "c": 982.489}',
    )
    assert unbacked == ["42"]


def test_number_check_accepts_monetary_display_scales() -> None:
    """
    GIVEN amounts stored as 3414700 and 356600
    WHEN prose quotes 3414.7 and 356.6 after a thousands rescale
    THEN those figures are backed and an unrelated 99 is not
    """
    unbacked: list[str] = list_unbacked_prose_numbers(
        prose="Debt was 3414.7 billion after rising 356.6 billion; a side figure was 99.",
        context_text='{"level": 3414700.0, "change": 356600.0}',
    )
    assert unbacked == ["99"]


class EconomicRecapWriterTests(TestCase):
    """Tests that a failed number check does not save a recap."""

    def test_delete_economic_recap_pillar_drafts_older_than(self) -> None:
        """
        GIVEN one draft older than the cutoff and one newer
        WHEN delete_economic_recap_pillar_drafts_older_than runs
        THEN only the older draft is removed
        """
        old_draft: EconomicRecapPillarModel = EconomicRecapPillarModel.objects.create(
            location="US",
            horizon="quarterly",
            year=2024,
            quarter=1,
            pillar=EconomicRecapPillarChoices.MACRO,
            content_hash="old-hash",
            content={"subtitle": "Old.", "summary": "Old.", "themes": []},
        )
        EconomicRecapPillarModel.objects.filter(pk=old_draft.pk).update(
            date_added=datetime(
                year=2024, month=1, day=1, hour=12, minute=0, tzinfo=UTC
            )
        )
        keep_draft: EconomicRecapPillarModel = EconomicRecapPillarModel.objects.create(
            location="US",
            horizon="quarterly",
            year=2025,
            quarter=3,
            pillar=EconomicRecapPillarChoices.MACRO,
            content_hash="new-hash",
            content={"subtitle": "New.", "summary": "New.", "themes": []},
        )
        deleted_count: int = delete_economic_recap_pillar_drafts_older_than(
            cutoff=datetime(year=2025, month=1, day=1, hour=0, minute=0, tzinfo=UTC)
        )
        assert deleted_count == 1
        assert (
            EconomicRecapPillarModel.objects.filter(pk=old_draft.pk).exists() is False
        )
        assert (
            EconomicRecapPillarModel.objects.filter(pk=keep_draft.pk).exists() is True
        )

    def test_get_saved_pillar_report_discards_invalid_draft(self) -> None:
        """
        GIVEN a matching-hash draft whose content is not a pillar report
        WHEN _get_saved_pillar_report runs
        THEN None is returned so generation can rewrite the step
        """
        recap_context: EconomicRecapContext = EconomicRecapContext(
            location="US",
            horizon="quarterly",
            year=2025,
            quarter=3,
            cutoff="2025-09-30",
            vintage_note="Latest stored vintage.",
            series=[],
            cross_series=[],
            policy_rates=[],
            market_yields=[],
        )
        EconomicRecapPillarModel.objects.create(
            location="US",
            horizon="quarterly",
            year=2025,
            quarter=3,
            pillar=EconomicRecapPillarChoices.MACRO,
            content_hash="same-hash",
            content=[{"section_id": "I.1", "heading": "Old", "prose": "Old prose."}],
        )
        assert (
            _get_saved_pillar_report(
                pillar="macro",
                content_hash="same-hash",
                recap_context=recap_context,
            )
            is None
        )

    def test_get_saved_closing_discards_invalid_draft(self) -> None:
        """
        GIVEN a matching-hash closing draft without overview
        WHEN _get_saved_closing runs
        THEN None is returned so generation can rewrite the step
        """
        recap_context: EconomicRecapContext = EconomicRecapContext(
            location="US",
            horizon="quarterly",
            year=2025,
            quarter=3,
            cutoff="2025-09-30",
            vintage_note="Latest stored vintage.",
            series=[],
            cross_series=[],
            policy_rates=[],
            market_yields=[],
        )
        EconomicRecapPillarModel.objects.create(
            location="US",
            horizon="quarterly",
            year=2025,
            quarter=3,
            pillar=EconomicRecapPillarChoices.CLOSING,
            content_hash="same-hash",
            content={
                "title": "Old title",
                "opening": "Old opening.",
                "synthesis": [],
                "risks": [],
            },
        )
        assert (
            _get_saved_closing(content_hash="same-hash", recap_context=recap_context)
            is None
        )

    @patch(
        target="llm_analysis.services.economic_analysis.economic_recap._run_closing_agent"
    )
    @patch(
        target="llm_analysis.services.economic_analysis.economic_recap._run_pillar_agent"
    )
    @patch(
        target="llm_analysis.services.economic_analysis.pipeline_orchestration.build_economic_recap_context"
    )
    @patch(
        target="llm_analysis.services.economic_analysis.pipeline_orchestration.is_llm_configured"
    )
    def test_unbacked_prose_figure_is_not_saved(
        self,
        mock_is_llm_configured: MagicMock,
        mock_build_context: MagicMock,
        mock_run_pillar_agent: MagicMock,
        mock_run_closing_agent: MagicMock,
    ) -> None:
        """
        GIVEN a pillar answer that quotes 99.9 when the context does not
        WHEN generation runs and the retry still quotes 99.9
        THEN the error is raised and no recap is saved
        """
        mock_is_llm_configured.return_value = True
        mock_build_context.return_value = EconomicRecapContext(
            location="US",
            horizon="quarterly",
            year=2025,
            quarter=3,
            cutoff="2025-09-30",
            vintage_note="Latest stored vintage.",
            series=[],
            cross_series=[],
            policy_rates=[],
            market_yields=[],
        )
        mock_run_pillar_agent.return_value = EconomicRecapPillarOutput(
            subtitle="Activity overstated.",
            summary="Growth was 99.9 percent.",
            themes=[
                EconomicRecapThemeOutput(
                    subtitle="Activity",
                    content="Growth was 99.9 percent.",
                )
            ],
        )
        try:
            generate_economic_recap(
                location="US", horizon="quarterly", year=2025, quarter=3
            )
            raised: bool = False
        except EconomicRecapNumberError:
            raised = True
        assert raised is True
        assert EconomicRecapModel.objects.count() == 0
        assert EconomicRecapPillarModel.objects.count() == 0
        assert mock_run_pillar_agent.call_count == 2
        mock_run_closing_agent.assert_not_called()

    @patch(
        target="llm_analysis.services.economic_analysis.economic_recap._run_closing_agent"
    )
    @patch(
        target="llm_analysis.services.economic_analysis.economic_recap._run_pillar_agent"
    )
    @patch(
        target="llm_analysis.services.economic_analysis.pipeline_orchestration.build_economic_recap_context"
    )
    @patch(
        target="llm_analysis.services.economic_analysis.pipeline_orchestration.is_llm_configured"
    )
    def test_passed_draft_is_reused_until_inputs_change(
        self,
        mock_is_llm_configured: MagicMock,
        mock_build_context: MagicMock,
        mock_run_pillar_agent: MagicMock,
        mock_run_closing_agent: MagicMock,
    ) -> None:
        """
        GIVEN a recap whose five drafts already passed
        WHEN the same inputs run again, then changed evidence, then another year
        THEN unchanged inputs skip the model, new evidence and a new year each rewrite
        """
        evidence_cutoff: str = "2025-09-30"

        def build_context(
            *,
            location: str,
            year: int,
            quarter: int | None,
            horizon: str,
        ) -> EconomicRecapContext:
            """Return a context for the requested period and current evidence cutoff."""
            return EconomicRecapContext(
                location=location,
                horizon=horizon,
                year=year,
                quarter=quarter,
                cutoff=evidence_cutoff,
                vintage_note="Latest stored vintage.",
                series=[],
                cross_series=[],
                policy_rates=[],
                market_yields=[],
            )

        mock_is_llm_configured.return_value = True
        mock_build_context.side_effect = build_context
        mock_run_pillar_agent.return_value = EconomicRecapPillarOutput(
            subtitle="Activity held up.",
            summary="Activity held up.",
            themes=[
                EconomicRecapThemeOutput(
                    subtitle="Activity",
                    content="Activity held up.",
                )
            ],
        )
        mock_run_closing_agent.return_value = EconomicRecapClosingOutput(
            title="Steady quarter",
            overview=EconomicRecapOverviewOutput(
                subtitle="Expansion continued with contained imbalances.",
                summary="Demand held up while imbalances stayed contained.",
                themes=[
                    EconomicRecapOverviewThemeOutput(
                        subtitle="Transmission still private-led",
                        content="Household and business demand carried the expansion.",
                    )
                ],
            ),
            risks=EconomicRecapPillarOutput(
                subtitle="Softening remains possible.",
                summary="A softer path remains possible if demand cools.",
                themes=[
                    EconomicRecapThemeOutput(
                        subtitle="Demand soft patch",
                        content="A softer path remains possible.",
                    )
                ],
            ),
        )
        generate_economic_recap(
            location="US", horizon="quarterly", year=2025, quarter=3
        )
        assert mock_run_pillar_agent.call_count == 4
        assert mock_run_closing_agent.call_count == 1
        assert EconomicRecapPillarModel.objects.count() == 5
        mock_run_pillar_agent.reset_mock()
        mock_run_closing_agent.reset_mock()
        generate_economic_recap(
            location="US", horizon="quarterly", year=2025, quarter=3
        )
        assert mock_run_pillar_agent.call_count == 0
        assert mock_run_closing_agent.call_count == 0
        evidence_cutoff = "2025-10-15"
        generate_economic_recap(
            location="US", horizon="quarterly", year=2025, quarter=3
        )
        assert mock_run_pillar_agent.call_count == 4
        assert mock_run_closing_agent.call_count == 1
        assert EconomicRecapPillarModel.objects.count() == 5
        mock_run_pillar_agent.reset_mock()
        mock_run_closing_agent.reset_mock()
        generate_economic_recap(
            location="US", horizon="quarterly", year=2024, quarter=3
        )
        assert mock_run_pillar_agent.call_count == 4
        assert mock_run_closing_agent.call_count == 1
        assert EconomicRecapPillarModel.objects.count() == 10
