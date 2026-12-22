# SPDX-FileCopyrightText: 2026 Health-RI
#
# SPDX-License-Identifier: Apache-2.0

"""
A source that sets ``"drop_invalid_values": true`` imports a new dataset or distribution that holds a value CKAN
rejects without that value. Each dropped value is saved as an error of the harvest object as soon as the value is
dropped (ckanext-harvest has no warning level), so that a later step of the import failing does not take it along.
Without the setting, and for an update whatever the setting, the object fails and what is stored stays as it was.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from ckan.plugins import toolkit
from ckanext.dcat.metadata_profiles import MetadataProfileError

from ckanext.fairdatapoint.harvesters.civity_harvester import (
    CivityHarvester,
    HarvestSourceConfigError,
    drops_invalid_values,
)

MODULE = "ckanext.fairdatapoint.harvesters.civity_harvester"
CONVERTER_MODULE = "ckanext.fairdatapoint.harvesters.domain.fair_data_point_record_to_package_converter"
DATASET = "dataset=https://fdp.example.org/dataset/1"
DATASERIES = "dataseries=https://fdp.example.org/series/1"
# the message of a dropped value names the property and the reason: <dataset> | <kind> <name> | property <field> | <reason>
BAD_NUMBER = "property number_of_records | Invalid integer (value lots)"
DROPS = '{"drop_invalid_values": true}'


class _MinimalHarvester(CivityHarvester):
    #: what the converter hands the import; None means the record holds nothing
    package = None
    profile_error = None

    def setup_record_provider(self, harvest_url, harvest_config_dict):
        pass

    def setup_record_to_package_converter(self, harvest_url, harvest_config_dict):
        if self.profile_error:
            raise self.profile_error
        self.record_to_package_converter = MagicMock()
        self.record_to_package_converter.record_to_package.side_effect = lambda *a, **k: (
            dict(self.package, resources=[dict(r) for r in self.package["resources"]]) if self.package else None
        )

    @staticmethod
    def _get_user_name():
        return "test-user"


def _rejects_a_bad_number(created, returns=lambda data: data.get("id")):
    """An action that fails on number_of_records until it is dropped."""

    def action(context, data):
        if "number_of_records" in data:
            raise toolkit.ValidationError({"number_of_records": ["Invalid integer"]})
        created.append(dict(data))
        return returns(data)

    return action


@pytest.fixture
def harvester():
    # A harvester is a singleton plugin: the same instance comes back, so what a test sets on it is taken
    # off again, and the mock of the error saving is on the class for as long as the test runs.
    instance = _MinimalHarvester()
    with patch.object(_MinimalHarvester, "_save_object_error"):
        yield instance
    for name in ("package", "profile_error"):
        vars(instance).pop(name, None)


def _patch_get_action(action):
    return patch(f"{MODULE}.toolkit.get_action", return_value=action)


def _patch_session():
    return patch(f"{MODULE}.model.Session")


def _harvest_object(guid=DATASET, status="new", content="<rdf/>", config=None, package_id=None):
    return MagicMock(
        id="object-1",
        guid=guid,
        content=content,
        package_id=package_id,
        extras=[SimpleNamespace(key="status", value=status)],
        source=SimpleNamespace(id="source-1", url="https://fdp.example.org", config=config),
    )


def _import(harvester, harvest_object, actions):
    """Run import_stage with the CKAN actions given by name, and no database."""
    with patch(f"{MODULE}.model") as model, patch(f"{MODULE}.start_run"), patch(
        f"{MODULE}.toolkit.get_action", side_effect=lambda name: actions[name]
    ), patch.object(CivityHarvester, "_find_package_to_adopt", return_value=None):
        model.Package.get.return_value = SimpleNamespace(owner_org="org", name="stored-name")
        return harvester.import_stage(harvest_object)


def _saved_messages(harvester):
    return [call.args[0] for call in harvester._save_object_error.call_args_list]


def test_a_dataset_with_an_invalid_value_is_created_without_it(harvester):
    created = []
    package = {"id": "pkg-id", "name": "n", "title": "T", "number_of_records": "lots"}

    with _patch_get_action(_rejects_a_bad_number(created)), _patch_session():
        result = harvester._create_or_update_package(
            package, "create", {"user": "u"}, MagicMock(), drop_invalid_values=True
        )

    assert result == "pkg-id"
    assert created == [{"id": "pkg-id", "name": "n", "title": "T"}]


def test_a_dataset_with_an_invalid_value_is_rejected_unless_the_source_asks_otherwise(harvester):
    created = []
    package = {"id": "pkg-id", "name": "n", "title": "T", "number_of_records": "lots"}

    with _patch_get_action(_rejects_a_bad_number(created)), _patch_session():
        result = harvester._create_or_update_package(package, "create", {"user": "u"}, MagicMock())

    assert result is None
    assert created == []
    assert "Error in [create] for package [T]" in _saved_messages(harvester)[-1]
    assert "number_of_records" in package


def test_an_update_is_never_stored_without_a_value_so_the_stored_one_stays(harvester):
    # Whatever the source says: dropping on an update would take the value the dataset has away
    created = []
    package = {"id": "pkg-id", "name": "n", "title": "T", "number_of_records": "lots"}

    with _patch_get_action(_rejects_a_bad_number(created)), _patch_session():
        result = harvester._create_or_update_package(package, "update", {"user": "u"}, MagicMock())

    assert result is None
    assert created == []
    assert "Error in [update] for package [T]" in _saved_messages(harvester)[-1]


def test_the_dropped_value_is_saved_as_an_error_at_once(harvester):
    harvest_object = MagicMock()
    package = {"id": "pkg-id", "name": "n", "title": "T", "number_of_records": "lots"}

    with _patch_get_action(_rejects_a_bad_number([])), _patch_session():
        harvester._create_or_update_package(
            package, "create", {"user": "u"}, harvest_object, drop_invalid_values=True
        )

    message, saved_for, stage = harvester._save_object_error.call_args[0]
    assert BAD_NUMBER in message and saved_for is harvest_object and stage == "Import"


def test_the_harvest_object_bookkeeping_is_redone_before_the_retry_of_a_create(harvester):
    harvest_object = MagicMock()
    package = {"id": "pkg-id", "name": "n", "title": "T", "number_of_records": "lots"}

    with _patch_get_action(_rejects_a_bad_number([])), _patch_session():
        harvester._create_or_update_package(
            package, "create", {"user": "u"}, harvest_object, drop_invalid_values=True
        )

    # once before the create, once again before the retry
    assert harvest_object.add.call_count == 2
    assert harvest_object.package_id == "pkg-id"


def test_a_dataset_that_cannot_be_helped_by_dropping_a_value_is_reported_as_before(harvester):
    def always_fails(context, data):
        raise toolkit.ValidationError({"notes_translated": ["Missing value"]})

    package = {"id": "pkg-id", "name": "n", "title": "T"}

    with _patch_get_action(always_fails), _patch_session():
        result = harvester._create_or_update_package(
            package, "create", {"user": "u"}, MagicMock(), drop_invalid_values=True
        )

    assert result is None
    harvester._save_object_error.assert_called_once()


def test_a_dataset_that_still_fails_once_the_value_is_dropped_is_reported(harvester):
    def fails_on_two_things(context, data):
        errors = {"notes_translated": ["Missing value"]}
        if "number_of_records" in data:
            errors["number_of_records"] = ["Invalid integer"]
        raise toolkit.ValidationError(errors)

    package = {"id": "pkg-id", "name": "n", "title": "T", "number_of_records": "lots"}

    with _patch_get_action(fails_on_two_things), _patch_session():
        result = harvester._create_or_update_package(
            package, "create", {"user": "u"}, MagicMock(), drop_invalid_values=True
        )

    assert result is None
    # nothing was stored, and the failure is what the object reports
    assert "Error in [create] for package [T]" in _saved_messages(harvester)[-1]


def test_a_resource_with_an_invalid_value_is_created_without_it_and_the_resource_is_named(harvester):
    created = []
    resource = {"name": "Extract", "number_of_records": "lots"}

    with _patch_get_action(_rejects_a_bad_number(created, returns=lambda data: dict(data))):
        ok = harvester._create_resources(
            [resource], "pkg-id", "T", {"user": "u"}, MagicMock(), drop_invalid_values=True
        )

    assert ok is True
    assert created == [{"name": "Extract", "package_id": "pkg-id"}]
    assert "distribution Extract | " + BAD_NUMBER in harvester._save_object_error.call_args[0][0]


def test_a_resource_with_an_invalid_value_fails_the_import_unless_the_source_asks_otherwise(harvester):
    created = []
    resource = {"name": "Extract", "number_of_records": "lots"}

    with _patch_get_action(_rejects_a_bad_number(created, returns=lambda data: dict(data))):
        ok = harvester._create_resources([resource], "pkg-id", "T", {"user": "u"}, MagicMock())

    assert ok is False
    assert created == []
    assert "Error creating resource [T]" in harvester._save_object_error.call_args[0][0]


def test_a_resource_without_a_name_is_named_by_its_id(harvester):
    resource = {"id": "res-1", "number_of_records": "lots"}

    with _patch_get_action(_rejects_a_bad_number([], returns=lambda data: dict(data))):
        harvester._create_resources([resource], "pkg-id", "T", {"user": "u"}, MagicMock(), drop_invalid_values=True)

    assert "distribution res-1 | " + BAD_NUMBER in harvester._save_object_error.call_args[0][0]


def test_a_resource_that_still_fails_fails_the_import_of_its_dataset(harvester):
    def always_fails(context, data):
        raise toolkit.ValidationError({"url": ["Not a URL"]})

    with _patch_get_action(always_fails):
        ok = harvester._create_resources([{"name": "Extract"}], "pkg-id", "T", {"user": "u"}, MagicMock())

    assert ok is False
    assert "Error creating resource [T]" in harvester._save_object_error.call_args[0][0]


class TestImportStageKeepsTheWarnings:
    """The package is committed before its resources are: what went wrong with it must be saved by then."""

    @staticmethod
    def with_bad_number(harvester, guid=DATASET):
        harvester.package = {
            "id": "pkg-id", "name": "n", "title": "T", "number_of_records": "lots", "resources": [{"name": "R"}],
        }
        return _harvest_object(guid=guid, config=DROPS)

    def test_a_dropped_value_is_reported_when_a_resource_then_fails(self, harvester):
        def resource_fails(context, data):
            raise toolkit.ValidationError({"url": ["Not a URL"]})

        result = _import(
            harvester,
            self.with_bad_number(harvester),
            {"package_create": _rejects_a_bad_number([]), "resource_create": resource_fails},
        )

        messages = _saved_messages(harvester)
        assert result is False
        assert any(BAD_NUMBER in message for message in messages)
        assert any("Error creating resource" in message for message in messages)

    def test_a_dropped_value_is_reported_when_a_resource_raises(self, harvester):
        def resource_raises(context, data):
            raise toolkit.ObjectNotFound("gone")

        # The object fails and says why; an exception out of the stage would be redelivered and say nothing
        result = _import(
            harvester,
            self.with_bad_number(harvester),
            {"package_create": _rejects_a_bad_number([]), "resource_create": resource_raises},
        )

        messages = _saved_messages(harvester)
        assert result is False
        assert any(BAD_NUMBER in message for message in messages)
        assert any("Unexpected error creating resource [R]" in message and "gone" in message for message in messages)

    def test_a_resource_that_raises_does_not_stop_the_resources_after_it(self, harvester):
        created = []

        def second_only(context, data):
            if data["name"] == "first":
                raise RuntimeError("boom")
            created.append(data["name"])
            return dict(data)

        with _patch_get_action(second_only), _patch_session() as session:
            ok = harvester._create_resources(
                [{"name": "first"}, {"name": "second"}], "pkg-id", "T", {"user": "u"}, MagicMock()
            )

        assert ok is False
        assert created == ["second"]
        # a failed flush leaves the session aborted: it is rolled back before the error is saved
        session.rollback.assert_called_once_with()
        assert "Unexpected error creating resource [first]" in harvester._save_object_error.call_args[0][0]

    def test_an_update_with_an_invalid_value_fails_the_object_and_stores_nothing(self, harvester):
        created = []
        harvest_object = self.with_bad_number(harvester)
        harvest_object.extras = [SimpleNamespace(key="status", value="change")]
        harvest_object.package_id = "existing-pkg"

        result = _import(
            harvester,
            harvest_object,
            {"package_update": _rejects_a_bad_number(created), "resource_create": lambda c, d: dict(d)},
        )

        assert result is False
        assert created == []
        assert "Error in [update] for package [T]" in _saved_messages(harvester)[-1]

    def test_an_update_keeps_the_name_of_the_stored_dataset_whatever_the_title(self, harvester):
        stored = []
        harvester.package = {"id": "pkg-id", "name": "from-converter", "title": "A new title", "resources": []}
        harvest_object = _harvest_object(status="change", package_id="existing-pkg")

        def package_update(context, data):
            stored.append(dict(data))
            return data["id"]

        result = _import(harvester, harvest_object, {"package_update": package_update})

        assert result is True
        assert [(data["name"], data["title"]) for data in stored] == [("stored-name", "A new title")]

    def test_a_new_dataset_with_an_invalid_value_fails_the_object_without_the_setting(self, harvester):
        harvest_object = self.with_bad_number(harvester)
        harvest_object.source.config = None
        created = []

        result = _import(harvester, harvest_object, {"package_create": _rejects_a_bad_number(created)})

        assert result is False
        assert created == []
        assert "Error in [create] for package [T]" in _saved_messages(harvester)[-1]

    def test_a_dropped_value_is_reported_for_a_series(self, harvester):
        harvester.package = {"id": "series-id", "name": "s", "title": "S", "number_of_records": "lots", "resources": []}

        result = _import(
            harvester, _harvest_object(guid=DATASERIES, config=DROPS), {"package_create": _rejects_a_bad_number([])}
        )

        assert result is True
        assert [BAD_NUMBER in message for message in _saved_messages(harvester)] == [True]

    def test_the_errors_saved_for_one_import_do_not_reach_the_next(self, harvester):
        # The harvester is one instance for all imports of a consumer.
        actions = {"package_create": _rejects_a_bad_number([]), "resource_create": lambda c, d: dict(d)}

        _import(harvester, self.with_bad_number(harvester), actions)
        saved_after_the_first = harvester._save_object_error.call_count
        harvester.package = {"id": "other-id", "name": "o", "title": "O", "resources": []}
        _import(harvester, _harvest_object(), actions)

        assert saved_after_the_first == 1
        assert harvester._save_object_error.call_count == 1

    def test_an_import_without_invalid_values_saves_nothing(self, harvester):
        harvester.package = {"id": "pkg-id", "name": "n", "title": "T", "resources": []}

        result = _import(harvester, _harvest_object(), {"package_create": _rejects_a_bad_number([])})

        assert result is True
        harvester._save_object_error.assert_not_called()


class TestImportStageWhenTheSourceCannotBeUsed:
    """An exception out of a stage would be redelivered by ckanext-harvest: the object has to fail instead."""

    def test_a_profile_retired_since_the_gather_stage_fails_the_object(self, harvester):
        harvester.profile_error = MetadataProfileError("Metadata profile 'x' is not enabled")

        result = _import(harvester, _harvest_object(), {})

        assert result is False
        message, _, stage = harvester._save_object_error.call_args[0]
        assert "Metadata profile 'x' is not enabled" in message and stage == "Import"

    def test_a_delete_needs_no_profile(self, harvester):
        harvester.profile_error = MetadataProfileError("Metadata profile 'x' is not enabled")
        deleted = []

        result = _import(
            harvester,
            _harvest_object(status="delete", package_id="pkg-id"),
            {"package_delete": lambda context, data: deleted.append(data)},
        )

        assert result is True
        assert deleted == [{"id": "pkg-id"}]

    @pytest.mark.parametrize("config", ["{not json", "[]", '"text"'])
    def test_a_configuration_that_is_not_a_json_object_fails_the_object(self, harvester, config):
        result = _import(harvester, _harvest_object(config=config), {})

        assert result is False
        assert "configuration of the harvest source" in harvester._save_object_error.call_args[0][0]

    def test_a_record_that_holds_nothing_fails_the_object_with_that_reason(self, harvester):
        harvester.package = None

        result = _import(harvester, _harvest_object(), {})

        assert result is False
        assert "The record holds no dataset" in harvester._save_object_error.call_args[0][0]

    @pytest.mark.parametrize("config", ["{not json", "[]"])
    def test_the_fetch_stage_fails_the_object_for_a_broken_configuration(self, harvester, config):
        result = harvester.fetch_stage(_harvest_object(config=config))

        assert result is False
        assert "configuration of the harvest source" in harvester._save_object_error.call_args[0][0]


class TestGatherCreatesTheSeriesFirst:
    """A dataset is linked to the series its source imported before it: the series objects come first."""

    SERIES = [f"dataseries=https://fdp.example.org/series/{n}" for n in range(12)]
    DATASETS = [f"dataset=https://fdp.example.org/dataset/{n}" for n in range(12)]

    def gather(self, harvester, in_db):
        created = []

        def harvest_object(guid, extras, **kwargs):
            created.append((extras[0], guid))
            return MagicMock(id=guid)

        # Interleaved, and from a set as the record provider hands them over
        in_harvest = {guid for pair in zip(self.DATASETS, self.SERIES) for guid in pair}
        job = SimpleNamespace(id="job-1", source=SimpleNamespace(id="source-1", url="https://fdp.example.org", config=None))
        harvester.record_provider = MagicMock()
        harvester.record_provider.get_record_ids.return_value = iter(in_harvest)

        with patch(f"{MODULE}.model") as model, patch(f"{MODULE}.HarvestObject", side_effect=harvest_object), \
                patch(f"{MODULE}.HOExtra", side_effect=lambda key, value: value), \
                patch.object(_MinimalHarvester, "_get_guids_to_package_ids_from_database", return_value=in_db):
            model.Session.query.return_value.filter_by.return_value.first.return_value = None
            harvester.gather_stage(job)

        return created

    @staticmethod
    def position(created, status, guid):
        return created.index((status, guid))

    def assert_series_first(self, created, status):
        of_status = [guid for s, guid in created if s == status]
        kinds = ["series" if "dataseries=" in guid else "dataset" for guid in of_status]
        assert kinds == sorted(kinds, key=lambda kind: kind != "series")
        assert {"series", "dataset"} <= set(kinds)

    def test_new_series_are_created_before_new_datasets(self, harvester):
        created = self.gather(harvester, in_db={})

        assert len(created) == 24
        self.assert_series_first(created, "new")

    def test_changed_series_are_created_before_changed_datasets(self, harvester):
        in_db = {guid: f"pkg-{n}" for n, guid in enumerate(self.SERIES + self.DATASETS)}

        created = self.gather(harvester, in_db=in_db)

        assert len(created) == 24
        self.assert_series_first(created, "change")


class TestTheSourceConfiguration:
    def test_no_configuration_is_an_empty_one(self):
        assert CivityHarvester._get_harvest_config(None) == {}
        assert CivityHarvester._get_harvest_config("") == {}

    def test_a_json_object_is_read(self):
        assert CivityHarvester._get_harvest_config('{"profile": "a"}') == {"profile": "a"}

    @pytest.mark.parametrize("config", ["{not json", "[]", "3", "null"])
    def test_anything_else_is_a_configuration_error_for_the_stage_to_report(self, config):
        with pytest.raises(HarvestSourceConfigError, match="configuration of the harvest source"):
            CivityHarvester._get_harvest_config(config)

    def test_a_configuration_error_is_not_a_profile_error(self):
        # It is its own class so that a trace of it does not blame a metadata profile; stages catch both
        assert issubclass(HarvestSourceConfigError, ValueError)
        assert not issubclass(HarvestSourceConfigError, MetadataProfileError)


class TestDropInvalidValues:
    def test_the_boolean_true_asks_for_it(self):
        assert drops_invalid_values({"drop_invalid_values": True}) is True

    @pytest.mark.parametrize(
        "config", [{}, None, {"drop_invalid_values": False}, {"drop_invalid_values": "true"}, {"drop_invalid_values": 1}]
    )
    def test_anything_else_does_not(self, config):
        assert drops_invalid_values(config) is False


class TestTheParserKeepsInvalidValues:
    """Without this the parser leaves a bad number out and the import has nothing to report."""

    def test_the_converter_creates_its_parser_to_keep_them(self):
        from ckanext.fairdatapoint.harvesters.domain.fair_data_point_record_to_package_converter import (
            FairDataPointRecordToPackageConverter,
        )

        converter = FairDataPointRecordToPackageConverter(profile="fairdatapoint_dcat_ap")
        guid = "catalog=https://example.org/catalog;dataset=https://example.org/dataset"

        with patch(f"{CONVERTER_MODULE}.FairDataPointRDFParser") as parser:
            parser.return_value.datasets.return_value = iter([{"title": "T"}])
            converter.record_to_package(guid, "<a> <b> <c> .")

        assert parser.call_args.kwargs["keep_invalid_values"] is True

    def test_the_catalog_profiles_get_the_flag_of_the_parser(self):
        from rdflib import DCAT, RDF, URIRef

        from ckanext.fairdatapoint.processors import FairDataPointRDFParser

        seen = []

        class Recorder:
            def __init__(self, graph, compatibility_mode=False):
                pass

            def parse_dataset(self, catalog_dict, catalog_ref):
                seen.append(self.keep_invalid_values)
                return catalog_dict

        parser = FairDataPointRDFParser(profiles=["fairdatapoint_dcat_ap"], keep_invalid_values=True)
        parser._profiles = [Recorder]
        parser.g.add((URIRef("http://example.org/c"), RDF.type, DCAT.Catalog))

        list(parser.catalogs())

        assert seen == [True]


class TestSeriesLeftOut:
    """The parser links a dataset only to the series it is given; it is silent about the others."""

    GUID = "catalog=https://example.org/catalog;dataset=https://example.org/dataset"
    TWO_SERIES = """
        @prefix dcat: <http://www.w3.org/ns/dcat#> .
        <https://example.org/dataset> a dcat:Dataset ;
            dcat:inSeries <https://example.org/series/mapped>, <https://example.org/series/other> .
    """
    NO_SERIES = "@prefix dcat: <http://www.w3.org/ns/dcat#> . <https://example.org/dataset> a dcat:Dataset ."

    def convert(self, series_mapping, turtle=TWO_SERIES):
        from rdflib import Graph

        from ckanext.fairdatapoint.harvesters.domain.fair_data_point_record_to_package_converter import (
            FairDataPointRecordToPackageConverter,
        )

        converter = FairDataPointRecordToPackageConverter(profile="fairdatapoint_dcat_ap")

        with patch(f"{CONVERTER_MODULE}.FairDataPointRDFParser") as parser:
            parser.return_value.g = Graph().parse(data=turtle, format="turtle")
            parser.return_value.datasets.return_value = iter([{"title": "T"}])
            converter.record_to_package(self.GUID, "<a> <b> <c> .", series_mapping=series_mapping)

    def test_names_the_series_the_source_has_not_imported(self, caplog):
        with caplog.at_level("WARNING"):
            self.convert({"https://example.org/series/mapped": {"id": "series-1"}})

        assert len(caplog.records) == 1
        message = caplog.records[0].getMessage()
        assert "https://example.org/series/other" in message and "series/mapped" not in message
        assert self.GUID in message

    def test_says_nothing_when_every_series_is_linked(self, caplog):
        with caplog.at_level("WARNING"):
            self.convert(
                {
                    "https://example.org/series/mapped": {"id": "series-1"},
                    "https://example.org/series/other": {"id": "series-2"},
                }
            )

        assert caplog.records == []

    def test_a_dataset_without_a_series_is_not_reported(self, caplog):
        with caplog.at_level("WARNING"):
            self.convert(None, turtle=self.NO_SERIES)

        assert caplog.records == []
