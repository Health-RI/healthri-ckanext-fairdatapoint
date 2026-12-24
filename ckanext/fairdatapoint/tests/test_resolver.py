# SPDX-FileCopyrightText: 2024 Stichting Health-RI
#
# SPDX-License-Identifier: AGPL-3.0-only
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest
import rdflib
from rdflib import Graph

from ckanext.fairdatapoint import resolver as resolver_module
from ckanext.fairdatapoint.resolver import (
    MAX_REDIRECTS,
    UnsafeUriError,
    resolvable_label_resolver,
    _canonicalize_dpv_uri,
    _canonicalize_uri,
    _check_public_destination,
    _get_public,


    _canonicalize_wikidata_uri,
)
from ckanext.fairdatapoint import run_scope

TEST_DATA_DIRECTORY = Path(Path(__file__).parent.resolve(), "test_data")
PUBLIC_ADDRESS = "93.184.216.34"


@pytest.fixture(autouse=True)
def public_dns():
    """Every host resolves to a public address, so the tests do not depend on DNS"""
    with patch(
        "ckanext.fairdatapoint.resolver._resolve_addresses",
        return_value={PUBLIC_ADDRESS},
    ):
        yield


class TestGenericResolverClass:

    wikidata_data_catalog_path = Path(
        TEST_DATA_DIRECTORY, "wikidata_data_catalog_entry.ttl"
    )
    fdp_profile_path = Path(TEST_DATA_DIRECTORY, "fdp_profile.ttl")

    def test_literal_dict_from_graph(self):
        resolver = resolvable_label_resolver()
        reference_graph = Graph().parse(self.wikidata_data_catalog_path)

        resolver.label_graph = reference_graph

        literal_dict = resolver.literal_dict_from_graph(
            "http://www.wikidata.org/entity/Q29937289"
        )

        reference_dict = {
            "en": "data catalog",
            "nl": "datacatalogus",
        }

        assert literal_dict == reference_dict

    @patch("ckanext.fairdatapoint.resolver.resolvable_label_resolver.load_graph")
    def test_load_translate(self, load_graph):
        resolver = resolvable_label_resolver()
        # with open(self.wikidata_data_catalog_path) as file:
        load_graph.return_value = rdflib.Graph().parse(self.wikidata_data_catalog_path)
        resolver.label_graph = rdflib.Graph().parse(self.wikidata_data_catalog_path)
        ckan_translation_list = resolver.load_and_translate_uri(
            "http://www.wikidata.org/entity/Q29937289"
        )
        load_graph.assert_called_once_with("http://www.wikidata.org/entity/Q29937289")

        # Make sure order is correct, as graph traversion is random
        ckan_translation_list = sorted(
            ckan_translation_list, key=lambda x: x["lang_code"]
        )

        reference_translation_list = [
            {
                "term": "http://www.wikidata.org/entity/Q29937289",
                "term_translation": "data catalog",
                "lang_code": "en",
            },
            {
                "term": "http://www.wikidata.org/entity/Q29937289",
                "term_translation": "datacatalogus",
                "lang_code": "nl",
            },
        ]

        assert ckan_translation_list == reference_translation_list

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    @patch("ckanext.fairdatapoint.resolver.get_bioportal_api_key")
    def test_load_graph_bioontology_no_api_key(self, mock_api_key, mock_requests_get):
        """When no API key is configured, URI should be skipped and no request made"""
        from ckanext.fairdatapoint.resolver import SKIP_URIS

        mock_api_key.return_value = None
        resolver = resolvable_label_resolver()

        test_uri = "http://purl.bioontology.org/ontology/ICD10CM/U07.1"
        result_graph = resolver.load_graph(test_uri)

        # No network call should be made
        mock_requests_get.assert_not_called()
        # URI should be added to skip list
        assert test_uri in SKIP_URIS
        # Graph is returned (may be empty), but crucially no exception bubbles up
        assert isinstance(result_graph, Graph)

    def test_load_graph_skips_already_skipped_uri(self):
        """If URI is in SKIP_URIS, load_graph should return immediately without parsing"""

        resolver = resolvable_label_resolver()
        # Seed the resolver with a small graph so we can check object identity
        initial_graph = Graph()
        initial_graph.parse(data="""
            @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
            <http://example.org/thing> rdfs:label "Example"@en .
        """, format="turtle")
        resolver.label_graph = initial_graph

        test_uri = "http://example.org/already-skipped"

        # Call load_graph; because URI is skipped, it should simply return the current graph
        returned_graph = resolver.load_graph(test_uri)
        # Ensure it returned the same graph object and did not clear/replace it
        assert returned_graph is initial_graph
        assert len(returned_graph) == len(initial_graph)

    @patch("ckanext.fairdatapoint.resolver.resolvable_label_resolver.load_graph")
    def test_load_translate_no_label(self, load_graph):
        resolver = resolvable_label_resolver()
        load_graph.return_value = rdflib.Graph().parse(self.fdp_profile_path)
        resolver.label_graph = rdflib.Graph().parse(self.fdp_profile_path)
        ckan_translation_list = resolver.load_and_translate_uri(
            "https://fdp.healthdata.nl/profile/2f08228e-1789-40f8-84cd-28e3288c3604"
        )
        load_graph.assert_called_once_with(
            "https://fdp.healthdata.nl/profile/2f08228e-1789-40f8-84cd-28e3288c3604"
        )

        # Make sure order is correct, as graph traversion is random
        ckan_translation_list = sorted(
            ckan_translation_list, key=lambda x: x["lang_code"]
        )

        reference_translation_list = [
            {
                "term": "https://fdp.healthdata.nl/profile/2f08228e-1789-40f8-84cd-28e3288c3604",
                "term_translation": "Dataset Profile",
                "lang_code": "en",
            },
        ]

        assert ckan_translation_list == reference_translation_list

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    @patch("ckanext.fairdatapoint.resolver.get_bioportal_api_key")
    def test_load_graph_bioontology_failure(self, mock_api_key, mock_requests_get):
        """Test loading a BioOntology URI with failed response"""
        resolver = resolvable_label_resolver()
        
        # Mock the API key
        mock_api_key.return_value = "test-api-key-12345"
        
        # Mock a failed response
        mock_response = MagicMock()
        mock_response.status_code = 404
        mock_response.text = "Not Found"
        mock_requests_get.return_value = mock_response
        
        test_uri = "http://purl.bioontology.org/ontology/INVALID/999999"
        
        # Call load_graph - should handle the error gracefully
        resolver.load_graph(test_uri)
        
        # Verify the URI is added to SKIP_URIS after failure
        from ckanext.fairdatapoint.resolver import SKIP_URIS
        assert test_uri in SKIP_URIS
        
        mock_requests_get.assert_called_once()

    @patch("ckanext.fairdatapoint.resolver.resolvable_label_resolver.load_graph")
    def test_load_and_translate_bioontology_uri(self, mock_load_graph):
        """Test complete flow of loading and translating a BioOntology URI - fully offline"""
        resolver = resolvable_label_resolver()
        
        # Create a JSON-LD response with the expected structure
        jsonld_response = """
        {
            "@context": {
                "skos": "http://www.w3.org/2004/02/skos/core#",
                "prefLabel": "skos:prefLabel"
            },
            "@id": "http://purl.bioontology.org/ontology/ICD10CM/U07.1",
            "prefLabel": [
                {"@value": "COVID-19", "@language": "en"}
            ]
        }
        """
        
        # Parse the JSON-LD into a graph and set it as the return value
        mock_graph = rdflib.Graph().parse(data=jsonld_response, format="json-ld")
        mock_load_graph.return_value = mock_graph
        
        # Also set the resolver's label_graph to the same graph
        resolver.label_graph = mock_graph
        
        test_uri = "http://purl.bioontology.org/ontology/ICD10CM/U07.1"
        
        # Call load_and_translate_uri - this will use the mocked load_graph
        ckan_translation_list = resolver.load_and_translate_uri(test_uri)
        
        # Verify load_graph was called with the correct URI
        mock_load_graph.assert_called_once_with(test_uri)
        
        # Sort for consistent comparison
        ckan_translation_list = sorted(
            ckan_translation_list, key=lambda x: x["lang_code"]
        )

        reference_translation_list = [
            {
                "term": "http://purl.bioontology.org/ontology/ICD10CM/U07.1",
                "term_translation": "COVID-19",
                "lang_code": "en",
            },
        ]

        assert ckan_translation_list == reference_translation_list

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_load_graph_empty_graph_resets_label_graph(self, mock_requests_get):
        """Test that empty_graph clears the existing graph (line 110)."""
        resolver = resolvable_label_resolver()

        # Ensure instance attribute exists and seed graph with data
        resolver.label_graph = Graph()
        resolver.label_graph.parse(
            data="""
                @prefix ex: <http://example.com/> .
                ex:thing a ex:Type .
            """,
            format="turtle",
        )

        test_uri = "http://example.com/graph"
        mock_requests_get.side_effect = Exception("boom")

        result_graph = resolver.load_graph(test_uri, empty_graph=True)

        assert result_graph is resolver.label_graph
        assert len(result_graph) == 0

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_load_and_translate_europa_vocabulary(self, mock_requests_get):
        """Test complete end-to-end flow with Europa Publications Office vocabulary URI"""
        from ckanext.fairdatapoint.resolver import SKIP_URIS
        SKIP_URIS.clear()
        
        resolver = resolvable_label_resolver()
        
        # Mock response with RDF/XML data for Dutch language
        mock_response = MagicMock()
        mock_response.text = """<?xml version="1.0" encoding="utf-8"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
         xmlns:skos="http://www.w3.org/2004/02/skos/core#">
    <rdf:Description rdf:about="http://publications.europa.eu/resource/authority/language/NLD">
        <skos:prefLabel xml:lang="nl">Nederlands</skos:prefLabel>
        <skos:prefLabel xml:lang="en">Dutch</skos:prefLabel>
    </rdf:Description>
</rdf:RDF>"""
        mock_response.raise_for_status = MagicMock()
        mock_requests_get.return_value = mock_response
        
        test_uri = "http://publications.europa.eu/resource/authority/language/NLD"
        
        # Call the complete flow
        ckan_translation_list = resolver.load_and_translate_uri(test_uri)
        
        # Verify the request was made
        assert mock_requests_get.call_count >= 1
        
        # Sort for consistent comparison
        ckan_translation_list = sorted(
            ckan_translation_list, key=lambda x: x["lang_code"]
        )
        
        # Verify the expected translations
        reference_translation_list = [
            {
                "term": "http://publications.europa.eu/resource/authority/language/NLD",
                "term_translation": "Dutch",
                "lang_code": "en",
            },
            {
                "term": "http://publications.europa.eu/resource/authority/language/NLD",
                "term_translation": "Nederlands",
                "lang_code": "nl",
            },
        ]
        
        assert ckan_translation_list == reference_translation_list

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_load_graph_with_xml_format(self, mock_requests_get):
        """Test loading graph with XML format data"""
        from ckanext.fairdatapoint.resolver import SKIP_URIS
        SKIP_URIS.clear()
        
        resolver = resolvable_label_resolver()
        resolver.label_graph = Graph()
        
        # Mock response with RDF/XML data
        mock_response = MagicMock()
        mock_response.text = """<?xml version="1.0" encoding="utf-8"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
         xmlns:skos="http://www.w3.org/2004/02/skos/core#">
    <rdf:Description rdf:about="http://publications.europa.eu/resource/authority/language/NLD">
        <skos:prefLabel xml:lang="nl">Nederlands</skos:prefLabel>
        <skos:prefLabel xml:lang="en">Dutch</skos:prefLabel>
    </rdf:Description>
</rdf:RDF>"""
        mock_response.raise_for_status = MagicMock()
        mock_requests_get.return_value = mock_response
        
        test_uri = "http://publications.europa.eu/resource/authority/language/NLD"
        result_graph = resolver.load_graph(test_uri)
        
        # Verify the request was made
        assert mock_requests_get.call_count >= 1
        # Check that the graph contains data
        assert len(result_graph) > 0
        # Verify we can extract the labels
        label_dict = resolver.literal_dict_from_graph(test_uri)
        assert label_dict.get("nl") == "Nederlands"
        assert label_dict.get("en") == "Dutch"

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_load_graph_with_turtle_format(self, mock_requests_get):
        """Test loading graph with Turtle format data"""
        from ckanext.fairdatapoint.resolver import SKIP_URIS
        SKIP_URIS.clear()
        
        resolver = resolvable_label_resolver()
        resolver.label_graph = Graph()
        
        # Mock response with Turtle data
        mock_response = MagicMock()
        mock_response.text = """@prefix skos: <http://www.w3.org/2004/02/skos/core#> .

<http://publications.europa.eu/resource/authority/language/NLD>
    skos:prefLabel "Nederlands"@nl, "Dutch"@en ."""
        mock_response.raise_for_status = MagicMock()
        mock_requests_get.return_value = mock_response
        
        test_uri = "http://publications.europa.eu/resource/authority/language/NLD"
        result_graph = resolver.load_graph(test_uri)
        
        # Verify the request was made
        assert mock_requests_get.call_count >= 1
        # Check that the graph contains data
        assert len(result_graph) > 0
        # Verify we can extract the labels
        label_dict = resolver.literal_dict_from_graph(test_uri)
        assert label_dict.get("nl") == "Nederlands"
        assert label_dict.get("en") == "Dutch"

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_load_graph_with_invalid_data(self, mock_requests_get):
        """Test that invalid data adds URI to SKIP_URIS"""
        from ckanext.fairdatapoint.resolver import SKIP_URIS
        SKIP_URIS.clear()
        
        resolver = resolvable_label_resolver()
        resolver.label_graph = Graph()
        
        # Mock response with invalid RDF data
        mock_response = MagicMock()
        mock_response.text = "This is not valid RDF data in any format"
        mock_response.raise_for_status = MagicMock()
        mock_requests_get.return_value = mock_response
        
        test_uri = "http://example.com/invalid"
        resolver.load_graph(test_uri)
        
        # Verify the request was made
        assert mock_requests_get.call_count >= 1
        # Verify URI was added to skip list after parsing failures
        assert test_uri in SKIP_URIS


