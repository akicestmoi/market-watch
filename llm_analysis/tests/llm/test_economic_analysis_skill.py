"""Tests that the economic-analysis skill lists questions in report order."""

from pathlib import Path


def test_economic_analysis_skill_lists_questions_in_report_order() -> None:
    """
    GIVEN the economic-analysis skill
    WHEN its headings are read in file order
    THEN I.1 through I.9, II.1 through II.11, III.1 through III.10,
    IV.1 through IV.9, and D.1 through D.9 appear in that order
    """
    skill_text: str = Path("llm_analysis/llm/skills/economic-analysis.md").read_text(
        encoding="utf-8"
    )
    headings: list[str] = []
    headings.extend(f"### I.{index}" for index in range(1, 10))
    headings.extend(f"### II.{index}" for index in range(1, 12))
    headings.extend(f"### III.{index}" for index in range(1, 11))
    headings.extend(f"### IV.{index}" for index in range(1, 10))
    headings.extend(f"### D.{index}" for index in range(1, 10))
    positions: list[int] = [skill_text.index(heading) for heading in headings]
    assert positions == sorted(positions)
