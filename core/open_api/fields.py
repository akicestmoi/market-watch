"""Shared DRF request serializer fields used across apps."""

from collections.abc import Sequence

from rest_framework import serializers
from rest_framework.fields import CharField, ChoiceField, IntegerField


class CommaSeparatedChoiceField(
    serializers.Field[list[object] | None, str, list[object] | None, object]
):
    """CSV query value; each token validated via 'ChoiceField'.

    Pass 'enum_class' (e.g. a Django 'TextChoices') to wrap each validated
    value as that enum member; otherwise raw choice values are returned.
    """

    def __init__(
        self,
        choices: Sequence[tuple[str, object] | str],
        *,
        enum_class: type | None = None,
        required: bool | None = None,
        allow_blank: bool = False,
        allow_null: bool = False,
    ) -> None:
        """Initialize with 'ChoiceField'-compatible 'choices'."""
        self.choice_field: ChoiceField = serializers.ChoiceField(choices=choices)
        self.enum_class = enum_class
        self._string_field: CharField = serializers.CharField(
            allow_blank=allow_blank,
            required=required,
            allow_null=allow_null,
        )
        # djangorestframework-stubs: Field.__init__ embeds Field[Unknown, ...]; no tighter stub.
        super().__init__(  # pyright: ignore[reportUnknownMemberType]
            required=required,
            allow_null=allow_null,
        )

    def to_internal_value(self, data: str) -> list[object] | None:
        """Split on commas and validate each token against 'choices'."""
        value: str = self._string_field.to_internal_value(data)
        if not value or not value.strip():
            return None
        items: list[object] = []
        for token in value.split(sep=","):
            stripped_token: str = token.strip()
            if not stripped_token:
                continue
            # djangorestframework-stubs: ChoiceField.to_internal_value choices are untyped in stubs.
            validated: object = self.choice_field.to_internal_value(  # pyright: ignore[reportUnknownMemberType]
                data=stripped_token
            )
            if self.enum_class is not None:
                validated = self.enum_class(validated)
            items.append(validated)
        return items or None


class CommaSeparatedIntegerField(
    serializers.Field[list[int] | None, str, list[int] | None, object]
):
    """CSV of integers (e.g. ids or month numbers)."""

    def __init__(
        self,
        *,
        min_value: int | None = None,
        max_value: int | None = None,
        required: bool | None = None,
        allow_blank: bool = False,
        allow_null: bool = False,
    ) -> None:
        """Initialize with optional min/max bounds per token."""
        self.min_value = min_value
        self.max_value = max_value
        self.integer_field: IntegerField = serializers.IntegerField()
        self._string_field: CharField = serializers.CharField(
            allow_blank=allow_blank,
            required=required,
            allow_null=allow_null,
        )
        # djangorestframework-stubs: Field.__init__ embeds Field[Unknown, ...]; no tighter stub.
        super().__init__(  # pyright: ignore[reportUnknownMemberType]
            required=required,
            allow_null=allow_null,
        )

    def to_internal_value(self, data: str) -> list[int] | None:
        """Split on commas and validate each token as an integer."""
        value: str = self._string_field.to_internal_value(data)
        if not value or not value.strip():
            return None
        items: list[int] = []
        for token in value.split(sep=","):
            stripped_token: str = token.strip()
            if not stripped_token:
                continue
            number: int = self.integer_field.to_internal_value(data=stripped_token)
            if self.min_value is not None and number < self.min_value:
                raise serializers.ValidationError(
                    detail=f"Ensure this value is greater than or equal to {self.min_value}."
                )
            if self.max_value is not None and number > self.max_value:
                raise serializers.ValidationError(
                    detail=f"Ensure this value is less than or equal to {self.max_value}."
                )
            items.append(number)
        return items or None