class TestWikidataURIHandling:
    """Test Wikidata-specific URI handling in the resolver"""

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_wikidata_uri_with_non_entity_or_wiki_path_is_skipped(
        self, mock_requests_get
    ):
        """Wikidata-domain URI with other paths should be skipped without raising."""
        from ckanext.fairdatapoint.resolver import SKIP_URIS

        SKIP_URIS.clear()

        resolver = resolvable_label_resolver()
        resolver.label_graph = Graph()

        test_uri = "https://www.wikidata.org/some/other/path"

        # Execute: this must not raise
        result_graph = resolver.load_graph(test_uri)

        # The resolver currently skips unsupported Wikidata paths
        assert test_uri in SKIP_URIS
        # No outbound request is made because entity id extraction fails early
        mock_requests_get.assert_not_called()
        # Return type remains stable
        assert isinstance(result_graph, Graph)

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_load_wikidata_graph_with_entity_uri(self, mock_requests_get):
        """Test loading Wikidata graph with /entity/ format URI"""
        from ckanext.fairdatapoint.resolver import SKIP_URIS
        SKIP_URIS.clear()
        
        resolver = resolvable_label_resolver()
        resolver.label_graph = Graph()
        
        # Mock response with Turtle data
        mock_response = MagicMock()
        mock_response.text = """@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .

<http://www.wikidata.org/entity/Q123>
    rdfs:label "test entity"@en ;
    skos:prefLabel "test entiteit"@nl ."""
        mock_response.raise_for_status = MagicMock()
        mock_requests_get.return_value = mock_response
        
        test_uri = "http://www.wikidata.org/entity/Q123"
        result_graph = resolver.load_graph(test_uri)
        
        # Verify the correct Wikidata API endpoint was called
        mock_requests_get.assert_called_once()
        called_url = mock_requests_get.call_args[0][0]
        called_kwargs = mock_requests_get.call_args[1]
        headers = called_kwargs.get("headers") or {}

        assert "Special:EntityData/Q123" in called_url

        # Verify that appropriate headers are sent for content negotiation and identification
        # (these assertions intentionally check for key substrings rather than exact matches,
        # to avoid over-coupling tests to minor header formatting changes)
        accept_header = headers.get("Accept", "")
        user_agent_header = headers.get("User-Agent", "")

        assert "turtle" in accept_header.lower()
        assert user_agent_header != ""

        # Check that the graph contains data
        assert len(result_graph) > 0

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_load_wikidata_graph_with_wiki_uri(self, mock_requests_get):
        """Test loading Wikidata graph with /wiki/ format URI"""
        from ckanext.fairdatapoint.resolver import SKIP_URIS
        SKIP_URIS.clear()
        
        resolver = resolvable_label_resolver()
        resolver.label_graph = Graph()
        
        # Mock response with Turtle data
        mock_response = MagicMock()
        mock_response.text = """@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

<http://www.wikidata.org/entity/Q456>
    rdfs:label "another entity"@en ."""
        mock_response.raise_for_status = MagicMock()
        mock_requests_get.return_value = mock_response
        
        # Test with /wiki/ format (should be converted to Special:EntityData)
        test_uri = "http://www.wikidata.org/wiki/Q456"
        result_graph = resolver.load_graph(test_uri)
        
        # Verify the correct Wikidata API endpoint was called
        mock_requests_get.assert_called_once()
        called_url = mock_requests_get.call_args[0][0]
        assert "Special:EntityData/Q456" in called_url
        
        # Check that the graph contains data
        assert len(result_graph) > 0

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_load_wikidata_graph_with_property_uri(self, mock_requests_get):
        """Test loading Wikidata graph with Property ID (P prefix)"""
        from ckanext.fairdatapoint.resolver import SKIP_URIS
        SKIP_URIS.clear()
        
        resolver = resolvable_label_resolver()
        resolver.label_graph = Graph()
        
        # Mock response
        mock_response = MagicMock()
        mock_response.text = """@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

<http://www.wikidata.org/entity/P31>
    rdfs:label "instance of"@en ."""
        mock_response.raise_for_status = MagicMock()
        mock_requests_get.return_value = mock_response
        
        test_uri = "http://www.wikidata.org/wiki/P31"
        resolver.load_graph(test_uri)
        
        # Verify the correct endpoint with Property ID
        mock_requests_get.assert_called_once()
        called_url = mock_requests_get.call_args[0][0]
        assert "Special:EntityData/P31" in called_url

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_load_wikidata_graph_handles_http_error(self, mock_requests_get):
        """Test that HTTP errors are handled gracefully for Wikidata URIs"""
        from ckanext.fairdatapoint.resolver import SKIP_URIS
        SKIP_URIS.clear()
        
        resolver = resolvable_label_resolver()
        resolver.label_graph = Graph()
        
        # Mock failed response
        mock_response = MagicMock()
        mock_response.raise_for_status.side_effect = Exception("HTTP 404")
        mock_requests_get.return_value = mock_response
        
        test_uri = "http://www.wikidata.org/entity/Q99999999"
        result_graph = resolver.load_graph(test_uri)
        
        # URI should be added to skip list after failure
        assert test_uri in SKIP_URIS
        # Should return the (empty) graph without raising exception
        assert isinstance(result_graph, Graph)

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_load_wikidata_different_domains(self, mock_requests_get):
        """Test that both wikidata.org and www.wikidata.org are recognized"""
        from ckanext.fairdatapoint.resolver import SKIP_URIS
        SKIP_URIS.clear()
        
        resolver = resolvable_label_resolver()
        resolver.label_graph = Graph()
        
        mock_response = MagicMock()
        mock_response.text = """@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
<http://www.wikidata.org/entity/Q789> rdfs:label "test"@en ."""
        mock_response.raise_for_status = MagicMock()
        mock_requests_get.return_value = mock_response
        
        # Test without www prefix
        test_uri1 = "http://wikidata.org/wiki/Q789"
        resolver.load_graph(test_uri1)
        
        assert mock_requests_get.call_count == 1
        called_url = mock_requests_get.call_args[0][0]
        assert "Special:EntityData/Q789" in called_url
        
        # Reset and test with www prefix
        mock_requests_get.reset_mock()
        SKIP_URIS.clear()
        resolver.label_graph = Graph()
        
        test_uri2 = "https://www.wikidata.org/entity/Q789"
        resolver.load_graph(test_uri2)
        
        assert mock_requests_get.call_count == 1
        called_url = mock_requests_get.call_args[0][0]
        assert "Special:EntityData/Q789" in called_url

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_load_and_translate_wikidata_uri_complete_flow(self, mock_requests_get):
        """Test complete end-to-end flow of loading and translating a Wikidata URI"""
        from ckanext.fairdatapoint.resolver import SKIP_URIS
        SKIP_URIS.clear()
        
        resolver = resolvable_label_resolver()
        resolver.label_graph = Graph()
        
        # Mock response with multilingual labels
        mock_response = MagicMock()
        mock_response.text = """@prefix skos: <http://www.w3.org/2004/02/skos/core#> .

<http://www.wikidata.org/entity/Q29937289>
    skos:prefLabel "data catalog"@en, "datacatalogus"@nl ."""
        mock_response.raise_for_status = MagicMock()
        mock_requests_get.return_value = mock_response
        
        # Use /entity/ format to match what Wikidata actually returns in the RDF
        test_uri = "http://www.wikidata.org/entity/Q29937289"
        
        # Call the complete flow
        ckan_translation_list = resolver.load_and_translate_uri(test_uri)
        
        # Verify translations were extracted
        assert len(ckan_translation_list) == 2
        
        # Sort for consistent comparison
        ckan_translation_list = sorted(
            ckan_translation_list, key=lambda x: x["lang_code"]
        )
        
        # Verify the expected format
        expected = [
            {
                "term": "http://www.wikidata.org/entity/Q29937289",
                "term_translation": "data catalog",
                "lang_code": "en",
            },
            {
                "term": "http://www.wikidata.org/entity/Q29937289",
                "term_translation": "datacatalogus",
                "lang_code": "nl",
            },
        ]

        assert ckan_translation_list == expected


