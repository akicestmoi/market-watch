"""drf-spectacular postprocessing hooks for Market Watch OpenAPI schemas."""

import inspect
from collections.abc import Mapping
from enum import Enum

from django.db.models import Choices
from drf_spectacular.drainage import warn
from drf_spectacular.generators import SchemaGenerator
from drf_spectacular.plumbing import ResolvedComponent, deep_import_string, safe_ref
from drf_spectacular.settings import spectacular_settings
from pydantic import TypeAdapter, ValidationError

# Usage of dict: one OpenAPI JSON object after isinstance(dict) / TypeAdapter narrowing.
type OpenApiJsonObject = dict[str, "OpenApiJsonValue"]
type OpenApiJsonValue = (
    str
    | int
    | float
    | bool
    | None
    | list["OpenApiJsonValue"]
    # Usage of dict: recursive OpenAPI JSON objects.
    | dict[str, "OpenApiJsonValue"]
)

_OPENAPI_JSON_OBJECT_ADAPTER: TypeAdapter[OpenApiJsonObject] = TypeAdapter[
    OpenApiJsonObject
](type=OpenApiJsonObject)
_CHOICE_SEQUENCE_ADAPTER: TypeAdapter[list[str | tuple[str, str]]] = TypeAdapter[
    list[str | tuple[str, str]]
](type=list[str | tuple[str, str]])


def _get_openapi_json_object(value: object) -> OpenApiJsonObject | None:
    """Validate a loose object as an OpenAPI JSON object, or return None."""
    try:
        return _OPENAPI_JSON_OBJECT_ADAPTER.validate_python(value)
    except ValidationError:
        return None


def _list_choice_values_from_sequence(resolved: object) -> list[str]:
    """Collect non-blank choice values from a plain sequence override."""
    try:
        validated_choices: list[str | tuple[str, str]] = (
            _CHOICE_SEQUENCE_ADAPTER.validate_python(resolved)
        )
    except ValidationError:
        return []
    choice_values: list[str] = []
    for choice in validated_choices:
        if isinstance(choice, str):
            if choice != "":
                choice_values.append(choice)
            continue
        value: str = choice[0]
        if value != "":
            choice_values.append(value)
    return choice_values


def _list_choice_values_from_text_choices(choices_class: type[Choices]) -> list[str]:
    """Collect non-blank values from a Django 'TextChoices' / 'Choices' class."""
    choice_values: list[str] = []
    for value, _label in choices_class.choices:
        if value not in ("", None):
            choice_values.append(str(value))
    return choice_values


def _list_choice_values(choices: object) -> list[str]:
    """Resolve an ENUM_NAME_OVERRIDES value into non-blank choice values."""
    resolved: object = choices
    if isinstance(resolved, str):
        resolved = deep_import_string(string=resolved)
    if not resolved:
        return []
    if inspect.isclass(resolved) and issubclass(resolved, Choices):
        return _list_choice_values_from_text_choices(choices_class=resolved)
    if inspect.isclass(resolved) and issubclass(resolved, Enum):
        return [
            str(member.value) for member in resolved if member.value not in ("", None)
        ]
    if callable(resolved) and not inspect.isclass(resolved):
        resolved = resolved()
    return _list_choice_values_from_sequence(resolved=resolved)


def _get_enum_name_by_values() -> dict[frozenset[str], str]:
    """Map choice-value sets from ENUM_NAME_OVERRIDES to their OpenAPI names."""
    enum_name_by_values: dict[frozenset[str], str] = {}
    # Usage of dict: keys are override display names; values are import paths / lists.
    overrides: Mapping[str, object] = spectacular_settings.ENUM_NAME_OVERRIDES
    for enum_name, choices in overrides.items():
        choice_values: list[str] = _list_choice_values(choices=choices)
        if not choice_values:
            warn(
                f"unable to load choice override for {enum_name} from "
                "ENUM_NAME_OVERRIDES. please check module path string.",
            )
            continue
        enum_name_by_values[frozenset(choice_values)] = enum_name
    return enum_name_by_values


