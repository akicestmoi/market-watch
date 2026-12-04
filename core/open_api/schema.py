"""Shared OpenAPI / drf-spectacular helpers and API tag definitions."""

import functools
from collections.abc import Callable
from enum import StrEnum
from typing import TypeVar

from drf_spectacular.types import OpenApiTypes

# drf-spectacular: extend_schema is partially unknown in published stubs.
from drf_spectacular.utils import (
    OpenApiExample,
    OpenApiParameter,
    OpenApiResponse,
    extend_schema,  # pyright: ignore[reportUnknownVariableType]
)
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response

from core.open_api.serializers import (
    APIListSerializer,
    APIModelSerializer,
    APISerializer,
)


class ApiTags(StrEnum):
    """API Tags for OpenAPI documentation."""

    ASSETS = "Assets"
    ASSET_PRICES = "Asset Prices"
    ECONOMIC_INDICATOR_INFORMATION = "Economic Indicator Information"
    ECONOMIC_DATA = "Economic Data"
    PUBLICATION_SCHEDULE = "Publication Schedule"
    CENTRAL_BANKS = "Central Banks"
    LOGS = "Logs"
    HOLIDAYS = "Holidays"
    MARKET_ANALYSIS = "Market Analysis"
    SECTOR_ANALYSIS = "Sector Analysis"
    BOND_AUCTIONS = "Bond Auctions"
    BOND_HOLDERS = "Bond Holders"
    MANAGEMENT = "Management"


# Stock OpenAPI example messages for known client-error status codes.
DEFAULT_ERROR_MESSAGE_BY_STATUS_CODE: dict[int, str] = {
    400: "Bad Request - The request could not be understood by the server",
    404: "Not Found - The requested resource was not found",
    409: (
        "Conflict - The resource is locked or the operation conflicts "
        "with current state"
    ),
    422: (
        "Unprocessable Entity - The request was well-formed but semantically invalid"
    ),
}


class _MessageOpenApiResponse(OpenApiResponse):
    """OpenAPI error response with a single 'message' example body."""

    def __init__(
        self,
        *,
        status_code: int,
        example_name: str,
        message: str | None = None,
    ) -> None:
        """Initialize the OpenApiResponse."""
        example_message: str = (
            message
            or DEFAULT_ERROR_MESSAGE_BY_STATUS_CODE.get(status_code)
            or example_name
        )
        super().__init__(
            response=status_code,
            examples=[
                OpenApiExample(name=example_name, value={"message": example_message})
            ],
        )


class BadRequestOpenApiResponse(_MessageOpenApiResponse):
    """400 Bad Request OpenAPI response."""

    def __init__(self, message: str) -> None:
        """Initialize the OpenApiResponse with an explicit error message example."""
        super().__init__(
            status_code=status.HTTP_400_BAD_REQUEST,
            example_name="Bad Request",
            message=message,
        )


class NotFoundOpenApiResponse(_MessageOpenApiResponse):
    """404 Not Found OpenAPI response."""

    def __init__(self, message: str) -> None:
        """Initialize the OpenApiResponse with an explicit error message example."""
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            example_name="Not Found",
            message=message,
        )


class ConflictOpenApiResponse(_MessageOpenApiResponse):
    """409 Conflict OpenAPI response (e.g. Redis lock held)."""

    def __init__(self, message: str) -> None:
        """Initialize the OpenApiResponse with an explicit error message example."""
        super().__init__(
            status_code=status.HTTP_409_CONFLICT,
            example_name="Conflict",
            message=message,
        )


class UnprocessableEntityOpenApiResponse(_MessageOpenApiResponse):
    """422 Unprocessable Entity OpenAPI response."""

    def __init__(self, message: str) -> None:
        """Initialize the OpenApiResponse with an explicit error message example."""
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            example_name="Unprocessable Entity",
            message=message,
        )


