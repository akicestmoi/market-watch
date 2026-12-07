"""Shared audit checks and fix-prompt reruns for daily and weekly market recaps."""

import re
from enum import StrEnum
from typing import NamedTuple, Protocol, TypeVar

from pydantic_ai import Agent

_MAX_RECAP_AUDIT_RERUNS: int = 2
_MARKDOWN_BULLET_LINE_PATTERN: re.Pattern[str] = re.compile(pattern=r"(?m)^[-*]\s+\S")


class RecapFormatError(Exception):
    """One or more recap audits still failed after the allowed reruns."""


class RecapType(StrEnum):
    """Closed set of market recaps that share these audits."""

    DAILY = "Daily recap"
    WEEKLY = "Weekly recap"


class _HasZoneSummaries(Protocol):
    """Structured daily or weekly recap output with the four zone detail fields."""

    us_summary: str
    eur_summary: str
    jp_summary: str
    additional_summary: str


_TZoneRecap = TypeVar(name="_TZoneRecap", bound=_HasZoneSummaries)


class _RecapAuditName(StrEnum):
    """Closed set of recap audits run after each generation."""

    MISSING_FORMAT = "missing_format"


class _ListRecapAuditFailures(Protocol):
    """Return failure details for one audit, or an empty list when it passes."""

    def __call__(self, *, output_to_audit: _HasZoneSummaries) -> list[str]: ...


class _BuildRecapAuditFixPrompt(Protocol):
    """Build the fix-prompt section for one failed audit."""

    def __call__(self, *, failure_details: list[str]) -> str: ...


class _RecapAudit(NamedTuple):
    """One audit: the check function and the fix prompt used when it fails."""

    list_failures: _ListRecapAuditFailures
    build_fix_prompt: _BuildRecapAuditFixPrompt


def _does_zone_summary_have_required_format(*, zone_text: str) -> bool:
    """Return True when the zone has a non-bullet opener plus at least one bullet."""
    non_empty_lines: list[str] = [
        line.strip() for line in zone_text.splitlines() if line.strip()
    ]
    if len(non_empty_lines) < 2:
        return False
    # The first non-empty line is the mandatory one-sentence opener.
    opener_line: str = non_empty_lines[0]
    if _MARKDOWN_BULLET_LINE_PATTERN.match(string=opener_line) is not None:
        return False
    # Remaining lines are the thematic body; at least one must be a markdown bullet.
    return any(
        _MARKDOWN_BULLET_LINE_PATTERN.match(string=line) is not None
        for line in non_empty_lines[1:]
    )


class _ZoneSummaryField(NamedTuple):
    """One zone detail field name paired with its text for format checks."""

    field_name: str
    zone_text: str


def _list_zone_fields_missing_required_format(
    *, output_to_audit: _HasZoneSummaries
) -> list[str]:
    """Return zone field names missing the mandatory opener and/or bullets."""
    zone_fields: list[_ZoneSummaryField] = [
        _ZoneSummaryField(
            field_name="us_summary", zone_text=output_to_audit.us_summary
        ),
        _ZoneSummaryField(
            field_name="eur_summary", zone_text=output_to_audit.eur_summary
        ),
        _ZoneSummaryField(
            field_name="jp_summary", zone_text=output_to_audit.jp_summary
        ),
        _ZoneSummaryField(
            field_name="additional_summary",
            zone_text=output_to_audit.additional_summary,
        ),
    ]
    missing_fields: list[str] = []
    for zone_field in zone_fields:
        if not _does_zone_summary_have_required_format(zone_text=zone_field.zone_text):
            missing_fields.append(zone_field.field_name)
    return missing_fields


def _build_missing_format_fix_prompt(*, failure_details: list[str]) -> str:
    """Return the rewrite ask for zones missing the opener and/or bullets."""
    fields_label: str = ", ".join(failure_details)
    return (
        "FORMAT REJECTION\n"
        f"These fields lacked the mandatory format: {fields_label}. "
        "Rewrite each with (1) a mandatory one-sentence opener, then "
        "(2) required detailed '- Subtitle: content' bullets. "
        "Do not leave a zone as opener-only, bullets-only, or prose-only."
    )


_RECAP_AUDIT_BY_NAME: dict[_RecapAuditName, _RecapAudit] = {
    _RecapAuditName.MISSING_FORMAT: _RecapAudit(
        list_failures=_list_zone_fields_missing_required_format,
        build_fix_prompt=_build_missing_format_fix_prompt,
    ),
}


class _FailedRecapAudit(NamedTuple):
    """One audit that failed on the current recap output."""

    audit_name: _RecapAuditName
    failure_details: list[str]
    fix_prompt_section: str


def _list_failed_recap_audits(
    *, output_to_audit: _HasZoneSummaries
) -> list[_FailedRecapAudit]:
    """Run every mapped audit and return the ones that failed."""
    failed_audits: list[_FailedRecapAudit] = []
    for audit_name, audit in _RECAP_AUDIT_BY_NAME.items():
        failure_details: list[str] = audit.list_failures(
            output_to_audit=output_to_audit
        )
        if not failure_details:
            continue
        failed_audits.append(
            _FailedRecapAudit(
                audit_name=audit_name,
                failure_details=failure_details,
                fix_prompt_section=audit.build_fix_prompt(
                    failure_details=failure_details
                ),
            )
        )
    return failed_audits


def _build_prompt_with_stacked_audit_fixes(
    *, base_prompt: str, failed_audits: list[_FailedRecapAudit]
) -> str:
    """Append every failed audit's fix section onto the base prompt."""
    fix_sections: list[str] = [
        failed_audit.fix_prompt_section for failed_audit in failed_audits
    ]
    return f"{base_prompt}\n\n" + "\n\n".join(fix_sections)


def run_recap_agent_with_audits(
    *,
    base_prompt: str,
    agent: Agent[None, _TZoneRecap],
    recap_type: RecapType,
) -> _TZoneRecap:
    """Run the recap agent, then audit and rerun with stacked fix prompts as needed."""
    initial_recap_output: _TZoneRecap = agent.run_sync(user_prompt=base_prompt).output
    output_to_audit: _TZoneRecap = initial_recap_output
    for _ in range(_MAX_RECAP_AUDIT_RERUNS):
        failed_audits: list[_FailedRecapAudit] = _list_failed_recap_audits(
            output_to_audit=output_to_audit
        )
        if not failed_audits:
            return output_to_audit
        output_to_audit = agent.run_sync(
            user_prompt=_build_prompt_with_stacked_audit_fixes(
                base_prompt=base_prompt,
                failed_audits=failed_audits,
            )
        ).output

    failed_audits_after_reruns: list[_FailedRecapAudit] = _list_failed_recap_audits(
        output_to_audit=output_to_audit
    )
    if not failed_audits_after_reruns:
        return output_to_audit
    failed_labels: list[str] = [
        f"{failed_audit.audit_name} ({', '.join(failed_audit.failure_details)})"
        for failed_audit in failed_audits_after_reruns
    ]
    raise RecapFormatError(
        f"{recap_type} failed audits after {_MAX_RECAP_AUDIT_RERUNS} reruns: "
        + "; ".join(failed_labels)
        + "."
    )
