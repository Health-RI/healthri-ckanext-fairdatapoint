# SPDX-FileCopyrightText: 2023 Civity
# SPDX-FileContributor: 2024 Stichting Health-RI
#
# SPDX-License-Identifier: AGPL-3.0-only


import logging
import re
from typing import Iterable, KeysView, Union
from collections import deque

import requests
from rdflib import DCAT, DCTERMS, RDF, BNode, Graph, Literal, Namespace, URIRef
from rdflib.term import Node
from requests import HTTPError, JSONDecodeError

from ckanext.fairdatapoint.harvesters.domain.fair_data_point import (
    REQUEST_TIMEOUT,
    FairDataPoint,
)
from ckanext.fairdatapoint.harvesters.domain.graph_to_fdp_record_mapper import (
    GraphToFdpRecordMapper,
)
from ckanext.fairdatapoint.harvesters.domain.identifier import Identifier

ADMS = Namespace("http://www.w3.org/ns/adms#")
HEALTH = Namespace("http://healthdataportal.eu/ns/health#")
LDP = Namespace("http://www.w3.org/ns/ldp#")
VCARD = Namespace("http://www.w3.org/2006/vcard/ns#")

# The links from a dataset to its distributions. A sample and an analytics distribution are distributions that the
# FDP keeps as documents of their own, like the distributions under dcat:distribution.
DISTRIBUTION_PREDICATES = (DCAT.distribution, ADMS.sample, HEALTH.analytics)

log = logging.getLogger(__name__)