# TypeVars must stay unannotated — `name: TypeVar = TypeVar(...)` makes pyright
# treat the name as the TypeVar class instead of a type variable.
S = TypeVar(
    name="S",
    bound=APISerializer | APIListSerializer | APIModelSerializer,
)

_ViewMethod = TypeVar(name="_ViewMethod", bound=Callable[..., Response])


class SuccessResponse:
    """Base Success Response class for OpenAPI documentation."""

    def __init__(
        self,
        response_serializer: type[S],
        status_code: int = status.HTTP_200_OK,
    ) -> None:
        self.response_serializer = response_serializer
        self.status_code = status_code


class DefaultOpenApiResponseSerializer(APISerializer):
    """Default OpenApi Response Serializer."""

    message: serializers.CharField = serializers.CharField()


class OkOpenApiResponse(SuccessResponse):
    """200 OK Response."""

    def __init__(self, response_serializer: type[S] | None = None) -> None:
        super().__init__(
            response_serializer=response_serializer or DefaultOpenApiResponseSerializer,
            status_code=status.HTTP_200_OK,
        )


class CreatedOpenApiResponse(SuccessResponse):
    """201 Created Response."""

    def __init__(self, response_serializer: type[S] | None = None) -> None:
        super().__init__(
            response_serializer=response_serializer or DefaultOpenApiResponseSerializer,
            status_code=status.HTTP_201_CREATED,
        )


class AcceptedOpenApiResponse(SuccessResponse):
    """202 Accepted Response (async work queued)."""

    def __init__(self, response_serializer: type[S] | None = None) -> None:
        super().__init__(
            response_serializer=response_serializer or DefaultOpenApiResponseSerializer,
            status_code=status.HTTP_202_ACCEPTED,
        )


def _build_parameters_for_get_requests(
    request_serializer: type[APISerializer | APIListSerializer],
) -> list[OpenApiParameter]:
    """Build parameters for GET requests in OpenAPI documentation."""
    parameters: list[OpenApiParameter] = []

    serializer_instance: APISerializer | APIListSerializer = request_serializer()
    fields = getattr(serializer_instance, "fields", {})
    # djangorestframework-stubs: BindingDict.items() yields Unknown field values.
    for field_name, field in fields.items():  # pyright: ignore[reportUnknownVariableType]
        # djangorestframework-stubs: Field.choices is partially Unknown in stubs.
        if hasattr(field, "choices") and field.choices:  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
            parameters.append(
                OpenApiParameter(
                    name=field_name,
                    type=str,
                    location=OpenApiParameter.QUERY,
                    # djangorestframework-stubs: Field.required is Unknown on dynamic fields.
                    required=field.required,  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
                    # djangorestframework-stubs: Field.choices keys are Unknown in stubs.
                    enum=list(field.choices.keys()),  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
                    description=f"Filter by {field_name}",
                )
            )
        else:
            field_type: OpenApiTypes = OpenApiTypes.STR
            if hasattr(field, "input_type"):
                # djangorestframework-stubs: Field.input_type is partially Unknown in stubs.
                if field.input_type == "date":  # pyright: ignore[reportUnknownMemberType]
                    field_type = OpenApiTypes.DATE
                # djangorestframework-stubs: Field.input_type is partially Unknown in stubs.
                elif field.input_type == "datetime":  # pyright: ignore[reportUnknownMemberType]
                    field_type = OpenApiTypes.DATE
                else:
                    field_type = OpenApiTypes.STR

            parameters.append(
                OpenApiParameter(
                    name=field_name,
                    type=field_type,
                    location=OpenApiParameter.QUERY,
                    # djangorestframework-stubs: Field.required is Unknown on dynamic fields.
                    required=field.required,  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
                    description=f"Filter by {field_name}",
                )
            )

    return parameters


