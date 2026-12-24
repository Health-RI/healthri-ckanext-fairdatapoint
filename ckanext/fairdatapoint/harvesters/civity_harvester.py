# SPDX-FileCopyrightText: 2023 Civity
# SPDX-FileContributor: 2024 Stichting Health-RI
#
# SPDX-License-Identifier: AGPL-3.0-only

from sqlalchemy import true
import cgitb
import json
import logging
import re
import sys
import uuid
import warnings
from abc import abstractmethod

import ckan.plugins.toolkit as toolkit
from ckan import model
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from ckanext.dcat.harvesters.base import DCATHarvester
from ckanext.dcat.harvesters.guard import guard_fetch, guard_gather, guard_import
from ckanext.dcat.harvesters.invalid_values import call_dropping_invalid_values
from ckanext.dcat.problems import DISTRIBUTION, messages_for_drops, messages_for_parse_problems, object_error_messages
# The key of the source configuration and how it is read are those of the DCAT RDF harvester: one setting
# means the same in every harvester of the deployment. FDP drops a value on a create only (see import_stage).
from ckanext.dcat.harvesters.rdf import DROP_INVALID_VALUES_KEY as DROP_INVALID_VALUES  # noqa: F401
from ckanext.dcat.harvesters.rdf import drops_invalid_values
from ckanext.dcat.metadata_profiles import MetadataProfileError
from ckanext.fairdatapoint.harvesters.domain.identifier import Identifier
from ckanext.fairdatapoint.run_scope import start_run
from ckanext.fairdatapoint.schema_fields import drop_fields_not_in_the_schema
from ckanext.harvest.harvesters import HarvesterBase
from ckanext.harvest.model import HarvestObject
from ckanext.harvest.model import HarvestObjectExtra as HOExtra
from ckanext.harvest.model import HarvestSource

ID = "id"

log = logging.getLogger(__name__)

_PACKAGE_NAME_KEY_VIOLATION_RE = re.compile(r'unique constraint "package_name_key"')

# A new package's name is picked via a check-then-insert (see
# HarvesterBase._gen_new_name): another harvest process can commit a package
# under that same name in the gap between the check and our own insert. This
# bounds how many times we regenerate the name and retry before giving up.
MAX_NAME_CONFLICT_RETRIES = 3

def text_traceback():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = "the original traceback:".join(
            cgitb.text(sys.exc_info()).split("the original traceback:")[1:]
        ).strip()
    return res


class CivityHarvesterException(Exception):
    pass


class HarvestSourceConfigError(ValueError):
    """The configuration of a harvest source cannot be used (not JSON, not an object, a bad timeout)."""


