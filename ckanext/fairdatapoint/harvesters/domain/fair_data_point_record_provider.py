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

# The FDP writes the blank nodes of a document as IRIs of this scheme (internalURI:publisher0). Every document
# numbers its own, so the nodes of two documents with the same name are not the same node.
INTERNAL_URI_SCHEME = "internalURI:"

log = logging.getLogger(__name__)


def _is_internal(node: Node) -> bool:
    return isinstance(node, URIRef) and str(node).startswith(INTERNAL_URI_SCHEME)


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
        analytics distributions, and their access services), its variables and its contact point merged into it.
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

        # Add information from the distributions, samples and analytics, and from the variables, to the graph
        fetched = set()
        for predicate in DISTRIBUTION_PREDICATES:
            for distribution_uri in list(g.objects(subject=subject_uri, predicate=predicate)):
                self._add_document(g, distribution_uri, fetched, follow=(DCAT.accessService,))
        for variables_uri in list(g.objects(subject=subject_uri, predicate=HEALTH.hasVariables)):
            self._add_document(g, variables_uri, fetched)

        # Look-up contact information
        for contact_point_uri in self.get_values(g, subject_uri, DCAT.contactPoint):
            if isinstance(contact_point_uri, URIRef):
                self._parse_contact_point(
                    g=g, subject_uri=subject_uri, contact_point_uri=contact_point_uri
                )

        result = g.serialize(format="ttl")

        return result

    def _add_document(self, g: Graph, uri: Node, fetched: set, follow: tuple = ()):
        """
        Merge the document at `uri` (a distribution, sample, analytics distribution, access service or table
        group of variables) into `g`: its own properties and the parts of it that the FDP writes as blank nodes.
        When the document cannot be fetched the link stays a bare reference. A document is fetched once.

        The objects of the `follow` predicates that are not part of the document are documents themselves and
        are merged the same way.
        """
        if not isinstance(uri, URIRef) or _is_internal(uri) or uri in fetched:
            return
        fetched.add(uri)

        document_g = self.fair_data_point.get_graph(uri)

        self._remove_fdp_defaults(document_g, uri)

        self._copy_with_internal_nodes(document_g, g, uri)

        for predicate in follow:
            for linked_uri in list(document_g.objects(subject=uri, predicate=predicate)):
                if not any(document_g.predicates(subject=linked_uri)):
                    self._add_document(g, linked_uri, fetched)

    @staticmethod
    def _copy_with_internal_nodes(source_graph: Graph, target_graph: Graph, subject: URIRef):
        """
        Copy the triples of `subject` and of the blank nodes reachable from it. An internal node gets a blank
        node of its own, so that it cannot merge with an equally named node of another document.
        """
        renamed = {}

        def target_of(node: Node) -> Node:
            if _is_internal(node):
                return renamed.setdefault(node, BNode())
            return node

        queue = deque([subject])
        visited = set()
        while queue:
            current = queue.popleft()
            if current in visited:
                continue
            visited.add(current)

            for predicate, obj in source_graph.predicate_objects(subject=current):
                target_graph.add((target_of(current), predicate, target_of(obj)))
                if isinstance(obj, BNode) or _is_internal(obj):
                    queue.append(obj)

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

    def _map_record(self, url: str, root: bool = False):
        mapper = GraphToFdpRecordMapper(url)
        graph = self.fair_data_point.get_graph(url)
        if root and graph is not None and len(graph) == 0:
            # An unreachable or non-RDF end point gives an empty graph, which the mapper turns into a record with
            # nothing in it: the gather would list no records and end ok. Raised, the gather records the error.
            raise ValueError(f"The FAIR Data Point at {url} gave no record: it is unreachable or not RDF")
        return mapper.map(graph)

    def _breadth_first_search_records(self, start_url: str):
        queue = deque([start_url])
        visited = set()
        while queue:
            url = queue.popleft()
            if url in visited:
                continue
            visited.add(url)
            record = self._map_record(url, root=url == start_url)
            if record:
                yield record
                queue.extend(record.children())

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
