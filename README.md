<!--
SPDX-FileCopyrightText: 2023 Civity 
SPDX-FileContributor: 2024 Stichting Health-RI

SPDX-License-Identifier: CC-BY-4.0
-->

[![Tests](https://github.com/Health-RI/healthri-ckanext-fairdatapoint/actions/workflows/ci.yml/badge.svg)](https://github.com/Health-RI/healthri-ckanext-fairdatapoint/actions/workflows/ci.yml)
[![Coverage](https://sonarcloud.io/api/project_badges/measure?project=Health-RI_healthri-ckanext-fairdatapoint&metric=coverage)](https://sonarcloud.io/summary/new_code?id=Health-RI_healthri-ckanext-fairdatapoint)
[![Quality Gate Status](https://sonarcloud.io/api/project_badges/measure?project=Health-RI_healthri-ckanext-fairdatapoint&metric=alert_status)](https://sonarcloud.io/summary/new_code?id=Health-RI_healthri-ckanext-fairdatapoint)
[![Release](https://github.com/Health-RI/healthri-ckanext-fairdatapoint/actions/workflows/release.yml/badge.svg)](https://github.com/Health-RI/healthri-ckanext-fairdatapoint/actions/workflows/release.yml)
[![GitHub contributors](https://img.shields.io/github/contributors/Health-RI/healthri-ckanext-fairdatapoint)](https://github.com/Health-RI/healthri-ckanext-fairdatapoint/graphs/contributors)
[![Contributor Covenant](https://img.shields.io/badge/Contributor%20Covenant-2.1-4baaaa.svg)](CODE_OF_CONDUCT.md)

# ckanext-fairdatapoint

CKAN harvester for [FAIR Data Point](https://www.fairdatapoint.org/). Contains a harvester for FAIR data points. In the future, the FAIR data point API might be supported by this extension too.

## Stages

The harvester runs in three stages. Each of these stages can be modified.

 1. Gather stage. The gather stage uses the FairDataPointRecordProvider (`ckanext/fairdatapoint/harvesters/domain/fair_data_point_record_provider.py`) to create a list of identifiers of the objects which should be included in the harvest. In case of a FAIR data point, this list includes catalogs and datasets. In the future, collections could be added;
 2. Fetch stage. The fetch stage downloads the RDF of each record. The record provider then adds the information of the record's distributions (also its samples, `adms:sample`, and its analytics distributions, `healthdcatap:analytics`, with their `dcat:accessService` documents), of its variables (`healthdcatap:hasVariables`) and of its contact point to the graph, so the import sees one self-contained record;
 3. Import stage. The import stage does the actual import. How the RDF from the FAIR data point is mapped to CKAN packages and resources is determined by so-called application profiles. In case of a FAIR data point which uses custom fields, a profile must be created. A profile can be defined as a Python class in `ckanext/fairdatapoint/profiles.py`. The new profile must be registered in the `[project.entry-points."ckan.rdf.profiles"]` section of `pyproject.toml`. Which profile is used for a particular source is determined by the harvester configuration.

### Selecting the metadata profile of a source

A harvest source picks one of the metadata profiles the deployment enables (`GDI_METADATA_PROFILES`; see
`docs/metadata-profiles.md` in `healthri-ckan-docker`) in its configuration:

```json
{
 "metadata_profile": "healthdcat_r8"
}
```

- Absent, `null` or empty: the main profile of the deployment.
- A profile that is not enabled, or an RDF profile that is not installed, is rejected when the source is saved (the
  message names the enabled profiles). One that is retired or removed afterwards fails the harvest job with a gather
  error, with no fallback to the main profile. The same goes for a source configuration that is not a JSON object
  (a source saved before this was checked) and for a `request_timeout` that is not an integer, which is also rejected
  when the source is saved. An object that was queued before the profile went away fails with an import error; deletes
  still run, because they need no profile. A source configuration that is not a JSON object or has a `request_timeout`
  that is not an integer also fails the object in the fetch stage.
- The FAIR data point clean-up (tags, labels) runs whichever profile is selected. `gdi_current` already includes it
  (`fairdatapoint_dcat_ap`); for other profiles `fairdatapoint_additive` is added after the profile's own RDF profiles.
- A value CKAN rejects (for example a `number_of_records` that is not a number) fails the object with CKAN's error,
  and what is stored stays as it was. A source that sets `"drop_invalid_values": true` imports a **new** dataset
  without such a value instead; each dropped value is saved as an error of the harvest object, as soon as it is
  dropped, and ckanext-harvest has no warning level, so such a dataset counts as errored in the harvest report. An
  update never drops a value, whatever the setting: that would erase the value the dataset already has. A resource
  that cannot be created fails the object with that error, whatever it is, and the resources after it are still
  created.
- A dataset keeps the name it was created with, and so its URL, however often it is harvested. Its title may change;
  its name does not.
- Where the conformance of a dataset to a metadata profile is shown: ckanext-gdi-userportal computes it on demand (the
  dataset page, the search badge, a report for sysadmins and `ckan profiles conformance`). The harvester does not
  report it.
- A dataset is linked to the dataset series that the same source imported. A series that this source has not imported
  yet, or at all, is named in a WARNING in the log, and the link is made on the harvest that finds the series.
- A series is imported with the fields its schema has. A list of dicts the schema has no field for (a contact point, a
  creator, ...) would make CKAN refuse the series, so it is left out and named in an INFO line in the log.

The older `profile` key is legacy but still supported, as an explicit override. It is a chain of RDF profile names
separated by spaces or commas (for example `"fairdatapoint_dcat_ap euro_dcat_ap_nl"`), read the way ckanext-dcat reads
it, and no profile is added to it. Setting both `metadata_profile` and `profile` is rejected, and `profile` is checked
against the installed RDF profiles when the source is saved. A deployment that enables a metadata profile other than
`gdi_current` gets a WARNING in the gather stage for each source that still uses `profile`.

Moving a source from `profile` to `metadata_profile` is not neutral. With `"profile": "fairdatapoint_dcat_ap"`
the source is parsed with that one RDF profile; with `"metadata_profile": "gdi_current"` (or no key at all) it is
parsed with `fairdatapoint_dcat_ap` **and** `euro_dcat_ap_nl`. Re-harvest and compare before moving a source.

### Clearing the harvest history

`ckan harvester source clear-history <SOURCE_ID_OR_NAME>` deletes every harvest object of a source and keeps its
datasets. The next harvest takes each record for new. Such a record is **adopted**, as the DCAT RDF harvester of
ckanext-dcat does: an existing dataset that has the record in its `guid` extra, is in the organization of the source
and was imported by no active source is updated, with its name kept, instead of being created a second time. A
dataset of another organization, or one that an active source imported (two sources can publish the same record), is
never taken over; a dataset that nobody imported and that has the guid in the organization of the source (made by
hand) cannot be told from the first case and is adopted.

Datasets that were duplicated before this was in place stay duplicated, and nothing deletes them. This query lists the
candidates: active packages with a `guid` extra and no current harvest object. It also matches datasets of sources whose
history was cleared, so it is a list to review, not to delete. It is for CKAN 2.11 (`package_extra`); on CKAN 2.12 the
extras move to a `package.extras` column.

```sql
SELECT p.id, p.name FROM package p
JOIN package_extra e ON e.package_id = p.id AND e.key = 'guid' AND e.state = 'active'
WHERE p.state = 'active' AND p.type = 'dataset'
  AND NOT EXISTS (SELECT 1 FROM harvest_object o WHERE o.package_id = p.id AND o.current = true);
```

Clearing with `-k` (`-k 1`: the option takes a value, and any value turns it on, even `false`) keeps the current
objects and avoids the question altogether.

To run a harvest source from the command line:

```bash
ckan --config=<full path to CKAN ini-file> harvester job <source id>
```

Use `harvester job` rather than `harvester run-test`: `run-test` runs the stages in the CLI process, next to the
gather and fetch consumers that are already running, and the two race each other.

To rebuild the index in case it is not automatically updated after clearing all packages from a harvester:

```bash
ckan --config=<full path to CKAN ini-file> search-index rebuild
```

For more information go to [GDI harvester information](https://genomicdatainfrastructure.github.io/gdi-userportal-docs/docs/ckan/harvester/)

## Requirements

Compatibility with core CKAN versions:

| CKAN version    | Compatible?                    |
|-----------------|--------------------------------|
| 2.11            | tested (CI runs on 2.11)       |
| 2.10 and older  | not tested                     |

## Installation

To install healthri-ckanext-fairdatapoint:

1. Activate your CKAN virtual environment, for example:

     . /usr/lib/ckan/default/bin/activate

2. Clone the source and install it on the virtualenv

    git clone https://github.com/Health-RI/healthri-ckanext-fairdatapoint.git
    cd healthri-ckanext-fairdatapoint
    pip install -e .

3. Add the plugins to the `ckan.plugins` setting in your CKAN config file (by default
   `/etc/ckan/default/ckan.ini`):

   - `fairdatapointharvester`: the FAIR data point harvester. Required to harvest.
   - `fairdatapoint`: registers the template, public and fanstatic directories of the extension with CKAN. They are
     empty at the moment, so the harvester works without it.

4. Restart CKAN. For example if you've deployed CKAN with Apache on Ubuntu:

     sudo service apache2 reload

## Config settings

### Catalog harvesting

There is a setting `ckanext.fairdatapoint.harvest_catalogs`. Default is `false`. If set to `true`,
CKAN will harvest catalogs as datasets.

The setting can be overridden per harvest source, by setting `"harvest_catalogs": "true"` or
`"harvest_catalogs": "false"` in the configuration JSON of the harvest source.

### Request timeout

The FDP harvester supports a per-request timeout in seconds via
`ckanext.fairdatapoint.request_timeout`. Default is `100`.

The setting can be overridden per harvester source by adding
`"request_timeout": "30"` (or another integer value in seconds) in the harvester configuration JSON.

### Label resolving

Labels are always resolved: for each URI-valued term of a dataset that has no label yet in a language, the
harvester loads the label from the URI's source and stores it as a CKAN translation. There is no switch to
turn this off.

The resolvers, chosen by the URI's host:

- Wikidata entities (`wikidata.org` URIs), read from the Wikidata entity RDF.
- BioOntology URIs (`bioontology.org`), read from the BioOntology API. The API needs the BioPortal key set
  with `ckanext.fairdatapoint.bioportal_api_key`; without it these URIs are not loaded.
- ICD-10 URIs (`http://icd.who.int/browse10/...`), read from the public WHO ICD-10 browser.
- DPV doc pages (`w3c.github.io` and `w3c-cg.github.io` URIs), rewritten to their `w3id.org` identifier first.
- Any other `http(s)` URI, loaded by content negotiation.

Which values of a dataset are looked up is decided by the dataset schema, through the action
`gdi_terms_to_translate` of ckanext-gdi-userportal: the values of the fields that the catalogue shows as a
label, so every label it sends out is stored. A deployment without that extension uses the field lists in
`ckanext/fairdatapoint/labels.py`. The answer of the action is final when it is a list: a dataset schema that marks no field to translate
(an empty list) means that no label is resolved. When the action is not installed, raises (a WARNING says so) or does not
answer with a list of terms, the field lists are used. Those lists are a fallback for deployments whose
ckanext-gdi-userportal does not have the action yet: they are frozen, and go once the action is in a release of it.
The action raises when the dataset schema cannot be read, so a schema that is unavailable is never taken for one that
marks nothing.

The labels are stored in English, Dutch and every other language the dataset schema offers in its form
(`form_languages`); no setting of this extension is needed for that. When the schema action fails, English and Dutch
are used and a WARNING says so. A language tag of a source counts as its primary language: `@nl-NL`, `@NL` and `@nl`
are all Dutch (and `pt-BR` and `pt-PT` are one language). Of several labels in a language the one tagged `@nl` is kept
over one with a region, and of labels that rank alike the one with the lowest tag and then the lowest text, so the
label does not depend on the order the source lists them in. The languages are read once for each dataset.

A label that cannot be fetched because the host does not answer (no connection, a timeout, a server error) is asked
for again for the next dataset. A label the source does not have (not found, refused, not RDF) is not asked for again
in the same harvest run.

## Developer installation

To install ckanext-fairdatapoint for development, activate your CKAN virtualenv and
do:

    git clone https://github.com/Health-RI/healthri-ckanext-fairdatapoint.git
    cd healthri-ckanext-fairdatapoint
    pip install -e '.[dev]'

Fairdatapoint plugin depends on `ckanext-scheming`, `ckanext-harvest` and `ckanext-dcat` (the
[Health-RI fork](https://github.com/Health-RI/healthri-ckanext-dcat), not the upstream
one). Make sure these are installed, otherwise run:

```commandline
pip install -e 'git+https://github.com/ckan/ckanext-scheming.git@release-3.1.0#egg=ckanext-scheming[requirements]'
pip install -e 'git+https://github.com/ckan/ckanext-harvest.git@v1.6.1#egg=ckanext-harvest[requirements]'
pip install -e 'git+https://github.com/Health-RI/healthri-ckanext-dcat.git@v1.0.0#egg=ckanext-dcat'
pip install -r "${PIP_SRC:-$VIRTUAL_ENV/src}/ckanext-dcat/requirements.txt"
```

The tests of CI also install `ckanext-fluent` (the latest version, from GitHub, with its `requirements.txt`).

These are the versions that the tests of CI install (`.github/workflows/ci.yml`); take them from there if they
have moved on. The metadata profiles described above need a release of the dcat fork that has them.

## Tests

To run the tests go to [GDI harvester test information](https://genomicdatainfrastructure.github.io/gdi-userportal-docs/developer-guide/ckan/extension-local-setup-and-testing/)

The tests need a CKAN database configured in `test.ini`. From the repository root, with the development
requirements installed:

```bash
pytest --ckan-ini=test.ini ckanext/fairdatapoint
```

CI runs the same command (`.github/workflows/ci.yml`).

## Releasing

Run the `Release` workflow (`.github/workflows/release.yml`) by hand from the Actions tab, on the default branch.
Choose the part of the version to raise (`bump`: `patch`, `minor` or `major`) and whether to do a dry run
(`dry_run`: shows the version and publishes nothing).

1. It refuses to run unless the `test-summary` check has succeeded on the commit.
2. It computes the next version from the latest `vX.Y.Z` tag (the first release is 1.0.0).
3. It writes that version into `pyproject.toml` on a release commit and tags that commit `vX.Y.Z`.
4. It pushes the tag and creates the GitHub release, with generated notes as the changelog.

The release commit is reachable from the tag only; the default branch is not changed. So the `version = "0.0.0"`
in `pyproject.toml` is a placeholder that stays as it is. healthri-ckan-docker installs the extension from the tag.

## Translations

The message catalogue is extracted with the mapping in `babel.cfg`. From the repository root:

```bash
pybabel extract -F babel.cfg -k "translate isPlural" -c "TRANSLATORS:" -w 80 \
  --project ckanext-fairdatapoint -o ckanext/fairdatapoint/i18n/ckanext-fairdatapoint.pot .
pybabel update -i ckanext/fairdatapoint/i18n/ckanext-fairdatapoint.pot \
  -d ckanext/fairdatapoint/i18n -D ckanext-fairdatapoint --previous
pybabel compile -d ckanext/fairdatapoint/i18n -D ckanext-fairdatapoint --statistics
```

## License

This work is licensed under multiple licenses. Because keeping this section up-to-date is challenging, here is a brief summary:

- All original source code is licensed under [AGPL](./LICENSES/AGPL-3.0-only.txt).
- All documentation is licensed under [CC-BY-4.0](./LICENSES/CC-BY-4.0.txt).
- Some configuration and data files are licensed under [CC-BY-4.0](./LICENSES/CC-BY-4.0.txt).
- For more accurate information, check the individual files.
