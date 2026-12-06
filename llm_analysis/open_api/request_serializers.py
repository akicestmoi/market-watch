"""DRF request serializers for market analysis API inputs."""

from rest_framework import serializers
from rest_framework.fields import (
    BooleanField,
    CharField,
    ChoiceField,
    DateField,
    IntegerField,
)

from core.models import LocationChoices
from core.open_api.serializers import APISerializer
from llm_analysis.models import (
    EconomicRecapHorizonChoices,
    NewsSourceChoices,
)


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

    role: ChoiceField = serializers.ChoiceField(
        choices=[("user", "user"), ("assistant", "assistant")],
    )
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
        choices=LocationChoices.choices,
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


class GetEconomicRecapSerializer(APISerializer):
    """Country and horizon, plus an optional year and quarter."""

    location: ChoiceField = serializers.ChoiceField(
        choices=LocationChoices.main_coverage_choices()
    )
    horizon: ChoiceField = serializers.ChoiceField(
        choices=EconomicRecapHorizonChoices.choices
    )
    year: IntegerField = serializers.IntegerField(
        required=False, allow_null=True, min_value=2010
    )
    quarter: IntegerField = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=4
    )


class GenerateEconomicRecapSerializer(APISerializer):
    """Country, horizon, and the finished period to write."""

    location: ChoiceField = serializers.ChoiceField(
        choices=LocationChoices.main_coverage_choices()
    )
    horizon: ChoiceField = serializers.ChoiceField(
        choices=EconomicRecapHorizonChoices.choices
    )
    year: IntegerField = serializers.IntegerField(min_value=2010)
    quarter: IntegerField = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=4
    )
