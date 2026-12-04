"""API views for economic data ingestion and retrieval."""

import json
import logging
from datetime import date
from typing import NotRequired, TypedDict

from django.db.models import QuerySet
from pydantic import TypeAdapter
from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from core.models import OperationOutcomeChoices
from core.open_api.schema import (
    ApiTags,
    BadRequestOpenApiResponse,
    ConflictOpenApiResponse,
    CreatedOpenApiResponse,
    NotFoundOpenApiResponse,
    OkOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.services.cache import (
    VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME,
    VersionedRedisCacheName,
    bump_versioned_redis_cache,
)
from core.services.locks import acquire_redis_lock
from core.views import BaseAPIView
from economic_overview.models.common import (
    EconomicDataLocationChoices,
    EconomicDataSourceChoices,
)
from economic_overview.models.economic_indicators import (
    EconomicDataCategoryChoices,
    EconomicDataModel,
    EconomicDataSubcategoryChoices,
    EconomicIndicatorInformationModel,
    EconomicPublicationFrequencyChoices,
    IndicatorDisplayModeChoices,
    PublicationScheduleModeChoices,
)
from economic_overview.models.publication import PublicationScheduleModel
from economic_overview.open_api.request_serializers import (
    DayEconomicDataIngestionSerializer,
    DeleteEconomicDataSerializer,
    HistoricalEconomicDataIngestionSerializer,
    LatestEconomicDataIngestionSerializer,
    ListEconomicDataSerializer,
    SpecificEconomicDataIngestionSerializer,
)
from economic_overview.open_api.response_serializers import (
    DayEconomicDataIngestionResponseSerializer,
    DeleteEconomicDataResponseSerializer,
    EconomicDataResponseSerializer,
    HistoricalEconomicDataIngestionResponseSerializer,
    LatestEconomicDataIngestionResponseSerializer,
    SpecificEconomicDataIngestionResponseSerializer,
)
from economic_overview.services.economic_data.indicators import (
    delete_economic_data,
    get_economic_data,
    get_economic_indicators_by_names,
    get_lock_key_for_economic_data_ingestion,
    identify_not_existing_indicators,
)
from economic_overview.services.economic_data.ingest import (
    EconomicPublicationDayIngestResult,
    SpecificEconomicDataNotUpdatedItem,
    ingest_economic_data,
    ingest_economic_data_for_publication_day,
    ingest_historical_economic_data,
    ingest_specific_economic_data,
)
from economic_overview.services.publication import update_publication_schedules

logger: logging.Logger = logging.getLogger(name=__name__)
ECONOMIC_DATA_JSON: str = "economic_overview/data_sources/economic_data.json"


class EconomicOverviewBaseView(BaseAPIView):
    """Base view for economic overview operations."""

    def _validate_indicators_exist(self, indicator_names: list[str]) -> None:
        """Raise NotFound if any indicator name is missing from the database."""
        if not indicator_names:
            return None

        not_existing_indicators: list[str] = identify_not_existing_indicators(
            indicator_names=indicator_names
        )
        if not_existing_indicators:
            raise NotFound(
                detail=(
                    f"indicators: {not_existing_indicators} do not exist in database."
                )
            )


class _EconomicIndicatorJsonRecord(TypedDict):
    """One indicator record from 'economic_data.json'."""

    id: int
    location: EconomicDataLocationChoices
    category: EconomicDataCategoryChoices
    subcategory: EconomicDataSubcategoryChoices
    series_label: str
    full_name: str
    technical_name: str
    frequency: EconomicPublicationFrequencyChoices
    source: EconomicDataSourceChoices
    ticker: str
    base_unit: str
    base_currency: str
    default_mode: IndicatorDisplayModeChoices
    description: str
    source_url: str
    measure_type: str
    parent_series_label: str
    expansion_relation: str
    is_hidden: bool
    publication_schedule_mode: NotRequired[str]
    base_year: NotRequired[int]


class _EconomicIndicatorDefaults(TypedDict):
    """ORM defaults for 'EconomicIndicatorInformationModel.update_or_create'."""

    location: EconomicDataLocationChoices
    category: EconomicDataCategoryChoices
    subcategory: EconomicDataSubcategoryChoices
    series_label: str
    full_name: str
    technical_name: str
    frequency: EconomicPublicationFrequencyChoices
    source: EconomicDataSourceChoices
    ticker: str
    base_unit: str
    base_currency: str
    default_mode: IndicatorDisplayModeChoices
    description: str
    source_url: str
    measure_type: str
    parent_series_label: str
    expansion_relation: str
    is_hidden: bool
    publication_schedule_mode: str
    base_year: NotRequired[int]


_ECONOMIC_INDICATOR_JSON_ADAPTER: TypeAdapter[list[_EconomicIndicatorJsonRecord]] = (
    TypeAdapter[list[_EconomicIndicatorJsonRecord]](
        type=list[_EconomicIndicatorJsonRecord]
    )
)


class GenerateBaseEconomicIndicatorInformationView(BaseAPIView):
    """Generate Base Economic Indicator Information APIView."""

    @open_api(
        tags=[ApiTags.ECONOMIC_INDICATOR_INFORMATION],
        summary="Generate Base Economic Data",
        description="Generate base economic indicator information from JSON file.",
        response=OkOpenApiResponse(),
        error_responses=[
            BadRequestOpenApiResponse(message="Invalid economic_data.json"),
        ],
    )
    def post(self, _request: Request) -> Response:
        """Generate economic indicator information from 'economic_data.json'."""
        with open(file=ECONOMIC_DATA_JSON) as f:
            indicator_records: object = json.load(fp=f)
        try:
            indicator_json_entries: object = (
                _ECONOMIC_INDICATOR_JSON_ADAPTER.validate_python(indicator_records)
            )
        except PydanticValidationError as exc:
            raise ValidationError(detail=f"Invalid economic_data.json: {exc}") from exc

        for indicator_json_entry in indicator_json_entries:
            logger.info(
                "Generating economic indicator information: %s",
                indicator_json_entry["full_name"],
            )
            indicator_defaults: _EconomicIndicatorDefaults = _EconomicIndicatorDefaults(
                location=indicator_json_entry["location"],
                category=indicator_json_entry["category"],
                subcategory=indicator_json_entry["subcategory"],
                series_label=indicator_json_entry["series_label"],
                full_name=indicator_json_entry["full_name"],
                technical_name=indicator_json_entry["technical_name"],
                frequency=indicator_json_entry["frequency"],
                source=indicator_json_entry["source"],
                ticker=indicator_json_entry["ticker"],
                base_unit=indicator_json_entry["base_unit"],
                base_currency=indicator_json_entry["base_currency"],
                default_mode=indicator_json_entry["default_mode"],
                description=indicator_json_entry["description"],
                source_url=indicator_json_entry["source_url"],
                measure_type=indicator_json_entry["measure_type"],
                parent_series_label=indicator_json_entry["parent_series_label"],
                expansion_relation=indicator_json_entry["expansion_relation"],
                is_hidden=indicator_json_entry["is_hidden"],
                publication_schedule_mode=indicator_json_entry.get(
                    "publication_schedule_mode",
                    PublicationScheduleModeChoices.CALENDAR,
                ),
            )
            if "base_year" in indicator_json_entry:
                indicator_defaults["base_year"] = indicator_json_entry["base_year"]
            indicator, _ = EconomicIndicatorInformationModel.objects.update_or_create(
                id=indicator_json_entry["id"],
                defaults=indicator_defaults,
            )
            # Lookup by indicator only — including null date fields in the
            # lookup creates a second empty schedule whenever dates are filled.
            PublicationScheduleModel.objects.get_or_create(indicator=indicator)

        bump_versioned_redis_cache(
            namespace=VERSIONED_REDIS_CACHE_NAMESPACE_BY_NAME[
                VersionedRedisCacheName.ECONOMIC_DISPLAY
            ]
        )
        return Response(
            data={
                "message": "Economic indicator information successfully generated.",
            },
            status=status.HTTP_200_OK,
        )


class _LatestEconomicDataIngestionValidatedData(TypedDict, total=False):
    """Validated data for 'LatestEconomicDataIngestionSerializer'."""

    update_schedule: bool


class IngestLatestEconomicDataView(EconomicOverviewBaseView):
    """Ingest the latest value for every economic indicator."""

    @open_api(
        tags=[ApiTags.ECONOMIC_DATA],
        summary="Ingest Latest Economic Data",
        description=(
            "Ingest the latest available value for every economic "
            "indicator. Optionally refresh publication schedules for those indicators."
        ),
        request_serializer=LatestEconomicDataIngestionSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=LatestEconomicDataIngestionResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(message="Invalid update_schedule."),
            ConflictOpenApiResponse(
                message="Economic data ingestion is already in progress."
            ),
        ],
    )
    def post(
        self, validated_data: _LatestEconomicDataIngestionValidatedData
    ) -> Response:
        """Ingest the latest value for all indicators."""
        update_schedule: bool = validated_data.get("update_schedule", True)
        indicators: QuerySet[EconomicIndicatorInformationModel] = (
            get_economic_indicators_by_names()
        )

        with acquire_redis_lock(
            key=get_lock_key_for_economic_data_ingestion(),
            locked_detail="Economic data ingestion is already in progress.",
        ):
            indicator_not_updated: list[str] = ingest_economic_data(
                indicators=indicators,
                use_frequency_lookback=False,
            )
            schedule_not_updated: list[str] = []
            if update_schedule:
                schedule_not_updated = update_publication_schedules(
                    indicators=indicators
                )
        return Response(
            data=get_serializer_payload(
                serializer=LatestEconomicDataIngestionResponseSerializer(
                    instance={
                        "message": "Latest economic data successfully ingested",
                        "updated_indicators": [
                            indicator.full_name for indicator in indicators
                        ],
                        "indicator_not_updated": indicator_not_updated,
                        "schedule_not_updated": schedule_not_updated,
                        "status": (
                            OperationOutcomeChoices.PARTIAL.value
                            if indicator_not_updated or schedule_not_updated
                            else OperationOutcomeChoices.SUCCESS.value
                        ),
                    },
                )
            ),
            status=status.HTTP_201_CREATED,
        )