class TestDpvCanonicalization:
    """Tests for the DPV doc-page -> w3id.org URI canonicalizer and its wiring
    into `load_graph`/`literal_dict_from_graph`/`load_and_translate_uri`."""

    def test_canonicalize_core_module(self):
        assert _canonicalize_dpv_uri(
            "https://w3c.github.io/dpv/2.1/dpv/#ResearchAndDevelopment"
        ) == "https://w3id.org/dpv#ResearchAndDevelopment"

    def test_canonicalize_current_github_org(self):
        assert _canonicalize_dpv_uri(
            "https://w3c-cg.github.io/dpv/2.1/dpv/#AcademicResearch"
        ) == "https://w3id.org/dpv#AcademicResearch"

    def test_canonicalize_submodule(self):
        assert _canonicalize_dpv_uri(
            "https://w3c-cg.github.io/dpv/2.1/pd/#Age"
        ) == "https://w3id.org/dpv/pd#Age"

    def test_canonicalize_no_fragment(self):
        assert _canonicalize_dpv_uri(
            "https://w3c-cg.github.io/dpv/2.1/dpv/"
        ) == "https://w3id.org/dpv"

    def test_canonicalize_ignores_unrelated_host(self):
        assert _canonicalize_dpv_uri(
            "https://example.com/dpv/2.1/dpv/#ResearchAndDevelopment"
        ) is None

    def test_canonicalize_ignores_direct_file_links(self):
        """A path deeper than /dpv/<version>/<module>/ (e.g. a direct .ttl download)
        already works via content negotiation and should not be rewritten."""
        assert _canonicalize_dpv_uri(
            "https://w3c-cg.github.io/dpv/2.1/dpv/dpv.ttl"
        ) is None

    def test_canonicalize_host_is_case_insensitive(self):
        """URI hostnames are case-insensitive; an upper-cased GitHub Pages host
        should still be recognized and rewritten."""
        assert _canonicalize_dpv_uri(
            "https://W3C-CG.GITHUB.IO/dpv/2.1/dpv/#ResearchAndDevelopment"
        ) == "https://w3id.org/dpv#ResearchAndDevelopment"

    def test_canonicalize_uri_wrapper_swallows_malformed_input(self):
        """A malformed URI (e.g. an invalid IPv6-style host) makes urlparse raise
        ValueError inside an individual canonicalizer; `_canonicalize_uri` -- the
        function every caller actually uses -- treats that as "no match" rather
        than letting the exception escape."""
        malformed_uri = "http://[invalid"
        assert _canonicalize_uri(malformed_uri) == malformed_uri

    def test_load_graph_does_not_raise_on_malformed_uri(self):
        resolver = resolvable_label_resolver()
        result_graph = resolver.load_graph("http://[invalid")
        assert isinstance(result_graph, Graph)

    def test_literal_dict_from_graph_does_not_raise_on_malformed_uri(self):
        resolver = resolvable_label_resolver()
        assert resolver.literal_dict_from_graph("http://[invalid") == {}

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_load_graph_fetches_canonical_uri(self, mock_requests_get):
        """load_graph should fetch the w3id.org URI, not the doc-page URI."""
        from ckanext.fairdatapoint.resolver import SKIP_URIS
        SKIP_URIS.clear()

        resolver = resolvable_label_resolver()

        mock_response = MagicMock()
        mock_response.text = """@prefix skos: <http://www.w3.org/2004/02/skos/core#> .

<https://w3id.org/dpv#ResearchAndDevelopment>
    skos:prefLabel "Research and Development"@en ."""
        mock_response.raise_for_status = MagicMock()
        mock_requests_get.return_value = mock_response

        doc_page_uri = "https://w3c.github.io/dpv/2.1/dpv/#ResearchAndDevelopment"
        resolver.load_graph(doc_page_uri)

        fetched_uri = mock_requests_get.call_args.args[0]
        assert fetched_uri == "https://w3id.org/dpv#ResearchAndDevelopment"

    def test_literal_dict_from_graph_looks_up_canonical_subject(self):
        """literal_dict_from_graph should find labels even when the graph only
        contains the canonical w3id.org subject, given the original doc-page URI."""
        resolver = resolvable_label_resolver()
        resolver.label_graph = Graph().parse(
            data="""
                @prefix skos: <http://www.w3.org/2004/02/skos/core#> .
                <https://w3id.org/dpv#ResearchAndDevelopment>
                    skos:prefLabel "Research and Development"@en .
            """,
            format="turtle",
        )

        literal_dict = resolver.literal_dict_from_graph(
            "https://w3c.github.io/dpv/2.1/dpv/#ResearchAndDevelopment"
        )

        assert literal_dict == {"en": "Research and Development"}

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_load_and_translate_dpv_doc_page_uri(self, mock_requests_get):
        """End-to-end: the stored translation is keyed by the original doc-page
        URI (matching what a harvested dataset actually references), even though
        the lookup happens against the canonical w3id.org URI."""
        from ckanext.fairdatapoint.resolver import SKIP_URIS
        SKIP_URIS.clear()

        resolver = resolvable_label_resolver()

        mock_response = MagicMock()
        mock_response.text = """@prefix skos: <http://www.w3.org/2004/02/skos/core#> .

<https://w3id.org/dpv#ResearchAndDevelopment>
    skos:prefLabel "Research and Development"@en ."""
        mock_response.raise_for_status = MagicMock()
        mock_requests_get.return_value = mock_response

        doc_page_uri = "https://w3c.github.io/dpv/2.1/dpv/#ResearchAndDevelopment"
        ckan_translation_list = resolver.load_and_translate_uri(doc_page_uri)

        assert ckan_translation_list == [
            {
                "term": doc_page_uri,
                "term_translation": "Research and Development",
                "lang_code": "en",
            }
        ]


