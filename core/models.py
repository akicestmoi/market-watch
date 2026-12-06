"""Shared base models and app-wide choices used by domain apps."""

from collections.abc import Sequence
from datetime import datetime
from typing import ClassVar, Self, TypeVar

from django.core.exceptions import ObjectDoesNotExist
from django.db import models
from django.db.models.enums import Choices
from django.db.models.fields.related import ForeignKey
from django.utils.translation import gettext_lazy as _
from rest_framework.exceptions import NotFound

# TypeVars must stay unannotated — `name: TypeVar = TypeVar(...)` makes pyright
# treat the name as the TypeVar class instead of a type variable.
ChoiceT = TypeVar(name="ChoiceT", bound=Choices)
_ModelT = TypeVar(name="_ModelT", bound="BaseModel")


class LocationChoices(models.TextChoices):
    """Shared location and region codes used across the app."""

    GLOBAL = "GLOBAL", _(message="Global")
    US = "US", _(message="United States")
    EU = "EU", _(message="Europe")
    DE = "DE", _(message="Germany")
    ES = "ES", _(message="Spain")
    IT = "IT", _(message="Italy")
    FR = "FR", _(message="France")
    JP = "JP", _(message="Japan")

    @classmethod
    def from_label(cls, label: str) -> LocationChoices:
        """Return the location choice matching the given display label."""
        return get_choice_from_label(choices=cls, label=label)

    @classmethod
    def ordered(cls) -> list[LocationChoices]:
        """Geographic locations in display order (excludes 'GLOBAL')."""
        order: list[str] = ["US", "EU", "FR", "JP", "DE", "ES", "IT"]
        return [cls[value] for value in order]

    @classmethod
    def main_coverage(cls) -> list[LocationChoices]:
        """Countries this app covers in depth: the United States, France, and Japan."""
        return [cls.US, cls.FR, cls.JP]

    @classmethod
    def get_values(cls) -> list[str]:
        """Stored location codes in 'ordered()' order."""
        return [member.value for member in cls.ordered()]

    @classmethod
    def get_main_coverage_values(cls) -> list[str]:
        """Stored codes for 'main_coverage()' locations."""
        return [member.value for member in cls.main_coverage()]

    @classmethod
    def get_labels(cls) -> list[str]:
        """Display labels in 'ordered()' order."""
        return get_choice_labels(choices=cls)

    @classmethod
    def ordered_choices(cls) -> list[tuple[str, str]]:
        """Django / DRF choices tuples for 'ordered()' locations (no 'GLOBAL')."""
        return [(member.value, str(member.label)) for member in cls.ordered()]

    @classmethod
    def main_coverage_choices(cls) -> list[tuple[str, str]]:
        """Django / DRF choices tuples for 'main_coverage()' locations."""
        return [(member.value, str(member.label)) for member in cls.main_coverage()]


class OperationOutcomeChoices(models.TextChoices):
    """How a unit of work finished (Celery return, ingest API, scheduled run)."""

    SUCCESS = "success", _(message="Success")
    PARTIAL = "partial", _(message="Partial")
    SKIPPED = "skipped", _(message="Skipped")
    ERROR = "error", _(message="Error")


def get_choice_from_label(choices: type[ChoiceT], label: str) -> ChoiceT:
    """Return the member of 'choices' whose display label matches 'label'."""
    for choice in choices:
        if str(choice.label) == label:
            return choice
    available: list[str] = [str(member.label) for member in choices]
    raise ValueError(
        f"Choice does not exist for label {label!r}, available labels: {available}"
    )


def get_choice_labels(choices: type[ChoiceT]) -> list[str]:
    """Display labels in 'ordered()' order when defined, else declaration order."""
    ordered_attr: object = getattr(choices, "ordered", None)
    if callable(ordered_attr):
        ordered_members_raw: object = ordered_attr()
        if isinstance(ordered_members_raw, Sequence) and not isinstance(
            ordered_members_raw, (str, bytes)
        ):
            labels: list[str] = []
            ordered_members: list[object] = list(
                # django-stubs: Choices.ordered() returns untyped Sequence in stubs.
                ordered_members_raw  # pyright: ignore[reportUnknownArgumentType]
            )
            for ordered_member_raw in ordered_members:
                if isinstance(ordered_member_raw, choices):
                    labels.append(str(ordered_member_raw.label))
            return labels
    return [str(choice.label) for choice in choices]


class BaseManager(models.Manager[_ModelT]):
    """Default manager for BaseModel subclasses."""

    def get(self, *args: object, **kwargs: object) -> _ModelT:
        """Get one model instance, raising DRF NotFound when it does not exist."""
        try:
            return super().get(*args, **kwargs)
        except ObjectDoesNotExist:
            raise NotFound(detail=f"No {self.model.__name__} found matching {kwargs}")


class BaseModel(models.Model):
    """Abstract base with created and modified timestamps for persisted records."""

    date_added: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        auto_now_add=True,
        help_text="UTC timestamp when this record was first created.",
    )
    last_modified: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        auto_now=True,
        help_text="UTC timestamp of the most recent save of this record.",
    )

    objects: ClassVar[BaseManager[Self]] = BaseManager()

    class Meta:
        """Base model metadata."""

        abstract: bool = True

    def convert_to_dict(
        self,
        remove_foreign_key: bool = False,
        remove_auto_fields: bool = True,
        remove_cache_fields: bool = True,
        remove_specific_fields: list[str] | None = None,
    ) -> dict[str, object]:  # Usage of dict: per-model TypedDicts not yet defined.
        """Return this instance as a plain dict of field names to values."""
        auto_fields: list[str] = ["id", "date_added", "last_modified"]
        cache_fields: list[str] = ["_prefetched_objects_cache", "_state"]
        fields_to_remove: list[str] = []

        if remove_cache_fields:
            fields_to_remove.extend(cache_fields)
        if remove_auto_fields:
            fields_to_remove.extend(auto_fields)
        if remove_foreign_key:
            foreign_key_list: list[str] = [
                field.name
                for field in self._meta.get_fields()
                if isinstance(field, ForeignKey)
            ]
            fields_to_remove.extend(
                [f"{foreign_key}_id" for foreign_key in foreign_key_list]
            )
        if remove_specific_fields:
            fields_to_remove.extend(remove_specific_fields)

        # Usage of dict: keys are Django model field names; values are serialized field values until per-model TypedDicts exist.
        model_as_dict: dict[str, object] = {
            key: value
            for key, value in self.__dict__.items()
            if key not in fields_to_remove
        }
        return model_as_dict


class BaseLogModel(BaseModel):
    """Abstract base for human-readable change logs tied to a parent record."""

    logs: models.TextField[str, str] = models.TextField(
        help_text="Human-readable change / ingest log for the related domain record.",
    )

    class Meta(BaseModel.Meta):
        """Base log model metadata (newest first)."""

        abstract: bool = True
        ordering: list[str] = ["-date_added"]
