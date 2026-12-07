"""Tests for shared daily/weekly recap audit helpers."""

from unittest.mock import MagicMock

from django.test import SimpleTestCase
from pydantic_ai import Agent

from llm_analysis.llm.schemas import DailyRecapOutput, WeeklyRecapOutput
from llm_analysis.services.market_analysis.recap_audit import (
    _MAX_RECAP_AUDIT_RERUNS,
    RecapFormatError,
    RecapType,
    _list_zone_fields_missing_required_format,
    run_recap_agent_with_audits,
)


class ListZoneFieldsMissingRequiredFormatTests(SimpleTestCase):
    """Unit tests for the missing-format audit check."""

    def test_list_zone_fields_missing_required_format(self) -> None:
        """
        GIVEN zone texts that are prose-only, bullets-only, or complete
        WHEN _list_zone_fields_missing_required_format runs
        THEN only incomplete zones are flagged
        """
        incomplete: DailyRecapOutput = DailyRecapOutput(
            title="4 December 2026: Test session",
            main_summary="Worldwide mainline stayed quiet.",
            us_summary="US equities fell on weak payrolls.",
            eur_summary="- Stocks: Euro Stoxx 50 was mixed.",
            jp_summary=(
                "Japanese equities fell on AI concerns.\n- Stocks: Nikkei fell (-1.2%)."
            ),
            additional_summary="",
        )
        assert _list_zone_fields_missing_required_format(
            output_to_audit=incomplete
        ) == [
            "us_summary",
            "eur_summary",
            "additional_summary",
        ]

        complete: WeeklyRecapOutput = WeeklyRecapOutput(
            title="01 Dec 2025 - 05 Dec 2025\nQuiet week across major zones",
            main_summary="Worldwide mainline stayed quiet.",
            us_summary=(
                "US markets were bearish on weak payrolls.\n"
                "- Stocks: S&P 500 fell (-1.4%)."
            ),
            eur_summary=(
                "Euro-area equities were mixed.\n- Stocks: Euro Stoxx 50 was mixed."
            ),
            jp_summary=(
                "Japanese equities fell on AI concerns.\n- Stocks: Nikkei fell (-1.2%)."
            ),
            additional_summary=(
                "Cross-asset moves were led by oil and crypto.\n"
                "- Commodities: Brent fell (-1.4%)."
            ),
        )
        assert _list_zone_fields_missing_required_format(output_to_audit=complete) == []


class RunRecapAgentWithAuditsTests(SimpleTestCase):
    """Unit tests for the audit mapper rerun loop."""

    def test_run_recap_agent_with_audits_returns_first_pass(self) -> None:
        """
        GIVEN a complete first-pass weekly output
        WHEN run_recap_agent_with_audits runs
        THEN the first output is returned without a rerun
        """
        complete: WeeklyRecapOutput = WeeklyRecapOutput(
            title="01 Dec 2025 - 05 Dec 2025\nQuiet week across major zones",
            main_summary="Worldwide mainline stayed quiet.",
            us_summary=(
                "US markets were bearish on weak payrolls.\n"
                "- Stocks: S&P 500 fell (-1.4%)."
            ),
            eur_summary=(
                "Euro-area equities were mixed.\n- Stocks: Euro Stoxx 50 was mixed."
            ),
            jp_summary=(
                "Japanese equities fell on AI concerns.\n- Stocks: Nikkei fell (-1.2%)."
            ),
            additional_summary=(
                "Cross-asset moves were led by oil and crypto.\n"
                "- Commodities: Brent fell (-1.4%)."
            ),
        )
        mock_result: MagicMock = MagicMock()
        mock_result.output = complete
        mock_agent: MagicMock = MagicMock(spec=Agent)
        mock_agent.run_sync.return_value = mock_result
        output: WeeklyRecapOutput = run_recap_agent_with_audits(
            base_prompt="base prompt",
            agent=mock_agent,
            recap_type=RecapType.WEEKLY,
        )
        assert output == complete
        mock_agent.run_sync.assert_called_once_with(user_prompt="base prompt")

    def test_run_recap_agent_with_audits_reruns_then_raises(self) -> None:
        """
        GIVEN incomplete output on every pass
        WHEN run_recap_agent_with_audits runs
        THEN RecapFormatError is raised after the max reruns
        """
        incomplete: DailyRecapOutput = DailyRecapOutput(
            title="4 December 2026: Test session",
            main_summary="Worldwide mainline stayed quiet.",
            us_summary="US equities fell on weak payrolls.",
            eur_summary="- Stocks: Euro Stoxx 50 was mixed.",
            jp_summary=(
                "Japanese equities fell on AI concerns.\n- Stocks: Nikkei fell (-1.2%)."
            ),
            additional_summary="",
        )
        mock_result: MagicMock = MagicMock()
        mock_result.output = incomplete
        mock_agent: MagicMock = MagicMock(spec=Agent)
        mock_agent.run_sync.return_value = mock_result
        with self.assertRaises(expected_exception=RecapFormatError) as raised:
            run_recap_agent_with_audits(
                base_prompt="base prompt",
                agent=mock_agent,
                recap_type=RecapType.DAILY,
            )
        assert "missing_format" in str(raised.exception)
        assert "us_summary" in str(raised.exception)
        assert mock_agent.run_sync.call_count == _MAX_RECAP_AUDIT_RERUNS + 1

    def test_run_recap_agent_with_audits_passes_after_one_rerun(self) -> None:
        """
        GIVEN incomplete first output then a complete rerun
        WHEN run_recap_agent_with_audits runs
        THEN the complete output is returned after one rerun
        """
        incomplete: DailyRecapOutput = DailyRecapOutput(
            title="4 December 2026: Test session",
            main_summary="Worldwide mainline stayed quiet.",
            us_summary="US equities fell on weak payrolls.",
            eur_summary="- Stocks: Euro Stoxx 50 was mixed.",
            jp_summary=(
                "Japanese equities fell on AI concerns.\n- Stocks: Nikkei fell (-1.2%)."
            ),
            additional_summary="",
        )
        complete: DailyRecapOutput = DailyRecapOutput(
            title="4 December 2026: Test session",
            main_summary="Worldwide mainline stayed quiet.",
            us_summary=(
                "US markets were bearish on weak payrolls.\n"
                "- Stocks: S&P 500 fell (-1.4%)."
            ),
            eur_summary=(
                "Euro-area equities were mixed.\n- Stocks: Euro Stoxx 50 was mixed."
            ),
            jp_summary=(
                "Japanese equities fell on AI concerns.\n- Stocks: Nikkei fell (-1.2%)."
            ),
            additional_summary=(
                "Cross-asset moves were led by oil and crypto.\n"
                "- Commodities: Brent fell (-1.4%)."
            ),
        )
        first_result: MagicMock = MagicMock()
        first_result.output = incomplete
        second_result: MagicMock = MagicMock()
        second_result.output = complete
        mock_agent: MagicMock = MagicMock(spec=Agent)
        mock_agent.run_sync.side_effect = [first_result, second_result]
        output: DailyRecapOutput = run_recap_agent_with_audits(
            base_prompt="base prompt",
            agent=mock_agent,
            recap_type=RecapType.DAILY,
        )
        assert output == complete
        assert mock_agent.run_sync.call_count == 2
        second_prompt: str = mock_agent.run_sync.call_args_list[1].kwargs["user_prompt"]
        assert second_prompt.startswith("base prompt\n\nFORMAT REJECTION\n")
        assert "us_summary" in second_prompt
