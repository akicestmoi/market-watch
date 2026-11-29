"""Tests for market_analysis models."""

from datetime import date

from django.db.models.fields import DateField
from django.test import TestCase

from market_analysis.models import DailyRecapModel


def _recap_kwargs(**overrides: object) -> dict[str, object]:
    """Build DailyRecapModel create kwargs with optional overrides."""
    # Usage of dict: optional Django create() overrides for recap fixtures.
    base: dict[str, object] = {
        "reporting_date": date(year=2024, month=1, day=2),
        "title": "t",
        "main_summary": "main",
        "us_summary": "us",
        "eur_summary": "eur",
        "jp_summary": "jp",
        "additional_summary": "extra",
        "source_urls": [],
        "model_name": "gpt-6-luna",
        "prompt_version": "market_analysis.v1",
    }
    base.update(overrides)
    return base


class RecapUniquenessTests(TestCase):
    """Tests for DailyRecap uniqueness constraints."""

    def test_reporting_date_is_unique(self) -> None:
        """
        GIVEN DailyRecapModel
        WHEN inspecting reporting_date
        THEN the field is marked unique (avoids a deliberate failed INSERT
            that would spam Postgres ERROR logs)
        """
        reporting_date_field = DailyRecapModel._meta.get_field(
            field_name="reporting_date"
        )
        assert isinstance(reporting_date_field, DateField)
        assert reporting_date_field.unique is True

    def test_update_or_create_overwrites_same_date(self) -> None:
        """
        GIVEN a DailyRecap already exists for a reporting date
        WHEN update_or_create is called for the same date with new fields
        THEN the existing DailyRecap is updated and only one remains
        """
        DailyRecapModel.objects.create(
            **_recap_kwargs(title="old", main_summary="old body")
        )
        recap, created = DailyRecapModel.objects.update_or_create(
            reporting_date=date(year=2024, month=1, day=2),
            defaults={
                "title": "new",
                "main_summary": "new body",
                "us_summary": "us new",
                "eur_summary": "eur new",
                "jp_summary": "jp new",
                "additional_summary": "extra new",
                "source_urls": ["https://example.com"],
                "model_name": "gpt-6-luna",
                "prompt_version": "market_analysis.v1",
            },
        )
        assert created is False
        assert recap.title == "new"
        assert recap.main_summary == "new body"
        assert (
            DailyRecapModel.objects.filter(
                reporting_date=date(year=2024, month=1, day=2)
            ).count()
            == 1
        )