def _resolving_to(*addresses):
    return patch(
        "ckanext.fairdatapoint.resolver._resolve_addresses",
        return_value=set(addresses),
    )


def _response(status_code=200, location=None):
    response = MagicMock(status_code=status_code)
    response.headers = {"Location": location} if location else {}
    return response


def _requests(*responses):
    return patch(
        "ckanext.fairdatapoint.resolver.requests.get", side_effect=list(responses)
    )


class TestPublicDestinations:
    """The URIs of harvested records are only requested when they go to a public address."""

    @pytest.mark.parametrize(
        "address",
        [
            "127.0.0.1",
            "10.0.0.5",
            "172.16.0.1",
            "192.168.1.10",
            "169.254.169.254",
            "100.64.0.1",
            "0.0.0.0",
            "224.0.0.1",
            "::1",
            "fe80::1",
            "fd00::1",
            "ff02::1",
            "::ffff:10.0.0.1",
            "::ffff:127.0.0.1",
        ],
    )
    def test_non_public_addresses_are_rejected(self, address):
        with _resolving_to(address), pytest.raises(UnsafeUriError):
            _check_public_destination("http://vocabulary.example/term")

    @pytest.mark.parametrize(
        "address", [PUBLIC_ADDRESS, "8.8.8.8", "2606:4700:4700::1111", "::ffff:8.8.8.8"]
    )
    def test_public_addresses_are_accepted(self, address):
        with _resolving_to(address):
            _check_public_destination("https://vocabulary.example/term")

    def test_a_host_with_one_non_public_address_is_rejected(self):
        with _resolving_to(PUBLIC_ADDRESS, "10.0.0.5"), pytest.raises(UnsafeUriError):
            _check_public_destination("http://vocabulary.example/term")

    @pytest.mark.parametrize(
        "url",
        [
            "file:///etc/passwd",
            "ftp://vocabulary.example/term",
            "gopher://vocabulary.example/",
            "http:///no-host",
            "//vocabulary.example/term",
        ],
    )
    def test_other_schemes_and_missing_hosts_are_rejected(self, url):
        with pytest.raises(UnsafeUriError):
            _check_public_destination(url)

    def test_a_host_that_cannot_be_resolved_is_rejected(self):
        with patch(
            "ckanext.fairdatapoint.resolver._resolve_addresses",
            side_effect=OSError("no such host"),
        ), pytest.raises(UnsafeUriError):
            _check_public_destination("http://vocabulary.example/term")

    def test_an_empty_answer_is_rejected(self):
        with _resolving_to(), pytest.raises(UnsafeUriError):
            _check_public_destination("http://vocabulary.example/term")