class FairDataPointRecordProvider:

    def __init__(
        self,
        fdp_end_point: str,
        harvest_catalogs: bool = False,
        request_timeout: int = REQUEST_TIMEOUT,
    ):
        self.fair_data_point = FairDataPoint(
            fdp_end_point, request_timeout=request_timeout
        )
        self.harvest_catalogs = harvest_catalogs
        self.request_timeout = request_timeout

    def get_record_ids(self) -> KeysView[str]:
        log.debug(
            "FAIR Data Point get_records from {}".format(
                self.fair_data_point.fdp_end_point
            )
        )
        result = dict()
        for fdp_record in self._breadth_first_search_records(
            self.fair_data_point.fdp_end_point
        ):
            if self.harvest_catalogs and fdp_record.is_catalog():
                identifier = Identifier("")
                identifier.add("catalog", str(fdp_record.url))
                result[identifier.guid] = fdp_record.url
            elif fdp_record.is_dataset():
                identifier = Identifier("")
                identifier.add("dataset", str(fdp_record.url))
                result[identifier.guid] = fdp_record.url
            elif fdp_record.is_dataseries():
                identifier = Identifier("")
                identifier.add("dataseries", str(fdp_record.url))
                result[identifier.guid] = fdp_record.url
        return result.keys()

    def get_record_by_id(self, guid: str) -> str:
        """
        Return the record at `guid` as Turtle, with the information of its distributions (also its samples and
        analytics distributions) and contact point merged into it.
        """
        log.debug(
            "FAIR data point get_record_by_id from {} for {}".format(
                self.fair_data_point.fdp_end_point, guid
            )
        )

        identifier = Identifier(guid)

        subject_url = identifier.get_id_value()

        g = self.fair_data_point.get_graph(subject_url)

        subject_uri = URIRef(subject_url)

        self._remove_fdp_defaults(g, subject_uri)

        # Add information from the distributions, samples and analytics to the graph
        distribution_uris = []
        for predicate in DISTRIBUTION_PREDICATES:
            for distribution_uri in g.objects(subject=subject_uri, predicate=predicate):
                if distribution_uri not in distribution_uris:
                    distribution_uris.append(distribution_uri)

        for distribution_uri in distribution_uris:
            self._add_distribution(g, distribution_uri)

        # Look-up contact information
        for contact_point_uri in self.get_values(g, subject_uri, DCAT.contactPoint):
            if isinstance(contact_point_uri, URIRef):
                self._parse_contact_point(
                    g=g, subject_uri=subject_uri, contact_point_uri=contact_point_uri
                )

        result = g.serialize(format="ttl")

        return result

    def _add_distribution(self, g: Graph, distribution_uri: Node):
        """
        Merge the document of a distribution (or of a sample or analytics distribution) into `g`.
        When the document cannot be fetched the link stays a bare reference.
        """
        distribution_g = self.fair_data_point.get_graph(distribution_uri)

        self._remove_fdp_defaults(distribution_g, distribution_uri)

        for predicate in distribution_g.predicates(subject=distribution_uri):
            for distr_attribute_value in self.get_values(
                distribution_g, distribution_uri, predicate
            ):
                g.add((distribution_uri, predicate, distr_attribute_value))

                # If the predicate is accessService, loop through the access service and add its values
                if predicate == DCAT.accessService:
                    self._copy_blank_node_recursively(
                        distribution_g, g, distr_attribute_value
                    )

    def _parse_contact_point(
        self, g: Graph, subject_uri: URIRef, contact_point_uri: URIRef
    ):
        """
        Replace an ORCID contact point with a VCard that holds the name from the ORCID record.
        Other contact points are left as they are.
        """

        if "orcid" in str(contact_point_uri):
            g.remove((subject_uri, DCAT.contactPoint, contact_point_uri))
            vcard_node = BNode()
            g.add((subject_uri, DCAT.contactPoint, vcard_node))
            g.add((vcard_node, RDF.type, VCARD.Kind))
            g.add((vcard_node, VCARD.hasUID, contact_point_uri))
            try:
                orcid_response = requests.get(
                    str(contact_point_uri).rstrip("/") + "/public-record.json",
                    timeout=self.request_timeout,
                )
                json_orcid_response = orcid_response.json()
                name = json_orcid_response["displayName"]
                g.add((vcard_node, VCARD.fn, Literal(name)))
            except (JSONDecodeError, HTTPError) as e:
                log.error(f"Failed to get data from ORCID for {contact_point_uri}: {e}")

    @staticmethod
    def get_values(
        graph: Graph,
        subject: Union[str, URIRef, Node],
        predicate: Union[str, URIRef, Node],
    ) -> Iterable[Node]:
        subject_uri = URIRef(subject)
        predicate_uri = URIRef(predicate)

        for value in graph.objects(subject=subject_uri, predicate=predicate_uri):
            yield value

    def _map_record(self, url: str):
        mapper = GraphToFdpRecordMapper(url)
        graph = self.fair_data_point.get_graph(url)
        return mapper.map(graph)

    def _breadth_first_search_records(self, start_url: str):
        queue = deque([start_url])
        visited = set()
        while queue:
            url = queue.popleft()
            if url in visited:
                continue
            visited.add(url)
            record = self._map_record(url)
            if record:
                yield record
                queue.extend(record.children())

    @staticmethod
    def _copy_blank_node_recursively(
        source_graph: Graph, target_graph: Graph, node: Node
    ):
        """Iteratively copy all triples for a blank node and any nested blank nodes."""
        queue = deque([node])
        visited = set()

        while queue:
            current = queue.popleft()
            if current in visited:
                continue
            visited.add(current)

            for predicate, obj in source_graph.predicate_objects(subject=current):
                target_graph.add((current, predicate, obj))
                if isinstance(obj, BNode):
                    queue.append(obj)

    @staticmethod
    def _remove_fdp_defaults(g, subject_uri):
        for s, p, o in g.triples((subject_uri, DCTERMS.accessRights, None)):
            access_rights_default = URIRef(f"{subject_uri}#accessRights")
            if o == access_rights_default:
                g.remove((subject_uri, DCTERMS.accessRights, o))
                g.remove((access_rights_default, None, None))

        for subject, obj in list(g.subject_objects(DCTERMS.conformsTo)):
            if isinstance(obj, URIRef) and re.match(
                r"^https?://.*/profile/", str(obj), re.IGNORECASE
            ):
                g.remove((subject, DCTERMS.conformsTo, obj))