class _DayEconomicDataIngestionValidatedData(TypedDict):
    """Validated data for 'DayEconomicDataIngestionSerializer'."""

    date: date
    update_schedule: bool


class IngestDayEconomicDataView(EconomicOverviewBaseView):
    """Ingest economic indicators scheduled to publish on one calendar day."""

    @open_api(
        tags=[ApiTags.ECONOMIC_DATA],
        summary="Ingest Economic Data",
        description=(
            "Ingest the latest value for every indicator whose publication "
            "schedule falls on the given calendar day, then optionally roll "
            "those publication schedules."
        ),
        request_serializer=DayEconomicDataIngestionSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=DayEconomicDataIngestionResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(message="Date is required"),
            ConflictOpenApiResponse(
                message="Economic data ingestion is already in progress."
            ),
        ],
    )
    def post(self, validated_data: _DayEconomicDataIngestionValidatedData) -> Response:
        """Ingest indicators due on the requested publication day."""
        publication_day: date = validated_data["date"]
        update_schedule: bool = validated_data.get("update_schedule", True)
        with acquire_redis_lock(
            key=get_lock_key_for_economic_data_ingestion(),
            locked_detail="Economic data ingestion is already in progress.",
        ):
            ingest_result: EconomicPublicationDayIngestResult = (
                ingest_economic_data_for_publication_day(
                    publication_day=publication_day,
                    update_schedule=update_schedule,
                )
            )
        indicator_not_updated: list[str] = ingest_result["indicator_not_updated"]
        schedule_not_updated: list[str] = ingest_result["schedule_not_updated"]
        return Response(
            data=get_serializer_payload(
                serializer=DayEconomicDataIngestionResponseSerializer(
                    instance={
                        "message": (
                            "Economic data for publication day successfully ingested"
                        ),
                        "date": ingest_result["date"],
                        "updated_indicators": ingest_result["updated_indicators"],
                        "indicator_not_updated": indicator_not_updated,
                        "schedule_not_updated": schedule_not_updated,
                        "status": (
                            OperationOutcomeChoices.PARTIAL.value
                            if indicator_not_updated or schedule_not_updated
                            else OperationOutcomeChoices.SUCCESS.value
                        ),
                    },
                )
            ),
            status=status.HTTP_201_CREATED,
        )


