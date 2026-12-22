# SPDX-FileCopyrightText: 2024 Stichting Health-RI
#
# SPDX-License-Identifier: AGPL-3.0-only

from pathlib import Path

import pytest
import requests_mock
from pytest_mock import class_mocker, mocker
from rdflib import DCAT, DCTERMS, RDF, BNode, Graph, Literal, Namespace, URIRef

from ckanext.fairdatapoint.harvesters.domain.fair_data_point_record_provider import (
    FairDataPointRecordProvider,
)

ADMS = Namespace("http://www.w3.org/ns/adms#")
HEALTH = Namespace("http://healthdataportal.eu/ns/health#")
CSVW = Namespace("http://www.w3.org/ns/csvw#")
VCARD = Namespace("http://www.w3.org/2006/vcard/ns#")

TEST_DATA_DIRECTORY = Path(Path(__file__).parent.resolve(), "test_data")


def get_graph_by_id(*args, **kwargs):
    file_id = args[0]
    file_id = "_".join(file_id.split("/")[-2:])
    path_to_file = Path(TEST_DATA_DIRECTORY, f"{file_id}.ttl")
    graph = Graph().parse(path_to_file)
    return graph


class TestRecordProvider:
    fdp_record_provider = FairDataPointRecordProvider("http://test_end_point.com")

    @pytest.mark.parametrize(
        "fdp_response_file,expected",
        [
            (
                    Path(TEST_DATA_DIRECTORY, "root_fdp_response.ttl"),
                    {
                        'dataseries=http://example.org/DatasetSeries1', 'dataset=http://example.org/Dataset1'
                    }
            ),
            (
                    Path(TEST_DATA_DIRECTORY, "root_fdp_response_no_catalogs.ttl"),
                    set()
            ),
        ],
    )
    def test_get_record_ids(self, mocker, fdp_response_file, expected):
        fdp_get_graph = mocker.MagicMock(name="get_data")
        mocker.patch(
            "ckanext.fairdatapoint.harvesters.domain.fair_data_point.FairDataPoint.get_graph",
            new=fdp_get_graph,
        )
        fdp_get_graph.return_value = Graph().parse(fdp_response_file)

        actual = self.fdp_record_provider.get_record_ids()

        actual = set(actual)

        assert actual == expected

    @pytest.mark.parametrize(
        "fdp_response_file,expected",
        [
            (
                    Path(TEST_DATA_DIRECTORY, "fdp_multiple_parents.ttl"),
                    {
                        'dataseries=http://example.org/Dataseries1',
                        'dataset=http://example.org/Dataset1'
                    },
            )
        ],
    )
    def test_get_record_ids_multiple_parents(self, mocker, fdp_response_file, expected):
        fdp_get_graph = mocker.MagicMock(name="get_data")
        mocker.patch(
            "ckanext.fairdatapoint.harvesters.domain.fair_data_point.FairDataPoint.get_graph",
            new=fdp_get_graph,
        )
        fdp_get_graph.return_value = Graph().parse(fdp_response_file)
        actual = self.fdp_record_provider.get_record_ids()

        actual = set(actual)
        assert actual == expected

    @pytest.mark.parametrize(
        "harvest_catalogs, expected_keys",
        [
            (
                    False,
                    {
                        'dataset=http://example.com/dataset1'
                    },
            ),
            (
                    True,
                    {
                        'dataset=http://example.com/dataset1',
                        'catalog=http://example.com/catalog1'
                    }
            ),
        ],
    )
    def test_get_record_ids_configuration_harvest_catalogs(self, mocker, harvest_catalogs, expected_keys):
        """Test whether the harvest_catalogs setting affects the processing of catalogs correctly."""

        fdp_get_graph = mocker.MagicMock(name="get_data")
        mocker.patch(
            "ckanext.fairdatapoint.harvesters.domain.fair_data_point.FairDataPoint.get_graph",
            new=fdp_get_graph,
        )
        fdp_get_graph.return_value = Graph().parse(
            Path(TEST_DATA_DIRECTORY, "fdp_process_catalogs.ttl")
        )

        self.fdp_record_provider.harvest_catalogs = harvest_catalogs
        actual_result = self.fdp_record_provider.get_record_ids()

        actual_keys = set(actual_result)
        # Assertions
        assert actual_keys == expected_keys

    def test_get_record_ids_pass_none(self, mocker):
        with pytest.raises(
                ValueError, match="rdf_graph cannot be None"):
            fdp_get_graph = mocker.MagicMock(name="get_data")
            mocker.patch(
                "ckanext.fairdatapoint.harvesters.domain.fair_data_point.FairDataPoint.get_graph",
                new=fdp_get_graph,
            )
            fdp_get_graph.return_value = None
            self.fdp_record_provider.get_record_ids()

    def test_get_record_ids_raises_when_the_end_point_gives_no_record(self, mocker):
        # An unreachable end point gives an empty graph, not None: the gather must still fail, not list nothing
        mocker.patch(
            "ckanext.fairdatapoint.harvesters.domain.fair_data_point.FairDataPoint.get_graph",
            return_value=Graph(),
        )
        with pytest.raises(ValueError, match="gave no record"):
            self.fdp_record_provider.get_record_ids()

    def test_get_record_by_id(self, mocker):
        """A dataset with no distributions"""
        fdp_get_graph = mocker.MagicMock(name="get_data")
        mocker.patch(
            "ckanext.fairdatapoint.harvesters.domain.fair_data_point.FairDataPoint.get_graph",
            new=fdp_get_graph,
        )
        guid = (
            "catalog=https://fair.healthinformationportal.eu/catalog/1c75c2c9-d2cc-44cb-aaa8-cf8c11515c8d;"
            "dataset=https://fair.healthinformationportal.eu/dataset/898ca4b8-197b-4d40-bc81-d9cd88197670"
        )
        fdp_get_graph.side_effect = get_graph_by_id
        actual = self.fdp_record_provider.get_record_by_id(guid)
        expected = (
            Graph()
            .parse(
                Path(
                    TEST_DATA_DIRECTORY,
                    "dataset_898ca4b8-197b-4d40-bc81-d9cd88197670.ttl",
                )
            )
            .serialize()
        )
        assert actual == expected

    def test_get_record_by_id_distr(self, mocker):
        """A dataset with a distribution, title, description, licence, format and accessURL are added to dataset info"""
        fdp_get_graph = mocker.MagicMock(name="get_data")
        mocker.patch(
            "ckanext.fairdatapoint.harvesters.domain.fair_data_point.FairDataPoint.get_graph",
            new=fdp_get_graph,
        )
        guid = (
            "catalog=https://health-ri.sandbox.semlab-leiden.nl/catalog/e3faf7ad-050c-475f-8ce4-da7e2faa5cd0;"
            "dataset=https://health-ri.sandbox.semlab-leiden.nl/dataset/d7129d28-b72a-437f-8db0-4f0258dd3c25"
        )
        fdp_get_graph.side_effect = get_graph_by_id
        actual = self.fdp_record_provider.get_record_by_id(guid)
        expected = (
            Graph()
            .parse(
                Path(
                    TEST_DATA_DIRECTORY,
                    "dataset_d7129d28-b72a-437f-8db0-4f0258dd3c25_out.ttl",
                )
            )
            .serialize()
        )
        assert actual == expected

    def test_get_record_by_id_with_accessservice(self, mocker):
        """A distribution with an embedded access service (blank node) should have its properties copied"""
        fdp_get_graph = mocker.MagicMock(name="get_data")
        mocker.patch(
            "ckanext.fairdatapoint.harvesters.domain.fair_data_point.FairDataPoint.get_graph",
            new=fdp_get_graph,
        )
        guid = "dataset=https://example.org/dataset/with-accessservice"
        fdp_get_graph.side_effect = get_graph_by_id
        actual = self.fdp_record_provider.get_record_by_id(guid)
        expected = (
            Graph()
            .parse(
                Path(
                    TEST_DATA_DIRECTORY,
                    "dataset-distribution_with_accessservice_out.ttl",
                )
            )
            .serialize()
        )
        assert actual == expected

    def test_orcid_call(self, mocker):
        """if orcid url in contact point - add vcard full name"""
        with requests_mock.Mocker() as mock:
            mock.get(
                "https://orcid.org/0000-0002-4348-707X/public-record.json",
                json={"displayName": "N.K. De Vries"},
            )
            fdp_get_graph = mocker.MagicMock(name="get_data")
            mocker.patch(
                "ckanext.fairdatapoint.harvesters.domain.fair_data_point.FairDataPoint.get_graph",
                new=fdp_get_graph,
            )
            guid = (
                "catalog=https://covid19initiatives.health-ri.nl/p/ProjectOverview?focusarea="
                "http://purl.org/zonmw/generic/10006;"
                "dataset=https://covid19initiatives.health-ri.nl/p/Project/27866022694497978"
            )
            fdp_get_graph.side_effect = get_graph_by_id
            actual = self.fdp_record_provider.get_record_by_id(guid)
            expected = (
                Graph()
                .parse(Path(TEST_DATA_DIRECTORY, "Project_27866022694497978_out.ttl"))
                .serialize()
            )
            assert mock.called
            assert actual == expected

    def test_parse_contact_point_uses_request_timeout(self, mocker):
        g = Graph()
        subject = URIRef("http://example.org/dataset/1")
        contact_point = URIRef("https://orcid.org/0000-0002-4348-707X")
        g.add((subject, DCAT.contactPoint, contact_point))

        response = mocker.MagicMock()
        response.json.return_value = {"displayName": "N.K. De Vries"}
        orcid_get = mocker.patch(
            "ckanext.fairdatapoint.harvesters.domain.fair_data_point_record_provider.requests.get",
            return_value=response,
        )

        provider = FairDataPointRecordProvider(
            "http://test_end_point.com", request_timeout=99
        )
        provider._parse_contact_point(g, subject, contact_point)

        orcid_get.assert_called_once_with(
            "https://orcid.org/0000-0002-4348-707X/public-record.json",
            timeout=99,
        )

    def test_filter_conforms_to_removes_profile_links(self):
        """Profile URIs are stripped while other conformsTo values remain."""

        g = Graph()
        subject = URIRef("http://example.org/dataset/1")
        profile_uri = URIRef("https://fdp.example.com/profile/abc123")
        keep_uri = URIRef("https://www.w3.org/ns/dcat")

        g.add((subject, DCTERMS.conformsTo, profile_uri))
        g.add((subject, DCTERMS.conformsTo, keep_uri))

        self.fdp_record_provider._remove_fdp_defaults(g, subject)

        assert (subject, DCTERMS.conformsTo, profile_uri) not in g
        assert (subject, DCTERMS.conformsTo, keep_uri) in g

    def test_filter_conforms_to_removes_all_profile_only(self):
        """All conformsTo triples are removed when every value is an FDP profile URI."""

        g = Graph()
        subject = URIRef("http://example.org/dataset/2")
        profile_uris = [
            URIRef("https://fdp.example.com/profile/abc123"),
            URIRef("http://example.org/profile/xyz"),
        ]

        for uri in profile_uris:
            g.add((subject, DCTERMS.conformsTo, uri))

        self.fdp_record_provider._remove_fdp_defaults(g, subject)

        assert list(g.objects(subject=subject, predicate=DCTERMS.conformsTo)) == []


