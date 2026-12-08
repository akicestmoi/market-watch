"""Earlier economic recaps injected as narrative memory, not as context figures."""

from typing import NamedTuple, NotRequired, TypedDict

from pydantic import TypeAdapter, ValidationError

from llm_analysis.models import EconomicRecapHorizonChoices, EconomicRecapModel


class PreviousEconomicRecapContext(TypedDict):
    """One earlier recap the writer may use for continuity, not for figures."""

    horizon: str
    year: int
    quarter: int | None
    title: str
    overview: str


class _StoredTheme(TypedDict):
    """One theme bullet inside a stored overview."""

    content: str


class _StoredOverview(TypedDict):
    """Overview one-liner, summary, and theme bullets."""

    summary: str
    themes: list[_StoredTheme]
    subtitle: NotRequired[str]


class _StoredReport(TypedDict, total=False):
    """The narrative fields read from a stored economic recap."""

    overview: _StoredOverview


_STORED_REPORT_ADAPTER: TypeAdapter[_StoredReport] = TypeAdapter[_StoredReport](
    type=_StoredReport
)


def _read_report(*, analysis: object) -> _StoredReport | None:
    """Return the narrative fields, or None when the stored JSON is not a report."""
    try:
        return _STORED_REPORT_ADAPTER.validate_python(analysis)
    except ValidationError:
        return None


def _get_overview(*, analysis: object) -> str:
    """Join the stored overview subtitle, summary, and theme prose."""
    report: _StoredReport | None = _read_report(analysis=analysis)
    if report is None or "overview" not in report:
        return ""
    overview: _StoredOverview = report["overview"]
    parts: list[str] = []
    subtitle: str | None = overview.get("subtitle")
    if subtitle:
        parts.append(subtitle)
    if overview["summary"]:
        parts.append(overview["summary"])
    parts.extend(theme["content"] for theme in overview["themes"] if theme["content"])
    return "\n".join(parts)


def _get_context(*, recap: EconomicRecapModel) -> PreviousEconomicRecapContext:
    """Copy the narrative fields from one stored recap."""
    return PreviousEconomicRecapContext(
        horizon=recap.horizon,
        year=recap.year,
        quarter=recap.quarter,
        title=recap.title,
        overview=_get_overview(analysis=recap.analysis),
    )


def _get_saved_recap(
    *, location: str, horizon: str, year: int, quarter: int | None
) -> EconomicRecapModel | None:
    """Return one stored recap for this country and period."""
    return EconomicRecapModel.objects.filter(
        location=location, horizon=horizon, year=year, quarter=quarter
    ).first()


class _CalendarQuarter(NamedTuple):
    """One calendar year and its quarter number."""

    year: int
    quarter: int


def _previous_quarter(*, year: int, quarter: int) -> _CalendarQuarter:
    """Return the calendar quarter before 'quarter' of 'year'."""
    if quarter == 1:
        return _CalendarQuarter(year=year - 1, quarter=4)
    return _CalendarQuarter(year=year, quarter=quarter - 1)


def list_previous_economic_recap_context(
    *, location: str, horizon: str, year: int, quarter: int | None
) -> list[PreviousEconomicRecapContext]:
    """Return earlier recaps for continuity. An annual recap also sees that year's quarters."""
    context: list[PreviousEconomicRecapContext] = []
    if horizon == EconomicRecapHorizonChoices.ANNUAL.value:
        previous_year: EconomicRecapModel | None = _get_saved_recap(
            location=location,
            horizon=horizon,
            year=year - 1,
            quarter=None,
        )
        if previous_year is not None:
            context.append(_get_context(recap=previous_year))
        for report_quarter in (1, 2, 3, 4):
            quarterly: EconomicRecapModel | None = _get_saved_recap(
                location=location,
                horizon=EconomicRecapHorizonChoices.QUARTERLY.value,
                year=year,
                quarter=report_quarter,
            )
            if quarterly is not None:
                context.append(_get_context(recap=quarterly))
        return context
    if quarter is None:
        return []
    previous_quarter: _CalendarQuarter = _previous_quarter(year=year, quarter=quarter)
    previous: EconomicRecapModel | None = _get_saved_recap(
        location=location,
        horizon=horizon,
        year=previous_quarter.year,
        quarter=previous_quarter.quarter,
    )
    if previous is not None:
        context.append(_get_context(recap=previous))
    return context