class _HistoricalEconomicDataIngestionValidatedData(TypedDict):
    """Validated data for 'HistoricalEconomicDataIngestionSerializer'."""

    start_date: date
    end_date: date
    indicators: NotRequired[list[str]]


class IngestHistoricalEconomicDataView(EconomicOverviewBaseView):
    """Ingest historical economic data for a date window."""

    @open_api(
        tags=[ApiTags.ECONOMIC_DATA],
        summary="Ingest Historical Economic Data",
        description=(
            "Ingest every available value whose period falls in "
            "[start_date, end_date] inclusive. Pass `indicators` as indicator names "
            "to restrict the run; omit or pass an empty list to ingest all indicators."
        ),
        request_serializer=HistoricalEconomicDataIngestionSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=HistoricalEconomicDataIngestionResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="end_date must be greater than or equal to start_date."
            ),
            NotFoundOpenApiResponse(message="Indicator not found"),
            ConflictOpenApiResponse(
                message="Economic data ingestion is already in progress."
            ),
        ],
    )
    def post(
        self, validated_data: _HistoricalEconomicDataIngestionValidatedData
    ) -> Response:
        """Ingest historical economic data for a date window."""
        start_date: date = validated_data["start_date"]
        end_date: date = validated_data["end_date"]
        indicator_names: list[str] = validated_data.get("indicators", [])

        self._validate_indicators_exist(indicator_names=indicator_names)

        indicators: QuerySet[EconomicIndicatorInformationModel] = (
            get_economic_indicators_by_names(indicator_names=indicator_names)
        )
        with acquire_redis_lock(
            key=get_lock_key_for_economic_data_ingestion(),
            locked_detail="Economic data ingestion is already in progress.",
        ):
            indicator_not_updated: list[SpecificEconomicDataNotUpdatedItem] = (
                ingest_historical_economic_data(
                    indicators=indicators, start_date=start_date, end_date=end_date
                )
            )
        return Response(
            data=get_serializer_payload(
                serializer=HistoricalEconomicDataIngestionResponseSerializer(
                    instance={
                        "message": "Historical economic data successfully ingested",
                        "updated_indicators": [
                            indicator.full_name for indicator in indicators
                        ],
                        "indicator_not_updated": indicator_not_updated,
                        "status": (
                            OperationOutcomeChoices.PARTIAL.value
                            if indicator_not_updated
                            else OperationOutcomeChoices.SUCCESS.value
                        ),
                    },
                )
            ),
            status=status.HTTP_201_CREATED,
        )