class TestLinkedDocuments:
    """The parts of a dataset that the FDP keeps as documents of their own: samples, analytics, access services, variables."""

    GUID = "dataset=https://example.org/dataset/with-sample-and-analytics"
    SAMPLE = URIRef("https://example.org/sampledistribution/sample-1")
    ANALYTICS = URIRef("https://example.org/analyticsdistribution/analytics-1")
    PLAIN = URIRef("https://example.org/distribution/plain")
    DATASET = URIRef("https://example.org/dataset/with-sample-and-analytics")
    SERVICE = URIRef("https://example.org/dataservice/sample-service")
    VARIABLES = URIRef("https://example.org/variable/vars-1")

    @pytest.fixture
    def record(self, mocker):
        mocker.patch(
            "ckanext.fairdatapoint.harvesters.domain.fair_data_point.FairDataPoint.get_graph",
            new=mocker.MagicMock(side_effect=get_graph_by_id),
        )
        provider = FairDataPointRecordProvider("http://test_end_point.com")
        return Graph().parse(data=provider.get_record_by_id(self.GUID), format="ttl")

    def test_the_sample_is_described_in_the_record(self, record):
        assert (self.SAMPLE, RDF.type, DCAT.Distribution) in record
        assert (self.SAMPLE, DCTERMS.title, Literal("Sample title", lang="en")) in record
        assert (self.SAMPLE, DCAT.accessURL, URIRef("https://example.org/sample")) in record

    def test_the_analytics_is_described_in_the_record(self, record):
        assert (self.ANALYTICS, RDF.type, DCAT.Distribution) in record
        assert (self.ANALYTICS, DCTERMS.title, Literal("Analytics title", lang="en")) in record
        assert (self.ANALYTICS, DCAT.downloadURL, URIRef("https://example.org/analytics_download.txt")) in record

    def test_the_links_from_the_dataset_are_kept(self, record):
        dataset = URIRef("https://example.org/dataset/with-sample-and-analytics")
        assert (dataset, ADMS.sample, self.SAMPLE) in record
        assert (dataset, HEALTH.analytics, self.ANALYTICS) in record
        assert (dataset, DCAT.distribution, self.PLAIN) in record

    def test_the_fdp_default_profile_is_dropped_from_a_sample_as_from_a_distribution(self, record):
        assert (self.SAMPLE, DCTERMS.conformsTo, URIRef("https://example.org/profile/a-fdp-default")) not in record
        assert (self.SAMPLE, DCTERMS.conformsTo, URIRef("http://www.example.com/sample_conformsTo1")) in record

    def test_a_document_that_cannot_be_fetched_leaves_the_link_as_it_is(self, mocker):
        def get_graph(path):
            if "sampledistribution" in str(path):
                return Graph()
            return get_graph_by_id(str(path))

        mocker.patch(
            "ckanext.fairdatapoint.harvesters.domain.fair_data_point.FairDataPoint.get_graph",
            new=mocker.MagicMock(side_effect=get_graph),
        )
        provider = FairDataPointRecordProvider("http://test_end_point.com")
        record = Graph().parse(data=provider.get_record_by_id(self.GUID), format="ttl")

        assert (URIRef("https://example.org/dataset/with-sample-and-analytics"), ADMS.sample, self.SAMPLE) in record
        assert not list(record.predicate_objects(self.SAMPLE))
        assert (self.ANALYTICS, RDF.type, DCAT.Distribution) in record

    def test_the_access_service_of_a_sample_is_described_in_the_record(self, record):
        assert (self.SAMPLE, DCAT.accessService, self.SERVICE) in record
        assert (self.SERVICE, RDF.type, DCAT.DataService) in record
        assert (self.SERVICE, DCAT.endpointURL, URIRef("https://example.org/sample-endpoint")) in record
        assert (self.SERVICE, DCTERMS.title, Literal("Sample service", lang="en")) in record
        assert (self.SERVICE, DCTERMS.conformsTo, URIRef("https://example.org/profile/a-fdp-default")) not in record

    def test_the_parts_of_a_document_that_the_fdp_writes_as_internal_nodes_come_along(self, record):
        publisher = record.value(self.SERVICE, DCTERMS.publisher)
        assert (publisher, URIRef("http://xmlns.com/foaf/0.1/name"), Literal("Service publisher", lang="en")) in record

        retention = record.value(self.SAMPLE, HEALTH.retentionPeriod)
        assert (retention, RDF.type, DCTERMS.PeriodOfTime) in record
        assert record.value(retention, DCAT.endDate) is not None

    def test_an_embedded_access_service_is_copied_with_its_own_parts(self, record):
        service = record.value(self.ANALYTICS, DCAT.accessService)
        assert (service, DCAT.endpointURL, URIRef("https://example.org/embedded-endpoint")) in record
        contact = record.value(service, DCAT.contactPoint)
        assert record.value(contact, VCARD.fn) == Literal("Embedded service contact")

    def test_the_internal_nodes_of_different_documents_stay_apart(self, record):
        """Every FDP document numbers its own internal nodes (contactPoint0, publisher0, ...)."""
        dataset_contact = record.value(self.DATASET, DCAT.contactPoint)
        service_contact = record.value(self.SERVICE, DCAT.contactPoint)
        embedded_contact = record.value(record.value(self.ANALYTICS, DCAT.accessService), DCAT.contactPoint)

        assert len({dataset_contact, service_contact, embedded_contact}) == 3
        assert list(record.objects(dataset_contact, VCARD.fn)) == [Literal("Dataset contact")]
        assert list(record.objects(service_contact, VCARD.fn)) == [Literal("Service contact")]

    def test_the_variables_are_described_in_the_record(self, record):
        assert (self.DATASET, HEALTH.hasVariables, self.VARIABLES) in record
        assert (self.VARIABLES, RDF.type, CSVW.TableGroup) in record
        assert (self.VARIABLES, DCTERMS.conformsTo, URIRef("https://example.org/profile/a-fdp-default")) not in record

        table = record.value(self.VARIABLES, CSVW.table)
        assert record.value(table, CSVW.url) == URIRef("https://example.org/table.csv")
        columns = {str(record.value(column, CSVW.name)) for column in record.objects(table, CSVW.column)}
        assert columns == {"Col_1", "Col_2"}

    def test_a_document_that_is_linked_twice_is_fetched_once(self, mocker):
        get_graph = mocker.MagicMock(side_effect=lambda path: get_graph_by_id(str(path)))
        mocker.patch(
            "ckanext.fairdatapoint.harvesters.domain.fair_data_point.FairDataPoint.get_graph", new=get_graph
        )
        provider = FairDataPointRecordProvider("http://test_end_point.com")
        provider.get_record_by_id(self.GUID)

        fetched = [str(call.args[0]) for call in get_graph.call_args_list]
        assert len(fetched) == len(set(fetched))
        assert str(self.SERVICE) in fetched
        assert str(self.VARIABLES) in fetched