class TestPublicRedirects:
    """A redirect is checked like the request that led to it."""

    def test_a_response_that_is_not_a_redirect_is_returned(self):
        ok = _response(200)

        with _requests(ok) as mock_get:
            assert _get_public("http://vocabulary.example/term", {}) is ok

        # redirects are followed here, not by requests, so that each one is checked
        assert mock_get.call_args.kwargs["allow_redirects"] is False

    def test_a_redirect_to_a_public_host_is_followed(self):
        ok = _response(200)

        with _requests(_response(302, "http://other.example/term"), ok) as mock_get:
            assert _get_public("http://vocabulary.example/term", {}) is ok

        assert [call.args[0] for call in mock_get.call_args_list] == [
            "http://vocabulary.example/term",
            "http://other.example/term",
        ]

    def test_a_relative_redirect_is_resolved_against_the_url(self):
        with _requests(_response(301, "/other/term"), _response(200)) as mock_get:
            _get_public("https://vocabulary.example/term", {})

        assert mock_get.call_args_list[1].args[0] == "https://vocabulary.example/other/term"

    def test_a_redirect_to_a_non_public_address_is_not_followed(self):
        def resolve(hostname, port):
            return {"169.254.169.254"} if hostname == "metadata.internal" else {PUBLIC_ADDRESS}

        with patch(
            "ckanext.fairdatapoint.resolver._resolve_addresses", side_effect=resolve
        ), _requests(_response(302, "http://metadata.internal/latest")) as mock_get:
            with pytest.raises(UnsafeUriError):
                _get_public("http://vocabulary.example/term", {})

        assert mock_get.call_count == 1

    def test_too_many_redirects_are_rejected(self):
        loop = [_response(302, "http://vocabulary.example/next")] * (MAX_REDIRECTS + 1)

        with _requests(*loop) as mock_get, pytest.raises(UnsafeUriError):
            _get_public("http://vocabulary.example/term", {})

        assert mock_get.call_count == MAX_REDIRECTS + 1


class TestGenericLoaderDestinations:
    """The generic loader does not reach internal services."""

    def test_a_private_address_is_not_requested(self):
        resolver = resolvable_label_resolver()

        with _resolving_to("10.0.0.5"), patch(
            "ckanext.fairdatapoint.resolver.requests.get"
        ) as mock_get:
            assert resolver._load_generic_graph("http://internal.example/term") is False

        mock_get.assert_not_called()

    def test_load_graph_gives_no_labels_and_skips_the_uri(self):
        uri = "http://internal.example/term"
        resolver = resolvable_label_resolver()
        resolver_module.SKIP_URIS.discard(uri)

        try:
            with _resolving_to("10.0.0.5"), patch(
                "ckanext.fairdatapoint.resolver.requests.get"
            ) as mock_get:
                graph = resolver.load_graph(uri)

            mock_get.assert_not_called()
            assert len(graph) == 0
            assert uri in resolver_module.SKIP_URIS
        finally:
            resolver_module.SKIP_URIS.discard(uri)


