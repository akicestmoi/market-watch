"""DRF response serializers for management API outputs."""

from rest_framework import serializers
from rest_framework.fields import (
    CharField,
    DictField,
    IntegerField,
    ListField,
)

from core.open_api.serializers import APISerializer


class VersionedCacheBumpResultSerializer(APISerializer):
    """One version-stamped Redis cache after an operator bump."""

    name: CharField = serializers.CharField()
    version: CharField = serializers.CharField()


class BumpAllCachesResponseSerializer(APISerializer):
    """Response after bumping every registered version-stamped Redis cache."""

    message: CharField = serializers.CharField()
    caches: ListField = serializers.ListField(
        child=VersionedCacheBumpResultSerializer()
    )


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
    steps: ListField = serializers.ListField(child=DayIngestStepResultSerializer())


class IngestHistoricalQueuedResponseSerializer(APISerializer):
    """Response after queuing historical ingest on Celery."""

    message: CharField = serializers.CharField()
    request_id: CharField = serializers.CharField()
    task_id: CharField = serializers.CharField()
    start_date: CharField = serializers.CharField()
    end_date: CharField = serializers.CharField()


class DelayedJobStatusResponseSerializer(APISerializer):
    """Poll body for an operator delayed job."""

    request_id: CharField = serializers.CharField()
    status: CharField = serializers.CharField()
    task_name: CharField = serializers.CharField()
    # Usage of dict: delayed-task return payload keys vary by job.
    result: DictField = serializers.DictField(allow_null=True, required=False)
    error_message: CharField = serializers.CharField(allow_null=True, required=False)


class GenerateBaseScheduledTasksResponseSerializer(APISerializer):
    """Response after generating base scheduled-task slots from JSON."""

    message: CharField = serializers.CharField()
    upserted_count: IntegerField = serializers.IntegerField()


class RunScheduledTaskResponseSerializer(APISerializer):
    """Response after handing one scheduled-task slot to the worker."""

    message: CharField = serializers.CharField()
    event_id: IntegerField = serializers.IntegerField()
    task_name: CharField = serializers.CharField()
    celery_task_id: CharField = serializers.CharField()


class ScheduledTaskRunRecordSerializer(APISerializer):
    """One stored ScheduledTaskRun from the database."""

    id: IntegerField = serializers.IntegerField()
    event_id: IntegerField = serializers.IntegerField(allow_null=True)
    celery_task_id: CharField = serializers.CharField(allow_null=True)
    as_of_date: CharField = serializers.CharField()
    started_at: CharField = serializers.CharField(allow_null=True)
    finished_at: CharField = serializers.CharField(allow_null=True)
    outcome: CharField = serializers.CharField(allow_null=True)
    # Usage of dict: free-form task return / error payload for operators.
    details: DictField = serializers.DictField(allow_null=True, required=False)


class ScheduledTaskRunsListResponseSerializer(APISerializer):
    """Stored scheduled-task runs for one Paris run date."""

    date: CharField = serializers.CharField()
    runs: ListField = serializers.ListField(child=ScheduledTaskRunRecordSerializer())
