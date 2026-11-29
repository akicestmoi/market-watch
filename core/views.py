"""Base API view classes shared by domain endpoints."""

import logging
from typing import NamedTuple, NotRequired, TypedDict

from django.http import Http404
from pydantic import TypeAdapter
from pydantic import ValidationError as PydanticValidationError
from rest_framework import status
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

logger: logging.Logger = logging.getLogger(name=__name__)

# Usage of dict: keys are DRF serializer field names; values are message strings
# or lists of message strings (ErrorDetail coerces to str via TypeAdapter).
type _DrfFieldErrorDetail = dict[str, str | list[str]]

_FIELD_ERROR_DETAIL_ADAPTER: TypeAdapter[_DrfFieldErrorDetail] = TypeAdapter[
    _DrfFieldErrorDetail
](type=_DrfFieldErrorDetail)
_STRING_LIST_ADAPTER: TypeAdapter[list[str]] = TypeAdapter[list[str]](type=list[str])


class _FieldValidationError(TypedDict):
    """One field-level validation error (field name + message)."""

    field: str
    message: str


class _ErrorResponseDetail(TypedDict, total=False):
    """Optional structured error detail."""

    exception: str
    field_errors: list[_FieldValidationError]


class _ErrorResponseBody(TypedDict):
    """Standardized API error response body."""

    error: str
    message: str
    status_code: int
    detail: NotRequired[_ErrorResponseDetail | None]


class BaseErrorResponseModel:
    """Factory for standardized error response dictionaries."""

    @classmethod
    def create_error_response(
        cls,
        error_type: str,
        message: str,
        status_code: int,
        detail: _ErrorResponseDetail | None = None,
    ) -> _ErrorResponseBody:
        """Create a standardized error response dictionary."""
        body: _ErrorResponseBody = _ErrorResponseBody(
            error=error_type,
            message=message,
            status_code=status_code,
        )
        if detail is not None:
            body["detail"] = detail
        return body


def _format_validation_message_parts(value: str | list[str]) -> str:
    """Format one DRF field error value (string or list of messages) as text."""
    if isinstance(value, list):
        return "; ".join(value)
    return value


def _list_field_validation_errors_from_detail(
    detail: _DrfFieldErrorDetail,
) -> list[_FieldValidationError]:
    """Turn a DRF field-error dict into structured field validation errors."""
    field_errors: list[_FieldValidationError] = []
    for field, value in detail.items():
        field_errors.append(
            _FieldValidationError(
                field=field,
                message=_format_validation_message_parts(value=value),
            )
        )
    return field_errors


class _ClassifiedException(NamedTuple):
    """Error type, message, HTTP status, and optional structured detail."""

    error_type: str
    message: str
    status_code: int
    detail: _ErrorResponseDetail | None


def _classify_api_exception(
    exc: APIException,
) -> _ClassifiedException:
    """Map a DRF API exception to error type, message, status, and optional detail."""
    error_type: str = exc.__class__.__name__.replace("Exception", "").replace(
        "Error", ""
    )
    status_code: int = exc.status_code
    detail: _ErrorResponseDetail | None = None
    # Field-level ValidationError uses a dict; a bare string becomes a list.
    if isinstance(exc, ValidationError) and isinstance(exc.detail, dict):
        try:
            field_detail: _DrfFieldErrorDetail = (
                _FIELD_ERROR_DETAIL_ADAPTER.validate_python(exc.detail)
            )
        except PydanticValidationError:
            message: str = str(exc.detail)
        else:
            field_errors: list[_FieldValidationError] = (
                _list_field_validation_errors_from_detail(detail=field_detail)
            )
            message = "; ".join(
                f"{error['field']}: {error['message']}" for error in field_errors
            )
            detail = _ErrorResponseDetail(field_errors=field_errors)
    elif isinstance(exc, ValidationError) and isinstance(exc.detail, list):
        try:
            message_parts: list[str] = _STRING_LIST_ADAPTER.validate_python(exc.detail)
        except PydanticValidationError:
            message = str(exc.detail)
        else:
            message = _format_validation_message_parts(value=message_parts)
    else:
        message = str(exc.detail) if hasattr(exc, "detail") else str(exc)
    return _ClassifiedException(
        error_type=error_type,
        message=message,
        status_code=status_code,
        detail=detail,
    )


def _classify_view_exception(
    exc: Exception,
) -> _ClassifiedException:
    """Map any view exception to error type, message, status, and optional detail."""
    if isinstance(exc, Http404):
        message: str = str(exc) if str(exc) else "The requested resource was not found."
        return _ClassifiedException(
            error_type="Not Found",
            message=message,
            status_code=status.HTTP_404_NOT_FOUND,
            detail=None,
        )
    if isinstance(exc, APIException):
        return _classify_api_exception(exc=exc)
    if isinstance(exc, (TypeError, ValueError, KeyError, AttributeError)):
        error_type: str = exc.__class__.__name__.replace("Error", "")
        return _ClassifiedException(
            error_type=error_type,
            message="Invalid request data. Please check your input.",
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_ErrorResponseDetail(exception=str(exc)),
        )
    detail: _ErrorResponseDetail | None = None
    if hasattr(exc, "__dict__"):
        detail = _ErrorResponseDetail(exception=str(exc))
    return _ClassifiedException(
        error_type="Internal Server Error",
        message="An unexpected error occurred. Please try again later.",
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=detail,
    )


class BaseAPIView(APIView):
    """Shared DRF API view with JSON error handling."""

    def handle_exception(self, exc: Exception) -> Response:
        """Handle any view exception and always return a JSON response."""
        classified: _ClassifiedException = _classify_view_exception(exc=exc)

        logger.error(
            f"{classified.error_type}: {exc}",
            exc_info=True,
            extra={"path": self.request.path, "method": self.request.method},
        )

        error_data: _ErrorResponseBody = BaseErrorResponseModel.create_error_response(
            error_type=classified.error_type,
            message=classified.message,
            status_code=classified.status_code,
            detail=classified.detail,
        )
        return Response(data=error_data, status=classified.status_code)

    def finalize_response(
        self,
        request: Request,
        response: Response,
        *args: object,
        **kwargs: object,
    ) -> Response:
        """Ensure every response uses a JSON content type."""
        response = super().finalize_response(
            request=request, response=response, *args, **kwargs
        )
        if hasattr(response, "data") and not response.get(
            "Content-Type", ""
        ).startswith("application/json"):
            response["Content-Type"] = "application/json"

        return response