class CivityHarvester(HarvesterBase):
    """
    A Harvester base class for multiple harvesters. This class contains the harvester bookkeeping and delegates
    the harvester specific work to a RecordProvider (to access records from a harvest source) and a
    RecordToPackageConverter to convert proprietary data from the harvest source to CKAN packages.
    """

    record_provider = None

    record_to_package_converter = None

    @abstractmethod
    def setup_record_provider(self, harvest_url, harvest_config_dict):
        pass

    @abstractmethod
    def setup_record_to_package_converter(self, harvest_url, harvest_config_dict):
        pass

    @guard_gather
    def gather_stage(self, harvest_job):
        """
        The gather stage will receive a HarvestJob object and will be
        responsible for:
            - gathering all the necessary objects to fetch on a later.
              stage (e.g. for a CSW server, perform a GetRecords request)
            - creating the necessary HarvestObjects in the database, specifying
              the guid and a reference to its job. The HarvestObjects need a
              reference date with the last modified date for the resource, this
              may need to be set in a different stage depending on the type of
              source.
            - creating and storing any suitable HarvestGatherErrors that may
              occur.
            - returning a list with all the ids of the created HarvestObjects.
            - to abort the harvest, create a HarvestGatherError and raise an
              exception. Any created HarvestObjects will be deleted. Subclasses
              may store the error and return None instead, which keeps a
              ckanext-harvest gather consumer running.

        :param harvest_job: HarvestJob object
        :returns: A list of HarvestObject ids
        """

        logger = logging.getLogger(__name__ + ".gather_stage")

        logger.debug("Starting gather_stage for job: [%r]", harvest_job)

        #
        result = []

        self.setup_record_provider(
            harvest_job.source.url, self._get_harvest_config(harvest_job.source.config)
        )

        guids_to_package_ids = self._get_guids_to_package_ids_from_database(harvest_job)

        guids_in_db = set(guids_to_package_ids.keys())

        guids_in_harvest = self._get_guids_in_harvest(harvest_job)
        if guids_in_harvest:
            # Sort so that dataseries are processed before datasets
            guids_in_harvest = sorted(
                guids_in_harvest,
                key=lambda g: 0 if "dataseries=" in g else 1
            )

            guids_in_harvest_set = set(guids_in_harvest)

            # Lists in the sorted order: a set would lose it, and a dataset imported before the series it is
            # in would be left without the link until the next harvest.
            new = [guid for guid in guids_in_harvest if guid not in guids_in_db]
            delete = guids_in_db - guids_in_harvest_set
            change = [guid for guid in guids_in_harvest if guid in guids_in_db]

            for guid in new:
                existing = (
                    model.Session.query(HarvestObject)
                    .filter_by(guid=guid, harvest_source_id=harvest_job.source.id, harvest_job_id=harvest_job.id)
                    .first())
                if not existing:
                    obj = HarvestObject(
                        guid=guid,
                        job=harvest_job,
                        extras=[HOExtra(key="status", value="new")],
                    )
                    obj.save()
                    result.append(obj.id)
                else:
                    logger.info(
                        "Duplicate HarvestObject for guid [%s] and source [%s] already exists. Skipping.",
                        guid, harvest_job.source.id
                    )
            for guid in change:
                obj = HarvestObject(
                    guid=guid,
                    job=harvest_job,
                    package_id=guids_to_package_ids[guid],
                    extras=[HOExtra(key="status", value="change")],
                )
                obj.save()
                result.append(obj.id)
            for guid in delete:
                obj = HarvestObject(
                    guid=guid,
                    job=harvest_job,
                    package_id=guids_to_package_ids[guid],
                    extras=[HOExtra(key="status", value="delete")],
                )
                # TODO: the old objects are marked not current already, so if deleting the package
                # fails in the import stage, the package is orphaned and never deleted again.
                # Only this source's objects: another source can hold the same guid.
                model.Session.query(HarvestObject).filter_by(
                    guid=guid, harvest_source_id=harvest_job.source.id
                ).update({"current": False}, False)
                obj.save()
                result.append(obj.id)


        logger.debug("Finished gather_stage for job: [%r]", harvest_job)

        return result

    @guard_fetch
    def fetch_stage(self, harvest_object):
        """
        The fetch stage will receive a HarvestObject object and will be
        responsible for:
            - getting the contents of the remote object (e.g. for a CSW server,
              perform a GetRecordById request).
            - saving the content in the provided HarvestObject.
            - creating and storing any suitable HarvestObjectErrors that may
              occur.
            - returning True if everything is ok (the object should now be
              imported) or False if there were errors.

        :param harvest_object: HarvestObject object
        :returns: True if successful, False if not successful
        """

        logger = logging.getLogger(__name__ + ".fetch_stage")

        logger.debug("Starting fetch_stage for harvest object [%s]", harvest_object.id)

        try:
            self.setup_record_provider(
                harvest_object.source.url,
                self._get_harvest_config(harvest_object.source.config),
            )
        except (HarvestSourceConfigError, MetadataProfileError) as error:
            # Raising would make ckanext-harvest redeliver the message instead of failing the object.
            self._save_object_error(str(error), harvest_object)
            return False

        # Check harvest object status
        status = self._get_object_extra(harvest_object, "status")

        if status == "delete":
            # No need to fetch anything, just pass to the import stage
            result = True

        else:
            identifier = harvest_object.guid
            try:
                record = self.record_provider.get_record_by_id(identifier)

                if record:
                    try:
                        # Save the fetch contents in the HarvestObject
                        harvest_object.content = record
                        harvest_object.save()
                    except Exception as e:
                        self._save_object_error(
                            "Error saving harvest object for identifier [%s] [%r]"
                            % (identifier, e),
                            harvest_object,
                        )
                        return False

                    model.Session.commit()

                    logger.debug(
                        "Record content saved for ID [%s], harvest object ID [%s]",
                        harvest_object.guid,
                        harvest_object.id,
                    )

                    result = True
                else:
                    self._save_object_error(
                        "Empty record for identifier %s" % identifier, harvest_object
                    )
                    result = False

            except (
                Exception
            ):  # Broad exception because of unpredictability of Exceptions
                self._save_object_error(
                    "Error getting the record with identifier [%s] from record provider"
                    % identifier,
                    harvest_object,
                )
                result = False

        logger.debug("Finished fetch_stage for harvest object [%s]", harvest_object.id)

        return result

    @guard_import
    def import_stage(self, harvest_object):
        """
        The import stage will receive a HarvestObject object and will be
        responsible for:
            - performing any necessary action with the fetched object (e.g.
              create, update or delete a CKAN package).
              Note: if this stage creates or updates a package, a reference
              to the package should be added to the HarvestObject.
            - setting the HarvestObject.package (if there is one)
            - setting the HarvestObject.current for this harvest:
               - True if successfully created/updated
               - False if successfully deleted
            - setting HarvestObject.current to False for previous harvest
              objects of this harvest source if the action was successful.
            - creating and storing any suitable HarvestObjectErrors that may
              occur.
            - creating the HarvestObject - Package relation (if necessary)
            - returning True if the action was done or False if there were errors.

        The stage can be run again on one harvest object with `ckan harvester import`.

        :param harvest_object: HarvestObject object
        :returns: True if the action was done, False if there were errors.
        """

        logger = logging.getLogger(__name__ + ".import_stage")

        logger.debug("Starting import stage for harvest_object [%s]", harvest_object.id)

        status = self._get_object_extra(harvest_object, "status")

        if status == "delete":
            # A delete needs no profile: it must not fail because the profile of the source is gone.
            # Delete package
            context = {
                "model": model,
                "session": model.Session,
                "user": self._get_user_name(),
            }

            toolkit.get_action("package_delete")(
                context, {ID: harvest_object.package_id}
            )
            logger.info(
                "Deleted package {0} with guid {1}".format(
                    harvest_object.package_id, harvest_object.guid
                )
            )

            return True

        if harvest_object.content is None:
            self._save_object_error(
                "Empty content for object %s" % harvest_object.id,
                harvest_object,
                "Import",
            )
            return False

        try:
            harvest_config = self._get_harvest_config(harvest_object.source.config)
            self.setup_record_to_package_converter(harvest_object.source.url, harvest_config)
        except (HarvestSourceConfigError, MetadataProfileError) as error:
            # The profile of the source was retired or its configuration broken after the gather stage.
            # Raising would make ckanext-harvest redeliver the message instead of failing the object.
            self._save_object_error(str(error), harvest_object, "Import")
            return False

        try:
            identifier_harvest_object = Identifier(harvest_object.guid)
            datatype = identifier_harvest_object.get_id_type()
            # Label caches of this harvest job are scoped to it, see run_scope
            start_run(harvest_object.harvest_job_id)

            problems = []
            if datatype == "dataset":
                # Build mapping from dataseries GUID to package ID for the active dataset_series this source
                # imported: a dataset is linked to the series of its own source only
                series_results = model.Session.query(model.PackageExtra.value, model.Package.id) \
                    .join(model.Package) \
                    .join(HarvestObject, HarvestObject.package_id == model.Package.id) \
                    .filter(model.PackageExtra.key == 'guid') \
                    .filter(model.Package.type == 'dataset_series') \
                    .filter(model.Package.state == 'active') \
                    .filter(HarvestObject.harvest_source_id == harvest_object.harvest_source_id) \
                    .distinct() \
                    .all()
                series_mapping = {guid: {"id": series_id} for guid, series_id in series_results}
                package_dict = self.record_to_package_converter.record_to_package(
                    harvest_object.guid, str(harvest_object.content), series_mapping=series_mapping, problems=problems
                )
            else:
                package_dict = self.record_to_package_converter.record_to_package(
                    harvest_object.guid, str(harvest_object.content), problems=problems
                )
            if package_dict:
                for message in object_error_messages(messages_for_parse_problems(problems, package_dict)):
                    self._save_object_error(message, harvest_object, "Import")
            if not package_dict:
                raise CivityHarvesterException("The record holds no {0}".format(datatype))
            package_dict.setdefault("extras", []).append({"key": "guid", "value": identifier_harvest_object.get_id_value()})
        except Exception as e:
            logger.error(
                "Error converting record to package for identifier [%s] [%r]"
                % (harvest_object.id, e)
            )
            self._save_object_error(
                "Error converting record to package for identifier [%s] [%r]"
                % (harvest_object.id, e),
                harvest_object,
            )
            return False

        if status == "new":
            adopted = self._find_package_to_adopt(harvest_object, identifier_harvest_object)
            if adopted:
                # What a source finds again after its harvest history was cleared: an update, not a second copy
                logger.info(
                    "Adopting the existing package [%s] for guid [%s] instead of creating one",
                    adopted.name,
                    harvest_object.guid,
                )
                status = "change"
                harvest_object.package_id = adopted.id

        # Only a new dataset is imported without the values CKAN rejects, and only when the source asks for it
        drop_invalid_values = status == "new" and drops_invalid_values(harvest_config)

        if status == "change":
            # A dataset keeps its name, and with it its URL, for as long as it exists. Generating one again would
            # count the dataset's own name as taken and number it, so every harvest would give it another name.
            existing_package = model.Package.get(harvest_object.package_id)
            if existing_package:
                package_dict["name"] = existing_package.name

        logger.info(
            "Generating package name from title [{}]".format(package_dict["title"])
        )
        try:
            if status == "new" and "name" not in package_dict:
                try:
                    package_dict["name"] = self._gen_new_name(package_dict["title"])
                    logger.info(
                        "Generated package name from title [{}]: [{}]".format(
                            package_dict.get("title", "UNKNOWN TITLE"),
                            package_dict["name"]
                        )
                    )
                except TypeError:
                    logger.error(
                        "TypeError: error generating package name. Package title is not a string: [%s]",
                        str(package_dict.get("title"))
                    )
                    self._save_object_error(
                        "TypeError: error generating package name. Package title [%s] is not a string." %
                        str(package_dict.get("title")),
                        harvest_object,
                    )
                    return False

        except Exception as e:
            logger.exception("Unexpected error during name generation for package")
            self._save_object_error(str(e), harvest_object)
            return False


        # Fallback: ensure name is always set
        if "name" not in package_dict:
            package_dict["name"] = self._gen_new_name(package_dict["title"])


        # Unless already set by an extension, get the owner organization (if any)
        # from the harvest source dataset
        if not package_dict.get("owner_org"):
            source_dataset = model.Package.get(harvest_object.source.id)
            if source_dataset.owner_org:
                package_dict["owner_org"] = source_dataset.owner_org

        context = {
            "user": self._get_user_name(),
            "return_id_only": True,
            "ignore_auth": True,
        }

        # Variable for the new or existing package ID
        package_id = None

        # A series may be described with more than the model of a series has (a contact point, a creator, ...).
        # CKAN refuses a list of dicts it has no field for, which would fail the series: it is imported without them.
        if datatype == "dataseries":
            drop_fields_not_in_the_schema(package_dict, package_dict.get("type") or "dataset_series")

        # The package and its resources are saved in separate steps
        resources = package_dict.pop("resources")

        if status == "new":
            # If a package ID has not been assigned by the RecordToPackageConverter...
            if ID not in package_dict.keys():
                # ... we need to explicitly provide a new package ID.
                package_dict[ID] = str(uuid.uuid4())
                
            package_id = self._create_or_update_package(
                package_dict, "create", context, harvest_object, drop_invalid_values
            )

        elif status == "change":
            # Updating existing package, if all is well...
            package_dict[ID] = harvest_object.package_id

            # Update existing package. Never without a value CKAN rejects: that would erase the value the
            # dataset has already, so the object fails and the dataset stays as it was.
            package_id = self._create_or_update_package(
                package_dict, "update", context, harvest_object
            )

        # In case of success (package_id is defined in that case), create the resources
        if package_id:
            if not self._create_resources(
                resources, package_id, package_dict["title"], context, harvest_object, drop_invalid_values
            ):
                return False
        else:
            return False

        # Clear previous current HarvestObjects with the same GUID
        model.Session.query(HarvestObject).filter(
            HarvestObject.guid == harvest_object.guid,
            HarvestObject.harvest_source_id == harvest_object.harvest_source_id,
            HarvestObject.current == true(),
            HarvestObject.id != harvest_object.id
        ).update({"current": False}, synchronize_session=False)

        # Mark this object as current
        harvest_object.current = True
        harvest_object.add()

        model.Session.commit()

        logger.debug("Finished import stage for harvest_object [%s]", harvest_object.id)
        return True


    # How the DCAT harvesters read the datasets with a `guid` extra, on every CKAN version
    _read_datasets_from_db = DCATHarvester._read_datasets_from_db

    def _find_package_to_adopt(self, harvest_object, identifier):
        """
        The active package this source has to update for a record that it has no current object for, or None.

        A source that has no current object for a record takes the record for new. That is right for a record
        the source never had, but not for a source whose harvest history was cleared
        (``ckan harvester source clear-history`` without ``-k`` deletes every harvest object of the source and
        keeps its datasets): a second package would be created next to the first, which no harvest updates or
        deletes after that. The rules are those of the DCAT RDF harvester (ckanext-dcat ``_find_existing_package``):

        - a package that an earlier object of this source points at is found first;
        - else a package that has the record in its ``guid`` extra, is in the organization of the source and was
          imported by no active source. A package of another organization, or one an active source imported (two
          sources can publish the same record), is never taken over. A package nobody imported that has the guid
          in the organization of the source (made by hand) cannot be told from the first case and is adopted.

        Not the guid of the harvest object but the last value of it is what the ``guid`` extra holds (see
        ``import_stage``), so that is what is looked up.
        """
        is_series = identifier.get_id_type() == "dataseries"

        def of_the_type(packages):
            if is_series:
                return packages.filter(model.Package.type == "dataset_series")
            return packages.filter(model.Package.type != "dataset_series")

        imported = (
            model.Session.query(HarvestObject.package_id)
            .filter(HarvestObject.guid == str(harvest_object.guid))
            .filter(HarvestObject.harvest_source_id == harvest_object.harvest_source_id)
            .filter(HarvestObject.package_id.isnot(None))
        )
        own = of_the_type(
            model.Session.query(model.Package)
            .filter(model.Package.id.in_(imported))
            .filter(model.Package.state == "active")
        ).first()
        if own:
            return own

        with_the_guid = [row.id for row in self._read_datasets_from_db(identifier.get_id_value())]
        if not with_the_guid:
            return None

        source = model.Package.get(harvest_object.harvest_source_id)
        organization = source.owner_org if source else None

        # The flag is nullable and defaults to True: only an explicit False is a deleted source
        of_active_sources = (
            model.Session.query(HarvestObject.package_id)
            .join(HarvestSource, HarvestSource.id == HarvestObject.harvest_source_id)
            .filter(HarvestObject.package_id.isnot(None))
            .filter(HarvestSource.active.isnot(False))
        )
        orphans = (
            model.Session.query(model.Package)
            .filter(model.Package.id.in_(with_the_guid))
            .filter(model.Package.state == "active")
            .filter(~model.Package.id.in_(of_active_sources))
        )
        if organization:
            orphans = orphans.filter(model.Package.owner_org == organization)
        else:
            orphans = orphans.filter(sa.or_(model.Package.owner_org.is_(None), model.Package.owner_org == ""))

        return of_the_type(orphans).first()

    def _create_or_update_package(
        self, package_dict, create_or_update, context, harvest_object, drop_invalid_values=False
    ):
        if "revision_id" in package_dict.keys():
            package_dict.pop("revision_id")

        action = "package_" + create_or_update
        is_create = create_or_update == "create"
        # Only a fresh create can race another process on the package name;
        # an update reuses the existing package's own name, so it can never
        # collide with itself.
        attempts = MAX_NAME_CONFLICT_RETRIES if is_create else 1

        def save_reference():
            harvest_object.package_id = package_dict[ID]
            harvest_object.current = True
            harvest_object.add()
            model.Session.execute(
                "SET CONSTRAINTS harvest_object_package_id_fkey DEFERRED"
            )
            model.Session.flush()

        for attempt in range(1, attempts + 1):
            if is_create:
                # (Re)do the harvest object bookkeeping every attempt: the
                # rollback below after a name conflict wipes out whatever was
                # flushed here on a prior attempt.
                save_reference()

            try:
                if drop_invalid_values and is_create:
                    # CKAN rolls back on a validation error, so a create redoes the bookkeeping.
                    result, dropped = call_dropping_invalid_values(
                        toolkit.get_action(action),
                        context,
                        package_dict,
                        before_retry=save_reference,
                    )
                else:
                    result, dropped = toolkit.get_action(action)(context.copy(), package_dict), []
                # At once: the package is committed by now, and a later step that fails must not take the
                # note that a value was left out with it. One error per value, on the property it was lost from.
                for message in object_error_messages(messages_for_drops(dropped, package_dict)):
                    self._save_object_error(message, harvest_object, "Import")
                log.info(
                    "Successful [%s] for package with id [%s]", create_or_update, result
                )
                return result
            except toolkit.ValidationError as e:
                error_message = "Error in [{}] for package [{}]: [{}]".format(
                    create_or_update, package_dict["title"], e
                )
                log.error(error_message)
                self._save_object_error(error_message, harvest_object)
                return None
            except Exception as e:
                if not is_create or not self._is_package_name_conflict(e):
                    raise

                # The session is left aborted after a failed flush; roll
                # back before it can be used again, whether that's our own
                # retry below or the object error logging above/downstream.
                model.Session.rollback()

                if attempt == attempts:
                    error_message = (
                        "Giving up creating package [{}] after {} name "
                        "collisions in a row".format(
                            package_dict["title"], attempts
                        )
                    )
                    log.error(error_message)
                    self._save_object_error(error_message, harvest_object)
                    return None

                new_name = self._gen_new_name(package_dict["title"])
                log.warning(
                    "Name collision creating package [%s] with name [%s]; "
                    "retrying with [%s] (attempt %d/%d)",
                    package_dict["title"],
                    package_dict["name"],
                    new_name,
                    attempt,
                    attempts,
                )
                package_dict["name"] = new_name

        return None

    @staticmethod
    def _is_package_name_conflict(error):
        """
        True if a `package_name_key` unique-constraint violation shows up
        anywhere in this exception's cause/context chain.

        The collision can reach us wrapped in another exception, so every
        exception in the cause/context chain is checked. A node only counts
        when it is an `IntegrityError` for the `package_name_key` constraint.
        """
        seen = set()
        exc = error
        while exc is not None and id(exc) not in seen:
            seen.add(id(exc))
            if isinstance(exc, IntegrityError) and _PACKAGE_NAME_KEY_VIOLATION_RE.search(
                str(exc)
            ):
                return True
            exc = exc.__cause__ or exc.__context__
        return False

    def _create_resources(
        self, resource_dicts, package_id, package_title, context, harvest_object, drop_invalid_values=False
    ):
        result = True

        for resource_dict in resource_dicts:
            # Before the id is dropped below: it is what names a resource that has no name
            resource_label = resource_dict.get("name") or resource_dict.get("id")
            if "id" in resource_dict.keys():
                resource_dict.pop("id")

            if "revision_id" in resource_dict.keys():
                resource_dict.pop("revision_id")

            resource_dict["package_id"] = package_id
            try:
                if drop_invalid_values:
                    resource_dict, dropped = call_dropping_invalid_values(
                        toolkit.get_action("resource_create"), context, resource_dict
                    )
                else:
                    resource_dict, dropped = toolkit.get_action("resource_create")(context.copy(), resource_dict), []
                for message in object_error_messages(
                    messages_for_drops(dropped, {"title": package_title}, kind=DISTRIBUTION, locator=resource_label)
                ):
                    self._save_object_error(message, harvest_object, "Import")
                log.info(
                    "Created resource with id [%s]",
                    resource_dict.get("id", "NO ID Found"),
                )
            except toolkit.ValidationError as e:
                log.error("Error creating resource: [%s]", e.message)
                self._save_object_error(
                    "Error creating resource [%s] for identifier [%s] [%r]"
                    % (package_title, harvest_object.id, e),
                    harvest_object,
                )
                result = False
            except Exception as e:
                # Whatever else the action raises: out of the import stage it would be redelivered by
                # ckanext-harvest and end as an errored object that says nothing. The package is stored by
                # now, so this fails the object, with the dropped values saved above.
                log.exception("Unexpected error creating resource [%s]", resource_label)
                # The session may be left aborted by a failed flush; saving the error needs it usable
                model.Session.rollback()
                self._save_object_error(
                    "Unexpected error creating resource [%s] for package [%s] and identifier [%s] [%r]"
                    % (resource_label, package_title, harvest_object.id, e),
                    harvest_object,
                )
                result = False

        return result

    @staticmethod
    def _get_guids_to_package_ids_from_database(harvest_job):
        """
        Read from GUID's and associated package ID's as currently present from database to be able to create
        the three to do lists
        :param harvest_job:
        :return:
        """
        query = (
            model.Session.query(HarvestObject.guid, HarvestObject.package_id)
            .filter(HarvestObject.current == true())
            .filter(HarvestObject.harvest_source_id == harvest_job.source.id)
        )

        guid_to_package_id = {}

        for guid, package_id in query:
            guid_to_package_id[guid] = package_id

        return guid_to_package_id

    def _get_guids_in_harvest(self, harvest_job):
        """
        Get identifiers of records in harvest source. These should be present in CKAN once all imports have
        finished.
        :param harvest_job:
        :return:
        """
        guids_in_harvest = set()

        try:
            for identifier in self.record_provider.get_record_ids():
                try:
                    log.info("Got identifier [%s] from RecordProvider", identifier)
                    if identifier is None:
                        log.error(
                            "RecordProvider returned empty identifier [%r], skipping..."
                            % identifier
                        )
                        continue

                    guids_in_harvest.add(identifier)
                except Exception as e:
                    self._save_gather_error(
                        "Error for identifier [%s] in gather phase: [%r]"
                        % (identifier, e),
                        harvest_job,
                    )
                    continue
        except Exception as e:
            log.error("Exception: %s" % text_traceback())
            self._save_gather_error(
                "Error gathering the identifiers from the RecordProvider: [%s]"
                % str(e),
                harvest_job,
            )
            guids_in_harvest = None

        return guids_in_harvest

    @staticmethod
    def _get_harvest_config(config_str):
        """
        Loads the source configuration JSON object into a dict for convenient access.

        Raises HarvestSourceConfigError when it is not a JSON object. A source saved before the
        configuration was validated can hold anything, and every stage has to be able to report that
        instead of raising out of a queue consumer.
        """
        if not config_str:
            return {}

        try:
            config_dict = json.loads(config_str)
        except ValueError as error:
            raise HarvestSourceConfigError(
                "The configuration of the harvest source is not valid JSON: {0}".format(error)
            )
        if not isinstance(config_dict, dict):
            raise HarvestSourceConfigError("The configuration of the harvest source must be a JSON object")

        return config_dict

    @staticmethod
    def _get_object_extra(harvest_object, key):
        """
        Helper function for retrieving the value from a harvest object extra,
        given the key
        """
        for extra in harvest_object.extras:
            if extra.key == key:
                return extra.value
        return None