def _build_responses(
    response: SuccessResponse | None = None,
    error_responses: list[OpenApiResponse] | None = None,
    # Usage of dict: OpenAPI responses map; keys are HTTP status codes; values are response schema objects.
) -> dict[int, object]:
    """Build responses dictionary for OpenAPI documentation."""
    # Usage of dict: OpenAPI response map keyed by HTTP status code.
    responses_dict: dict[int, object] = {}

    if response and hasattr(response, "response_serializer"):
        responses_dict[response.status_code] = response.response_serializer
    else:
        responses_dict[status.HTTP_200_OK] = DefaultOpenApiResponseSerializer()

    if error_responses:
        for error_response in error_responses:
            responses_dict[error_response.response] = error_response

    return responses_dict


def _invalid_serializer_response(
    serializer: APISerializer | APIListSerializer,
) -> Response:
    """Return a 400 response carrying serializer error details."""
    return Response(
        data={
            # djangorestframework-stubs: Serializer.errors is ReturnDict without type args.
            "error_message": serializer.errors,  # pyright: ignore[reportUnknownMemberType]
        },
        status=status.HTTP_400_BAD_REQUEST,
    )


def _call_view_with_validated_request(
    func: Callable[..., Response],
    view: object,
    request: Request,
    request_serializer: type[APISerializer | APIListSerializer] | None,
    args: tuple[object, ...],
    # Usage of dict: drf-spectacular extend_schema kwargs; keys are OpenAPI decorator argument names.
    kwargs: dict[str, object],
) -> Response:
    """Validate the request and forward validated data to the view."""
    method: str | None = request.method
    if request_serializer is None or method not in {"POST", "PATCH", "GET", "DELETE"}:
        # First arg is the view instance (bound method's self); keep it positional.
        return func(view, request, *args, **kwargs)

    serializer: APISerializer | APIListSerializer
    if method in {"POST", "PATCH"}:
        serializer = request_serializer(data=request.data)
    else:
        serializer = request_serializer(data=request.query_params)
    if not serializer.is_valid():
        return _invalid_serializer_response(serializer=serializer)
    # First arg is the view instance (bound method's self); keep it positional.
    return func(view, serializer.validated_data, *args, **kwargs)


def open_api(
    tags: list[ApiTags],
    summary: str,
    description: str,
    request_serializer: type[APISerializer | APIListSerializer] | None = None,
    response: SuccessResponse | None = None,
    error_responses: list[OpenApiResponse] | None = None,
) -> Callable[[_ViewMethod], _ViewMethod]:
    """Decorate a DRF view method with OpenAPI schema and request validation."""

    def decorator(func: _ViewMethod) -> _ViewMethod:
        """Wrap a view method with OpenAPI schema and request validation."""
        parameters: list[OpenApiParameter]
        documented_request: type[APISerializer | APIListSerializer] | None
        if func.__name__ in {"get", "delete"} and request_serializer is not None:
            parameters = _build_parameters_for_get_requests(
                request_serializer=request_serializer
            )
            documented_request = None
        else:
            parameters = []
            documented_request = request_serializer

        # drf-spectacular: extend_schema return type is partially unknown in stubs.
        schema_decorator: Callable[..., Callable[..., Response]] = extend_schema(  # pyright: ignore[reportUnknownVariableType]
            tags=[tag.value for tag in tags],
            summary=summary,
            description=description,
            parameters=parameters,
            request=documented_request,
            responses=_build_responses(
                response=response,
                error_responses=error_responses,
            ),
        )

        @schema_decorator
        @functools.wraps(wrapped=func)
        def wrapper(
            self: object,
            request: Request,
            *args: object,
            **kwargs: object,
        ) -> Response:
            """Validate the request and forward validated data to the view."""
            return _call_view_with_validated_request(
                func=func,
                view=self,
                request=request,
                request_serializer=request_serializer,
                args=args,
                kwargs=kwargs,
            )

        # drf-spectacular: decorated wrapper does not match _ViewMethod in stubs.
        return wrapper  # pyright: ignore[reportReturnType]

    return decorator