class TestIcd10Resolver:
    """ICD-10 URIs are links into the WHO browser; labels come from its public JSON."""

    SUBCATEGORY = "http://icd.who.int/browse10/2019/en#/Y59.0"
    CATEGORY = "http://icd.who.int/browse10/2019/en#/Y59"

    @pytest.fixture(autouse=True)
    def _fresh_skip_uris(self, monkeypatch):
        from ckanext.fairdatapoint import resolver

        monkeypatch.setattr(resolver, "SKIP_URIS", set())

    @staticmethod
    def _response(json_data=None, text=""):
        response = MagicMock()
        response.json.return_value = json_data
        response.text = text
        return response

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_subcategory_label_comes_from_its_category_children(self, mock_get):
        mock_get.return_value = self._response(
            [
                {"ID": "Y59.0", "label": "Y59.0 Viral vaccines"},
                {"ID": "Y59.1", "label": "Y59.1 Rickettsial vaccines"},
            ]
        )

        result = resolvable_label_resolver().load_and_translate_uri(self.SUBCATEGORY)

        assert result == [
            {
                "term": self.SUBCATEGORY,
                "term_translation": "Viral vaccines",
                "lang_code": "en",
            }
        ]
        mock_get.assert_called_once()
        assert mock_get.call_args[0][0].endswith("/2019/en/JsonGetChildrenConcepts")
        assert mock_get.call_args[1]["params"]["ConceptId"] == "Y59"

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_category_label_comes_from_the_narrowest_block(self, mock_get):
        page = "Chapter XX (V01-Y98) Complications (Y40-Y84) Drugs (Y40-Y59) Y59"
        mock_get.side_effect = [
            self._response(text=page),
            self._response(
                [
                    {"ID": "Y58", "label": "Y58 Bacterial vaccines"},
                    {"ID": "Y59", "label": "Y59 Other and unspecified vaccines"},
                ]
            ),
        ]

        result = resolvable_label_resolver().load_and_translate_uri(self.CATEGORY)

        assert [r["term_translation"] for r in result] == [
            "Other and unspecified vaccines"
        ]
        assert mock_get.call_args_list[0][0][0].endswith("/GetConcept")
        assert mock_get.call_args_list[1][1]["params"]["ConceptId"] == "Y40-Y59"

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_label_uses_the_language_of_the_uri(self, mock_get):
        mock_get.return_value = self._response(
            [{"ID": "Y59.0", "label": "Y59.0 Virale vaccins"}]
        )
        uri = "http://icd.who.int/browse10/2019/nl#/Y59.0"

        result = resolvable_label_resolver().load_and_translate_uri(uri)

        assert result == [
            {"term": uri, "term_translation": "Virale vaccins", "lang_code": "nl"}
        ]

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_unknown_code_gives_no_translation(self, mock_get):
        mock_get.return_value = self._response(
            [{"ID": "Y59.1", "label": "Y59.1 Rickettsial vaccines"}]
        )

        assert resolvable_label_resolver().load_and_translate_uri(self.SUBCATEGORY) == []

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    def test_request_failure_gives_no_translation_and_is_not_retried(self, mock_get):
        mock_get.side_effect = Exception("boom")
        resolver = resolvable_label_resolver()

        assert resolver.load_and_translate_uri(self.SUBCATEGORY) == []
        assert resolver.load_and_translate_uri(self.SUBCATEGORY) == []
        assert mock_get.call_count == 1

    @pytest.mark.parametrize(
        "uri",
        [
            "http://icd.who.int/browse10/2019/en",
            "http://example.com/browse10/2019/en#/Y59.0",
            "http://icd.who.int/browse10/2019/en#/not-a-code",
        ],
    )
    def test_other_uris_are_not_routed_to_the_icd_loader(self, uri):
        resolver = resolvable_label_resolver()

        with patch.object(resolver, "_load_icd10_graph") as icd_loader, patch.object(
            resolver, "_load_generic_graph", return_value=True
        ) as generic_loader:
            resolver.load_graph(uri)

        icd_loader.assert_not_called()
        generic_loader.assert_called_once_with(uri)


class TestWikidataCanonicalization:
    """Tests for the Wikidata page URI -> entity URI canonicalizer and its wiring
    into `literal_dict_from_graph`."""

    wikidata_data_catalog_path = Path(
        TEST_DATA_DIRECTORY, "wikidata_data_catalog_entry.ttl"
    )

    def test_canonicalize_page_uri(self):
        assert _canonicalize_wikidata_uri(
            "http://www.wikidata.org/wiki/Q327718"
        ) == "http://www.wikidata.org/entity/Q327718"

    def test_canonicalize_https_page_uri(self):
        assert _canonicalize_wikidata_uri(
            "https://www.wikidata.org/wiki/Q327718"
        ) == "http://www.wikidata.org/entity/Q327718"

    def test_canonicalize_property_page_uri(self):
        assert _canonicalize_wikidata_uri(
            "http://www.wikidata.org/wiki/Property:P494"
        ) == "http://www.wikidata.org/entity/P494"

    def test_canonicalize_ignores_entity_uri(self):
        assert _canonicalize_wikidata_uri(
            "http://www.wikidata.org/entity/Q327718"
        ) is None

    def test_canonicalize_ignores_unrelated_host(self):
        assert _canonicalize_wikidata_uri(
            "http://www.example.com/wiki/Q327718"
        ) is None

    def test_canonicalize_ignores_non_entity_pages(self):
        assert _canonicalize_wikidata_uri(
            "https://www.wikidata.org/wiki/Special:EntityData/Q327718"
        ) is None

    def test_canonicalize_ignores_non_ascii_digits(self):
        assert _canonicalize_wikidata_uri(
            "https://www.wikidata.org/wiki/Q٣٢١"
        ) is None

    def test_canonicalize_host_is_case_insensitive(self):
        assert _canonicalize_wikidata_uri(
            "http://WWW.WIKIDATA.ORG/wiki/Q327718"
        ) == "http://www.wikidata.org/entity/Q327718"

    def test_canonicalize_uri_wrapper_rewrites_page_uri(self):
        assert _canonicalize_uri(
            "http://www.wikidata.org/wiki/Q29937289"
        ) == "http://www.wikidata.org/entity/Q29937289"

    def test_labels_are_found_for_a_page_uri(self):
        """The graph describes the entity URI; looking labels up with the page URI of
        the same item must find them."""
        resolver = resolvable_label_resolver()
        resolver.label_graph = Graph().parse(self.wikidata_data_catalog_path)

        by_page_uri = resolver.literal_dict_from_graph(
            "http://www.wikidata.org/wiki/Q29937289"
        )
        by_entity_uri = resolver.literal_dict_from_graph(
            "http://www.wikidata.org/entity/Q29937289"
        )

        assert by_page_uri
        assert by_page_uri == by_entity_uri


