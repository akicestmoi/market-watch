"""API views for rate-path probability matrices."""

from datetime import date
from typing import NotRequired, TypedDict

from rest_framework import status
from rest_framework.response import Response

from central_banks_overview.models import CentralBankChoices
from central_banks_overview.open_api.request_serializers import (
    GetCentralBankProbabilityMatrixSerializer,
)
from central_banks_overview.open_api.response_serializers import (
    CentralBankProbabilityMatrixResponseSerializer,
)
from central_banks_overview.services.probability_inference.common import (
    CentralBankProbabilityMatrix,
)
from central_banks_overview.services.probability_inference.output_probability_matrix import (
    get_central_bank_probability_matrices,
)
from core.open_api.schema import (
    ApiTags,
    BadRequestOpenApiResponse,
    OkOpenApiResponse,
    open_api,
)
from core.open_api.serializers import get_serializer_payload
from core.views import BaseAPIView


class _GetCentralBankProbabilityMatrixValidatedData(TypedDict):
    """Validated data for 'GetCentralBankProbabilityMatrixSerializer'."""

    date: date
    central_banks: NotRequired[list[CentralBankChoices] | None]


class GetCentralBankProbabilityMatrixView(BaseAPIView):
    """Get Central Bank Probability Matrix APIView."""

    @open_api(
        tags=[ApiTags.CENTRAL_BANKS],
        summary="Get Central Bank Probability Matrix",
        description="Get Central Bank Probability Matrix.",
        request_serializer=GetCentralBankProbabilityMatrixSerializer,
        response=OkOpenApiResponse(
            response_serializer=CentralBankProbabilityMatrixResponseSerializer
        ),
        error_responses=[BadRequestOpenApiResponse(message="date is required")],
    )
    def get(
        self, validated_data: _GetCentralBankProbabilityMatrixValidatedData
    ) -> Response:
        """Get Central Bank Probability Matrix."""
        target_date: date = validated_data["date"]
        central_banks: list[CentralBankChoices] = (
            validated_data.get("central_banks") or []
        )

        probability_matrices: list[CentralBankProbabilityMatrix] = (
            get_central_bank_probability_matrices(
                target_date=target_date,
                central_banks=central_banks,
            )
        )
        response_serializer: CentralBankProbabilityMatrixResponseSerializer = (
            CentralBankProbabilityMatrixResponseSerializer(
                instance=probability_matrices,
                many=True,
            )
        )
        return Response(
            data=get_serializer_payload(serializer=response_serializer),
            status=status.HTTP_200_OK,
        )