def _get_named_enum_ref_schema(
    *,
    enum_values: list[OpenApiJsonValue],
    schema_type: OpenApiJsonValue,
    enum_name_by_values: dict[frozenset[str], str],
    generator: SchemaGenerator,
) -> OpenApiJsonObject | None:
    """Build a `$ref` schema for a named enum component when values match an override."""
    filtered_enum_values: list[OpenApiJsonValue] = [
        value for value in enum_values if value not in ("", None)
    ]
    if not filtered_enum_values:
        return None
    choice_values: frozenset[str] = frozenset(
        str(value) for value in filtered_enum_values
    )
    enum_name: str | None = enum_name_by_values.get(choice_values)
    if enum_name is None:
        return None

    enum_schema: OpenApiJsonObject = {
        "type": schema_type,
        "enum": filtered_enum_values,
    }
    component: ResolvedComponent = ResolvedComponent(
        name=enum_name,
        type=ResolvedComponent.SCHEMA,
        schema=enum_schema,
        object=enum_name,
    )
    generator.registry.register_on_missing(component=component)
    return _get_openapi_json_object(value=safe_ref(schema=component.ref))


def _rewrite_parameter_enum_schema(
    *,
    parameter: OpenApiJsonObject,
    enum_name_by_values: dict[frozenset[str], str],
    generator: SchemaGenerator,
) -> None:
    """Rewrite one OpenAPI parameter's inlined enum to a named `$ref`, when known."""
    schema_raw: OpenApiJsonValue | None = parameter.get("schema")
    if not isinstance(schema_raw, dict):
        return
    schema: OpenApiJsonObject = schema_raw
    enum_values_raw: OpenApiJsonValue | None = schema.get("enum")
    if not isinstance(enum_values_raw, list):
        return
    schema_type: OpenApiJsonValue = schema.get("type", "string")
    ref_schema: OpenApiJsonObject | None = _get_named_enum_ref_schema(
        enum_values=enum_values_raw,
        schema_type=schema_type,
        enum_name_by_values=enum_name_by_values,
        generator=generator,
    )
    if ref_schema is None:
        return
    parameter["schema"] = ref_schema


def postprocess_parameter_enum_names(
    result: dict[str, object],
    generator: SchemaGenerator,
    **kwargs: object,
) -> dict[str, object]:
    """
    Point path/query/header parameter enums at ENUM_NAME_OVERRIDES components.

    spectacular's built-in enum hook only rewrites enums inside component
    schemas. Query and path parameters stay inlined; this hook applies the same
    pretty names there by matching on choice values.
    """
    del kwargs
    enum_name_by_values: dict[frozenset[str], str] = _get_enum_name_by_values()
    # Validate once so nested dict/list narrowing stays typed; mutate that tree,
    # then write it back onto the spectacular result.
    paths: OpenApiJsonObject | None = _get_openapi_json_object(
        value=result.get("paths", {}),
    )
    if paths is None:
        return result

    for path_item_raw in paths.values():
        if not isinstance(path_item_raw, dict):
            continue
        path_item: OpenApiJsonObject = path_item_raw
        for operation_raw in path_item.values():
            if not isinstance(operation_raw, dict):
                continue
            operation: OpenApiJsonObject = operation_raw
            parameters_raw: OpenApiJsonValue | None = operation.get("parameters")
            if not isinstance(parameters_raw, list):
                continue
            for parameter_raw in parameters_raw:
                if not isinstance(parameter_raw, dict):
                    continue
                parameter: OpenApiJsonObject = parameter_raw
                _rewrite_parameter_enum_schema(
                    parameter=parameter,
                    enum_name_by_values=enum_name_by_values,
                    generator=generator,
                )

    result["paths"] = paths

    # drf-spectacular: ComponentRegistry.build has incomplete published stubs.
    built_components: object = generator.registry.build(  # pyright: ignore[reportUnknownMemberType]
        extra_components=spectacular_settings.APPEND_COMPONENTS,
    )
    components: OpenApiJsonObject | None = _get_openapi_json_object(
        value=built_components,
    )
    if components is not None:
        result["components"] = components
    return result