class TestLanguageTagsOfASource:
    """A source tags its labels as it likes (`nl-NL`, `EN`); they count as the language they are in."""

    SUBJECT = "http://example.com/term/1"
    PREFIXES = "@prefix skos: <http://www.w3.org/2004/02/skos/core#> . @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> ."

    # The languages are handed in: with none, the resolver reads them from the dataset schema of the
    # deployment the tests run in
    def labels(self, statements, languages=("en", "nl")):
        resolver = resolvable_label_resolver()
        resolver.label_graph = Graph().parse(
            data="%s <%s> %s ." % (self.PREFIXES, self.SUBJECT, statements), format="turtle"
        )
        return resolver.literal_dict_from_graph(self.SUBJECT, languages)

    @pytest.mark.parametrize(
        ["statements", "expected"],
        [
            ('skos:prefLabel "Gezondheid"@nl-NL', {"nl": "Gezondheid"}),
            ('skos:prefLabel "Gezondheid"@NL', {"nl": "Gezondheid"}),
            ('skos:prefLabel "Health"@en-GB', {"en": "Health"}),
            ('skos:prefLabel "Health"@EN', {"en": "Health"}),
            ('skos:prefLabel "Health"', {"en": "Health"}),
            ('skos:prefLabel "Santé"@fr-FR', {}),
        ],
    )
    def test_a_tag_counts_as_its_primary_language(self, statements, expected):
        assert self.labels(statements) == expected

    def test_a_form_language_is_kept_whatever_its_region(self):
        statements = 'skos:prefLabel "Gesundheit"@de-DE, "Health"@en'

        assert self.labels(statements, languages=("en", "nl", "de")) == {"de": "Gesundheit", "en": "Health"}
        assert self.labels(statements) == {"en": "Health"}

    @pytest.mark.parametrize(
        "statements",
        [
            'skos:prefLabel "Gezondheid"@nl, "Gezondheid (Nederland)"@nl-NL',
            'skos:prefLabel "Gezondheid (Nederland)"@nl-NL, "Gezondheid"@nl',
        ],
    )
    def test_the_plain_tag_wins_over_one_with_a_region_whatever_the_order(self, statements):
        assert self.labels(statements) == {"nl": "Gezondheid"}

    @pytest.mark.parametrize(
        ["statements", "expected"],
        [
            # the same tag twice: the lowest text
            ('"Zebra"@nl, "Appel"@nl', {"nl": "Appel"}),
            # two regions: the lowest tag
            ('"Zuid"@nl-BE, "Noord"@nl-NL', {"nl": "Zuid"}),
            # the plain tag beats any region, however low the region's tag or text
            ('"Aaa"@nl-AA, "Zzz"@nl', {"nl": "Zzz"}),
        ],
    )
    def test_labels_that_rank_alike_give_the_same_label_in_whatever_order_the_graph_is_read(self, statements, expected):
        first, second = [part.strip() for part in statements.split(", ")]

        # a graph does not promise an order: both orders of the statements have to give one answer
        assert self.labels("skos:prefLabel %s, %s" % (first, second)) == expected
        assert self.labels("skos:prefLabel %s, %s" % (second, first)) == expected

    def test_a_private_use_tag_is_not_a_language_of_the_catalogue(self):
        # x-private reduces to "x", which no catalogue offers
        assert self.labels('skos:prefLabel "Geheim"@x-private, "Health"@en') == {"en": "Health"}

    def test_two_regions_of_a_form_language_are_one_language(self):
        statements = 'skos:prefLabel "Brasil"@pt-BR, "Portugal"@pt-PT'

        assert self.labels(statements, languages=("en", "nl", "pt")) == {"pt": "Brasil"}

    def test_a_later_predicate_still_overwrites_an_earlier_one(self):
        # skos:prefLabel is the most authoritative of the three, also when it only has a regional tag
        statements = 'rdfs:label "label"@nl ; skos:prefLabel "voorkeurslabel"@nl-NL'

        assert self.labels(statements) == {"nl": "voorkeurslabel"}

    def test_the_label_is_stored_in_the_language_not_the_tag(self):
        resolver = resolvable_label_resolver()
        resolver.label_graph = Graph().parse(
            data='%s <%s> skos:prefLabel "Gezondheid"@nl-NL .' % (self.PREFIXES, self.SUBJECT), format="turtle"
        )

        with patch("ckanext.fairdatapoint.resolver.resolvable_label_resolver.load_graph"):
            translations = resolver.load_and_translate_uri(self.SUBJECT)

        assert translations == [{"term": self.SUBJECT, "term_translation": "Gezondheid", "lang_code": "nl"}]

    def test_the_languages_handed_in_are_used_without_asking_the_schema(self):
        resolver = resolvable_label_resolver()
        resolver.label_graph = Graph().parse(
            data='%s <%s> skos:prefLabel "Gesundheit"@de-DE .' % (self.PREFIXES, self.SUBJECT), format="turtle"
        )

        with patch("ckanext.fairdatapoint.resolver.resolve_languages") as read, patch(
            "ckanext.fairdatapoint.resolver.resolvable_label_resolver.load_graph"
        ):
            translations = resolver.load_and_translate_uri(self.SUBJECT, ["en", "de"])

        read.assert_not_called()
        assert [t["lang_code"] for t in translations] == ["de"]


