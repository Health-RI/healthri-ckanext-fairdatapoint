# SPDX-FileCopyrightText: 2023 Civity
# SPDX-FileContributor: 2024 Stichting Health-RI
#
# SPDX-License-Identifier: AGPL-3.0-only
import json
import logging

from ckan.plugins import implements, toolkit

from ckanext.dcat.interfaces import IDCATRDFHarvester
from ckanext.dcat.metadata_profiles import (
    ORIGIN_RDF_PROFILE,
    MetadataProfileError,
    enabled_profiles,
    installed_rdf_profiles,
)
from ckanext.dcat.harvesters.guard import guard_gather
from ckanext.fairdatapoint.harvesters.civity_harvester import (
    DROP_INVALID_VALUES,
    CivityHarvester,
    HarvestSourceConfigError,
)
from ckanext.fairdatapoint.harvesters.config import (
    get_harvester_int_setting,
    get_harvester_setting,
)
from ckanext.fairdatapoint.harvesters.domain.fair_data_point import (
    REQUEST_TIMEOUT as FDP_REQUEST_TIMEOUT,
)
from ckanext.fairdatapoint.harvesters.domain.fair_data_point_record_provider import (
    FairDataPointRecordProvider,
)
from ckanext.fairdatapoint.harvesters.domain.fair_data_point_record_to_package_converter import (
    FairDataPointRecordToPackageConverter,
)
from ckanext.fairdatapoint.harvesters.metadata_profile import resolve_fdp_profile
from ckanext.fairdatapoint.run_scope import start_run

PROFILE = "profile"
HARVEST_CATALOG = "harvest_catalogs"
REQUEST_TIMEOUT = "request_timeout"
DEFAULT_REQUEST_TIMEOUT = FDP_REQUEST_TIMEOUT
# The metadata profile every deployment has; a raw `profile` chain is the same thing as it, less one RDF profile.
GDI_CURRENT = "gdi_current"

log = logging.getLogger(__name__)


class FairDataPointCivityHarvester(CivityHarvester):
    # The jobs of this harvester set the run in the import stage (see CivityHarvester.import_stage), but a
    # `dcat_rdf` source that parses with the FDP profile (`"profile": "fairdatapoint_dcat_ap"`) resolves the
    # labels of a whole source in the gather stage of ckanext-dcat. That stage only tells the plugins which
    # harvest job it is through this interface, so the hook below is the one place where the run is set for
    # those jobs. Without it their label caches would outlive the job.
    implements(IDCATRDFHarvester, inherit=True)

    def before_download(self, url, harvest_job):
        start_run(harvest_job.id)
        return url, []

    @staticmethod
    def _request_timeout(harvest_config_dict):
        """
        The request timeout of the source, else of the deployment.

        A value that is not an integer raises HarvestSourceConfigError, like the rest of a configuration the stages
        cannot use: every stage reports that, where the ValueError of ``asint`` would escape it and make
        ckanext-harvest redeliver the message (fetch) or stop its gather consumer (gather).
        """
        try:
            return get_harvester_int_setting(
                harvest_config_dict, REQUEST_TIMEOUT, DEFAULT_REQUEST_TIMEOUT
            )
        except (TypeError, ValueError):
            raise HarvestSourceConfigError(
                "The request timeout ('{0}' of the harvest source, else ckanext.fairdatapoint.{0}) "
                "must be an integer".format(REQUEST_TIMEOUT)
            )

    def setup_record_provider(self, harvest_url, harvest_config_dict):
        # The catalog setting can be set on CKAN level and overridden in the harvest source config
        harvest_catalogs = get_harvester_setting(
            harvest_config_dict, HARVEST_CATALOG, False
        )
        request_timeout = self._request_timeout(harvest_config_dict)

        self.record_provider = FairDataPointRecordProvider(
            harvest_url,
            harvest_catalogs,
            request_timeout=request_timeout,
        )

    def validate_config(self, config):
        """Called when a harvest source is saved; any exception rejects the config with its message."""
        if not config:
            config_dict = {}
        else:
            try:
                config_dict = json.loads(config)
            except ValueError as error:
                raise ValueError("The configuration is not valid JSON: {0}".format(error))
            if not isinstance(config_dict, dict):
                raise ValueError("The configuration must be a JSON object")

        # The profile and the request timeout are validated here; the other keys keep being read leniently.
        resolve_fdp_profile(config_dict, toolkit.config, installed_rdf_profiles())
        self._request_timeout(config_dict)
        if DROP_INVALID_VALUES in config_dict and not isinstance(config_dict[DROP_INVALID_VALUES], bool):
            raise ValueError("'{0}' must be true or false".format(DROP_INVALID_VALUES))

        return config

    @guard_gather
    def gather_stage(self, harvest_job):
        source = harvest_job.source
        try:
            # Against the installed profiles too: one that is not installed would otherwise pass here
            # and fail on every dataset in the import stage, after a fetch of each from the FDP.
            config_dict = self._get_harvest_config(source.config)
            resolved = self._resolve_profile(config_dict, installed_rdf_profiles())
            # The record provider is set up from the same configuration in the gather stage proper, which
            # raises for a timeout that is not an integer: check it here, where the error is reported.
            self._request_timeout(config_dict)
        except (HarvestSourceConfigError, MetadataProfileError) as error:
            # No fallback to the main profile: it would change the shape of the data unnoticed. Fail
            # the job through a gather error: raising would stop ckanext-harvest's gather consumer.
            self._save_gather_error(
                "Harvest source {0} cannot be harvested: {1}".format(source.id, error),
                harvest_job,
            )
            return None

        log.info(
            "Harvest job %s of source %s uses %s",
            harvest_job.id,
            source.id,
            resolved.describe(),
        )
        self._warn_when_outside_the_metadata_profiles(source, resolved)

        return super().gather_stage(harvest_job)

    @staticmethod
    def _warn_when_outside_the_metadata_profiles(source, resolved):
        """
        Say in the log that a source with a raw ``profile`` chain is not covered by the metadata profiles.

        It is parsed with exactly the RDF profiles it lists, and the clean-up of ``fairdatapoint_additive``
        is not added. That is as intended, and only worth a line where the deployment has enabled a
        metadata profile besides gdi_current: for gdi_current alone the chain is the same.
        """
        if resolved.origin != ORIGIN_RDF_PROFILE:
            return
        others = [name for name in enabled_profiles(toolkit.config) if name != GDI_CURRENT]
        if others:
            log.warning(
                "Harvest source %s uses the 'profile' key (%s), so it is parsed with exactly those RDF profiles "
                "and not with a metadata profile of this deployment (%s). Select one with 'metadata_profile' "
                "instead. For gdi_current that also adds euro_dcat_ap_nl to the chain.",
                source.id,
                ", ".join(resolved.rdf_profiles),
                ", ".join(enabled_profiles(toolkit.config)),
            )

    def setup_record_to_package_converter(self, harvest_url, harvest_config_dict):
        # The chain as ckanext-dcat resolved it, also for a raw `profile` of the source: that is split on
        # commas as well as spaces, which the converter would not do with the string as written.
        resolved = self._resolve_profile(harvest_config_dict)

        self.record_to_package_converter = FairDataPointRecordToPackageConverter(resolved.rdf_profiles)

    @staticmethod
    def _resolve_profile(harvest_config_dict, installed=None):
        return resolve_fdp_profile(harvest_config_dict, toolkit.config, installed)

    @staticmethod
    def info():
        return {
            "name": "fair_data_point_harvester",
            "title": "FAIR data point harvester",
            "description": "Harvester for end points implementing the FAIR data point protocol",
        }
