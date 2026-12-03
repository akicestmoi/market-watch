"""DRF response serializers for management API outputs."""

from rest_framework import serializers
from rest_framework.fields import CharField, DictField

from core.open_api.serializers import APISerializer


class DayIngestStepResultSerializer(APISerializer):
    """One step inside a Market Watch day ingest run."""

    name: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    # Usage of dict: step detail keys vary by ingest step (prices, STIR, …).
    detail: DictField = serializers.DictField()
    error: CharField = serializers.CharField(allow_null=True, required=False)


class IngestResponseSerializer(APISerializer):
    """Response after running the same-day Market Watch ingest bundle."""

    message: CharField = serializers.CharField()
    date: CharField = serializers.CharField()
    steps: serializers.ListField = serializers.ListField(
        child=DayIngestStepResultSerializer()
    )


class IngestHistoricalQueuedResponseSerializer(APISerializer):
    """Response after queuing historical ingest on Celery."""

    message: CharField = serializers.CharField()
    task_id: CharField = serializers.CharField()
    start_date: CharField = serializers.CharField()
    end_date: CharField = serializers.CharField()