class TestOnlyAMissingLabelIsRemembered:
    """A host that did not answer says nothing about the label: the job does not give up on the URI for it."""

    URI = "http://example.com/term/1"

    @pytest.fixture(autouse=True)
    def fresh_state(self, monkeypatch):
        monkeypatch.setattr(resolver_module, "SKIP_URIS", set())
        run_scope._run_stores.clear()
        run_scope._current_run.set(None)
        yield
        run_scope._run_stores.clear()
        run_scope._current_run.set(None)

    @staticmethod
    def server_error(status):
        import requests

        response = MagicMock(status_code=status, headers={}, text="")
        response.raise_for_status.side_effect = requests.HTTPError("%d" % status, response=response)
        return response

    @staticmethod
    def failure(name):
        import requests

        return {
            "connection": requests.ConnectionError("no route to host"),
            "timeout": requests.Timeout("timed out"),
        }[name]

    @pytest.mark.parametrize("name", ["connection", "timeout"])
    def test_a_host_that_cannot_be_reached_is_not_remembered_by_the_job(self, name):
        resolver = resolvable_label_resolver()

        with patch("ckanext.fairdatapoint.resolver._get_public", side_effect=self.failure(name)):
            resolver.load_graph(self.URI)

        assert self.URI not in resolver_module.SKIP_URIS
        assert resolver.is_unreachable(self.URI)

    @pytest.mark.parametrize("status", [500, 502, 503, 429, 408])
    def test_a_server_error_is_not_remembered_by_the_job(self, status):
        resolver = resolvable_label_resolver()

        with patch("ckanext.fairdatapoint.resolver._get_public", return_value=self.server_error(status)):
            resolver.load_graph(self.URI)

        assert self.URI not in resolver_module.SKIP_URIS
        assert resolver.is_unreachable(self.URI)

    @pytest.mark.parametrize("status", [400, 401, 403, 404, 410])
    def test_a_source_that_has_no_such_document_is_remembered_by_the_job(self, status):
        resolver = resolvable_label_resolver()

        with patch("ckanext.fairdatapoint.resolver._get_public", return_value=self.server_error(status)):
            resolver.load_graph(self.URI)

        assert self.URI in resolver_module.SKIP_URIS
        assert not resolver.is_unreachable(self.URI)

    def test_content_that_is_no_rdf_is_remembered_by_the_job(self):
        resolver = resolvable_label_resolver()
        response = MagicMock(status_code=200, headers={}, text="this is not RDF")

        with patch("ckanext.fairdatapoint.resolver._get_public", return_value=response):
            resolver.load_graph(self.URI)

        assert self.URI in resolver_module.SKIP_URIS
        assert not resolver.is_unreachable(self.URI)

    def test_the_same_resolver_does_not_ask_an_unreachable_host_twice(self):
        resolver = resolvable_label_resolver()

        with patch("ckanext.fairdatapoint.resolver._get_public", side_effect=self.failure("timeout")) as get:
            resolver.load_graph(self.URI)
            resolver.load_graph(self.URI)

        assert get.call_count == 1

    def test_without_a_harvest_job_the_next_dataset_asks_again(self):
        # one resolver for each dataset, and nothing that outlives it: a blip must not last until the consumer
        # is restarted, as it would in the set of the process
        with patch("ckanext.fairdatapoint.resolver._get_public", side_effect=self.failure("timeout")) as get:
            resolvable_label_resolver().load_graph(self.URI)
            resolvable_label_resolver().load_graph(self.URI)

        assert get.call_count == 2
        assert self.URI not in resolver_module.SKIP_URIS

    @pytest.mark.parametrize("name", ["connection", "timeout"])
    def test_an_unreachable_host_is_remembered_by_the_job_apart_from_the_missing_labels(self, name):
        run_scope.start_run("job-1")

        with patch("ckanext.fairdatapoint.resolver._get_public", side_effect=self.failure(name)):
            resolvable_label_resolver().load_graph(self.URI)

        store = run_scope._run_stores["job-1"]
        assert store[resolver_module.UNREACHABLE_URIS_STORE] == {self.URI}
        assert self.URI not in store.get(resolver_module.SKIP_URIS_STORE, set())

    def test_two_datasets_of_one_job_make_one_request_to_a_host_that_times_out(self):
        # One resolver for each dataset, as `resolve_labels` makes them: a host that hangs costs the job one
        # timeout, not one for every dataset
        run_scope.start_run("job-1")

        with patch("ckanext.fairdatapoint.resolver._get_public", side_effect=self.failure("timeout")) as get:
            first = resolvable_label_resolver()
            first.load_graph(self.URI)
            second = resolvable_label_resolver()
            second.load_graph(self.URI)

        assert get.call_count == 1
        # still not a missing label: a later job asks again, and the caller can tell the two apart
        assert second.is_unreachable(self.URI)
        assert self.URI not in resolver_module._skip_uris()

    def test_the_next_job_asks_an_unreachable_host_again(self):
        with patch("ckanext.fairdatapoint.resolver._get_public", side_effect=self.failure("timeout")) as get:
            run_scope.start_run("job-1")
            resolvable_label_resolver().load_graph(self.URI)
            run_scope.start_run("job-2")
            resolvable_label_resolver().load_graph(self.URI)

        assert get.call_count == 2

    def test_a_request_gives_up_on_a_host_soon(self):
        # A label is best effort: 100 seconds of waiting per term is the harvest of a catalogue that never ends
        connect, read = resolver_module.REQUEST_TIMEOUT

        with patch("ckanext.fairdatapoint.resolver._check_public_destination"), patch(
            "ckanext.fairdatapoint.resolver.requests.get", return_value=MagicMock(status_code=200, headers={})
        ) as get:
            resolver_module._get_public(self.URI, {})

        assert get.call_args.kwargs["timeout"] == resolver_module.REQUEST_TIMEOUT
        assert connect <= 10 and read <= 30

    def test_a_loader_says_whether_a_failure_is_transient(self):
        resolver = resolvable_label_resolver()

        with patch("ckanext.fairdatapoint.resolver._get_public", side_effect=self.failure("timeout")):
            timed_out = resolver._load_generic_graph(self.URI)
        with patch("ckanext.fairdatapoint.resolver._get_public", return_value=self.server_error(404)):
            missing = resolver._load_generic_graph(self.URI)

        assert timed_out is resolver_module.TRANSIENT
        assert missing is False
        # falsy like a failed load, for a caller that only asks whether the graph was loaded
        assert not timed_out

    @pytest.mark.parametrize(["status", "remembered"], [(503, False), (404, True)])
    def test_wikidata_follows_the_same_rule(self, status, remembered):
        uri = "http://www.wikidata.org/entity/Q1"
        resolver = resolvable_label_resolver()

        with patch("ckanext.fairdatapoint.resolver.requests.get", return_value=self.server_error(status)):
            resolver.load_graph(uri)

        assert (uri in resolver_module.SKIP_URIS) is remembered
        assert resolver.is_unreachable(uri) is not remembered

    @pytest.mark.parametrize(["status", "remembered"], [(503, False), (404, True)])
    @patch("ckanext.fairdatapoint.resolver.get_bioportal_api_key", return_value="key")
    def test_bioontology_follows_the_same_rule(self, _key, status, remembered):
        uri = "http://purl.bioontology.org/ontology/ICD10CM/U07.1"
        resolver = resolvable_label_resolver()

        with patch("ckanext.fairdatapoint.resolver.requests.get", return_value=MagicMock(status_code=status, text="")):
            resolver.load_graph(uri)

        assert (uri in resolver_module.SKIP_URIS) is remembered
        assert resolver.is_unreachable(uri) is not remembered


class TestSkipUrisPerHarvestJob:
    """URIs that failed to load are not tried again during one harvest job, and forgotten
    with it."""

    URI = "http://purl.bioontology.org/ontology/ICD10CM/U07.1"

    @pytest.fixture(autouse=True)
    def clean_state(self):
        run_scope._run_stores.clear()
        run_scope._current_run.set(None)
        resolver_module.SKIP_URIS.clear()
        yield
        run_scope._run_stores.clear()
        run_scope._current_run.set(None)
        resolver_module.SKIP_URIS.clear()

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    @patch("ckanext.fairdatapoint.resolver.get_bioportal_api_key", return_value=None)
    def test_a_failed_uri_is_kept_in_the_set_of_the_harvest_job(self, _api_key, _get):
        run_scope.start_run("job-1")

        resolvable_label_resolver().load_graph(self.URI)

        assert run_scope._run_stores["job-1"][resolver_module.SKIP_URIS_STORE] == {self.URI}
        assert self.URI not in resolver_module.SKIP_URIS

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    @patch("ckanext.fairdatapoint.resolver.get_bioportal_api_key", return_value=None)
    def test_a_failed_uri_is_not_tried_again_in_the_same_job(self, _api_key, _get):
        run_scope.start_run("job-1")
        resolver = resolvable_label_resolver()

        with patch.object(
            resolvable_label_resolver, "_load_bioontology_graph", return_value=False
        ) as loader:
            resolver.load_graph(self.URI)
            resolver.load_graph(self.URI)
            resolvable_label_resolver().load_graph(self.URI)

        assert loader.call_count == 1

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    @patch("ckanext.fairdatapoint.resolver.get_bioportal_api_key", return_value=None)
    def test_another_job_tries_a_failed_uri_again(self, _api_key, _get):
        run_scope.start_run("job-1")
        with patch.object(
            resolvable_label_resolver, "_load_bioontology_graph", return_value=False
        ) as loader:
            resolvable_label_resolver().load_graph(self.URI)

            run_scope.start_run("job-2")
            resolvable_label_resolver().load_graph(self.URI)

        assert loader.call_count == 2

    @patch("ckan.model.Session")
    @patch("ckanext.fairdatapoint.resolver.requests.get")
    @patch("ckanext.fairdatapoint.resolver.get_bioportal_api_key", return_value=None)
    def test_the_set_is_dropped_when_the_job_is_not_running_anymore(
        self, _api_key, _get, session
    ):
        run_scope.start_run("job-1")
        resolvable_label_resolver().load_graph(self.URI)
        session.query.return_value.filter.return_value.filter.return_value = []

        run_scope.forget_finished_runs(force=True)

        assert run_scope._run_stores == {}

    @patch("ckanext.fairdatapoint.resolver.requests.get")
    @patch("ckanext.fairdatapoint.resolver.get_bioportal_api_key", return_value=None)
    def test_without_a_harvest_job_the_process_wide_set_is_used(self, _api_key, _get):
        resolvable_label_resolver().load_graph(self.URI)

        assert self.URI in resolver_module.SKIP_URIS
        assert run_scope._run_stores == {}
