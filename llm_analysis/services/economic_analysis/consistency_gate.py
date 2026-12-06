"""Reject economic-recap prose that quotes a figure the recap context does not contain."""

import re
from decimal import ROUND_HALF_UP, Decimal
from typing import NamedTuple

_NUMBER_PATTERN: re.Pattern[str] = re.compile(
    pattern=r"(?<![\w.])-?\d+(?:\.\d+)?(?!\w)"
)
# 284,130 and 1,820.747 are one figure; the comma is an English thousands separator.
_GROUPED_NUMBER_PATTERN: re.Pattern[str] = re.compile(
    pattern=r"(?<![\w.])-?\d{1,3}(?:,\d{3})+(?:\.\d+)?(?!\w)"
)
_ALLOWED_THRESHOLDS: frozenset[Decimal] = frozenset(
    {Decimal(0), Decimal(50), Decimal(100)}
)
# Stored monetary prints at or above this are also matched after ÷1_000 / ÷1_000_000.
_MONETARY_RESCALE_FLOOR: Decimal = Decimal(1000)
_NEAR_ABSOLUTE: Decimal = Decimal("0.0005")
_NEAR_RELATIVE: Decimal = Decimal("0.02")


def _without_thousands_separators(*, text: str) -> str:
    """Join English thousands groups so 284,130 is one figure."""
    return _GROUPED_NUMBER_PATTERN.sub(
        repl=lambda match: match.group().replace(",", ""),
        string=text,
    )


def _add_monetary_display_scales(
    *, number: Decimal, context_numbers: set[Decimal]
) -> None:
    """Add billion/million display scales for a large stored monetary amount."""
    if abs(number) < _MONETARY_RESCALE_FLOOR:
        return
    context_numbers.add((number / Decimal(1000)).normalize())
    context_numbers.add((number / Decimal("1000000")).normalize())


def _collect_numbers(*, text: str) -> set[Decimal]:
    """Collect context figures, including monetary display-scale aliases."""
    plain_text: str = _without_thousands_separators(text=text)
    context_numbers: set[Decimal] = set()
    for match in _NUMBER_PATTERN.finditer(plain_text):
        number: Decimal = Decimal(match.group()).normalize()
        context_numbers.add(number)
        _add_monetary_display_scales(number=number, context_numbers=context_numbers)
    return context_numbers


def _quoted_quantum(*, token: str) -> Decimal:
    """Return the decimal place of a quoted figure, before trailing zeros drop."""
    unsigned_token: str = token.lstrip("-")
    if "." not in unsigned_token:
        return Decimal(1)
    fraction: str = unsigned_token.split(sep=".", maxsplit=1)[1]
    return Decimal(1).scaleb(-len(fraction))


def _is_near_context_number(
    *, number: Decimal, context_number: Decimal, quantum: Decimal
) -> bool:
    """Whether 'number' sits close enough to one context figure to count as backed."""
    difference: Decimal = abs(number - context_number)
    if difference <= max(quantum, _NEAR_ABSOLUTE):
        return True
    scale: Decimal = max(abs(context_number), abs(number), Decimal("0.01"))
    return difference / scale <= _NEAR_RELATIVE


def _quote_matches_context_number(
    *, number: Decimal, context_number: Decimal, quantum: Decimal
) -> bool:
    """Whether 'number' is 'context_number' after rounding or within the slack."""
    quoted_number: Decimal = number.quantize(exp=quantum, rounding=ROUND_HALF_UP)
    if context_number.quantize(exp=quantum, rounding=ROUND_HALF_UP) == quoted_number:
        return True
    return _is_near_context_number(
        number=number,
        context_number=context_number,
        quantum=quantum,
    )


def _is_backed_number(*, token: str, context_numbers: set[Decimal]) -> bool:
    """Whether 'token' is an allow-listed threshold or a backed context figure.

    A decline written as a positive magnitude still matches. Context -4.88
    backs prose that says the balance fell 4.88.
    """
    number: Decimal = Decimal(token)
    normalized_number: Decimal = number.normalize()
    if normalized_number in _ALLOWED_THRESHOLDS or normalized_number in context_numbers:
        return True
    quantum: Decimal = _quoted_quantum(token=token)
    opposite_number: Decimal = -number
    for context_number in context_numbers:
        if _quote_matches_context_number(
            number=number,
            context_number=context_number,
            quantum=quantum,
        ):
            return True
        if _quote_matches_context_number(
            number=opposite_number,
            context_number=context_number,
            quantum=quantum,
        ):
            return True
    return False


class ProseNumberGap(NamedTuple):
    """A quoted figure, the nearest context figure, and how far apart they are."""

    token: str
    closest: str | None
    difference: str | None


def _format_decimal(*, number: Decimal) -> str:
    """Format a decimal without scientific notation."""
    return format(number, "f")


def _get_closest_context_number(
    *, number: Decimal, context_numbers: set[Decimal]
) -> Decimal | None:
    """Return the context figure nearest to 'number'."""
    if not context_numbers:
        return None
    return min(
        context_numbers,
        key=lambda context_number: abs(context_number - number),
    )


def list_unbacked_prose_gaps(*, prose: str, context_text: str) -> list[ProseNumberGap]:
    """Return each unbacked quote with the nearest context figure and the difference.

    The difference is the quote minus that context figure. A quote is backed
    when it matches a context figure after ordinary rounding to the quote's
    decimal places, so a reported gap is larger than that rounding step.
    """
    plain_prose: str = _without_thousands_separators(text=prose)
    context_numbers: set[Decimal] = _collect_numbers(text=context_text)
    gaps: list[ProseNumberGap] = []
    seen: set[str] = set()
    for match in _NUMBER_PATTERN.finditer(plain_prose):
        token: str = match.group()
        if token in seen:
            continue
        seen.add(token)
        if _is_backed_number(token=token, context_numbers=context_numbers):
            continue
        closest: Decimal | None = _get_closest_context_number(
            number=Decimal(token),
            context_numbers=context_numbers,
        )
        if closest is None:
            gaps.append(ProseNumberGap(token=token, closest=None, difference=None))
            continue
        difference: Decimal = (Decimal(token) - closest).normalize()
        gaps.append(
            ProseNumberGap(
                token=token,
                closest=_format_decimal(number=closest),
                difference=_format_decimal(number=difference),
            )
        )
    return gaps


def list_unbacked_prose_numbers(*, prose: str, context_text: str) -> list[str]:
    """Return numeric literals in 'prose' that the context and the allow-list omit.

    Survey thresholds 0 (Tankan), 50 (PMI and NAHB), and 100 (INSEE climate) are
    allowed even when the context does not repeat them. 2, 2.0, and 2.00 match.
    A quoted figure also matches when it is a context figure rounded to the
    same number of decimal places (4.88 matches 4.876), when it sits within a
    small absolute or relative distance of a context figure, when only the
    sign differs (a fall of 4.88 matches -4.88), when English thousands
    separators are only grouping (284,130 matches 284130), or when prose uses a
    million/billion display scale of a stored amount at or above 1000
    (3414.7 for 3414700).
    """
    return [
        gap.token
        for gap in list_unbacked_prose_gaps(prose=prose, context_text=context_text)
    ]
