"""DRF request serializers for market analysis API inputs."""

from rest_framework import serializers
from rest_framework.fields import (
    BooleanField,
    CharField,
    ChoiceField,
    DateField,
)

from core.open_api.serializers import APISerializer
from market_analysis.models import ArticleRegionChoices, NewsSourceChoices


class ReportingDateSerializer(APISerializer):
    """Reporting date plus optional force flag for pipeline / generate."""

    reporting_date: DateField = serializers.DateField()
    force: BooleanField = serializers.BooleanField(required=False, default=False)


class GetRecapSerializer(APISerializer):
    """Optional reporting date to fetch a daily recap (latest when omitted)."""

    reporting_date: DateField = serializers.DateField(required=False)


class GetWeeklyRecapSerializer(APISerializer):
    """Week end date (Friday) used to fetch a weekly market recap."""

    week_friday: DateField = serializers.DateField()


class GenerateWeeklyRecapSerializer(APISerializer):
    """Week end date (Friday) used to generate a weekly market recap."""

    week_friday: DateField = serializers.DateField()


class ChatMessageSerializer(APISerializer):
    """One prior chat turn (user or assistant)."""

    role: ChoiceField = serializers.ChoiceField(choices=["user", "assistant"])
    content: CharField = serializers.CharField(max_length=8000)


class ChatAskSerializer(APISerializer):
    """Chat ask body: current question and optional prior messages."""

    question: CharField = serializers.CharField(max_length=4000)
    messages: ChatMessageSerializer = ChatMessageSerializer(
        many=True, required=False, default=list
    )


class GetArticleCacheSerializer(APISerializer):
    """Filters to inspect Redis-cached article analyses for a reporting date."""

    reporting_date: DateField = serializers.DateField()
    source_url: CharField = serializers.CharField(
        max_length=1000, required=False, allow_blank=True, default=""
    )


class ExtractArticleSerializer(APISerializer):
    """Query params to scrape catalog news wraps for a reporting date."""

    reporting_date: DateField = serializers.DateField()
    # djangorestframework-stubs: field name "source" shadows Field.source; invariant in stubs.
    source: ChoiceField = serializers.ChoiceField(  # pyright: ignore[reportIncompatibleVariableOverride]
        choices=NewsSourceChoices.choices,
        required=False,
        allow_null=True,
        allow_blank=True,
        default=None,
        help_text="Optional catalog source. Omit to scrape every configured source.",
    )
    region: ChoiceField = serializers.ChoiceField(
        choices=ArticleRegionChoices.choices,
        required=False,
        allow_null=True,
        allow_blank=True,
        default=None,
        help_text=(
            "Optional catalog region. Omit for every region; with a source, "
            "limits multi-region scrapers (e.g. Boursorama FR vs EU)."
        ),
    )

    def validate_source(self, value: str | None) -> str | None:
        """Treat blank query values as no source filter."""
        return value or None

    def validate_region(self, value: str | None) -> str | None:
        """Treat blank query values as no region filter."""
        return value or None
