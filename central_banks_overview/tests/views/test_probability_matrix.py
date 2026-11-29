"""Tests for probability-matrix API views."""

from datetime import date
from unittest.mock import MagicMock, patch

from rest_framework import status
from rest_framework.response import Response
from rest_framework.test import APITestCase

from central_banks_overview.models import CentralBankChoices


class TestGetCentralBankProbabilityMatrixViews(APITestCase):
    """Test cases for Get Central Bank Probability Matrix API Views."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.base_url: str = "/central-banks/probability-matrix"
        self.test_date: date = date(year=2024, month=1, day=15)

    @patch(
        "central_banks_overview.views.probability_matrix.get_central_bank_probability_matrices"
    )
    def test_get_probability_matrix_success(self, mock_get_matrices: MagicMock) -> None:
        """
        GIVEN valid date
        WHEN getting central bank probability matrices
        THEN the probability matrices are returned
        """
        mock_get_matrices.return_value = [
            {
                "central_bank": CentralBankChoices.FRB,
                "meeting_dates": [
                    date(year=2024, month=3, day=20),
                    date(year=2024, month=5, day=1),
                ],
                "probability_matrix": [
                    {
                        "expected_rate_step": 0,
                        "probabilities": [0.7, 0.75],
                    },
                    {
                        "expected_rate_step": 25,
                        "probabilities": [0.3, 0.25],
                    },
                ],
            }
        ]

        params: dict[str, str] = {
            "date": self.test_date.isoformat(),
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        # Usage of dict: response.json() wire shape (enum/date as str), not the
        # service TypedDict (CentralBankChoices / date).
        assert response.json() == [
            {
                "central_bank": CentralBankChoices.FRB.value,
                "meeting_dates": [
                    date(year=2024, month=3, day=20).isoformat(),
                    date(year=2024, month=5, day=1).isoformat(),
                ],
                "probability_matrix": [
                    {
                        "expected_rate_step": 0,
                        "probabilities": [0.7, 0.75],
                    },
                    {
                        "expected_rate_step": 25,
                        "probabilities": [0.3, 0.25],
                    },
                ],
            },
        ]
        mock_get_matrices.assert_called_once_with(
            target_date=self.test_date,
            central_banks=[],
        )

    @patch(
        "central_banks_overview.views.probability_matrix.get_central_bank_probability_matrices"
    )
    def test_get_probability_matrix_with_central_banks_filter(
        self, mock_get_matrices: MagicMock
    ) -> None:
        """
        GIVEN valid date and central banks filter
        WHEN getting central bank probability matrices
        THEN probability matrices for specified banks are returned
        """
        mock_get_matrices.return_value = [
            {
                "central_bank": CentralBankChoices.FRB,
                "meeting_dates": [date(year=2024, month=3, day=20)],
                "probability_matrix": [
                    {
                        "expected_rate_step": 0,
                        "probabilities": [0.8],
                    },
                ],
            }
        ]

        params: dict[str, str] = {
            "date": self.test_date.isoformat(),
            "central_banks": CentralBankChoices.FRB.value,
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "central_bank": CentralBankChoices.FRB.value,
                "meeting_dates": [date(year=2024, month=3, day=20).isoformat()],
                "probability_matrix": [
                    {
                        "expected_rate_step": 0,
                        "probabilities": [0.8],
                    },
                ],
            },
        ]
        mock_get_matrices.assert_called_once_with(
            target_date=self.test_date,
            central_banks=[CentralBankChoices.FRB],
        )

    @patch(
        "central_banks_overview.views.probability_matrix.get_central_bank_probability_matrices"
    )
    def test_get_probability_matrix_multiple_central_banks(
        self, mock_get_matrices: MagicMock
    ) -> None:
        """
        GIVEN valid date and multiple central banks
        WHEN getting central bank probability matrices
        THEN probability matrices for all specified banks are returned
        """
        mock_get_matrices.return_value = [
            {
                "central_bank": CentralBankChoices.FRB,
                "meeting_dates": [date(year=2024, month=3, day=20)],
                "probability_matrix": [
                    {
                        "expected_rate_step": 0,
                        "probabilities": [0.8],
                    },
                ],
            },
            {
                "central_bank": CentralBankChoices.ECB,
                "meeting_dates": [date(year=2024, month=4, day=15)],
                "probability_matrix": [
                    {
                        "expected_rate_step": 0,
                        "probabilities": [0.7],
                    },
                ],
            },
        ]

        params: dict[str, str] = {
            "date": self.test_date.isoformat(),
            "central_banks": f"{CentralBankChoices.FRB.value},{
                CentralBankChoices.ECB.value
            }",
        }
        response: Response = self.client.get(path=self.base_url, data=params)

        assert response.status_code == status.HTTP_200_OK
        assert response.json() == [
            {
                "central_bank": CentralBankChoices.FRB.value,
                "meeting_dates": [date(year=2024, month=3, day=20).isoformat()],
                "probability_matrix": [
                    {
                        "expected_rate_step": 0,
                        "probabilities": [0.8],
                    },
                ],
            },
            {
                "central_bank": CentralBankChoices.ECB.value,
                "meeting_dates": [date(year=2024, month=4, day=15).isoformat()],
                "probability_matrix": [
                    {
                        "expected_rate_step": 0,
                        "probabilities": [0.7],
                    },
                ],
            },
        ]
        mock_get_matrices.assert_called_once_with(
            target_date=self.test_date,
            central_banks=[CentralBankChoices.FRB, CentralBankChoices.ECB],
        )

    def test_get_probability_matrix_missing_date(self) -> None:
        """
        GIVEN request without date
        WHEN getting central bank probability matrices
        THEN a validation error is returned
        """
        response: Response = self.client.get(path=self.base_url)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == {
            "error_message": {"date": ["This field is required."]},
        }
