# SPDX-FileCopyrightText: 2026 Stichting Health-RI
#
# SPDX-License-Identifier: AGPL-3.0-only

import logging

import pytest

from ckanext.fairdatapoint import schema_fields
from ckanext.fairdatapoint.schema_fields import drop_fields_not_in_the_schema

SERIES_SCHEMA = {
    "dataset_fields": [
        {"field_name": "title_translated"},
        {"field_name": "contact", "repeating_subfields": [{"field_name": "name"}, {"field_name": "email"}]},
        {"field_name": "publisher", "repeating_subfields": [{"field_name": "name"}]},
    ]
}


@pytest.fixture
def schema(mocker):
    """The schema scheming serves for a series."""
    action = mocker.MagicMock(return_value=SERIES_SCHEMA)
    mocker.patch.object(schema_fields.toolkit, "get_action", return_value=action)
    return action


def series():
    return {
        "type": "dataset_series",
        "name": "a-series",
        "title": "A series",
        "title_translated": {"en": "A series"},
        "owner_org": "an-org",
        "tags": [{"name": "t"}],
        "extras": [{"key": "guid", "value": "g"}],
        "resources": [],
        "contact": [{"name": "Someone", "email": "someone@example.org"}],
        "creator": [{"name": "A creator"}],
        "theme": ["http://example.org/theme"],
        "access_rights": {"uri": "http://example.org/rights"},
        "version_notes": "a plain text",
    }


def test_a_list_of_dicts_the_schema_does_not_have_is_dropped(schema):
    package = series()

    dropped = drop_fields_not_in_the_schema(package, "dataset_series")

    assert "creator" not in package
    assert dropped == ["creator"]
    schema.assert_called_once_with({"ignore_auth": True}, {"type": "dataset_series"})


def test_the_fields_of_the_schema_and_of_a_package_are_kept(schema):
    package = series()

    drop_fields_not_in_the_schema(package, "dataset_series")

    for key in ("type", "name", "title", "title_translated", "owner_org", "tags", "extras", "resources",
                "contact", "version_notes"):
        assert key in package


def test_a_field_that_is_not_a_list_of_dicts_is_left_to_ckan(schema):
    """CKAN ignores such a field when the schema does not have it, so it is not touched or reported."""
    package = series()

    dropped = drop_fields_not_in_the_schema(package, "dataset_series")

    assert package["theme"] == ["http://example.org/theme"]
    assert package["access_rights"] == {"uri": "http://example.org/rights"}
    assert dropped == ["creator"]


def test_a_schema_that_cannot_be_read_changes_nothing(mocker):
    mocker.patch.object(schema_fields.toolkit, "get_action", side_effect=KeyError("scheming_dataset_schema_show"))
    package = series()

    assert drop_fields_not_in_the_schema(package, "dataset_series") == []
    assert package == series()


def test_a_type_without_a_schema_changes_nothing(mocker):
    action = mocker.MagicMock(side_effect=schema_fields.toolkit.ObjectNotFound())
    mocker.patch.object(schema_fields.toolkit, "get_action", return_value=action)
    package = series()

    assert drop_fields_not_in_the_schema(package, "dataset_series") == []
    assert package == series()


def test_what_is_dropped_is_said(schema, caplog):
    with caplog.at_level(logging.INFO, logger="ckanext.fairdatapoint.schema_fields"):
        drop_fields_not_in_the_schema(series(), "dataset_series")

    assert "creator" in caplog.text
    assert "dataset_series" in caplog.text
