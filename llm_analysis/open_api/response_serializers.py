"""DRF response serializers for market analysis API outputs."""

from rest_framework import serializers
from rest_framework.fields import (
    BooleanField,
    CharField,
    DateField,
    DateTimeField,
    IntegerField,
    JSONField,
    ListField,
)

from core.open_api.serializers import APISerializer


class QueuedAnalysisResponseSerializer(APISerializer):
    """Accepted body when an LLM recap job is queued on Celery."""

    message: CharField = serializers.CharField()
    request_id: CharField = serializers.CharField()
    task_id: CharField = serializers.CharField()
    already_running: BooleanField = serializers.BooleanField()


class DailyMarketRecapResponseSerializer(APISerializer):
    """Persisted daily market analysis recap."""

    id: IntegerField = serializers.IntegerField()
    reporting_date: DateField = serializers.DateField()
    title: CharField = serializers.CharField()
    main_summary: CharField = serializers.CharField()
    us_summary: CharField = serializers.CharField()
    eur_summary: CharField = serializers.CharField()
    jp_summary: CharField = serializers.CharField()
    additional_summary: CharField = serializers.CharField()
    source_urls: JSONField = serializers.JSONField()
    model_name: CharField = serializers.CharField()
    prompt_version: CharField = serializers.CharField()
    date_added: DateTimeField = serializers.DateTimeField()


class EconomicRecapResponseSerializer(APISerializer):
    """Persisted quarterly or annual economic recap."""

    id: IntegerField = serializers.IntegerField()
    location: CharField = serializers.CharField()
    horizon: CharField = serializers.CharField()
    year: IntegerField = serializers.IntegerField()
    quarter: IntegerField = serializers.IntegerField(allow_null=True)
    title: CharField = serializers.CharField()
    analysis: JSONField = serializers.JSONField()
    model_name: CharField = serializers.CharField()
    prompt_version: CharField = serializers.CharField()
    date_added: DateTimeField = serializers.DateTimeField()


class WeeklyMarketRecapResponseSerializer(APISerializer):
    """Persisted weekly market analysis recap."""

    id: IntegerField = serializers.IntegerField()
    week_friday: DateField = serializers.DateField()
    title: CharField = serializers.CharField()
    main_summary: CharField = serializers.CharField()
    us_summary: CharField = serializers.CharField()
    eur_summary: CharField = serializers.CharField()
    jp_summary: CharField = serializers.CharField()
    additional_summary: CharField = serializers.CharField()
    source_urls: JSONField = serializers.JSONField()
    model_name: CharField = serializers.CharField()
    prompt_version: CharField = serializers.CharField()
    date_added: DateTimeField = serializers.DateTimeField()


class WeeklyRecapReadinessResponseSerializer(APISerializer):
    """Whether a Mon–Fri week can generate a weekly recap."""

    week_friday: CharField = serializers.CharField()
    week_label: CharField = serializers.CharField()
    session_dates: ListField = serializers.ListField(child=serializers.CharField())
    full_holiday_dates: ListField = serializers.ListField(child=serializers.CharField())
    missing_session_dates: ListField = serializers.ListField(
        child=serializers.CharField()
    )
    is_complete: BooleanField = serializers.BooleanField()
    unlocked: BooleanField = serializers.BooleanField()
    has_weekly_recap: BooleanField = serializers.BooleanField()


class ChatResponseSerializer(APISerializer):
    """Chat turn result, including updated message history."""

    answer: CharField = serializers.CharField()
    citations: JSONField = serializers.JSONField()
    missing_information: JSONField = serializers.JSONField()
    uncertainties: JSONField = serializers.JSONField()
    messages: JSONField = serializers.JSONField()
    proposed_recap_title: CharField = serializers.CharField(
        required=False, allow_null=True, allow_blank=True
    )
    proposed_main_summary: CharField = serializers.CharField(
        required=False, allow_null=True, allow_blank=True
    )
    proposed_us_summary: CharField = serializers.CharField(
        required=False, allow_null=True, allow_blank=True
    )
    proposed_eur_summary: CharField = serializers.CharField(
        required=False, allow_null=True, allow_blank=True
    )
    proposed_jp_summary: CharField = serializers.CharField(
        required=False, allow_null=True, allow_blank=True
    )
    proposed_additional_summary: CharField = serializers.CharField(
        required=False, allow_null=True, allow_blank=True
    )
    proposed_recap_reporting_date: CharField = serializers.CharField(
        required=False, allow_null=True, allow_blank=True
    )
    cursor_guidelines_prompt: CharField = serializers.CharField(
        required=False, allow_null=True, allow_blank=True
    )
    recap_updated: BooleanField = serializers.BooleanField(
        required=False, default=False
    )


class ArticleCacheResponseSerializer(APISerializer):
    """Redis-cached article analysis digests for a reporting date."""

    reporting_date: CharField = serializers.CharField()
    prompt_version: CharField = serializers.CharField()
    ttl_seconds: IntegerField = serializers.IntegerField()
    count: IntegerField = serializers.IntegerField()
    items: JSONField = serializers.JSONField()
    error: CharField = serializers.CharField(required=False)


class ExtractedArticleItemSerializer(APISerializer):
    """One scraped wrap returned by article extraction."""

    source_key: CharField = serializers.CharField()
    source_name: CharField = serializers.CharField()
    regions: ListField = serializers.ListField(child=serializers.CharField())
    url: CharField = serializers.CharField()
    title: CharField = serializers.CharField()
    content: CharField = serializers.CharField()


class ExtractArticleSourceResultSerializer(APISerializer):
    """Per-source scrape status for an extract-article run (no nested articles)."""

    source_id: CharField = serializers.CharField()
    name: CharField = serializers.CharField()
    base_url: CharField = serializers.CharField()
    regions: ListField = serializers.ListField(child=serializers.CharField())
    comment: CharField = serializers.CharField(
        required=False, allow_null=True, allow_blank=True
    )


class ExtractArticleResponseSerializer(APISerializer):
    """Result of scraping catalog news wraps for a reporting date."""

    reporting_date: DateField = serializers.DateField()
    # djangorestframework-stubs: field name "source" shadows Field.source; invariant in stubs.
    source: CharField = serializers.CharField(  # pyright: ignore[reportIncompatibleVariableOverride]
        required=False,
        allow_null=True,
        help_text="Source filter applied to this extraction, when provided.",
    )
    region: CharField = serializers.CharField(
        required=False,
        allow_null=True,
        help_text="Region filter applied to this extraction, when provided.",
    )
    articles: ExtractedArticleItemSerializer = ExtractedArticleItemSerializer(many=True)
    sources: ExtractArticleSourceResultSerializer = (
        ExtractArticleSourceResultSerializer(many=True)
    )
