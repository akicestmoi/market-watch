"""Tests for Redis-backed central-bank probability matrix caching."""

from datetime import UTC, date, datetime
from unittest.mock import MagicMock, patch

from django.test import TestCase

from central_banks_overview.models import (
    CentralBankChoices,
    StirFuturesModel,
    StirFuturesNameChoices,
    StirFuturesSourceChoices,
)
from central_banks_overview.services.cache import (
    _format_probability_matrix_cache_key,
    _get_cache_version_for_probability_matrix,
    build_probability_matrix_cache_fingerprint,
    bump_probability_matrix_cache,
    get_cached_probability_matrix,
    set_cached_probability_matrix,
)
from central_banks_overview.services.probability_inference.common import (
    CentralBankProbabilityMatrix,
    ProbabilitiesByStep,
)
from core.testing import MockRedis


class TestProbabilityMatrixCache(TestCase):
    """Tests for probability-matrix Redis helpers."""

    def setUp(self) -> None:
        """Create a STIR futures price used in fingerprint tests."""
        self.future_price: StirFuturesModel = StirFuturesModel.objects.create(
            central_bank=CentralBankChoices.ECB,
            short_name=StirFuturesNameChoices.ESTR3M,
            full_name="3 Month ESTR Futures",
            maturity="Z5",
            first_accrual_date=date(year=2025, month=12, day=17),
            last_accrual_date=date(year=2026, month=3, day=17),
            date=date(year=2025, month=12, day=15),
            price=97.5,
            source=StirFuturesSourceChoices.YAHOO,
        )

    def test_build_probability_matrix_cache_fingerprint_is_stable(self) -> None:
        """
        GIVEN the same bank, date, meetings, rate, and futures inputs
        WHEN building a cache fingerprint twice
        THEN both fingerprints match
        """
        meeting_dates: list[datetime] = [
            datetime(year=2026, month=1, day=22, hour=13, minute=15, tzinfo=UTC)
        ]
        first_fingerprint: str = build_probability_matrix_cache_fingerprint(
            central_bank=CentralBankChoices.ECB,
            target_date=date(year=2025, month=12, day=15),
            meeting_dates=meeting_dates,
            initial_base_rate=2.0,
            future_prices=[self.future_price],
        )
        second_fingerprint: str = build_probability_matrix_cache_fingerprint(
            central_bank=CentralBankChoices.ECB,
            target_date=date(year=2025, month=12, day=15),
            meeting_dates=meeting_dates,
            initial_base_rate=2.0,
            future_prices=[self.future_price],
        )
        assert first_fingerprint == second_fingerprint
        assert first_fingerprint.startswith("ECB|2025-12-15|")

    @patch("core.services.cache.get_redis_client")
    def test_format_probability_matrix_cache_key_includes_version(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN a fingerprint string and a Redis version stamp
        WHEN building a Redis key
        THEN the key includes the version and a digest
        """
        fake_redis: MockRedis = MockRedis()
        fake_redis.stored["central_banks_overview:probability_matrix:version"] = "7"
        mock_get_redis_client.return_value = fake_redis
        key: str = _format_probability_matrix_cache_key(
            fingerprint="ECB|2025-12-15|probe"
        )
        version: str = _get_cache_version_for_probability_matrix()
        assert version == "7"
        assert version in key
        assert key.startswith("central_banks_overview:probability_matrix:")
        # Fingerprint digest is a fixed 32-char hex suffix after the last ':'.
        assert len(key.split(":")[-1]) == 32

    @patch("core.services.cache.get_redis_client")
    def test_set_and_get_cached_probability_matrix(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN a Redis client that stores setex values
        WHEN setting then getting a probability matrix
        THEN the validated payload is returned
        """
        fake_redis: MockRedis = MockRedis()
        mock_get_redis_client.return_value = fake_redis
        payload: CentralBankProbabilityMatrix = CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.ECB,
            meeting_dates=[date(year=2026, month=1, day=22)],
            probability_matrix=[
                ProbabilitiesByStep(expected_rate_step=0, probabilities=[0.6]),
                ProbabilitiesByStep(expected_rate_step=-25, probabilities=[0.4]),
            ],
        )

        set_cached_probability_matrix(fingerprint="ecb-probe", payload=payload)
        result: CentralBankProbabilityMatrix | None = get_cached_probability_matrix(
            fingerprint="ecb-probe"
        )

        assert result == payload
        assert fake_redis.stored

    @patch("core.services.cache.get_redis_client")
    def test_bump_probability_matrix_cache_bumps_version_and_deletes_payloads(
        self, mock_get_redis_client: MagicMock
    ) -> None:
        """
        GIVEN a cached probability matrix payload
        WHEN bump_probability_matrix_cache runs
        THEN the version bumps and the payload key is deleted
        """
        fake_redis: MockRedis = MockRedis()
        mock_get_redis_client.return_value = fake_redis
        payload: CentralBankProbabilityMatrix = CentralBankProbabilityMatrix(
            central_bank=CentralBankChoices.ECB,
            meeting_dates=[date(year=2026, month=1, day=22)],
            probability_matrix=[
                ProbabilitiesByStep(expected_rate_step=0, probabilities=[0.6]),
                ProbabilitiesByStep(expected_rate_step=-25, probabilities=[0.4]),
            ],
        )
        set_cached_probability_matrix(fingerprint="ecb-probe", payload=payload)
        assert any(
            key.startswith("central_banks_overview:probability_matrix:")
            and not key.endswith(":version")
            for key in fake_redis.stored
        )

        bump_probability_matrix_cache()

        assert (
            fake_redis.stored.get("central_banks_overview:probability_matrix:version")
            == "1"
        )
        assert not any(
            key.startswith("central_banks_overview:probability_matrix:")
            and not key.endswith(":version")
            for key in fake_redis.stored
        )