class _SpecificEconomicDataIngestionItemValidatedData(TypedDict):
    """Validated data for 'SpecificEconomicDataIngestionSerializerItem'."""

    indicator_name: str
    periods: list[str]


class IngestSpecificEconomicDataView(EconomicOverviewBaseView):
    """Ingest Specific Economic Data APIView."""

    @open_api(
        tags=[ApiTags.ECONOMIC_DATA],
        summary="Ingest Specific Economic Data",
        description=(
            "Ingest specific economic data for a specific indicator and period."
        ),
        request_serializer=SpecificEconomicDataIngestionSerializer,
        response=CreatedOpenApiResponse(
            response_serializer=SpecificEconomicDataIngestionResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(
                message="indicator_name is required | periods is required"
            ),
            NotFoundOpenApiResponse(message="Indicator not found"),
            ConflictOpenApiResponse(
                message="Economic data ingestion is already in progress."
            ),
        ],
    )
    def post(
        self, validated_data: list[_SpecificEconomicDataIngestionItemValidatedData]
    ) -> Response:
        """Ingest specific economic data for a specific indicator and period."""
        indicator_names: list[str] = [item["indicator_name"] for item in validated_data]
        periods: list[list[str]] = [item["periods"] for item in validated_data]
        self._validate_indicators_exist(indicator_names=indicator_names)

        indicators: QuerySet[EconomicIndicatorInformationModel] = (
            get_economic_indicators_by_names(indicator_names=indicator_names)
        )
        with acquire_redis_lock(
            key=get_lock_key_for_economic_data_ingestion(),
            locked_detail="Economic data ingestion is already in progress.",
        ):
            indicator_not_updated: list[SpecificEconomicDataNotUpdatedItem] = (
                ingest_specific_economic_data(indicators=indicators, periods=periods)
            )
        return Response(
            data=get_serializer_payload(
                serializer=SpecificEconomicDataIngestionResponseSerializer(
                    instance={
                        "message": "Economic data successfully ingested",
                        "indicator_not_updated": indicator_not_updated,
                        "status": (
                            OperationOutcomeChoices.PARTIAL.value
                            if indicator_not_updated
                            else OperationOutcomeChoices.SUCCESS.value
                        ),
                    },
                )
            ),
            status=status.HTTP_201_CREATED,
        )


