# SPDX-FileCopyrightText: 2026 Stichting Health-RI
#
# SPDX-License-Identifier: AGPL-3.0-only
"""
The fields of a harvested package that its schema does not have.

CKAN ignores a field that the schema does not know, but it refuses a package with a list of dicts in one (such
as ``contact`` or ``creator``): the whole create fails with ``The input field ... was not expected``. A FAIR
data point may describe a dataset series with more than the model of the series has, so such a field is left
out of the package, and the series is imported without it.
"""
from __future__ import annotations

import logging
from typing import Any

from ckan.logic.schema import default_update_package_schema
from ckan.plugins import toolkit

log = logging.getLogger(__name__)


def _schema_field_names(package_type: str) -> set[str] | None:
    """The names of the fields the schema of this package type has, or None when it cannot be asked.

    None means that the extension that knows the schema is not installed, has none for this type, or did not
    answer: the package is left as it is then, as before.
    """
    try:
        action = toolkit.get_action("scheming_dataset_schema_show")
    except Exception as error:  # not registered (no scheming), or no CKAN application to ask
        log.debug("Cannot ask for the schema of %s: %s", package_type, error)
        return None
    try:
        schema = action({"ignore_auth": True}, {"type": package_type})
    except toolkit.ObjectNotFound:  # no schema of this type
        return None
    except Exception as error:
        log.warning("Could not read the schema of %s, its fields are not checked: %s", package_type, error)
        return None

    fields = schema.get("dataset_fields") if isinstance(schema, dict) else None
    if not isinstance(fields, list):
        return None
    return {field["field_name"] for field in fields if isinstance(field, dict) and field.get("field_name")}


def _is_structured(value: Any) -> bool:
    """A list that holds a dict: what CKAN refuses when the schema has no field for it.

    A plain value, a list of them or a dict (a text per language) is ignored by CKAN, so it is left as it is.
    """
    return isinstance(value, list) and any(isinstance(item, dict) for item in value)


def drop_fields_not_in_the_schema(package_dict: dict, package_type: str) -> list[str]:
    """Remove the fields that hold a list of dicts and that the schema of the package type does not have.

    Returns the names of the fields removed, sorted. The fields of CKAN itself (tags, extras, resources, ...)
    are never removed.
    """
    known = _schema_field_names(package_type)
    if known is None:
        return []
    known |= set(default_update_package_schema())

    dropped = sorted(key for key, value in package_dict.items() if key not in known and _is_structured(value))
    for key in dropped:
        del package_dict[key]
    if dropped:
        log.info(
            "The schema of %s has no field for %s: left out of %s",
            package_type,
            ", ".join(dropped),
            package_dict.get("title") or package_dict.get("name") or "the package",
        )
    return dropped
