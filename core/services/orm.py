"""Shared ORM helpers: logged updates, upserts, and queryset dict conversion."""

from typing import TypeVar

from django.db import IntegrityError, transaction
from django.db.models import QuerySet
from rest_framework.exceptions import NotFound

from core.models import BaseLogModel, BaseModel

# TypeVars must stay unannotated — `name: TypeVar = TypeVar(...)` makes pyright
# treat the name as the TypeVar class instead of a type variable.
_ModelT = TypeVar(name="_ModelT", bound=BaseModel)
_LogModelT = TypeVar(name="_LogModelT", bound=BaseLogModel)


def _create_change_log(
    model_to_update: BaseModel,
    log_model: type[_LogModelT],
    update_logs: str,
) -> None:
    """Write one change log tied to 'model_to_update'."""
    fk_field: object = getattr(log_model, "fk_name", None)
    if fk_field is None:
        raise ValueError(f"{log_model.__name__} is missing fk_name.")
    if not isinstance(fk_field, str):
        raise ValueError(
            f"{log_model.__name__}.fk_name must be a str, got {type(fk_field)!r}."
        )
    # Usage of dict: FK field name varies by log model.
    log_kwargs: dict[str, object] = {
        fk_field: model_to_update,
        "logs": update_logs,
    }
    log_model.objects.create(**log_kwargs)


def update_with_logs(
    model_to_update: _ModelT,
    log_model: type[_LogModelT],
    # Usage of dict: field keys vary by model (abstract helper).
    updates: dict[str, object],
    logging_on_fields: list[str] | None = None,
    none_skip_fields: list[str] | None = None,
    enable_none_updates: bool = False,
) -> _ModelT:
    """Update an entity and create related log entries when fields change."""
    fields_to_log: list[str] = logging_on_fields or []
    fields_to_skip_none: list[str] = none_skip_fields or []

    if not fields_to_skip_none and not enable_none_updates:
        raise ValueError("Need to specify fields to skip or enable none updates.")

    if fields_to_skip_none:
        model_fields: list[str] = [
            field.name for field in model_to_update._meta.get_fields()
        ]
        if not all(field in model_fields for field in fields_to_skip_none):
            raise ValueError(f"Fields to skip must be in model: {model_fields}")

    update_logs: str = str(updates.get("logs") or "")
    has_changes: bool = False
    field_updates: list[tuple[str, object]] = [
        (key, value) for key, value in updates.items() if key != "logs"
    ]

    for field, new_value in field_updates:
        if field in fields_to_skip_none:
            existing_value: object = getattr(model_to_update, field, None)
            if existing_value is not None and new_value is None:
                return model_to_update

    for field, new_value in field_updates:
        old_value: object = getattr(model_to_update, field, None)
        if old_value != new_value:
            if enable_none_updates or new_value is not None:
                setattr(model_to_update, field, new_value)
                has_changes = True
                if field in fields_to_log:
                    update_logs += f" Updated {field} from {old_value} to {new_value}."

    if has_changes:
        model_to_update.save()
        _create_change_log(
            model_to_update=model_to_update,
            log_model=log_model,
            update_logs=update_logs,
        )

    return model_to_update


def upsert_with_logs(
    model: type[_ModelT],
    log_model: type[_LogModelT],
    # Usage of dict: lookup keys vary by model (abstract helper).
    lookup_kwargs: dict[str, object],
    # Usage of dict: field keys vary by model (abstract helper).
    updates: dict[str, object],
    logging_on_fields: list[str] | None = None,
    none_skip_fields: list[str] | None = None,
    enable_none_updates: bool = False,
) -> _ModelT:
    """Update an entity with logs when it exists, or create it when missing.

    Concurrent creates are safe when the model has a matching uniqueness
    constraint on 'lookup_kwargs': a lost race raises IntegrityError and
    returns the entity already written by the other process.
    """
    try:
        model_to_update: _ModelT = model.objects.get(**lookup_kwargs)
        return update_with_logs(
            model_to_update=model_to_update,
            log_model=log_model,
            updates=updates,
            logging_on_fields=logging_on_fields,
            none_skip_fields=none_skip_fields,
            enable_none_updates=enable_none_updates,
        )
    except NotFound:
        # BaseManager.get maps a missing row to DRF NotFound.
        # Usage of dict: merged create kwargs vary by model.
        create_data: dict[str, object] = {
            **lookup_kwargs,
            **{k: v for k, v in updates.items() if k != "logs"},
        }
        try:
            with transaction.atomic():
                return model.objects.create(**create_data)
        except IntegrityError:
            # Another process won the insert — leave their entity unchanged.
            return model.objects.get(**lookup_kwargs)


# Usage of dict: wraps convert_to_dict until per-model TypedDicts exist.
def convert_query_to_dictionary_list(
    queryset: QuerySet[_ModelT],
    remove_foreign_key: bool = False,
    remove_auto_fields: bool = True,
    remove_cache_fields: bool = True,
    remove_specific_fields: list[str] | None = None,
    # Usage of dict: list of ORM row dicts keyed by model field names for bulk operations.
) -> list[dict[str, object]]:
    """Convert a queryset into a list of plain field dictionaries."""
    return [
        model_instance.convert_to_dict(
            remove_foreign_key=remove_foreign_key,
            remove_auto_fields=remove_auto_fields,
            remove_cache_fields=remove_cache_fields,
            remove_specific_fields=remove_specific_fields,
        )
        for model_instance in queryset
    ]