class _ListEconomicDataValidatedData(TypedDict, total=False):
    """Validated data for 'ListEconomicDataSerializer'."""

    indicator_names: list[str]
    period: str


class _DeleteEconomicDataValidatedData(TypedDict, total=False):
    """Validated data for 'DeleteEconomicDataSerializer'."""

    ids: list[int] | None


class EconomicDataDetailedView(EconomicOverviewBaseView):
    """Economic Data Detailed APIView."""

    @open_api(
        tags=[ApiTags.ECONOMIC_DATA],
        summary="Get Economic Data Detailed",
        description="Get economic data detailed for a specific indicator and period.",
        request_serializer=ListEconomicDataSerializer,
        response=OkOpenApiResponse(response_serializer=EconomicDataResponseSerializer),
        error_responses=[
            BadRequestOpenApiResponse(message="Invalid indicator_names or period."),
            NotFoundOpenApiResponse(message="Indicator not found"),
        ],
    )
    def get(self, validated_data: _ListEconomicDataValidatedData) -> Response:
        """List economic data for a specific indicator and period."""
        indicator_names: list[str] = validated_data.get("indicator_names", [])
        period: str | None = validated_data.get("period")

        if indicator_names:
            self._validate_indicators_exist(indicator_names=indicator_names)

        economic_data_rows: QuerySet[EconomicDataModel] = get_economic_data(
            indicator_names=indicator_names, period=period
        )
        return Response(
            data=get_serializer_payload(
                serializer=EconomicDataResponseSerializer(
                    instance=economic_data_rows, many=True
                )
            ),
            status=status.HTTP_200_OK,
        )

    @open_api(
        tags=[ApiTags.ECONOMIC_DATA],
        summary="Delete Economic Data",
        description="Delete economic data by IDs.",
        request_serializer=DeleteEconomicDataSerializer,
        response=OkOpenApiResponse(
            response_serializer=DeleteEconomicDataResponseSerializer
        ),
        error_responses=[
            BadRequestOpenApiResponse(message="IDs must be comma-separated integers.")
        ],
    )
    def delete(self, validated_data: _DeleteEconomicDataValidatedData) -> Response:
        """Delete economic data by IDs."""
        ids: list[int] = validated_data.get("ids") or []

        deleted_count: int = delete_economic_data(ids=ids)
        return Response(
            data=get_serializer_payload(
                serializer=DeleteEconomicDataResponseSerializer(
                    instance={
                        "message": "Economic data successfully deleted",
                        "deleted_count": deleted_count,
                    },
                )
            ),
            status=status.HTTP_200_OK,
        )
