"""Shared DRF serializer bases typed for djangorestframework-stubs."""

from collections.abc import Mapping, Sequence
from typing import TypeVar

from django.db import models
from rest_framework import serializers

# Usage of dict: DRF serializer instance/validated payload keys vary by serializer.
type SerializerData = dict[str, object]
# One object, a mapping payload, or a sequence when constructed with many=True
# (TypedDict rows, model instances, or QuerySets of either).
type SerializerInstance = Mapping[str, object] | Sequence[object] | object

# TypeVars must stay unannotated — `name: TypeVar = TypeVar(...)` makes pyright
# treat the name as the TypeVar class instead of a type variable.
_SerializerModelT = TypeVar(name="_SerializerModelT")


class APISerializer(serializers.Serializer[SerializerInstance]):
    """Project 'Serializer' with the shared stubs type parameter."""


class APIListSerializer(serializers.ListSerializer[list[SerializerData]]):
    """Project 'ListSerializer' with the shared stubs type parameter."""


class APIModelSerializer(serializers.ModelSerializer[models.Model]):
    """Project 'ModelSerializer' bound to Django 'Model' for OpenAPI helpers."""


def get_serializer_payload(
    serializer: serializers.BaseSerializer[_SerializerModelT],
) -> SerializerInstance:
    """Return '.data' with a project type (DRF stubs leave ReturnDict untyped)."""
    # djangorestframework-stubs: Serializer.data is ReturnDict/ReturnList without
    # djangorestframework-stubs: Serializer.data is ReturnDict without type args; no published stub types payload keys for our serializers.
    return serializer.data  # pyright: ignore[reportUnknownMemberType, reportReturnType]
