# SPDX-FileCopyrightText: 2023 Civity
# SPDX-FileContributor: 2024 Stichting Health-RI
#
# SPDX-License-Identifier: AGPL-3.0-only

import logging
from typing import Any, Dict, Optional, Sequence, Union

from ckanext.dcat.profiles import DCAT
from ckanext.dcat.processors import RDFParserException
from ckanext.fairdatapoint.harvesters.domain.identifier import Identifier
from ckanext.fairdatapoint.processors import FairDataPointRDFParser

log = logging.getLogger(__name__)


class FairDataPointRecordToPackageConverter:
    def __init__(self, profile: Union[str, Sequence[str]]):
        # Space-separated RDF profile names (e.g. "fairdatapoint_dcat_ap euro_dcat_ap_nl", the
        # `ckanext.dcat.rdf.profiles` convention), or a list of them for the chain of a metadata profile.
        self.profile = profile

    def record_to_package(
        self, guid: str, record: str, series_mapping=None, problems=None
    ) -> Optional[Dict[str, Any]]:
        chain = self.profile.split() if isinstance(self.profile, str) else list(self.profile)
        # A value that is not an integer where one is expected is kept, so that the import can leave it out of the
        # dataset and report it (ckanext.dcat.harvesters.invalid_values) instead of losing it unnoticed.
        parser = FairDataPointRDFParser(profiles=chain, keep_invalid_values=True)
        if problems is not None:
            # What the profiles did not read of this record: the caller saves it on the harvest object
            parser.problems = problems

        try:
            parser.parse(record, _format="ttl")

            identifier = Identifier(guid)
            datatype = identifier.get_id_type()
            if datatype == "catalog":
                items = list(parser.catalogs())
            elif datatype == "dataseries":
                items = list(parser.dataset_series())
            else:
                items = list(parser.datasets(series_mapping=series_mapping))
                self._report_series_left_out(guid, parser, series_mapping)

            if not items:
                log.warning("No %s found in RDF", datatype)
                return None

            return items[0]  # Assuming single item per record
        except RDFParserException as e:
            raise Exception(f"Error parsing the RDF content [{record}]: {e}") from e

    @staticmethod
    def _report_series_left_out(guid, parser, series_mapping):
        """
        Say in the log which series of the dataset were not linked.

        A dataset is linked only to the series this source has imported. The parser skips the others
        without a word: a series of another source, one that failed to import, or one that is
        imported after the dataset. The last one is linked on the next harvest.
        """
        mapped = set(series_mapping or {})
        left_out = sorted(
            {str(series) for series in parser.g.objects(None, DCAT.inSeries)} - mapped
        )
        if left_out:
            log.warning(
                "Dataset %s is in the series %s, which this source has not imported: the link is "
                "left out and is made on the harvest that finds the series",
                guid,
                ", ".join(left_out),
            )
