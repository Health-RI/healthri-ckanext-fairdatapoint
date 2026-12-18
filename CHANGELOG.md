<!--
SPDX-FileCopyrightText: 2024 Strichting Health-RI

SPDX-License-Identifier: CC-BY-4.0
-->

# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

From 1.0.0 on, the changes of each release are the notes of its [GitHub Release](https://github.com/Health-RI/healthri-ckanext-fairdatapoint/releases); this file keeps the history up to v1.8.0 of the GDI User Portal, from which this repository was forked (those tags are `upstream/v*`).


## [v1.8.0] - 2026-12-12

### Added
- feat: adopt the dataset a source already has for a record it finds again by @Quinten in 65b7b51
- feat: resolve the labels of the terms the dataset schema marks by @Quinten in d03e6ac
- feat: resolve labels in the form languages of the dataset schema by @Quinten in 3363064
- feat: keep the datasets and series of each harvest source apart by @Quinten in 667f1a9
- feat: import a harvested FDP dataset without the values CKAN rejects by @Quinten in a07fbbf
- feat: log when a harvested dataset does not conform to its source's profile by @Quinten in 65407b0
- feat: let a harvest source select its metadata profile by @Quinten in 90a4c83
- feat: add an additive profile with the FAIR data point clean-up by @Quinten in a2dbc4c


### Changed
- ci: test against the dcat v2.6.1 release by @Bruno Pacheco in 0716110
- ci: test against the dcat v2.6.1 release by @Bruno Pacheco in cbece2d
- ci: test against the dcat v2.6.1 release by @Bruno Pacheco in 0b5cd9a
- ci: test against the dcat v2.6.0 release by @Bruno Pacheco in cddeaa8
- ci: test against the dcat v2.6.0 release by @Bruno Pacheco in 3e6ccc4
- ci: test against the dcat v2.6.0 release by @Bruno Pacheco in 60ed0bf
- docs: list the datasets that a cleared history duplicated by @Quinten in 5144e3b
- test: guard the before_download hook with a real dcat_rdf gather by @Quinten in a6edb3c
- Revert "refactor: remove the unused before_download hook of the FDP harvester" by @Quinten in 2bceb83
- refactor: remove the unused before_download hook of the FDP harvester by @Quinten in 35a1aeb
- docs: correct four comments and the README wording of the harvest source by @Quinten in 9777d3d
- docs: bring the README versions, plugins and release steps in line with CI by @Quinten in e411af2
- chore: point the package url at the GenomicDataInfrastructure repository by @Quinten in fe601be
- refactor: remove the unused template package helpers by @Quinten in 67c83b5
- docs: correct the README plugins, label and release sections by @Quinten in 2681ca2
- docs: replace the CKAN template text in the plugin test docstring by @Quinten in 3be9034
- refactor: take the default FDP request timeout from one constant by @Quinten in 60e320c
- refactor: drop the redundant length check on parsed items by @Quinten in d8dfb29
- refactor: use a raw string for the tag character pattern by @Quinten in b317e78
- refactor: drop the unused RESOLVE_LABELS constant by @Quinten in d265d01
- docs: say what the schema action, the warning and the label rules do by @Quinten in bf0963d
- refactor: drop the unused tag sanitising method of the FDP profile by @Quinten in cb8966b
- docs: correct what the profile docstring, the tests and the README say by @Quinten in a880036
- test: cover the scope of a harvest source against the database by @Quinten in f19814f
- test: expect the R8 contact point values as lists by @Quinten in e2cf3f6
- docs: document the metadata_profile key of a harvest source by @Quinten in 82a7868
- doc: update CHANGELOG.md for v1.7.4 by @LNDS-Sysadmins in 9c9892f
- doc: update CHANGELOG.md for v1.7.3 by @LNDS-Sysadmins in f2ec48b


### Fixed
- fix: remember unreachable label hosts per harvest job, drop the schema heuristic by @Quinten in 338f031
- fix: keep stored values and names, report conformance only in gdi-userportal by @Quinten in 2fe7aae
- chore: fix a spacing typo and drop a TODO that names another harvester by @Quinten in fb6b043
- chore: remove the debug script that prints records of three endpoints by @Quinten in 983449c
- docs: fix CONTRIBUTING links, placeholders and PR template by @Quinten in e07aa83
- docs: fix label, resolver and config comments and docstrings by @Quinten in 41e2ab8
- refactor: fix the record provider's return type and method name by @Quinten in dd76c8d
- fix: keep a failed label fetch out of the memory of the harvest job by @Quinten in 65e4257
- fix: say when the form languages of the schema cannot be read by @Quinten in 644c3b7
- fix: normalise label language tags and say when the schema marks nothing by @Quinten in 1944d38
- fix: create series objects first and fail the object for a resource error by @Quinten in 08578c3
- fix: reject a bad request timeout and parse with the resolved profile chain by @Quinten in f63495b
- fix: report dropped values at once and fail an object for an unusable source by @Quinten in 6387ede
- fix: keep a value that is not an integer so the import can report it by @Quinten in ab2405c


### Removed
- docs: remove the security reporting contact from CONTRIBUTING.md by @Quinten in 35d2b4c
- docs: correct the harvester docstrings and remove dead comments by @Quinten in 5d9ccc3


### Security
- docs: align the security reporting note with ckanext-gdi-userportal by @Quinten in 9d80b40


## [v1.7.4] - 2026-10-24

### Fixed
- fix(deps): require certifi>=2026.10.19 by @Bruno Pacheco in 5b27e64


## [v1.7.3] - 2026-10-08

### Added
- feat: resolve country labels of agents during harvest (#172) by @Quinten in 0c81a04


### Changed
- chore: trigger ci by @Quinten in 99e950f
- doc: update CHANGELOG.md for v1.7.2 by @LNDS-Sysadmins in 84d6351


### Fixed
- Merge pull request #173 from GenomicDataInfrastructure/fix/resolve-labels by @Quinten in a3e7310


## [v1.7.2] - 2026-09-23

### Changed
- Update requirements.txt by @Quinten in 5b762fb


## [v1.7.0] - 2026-09-21

### Changed
- Update test_package_name_race_condition.py by @Quinten in 0131db6
- Guard package-name collision checks by @Quinten in cbf8eb6
- Revert "Update test.yml" by @Quinten in 5353b10
- Update test.yml by @Quinten in 7af475d
- test: flipped the test to express the desired state by @TimVanMourik in 65e366d
- test: test that points out the DB race condition by @TimVanMourik in ea6e9bf
- Collect nested creator and publisher terms by @Quinten in 140fc0e
- doc: update CHANGELOG.md for v1.6.12 by @LNDS-Sysadmins in d176a8b


### Fixed
- Merge pull request #163 from GenomicDataInfrastructure/fix/multi-profile-support+status by @Quinten in e257691
- fix: race condition fix by @TimVanMourik in 5805424




## [v1.6.12] - 2026-07-06

### Changed
- chore(deps): update actions/checkout action to v7 by @Renovate Bot in 5888375
- chore(deps): update dependency requests to ~=2.34.2 by @Renovate Bot in 98204c5
- chore(deps): update ckan/ckan-postgres-dev docker tag to v2.12 by @Renovate Bot in 469f0cc
- chore(deps): update ckan/ckan-solr docker tag to v2.12 by @Renovate Bot in 938edbb
- chore(deps): update sonarsource/sonarqube-scan-action action to v8 by @Renovate Bot in e389008


### Fixed
- fix(sonar) validation when connecting to sonarcloud by @Hans-christian in ffe86fb
- fix: update ckanext-scheming pip install syntax for newer pip compatibility by @copilot-swe-agent[bot] in 24b49dc


## [v1.6.11] - 2026-04-16

### Changed
- chore(deps): update dependency requests to ~=2.33.1 [security] by @Renovate Bot in 3aad013
- doc: update CHANGELOG.md for v1.6.10 by @LNDS-Sysadmins in d5608d7


### Fixed
- fix: change Wikidata URL to restore label resolving by @Alexander Harms in 1e89bc0


## [v1.6.10] - 2026-02-25

### Changed
- Feedback sourcery by @Quinten in 9e03c1c
- doc: update CHANGELOG.md for v1.6.9 by @LNDS-Sysadmins in 92acab7
- doc: update CHANGELOG.md for v1.6.8 by @LNDS-Sysadmins in 367113a


### Fixed
- Update ckanext/fairdatapoint/tests/test_resolver.py by @Quinten in 195dda3
- Replace wikidata URL tests with resolver tests by @Quinten in 0f85ca4
- Enhance RDF resolver and add publisher_type by @Quinten in 245f3fe


## [v1.6.9] - 2026-02-16

### Changed
- Add per-request timeout for FDP harvester HTTP calls by @Hans-christian in efd4566


## [v1.6.8] - 2026-02-16

### Changed
- Update fair_data_point.py by @Quinten in de7ad79
- Introduce REQUEST_TIMEOUT and use for HTTP calls by @Quinten in 602ff0d
- Add request timeouts and robust RDF parsing by @Quinten in 5b2e49c
- chore(deps): update dependency rdflib to ~=7.6.0 by @Renovate Bot in d51a234
- chore(deps): update dependency setuptools to ~=80.10.2 by @Renovate Bot in 83acc52
- doc: update CHANGELOG.md for v1.6.7 by @LNDS-Sysadmins in 0c7b595


### Fixed
- Add tests for resolver graph loading/parsing by @Quinten in d1ca518
- Update resolver.py by @Quinten in 06f8dbc


## [v1.6.7] - 2026-01-16

### Changed
- Refactor accessService handling in record provider by @Quinten in 624e30a
- Add tests for distributions with embedded access services by @Quinten in d8aee06
- Update dataset_d7129d28-b72a-437f-8db0-4f0258dd3c25_out.ttl by @Quinten in 54d8259
- Update fair_data_point_record_provider.py by @Quinten in dda50d1
- Expand test dataset distribution RDF metadata by @Quinten in 3b46e00
- Enhance FAIR Data Point record handling and blank node support by @Quinten in 9f370f6
- Fix duplicate entry for CHANGELOG v1.6.5 by @Quinten in 5558eca
- doc: update CHANGELOG.md for v1.6.6 by @LNDS-Sysadmins in 7464699


### Fixed
- fix test output distribution by @Quinten in ddc5479


## [v1.6.6] - 2025-12-17

### Changed
- Refactor conformsTo triple removal logic by @Quinten in 61c294d
- Add tests for _filter_conforms_to method in record provider by @Quinten in d506058
- Remove dcterms:conformsTo from test dataset TTL files by @Quinten in 1e5537d
- Remove obsolete TestFilterConformsTo test class by @Quinten in 17ca482
- Remove profile URI filtering from conforms_to field by @Quinten in 5c13c9d
- Update CHANGELOG for version 1.6.5 by @Quinten in 7f467fd


## [v1.6.5] - 2025-12-15

### Changed
- Refactor profile methods and expand test coverage by @Quinten in 16bf5a0
- Filter profile URIs from conforms_to field in datasets by @Quinten in b5458c4


## [v1.6.4] - 2025-11-13

### Changed
- Update test_labels.py by @Quinten in 2ed2499
- Add tests for term extraction and label resolution by @Quinten in 581f068
- Add tests for FAIRDataPointDCATAPProfile tag and URL methods by @Quinten in ee3f288
- Initialize term_list in terms_in_package_dict by @Quinten in 3b058ec
- Improve label resolution and field handling by @Quinten in 0a2f3f0
- chore(deps): update dependency rdflib to ~=7.4.0 by @Renovate Bot in 4bb9c80
- doc: update CHANGELOG.md for v1.6.3 by @LNDS-Sysadmins in 3a780fc
- Update fsfe/reuse-action action to v6 by @Renovate Bot in ba59914
- doc: update CHANGELOG.md for v1.6.2 by @LNDS-Sysadmins in 592d6ea
- doc: update CHANGELOG.md for v1.6.1 by @LNDS-Sysadmins in 8cd273b


### Fixed
- Update test_resolver.py by @Quinten in 90b1a13
- Add tests for label resolver URI skipping logic by @Quinten in b4b982d


## [v1.6.3] - 2025-10-21

### Changed
- Move 'status' field to resource replace fields by @Quinten in f95ccfe


## [v1.6.2] - 2025-10-14

### Changed
- Improve error handling for RDF graph loading by @Quinten in f0cbe0c


## [v1.6.1] - 2025-10-03

### Added
- feat(multi-lingual-support) Added extra sanitasation on translated tags by @Hans-christian in d5fc478


### Changed
- Improve BioPortal API key handling and add tests by @Quinten in 62e42ce
- Aplly correct logging by @Hans-christian in 87f3866
- Apply suggestion from @sourcery-ai[bot] by @Hans-Christian in 68efa1f
- Remove commented out code by @Hans-Christian in 965769e
- Restrict label translations to supported languages by @Hans-christian in 74ed6d0
- Remove token set by @Hans-christian in 1492b15
- Bump packages by @Hans-christian in d3213f7
- Apply suggestion from @sourcery-ai[bot] by @Hans-Christian in c299bd4
- Fix test by @Hans-christian in fb035ed
- update test.yml by @Hans-christian in 29cf6c4
- chore(deps): update dependency rdflib to ~=7.2.1 by @Renovate Bot in 02c7b4b
- chore(deps): update actions/checkout action to v5 by @Renovate Bot in 9fa1f01
- doc: update CHANGELOG.md for v1.6.0 by @LNDS-Sysadmins in 116a1de


### Fixed
- fix release major minor and patch by @Hans-christian in 666f9b5
- Improve error handling and code clarity in label resolver by @Quinten in dd07134
- fix UT by @Hans-christian in 0c5e4fb
- fix UT by @Hans-christian in 6845adc
- fix test.yml by @Hans-christian in 8b751a2
- fix run by @Hans-christian in 60b5c4b
- patch sonar cloud by @Hans-christian in b38fe94
- fix UT by @Hans-christian in 5e83d33


## [v1.6.0] - 2025-07-08

### Changed
- chore(deps): update dependency setuptools to v80 [security] by @Renovate Bot in 8a4395f


## [v1.4.0] - 2025-06-10

### Added
- fix(feat) Finishing up UT for gather phase by @Hans-Chrstian in f0c4f90


### Changed
- Use name instead of guid instead by @Hans-christian in 2f60959
- Apply suggestions from code review by @Hans-Christian in bae45a4
- Update .github/workflows/test.yml by @Hans-Christian in 415dd04
- Feat(UT) Added UT for import stage by @Hans-Christian van der Werf in 9b76348
- Added Ut for gather phase by @Hans-Chrstian in 48810fd
- test(harvester): add unit tests for fetch_stage covering all status scenarios by @Hans-Chrstian in d54c62b
- test(harvester): add unit tests for fetch_stage covering all status scenarios by @Hans-Chrstian in e9297b3
- Applied sourcery comments by @Hans-Chrstian in 8c9ac1a
- Update ckanext/fairdatapoint/harvesters/civity_harvester.py by @Hans-Christian in db97ce7
- chore(deps): update redis docker tag to v8 by @Renovate Bot in bf2dd95
- doc: update CHANGELOG.md for v1.3.6 by @LNDS-Sysadmins in 3d670e0


### Fixed
- fix(ut) gather objects by @Hans-Christian van der Werf in f873372
- fix(UT) Add correct fixture to get UT working by @Hans-Chrstian in 1b3d51a
- fix UT by @Hans-Chrstian in d5c05b5
- fix(harvester): ensure unique package name, proper current flag, and prevent duplicate harvest objects by @Hans-Chrstian in d8a0e67


## [v1.3.6] - 2025-04-10

### Added
- feat:(ART-14066) update release plan by @jadzlnds in 9261860
- feat:(ART-14066) update release plan by @jadzlnds in 14ac072
- feat:(ART-14066) update release plan by @jadzlnds in 37cbdcc


### Changed
- Update ckanext/fairdatapoint/harvesters/domain/identifier.py by @Hans-Christian in 2b02ace


### Fixed
- fix UT by @Hans-Chrstian in 2739d1e
- fix(identifier): correctly parse values containing '=' in Identifier by @Hans-Chrstian in 11d9354


## [v1.3.5] - 2025-04-04

### Changed
- chore(deps): update dependency setuptools to v77 by @Renovate Bot in 25359a4
- chore(deps): update dependency setuptools to v76 by @Renovate Bot in 11baacd



## [v1.3.4] - 2025-04-04

### Changed
- Review comments by @Hans-Chrstian in 710cbc5
- simplify root response FDP without catalogs by @Hans-Chrstian in 3602365
- Refactor based on Sourcery comments by @Hans-Chrstian in 9152807
- refactor(domain): restructure FDP processing to use LDP hierarchy by @Hans-Chrstian in 49fc206


### Fixed
- fix license fdprecord by @Hans-Chrstian in 0c35768



## [v1.3.3] - 2025-04-04

### Added
- feat: integrate Health DCAT file on top of DCAT-AP 3 profile by @Hans-Chrstian in 5647b7c


### Changed
- Revert setuptools by @Hans-Chrstian in c3819c4
- use setuptools instead ckantoolkit by @Hans-Chrstian in 4a7a33d
- replace setuptools with ckantoolkit by @Hans-Chrstian in 69f482f
- chore(deps): update sonarsource/sonarcloud-github-action action to v4 by @Renovate Bot in d607991


### Removed
- Revert sonarcloud and removed six by @Hans-Chrstian in 8dfcf0e



### Added

## [v1.4.1] - 2024-11-21

### Fixed
* Fix: Resolve labels during harvesting by @Markus92 in

## [v1.4.0] - 2024-11-21

### What's Changed
* Dcat 2.1.0 by @hcvdwerf in https://github.com/GenomicDataInfrastructure/gdi-userportal-ckanext-fairdatapoint/pull/85
* Resolve labels during harvesting by @Markus92 in https://github.com/GenomicDataInfrastructure/gdi-userportal-ckanext-fairdatapoint/pull/83

### Security
* chore(deps): update dependency rdflib to ~=7.1.0 by @LNDS-Sysadmins in https://github.com/GenomicDataInfrastructure/gdi-userportal-ckanext-fairdatapoint/pull/82
* chore(deps): update fsfe/reuse-action action to v5 by @LNDS-Sysadmins in https://github.com/GenomicDataInfrastructure/gdi-userportal-ckanext-fairdatapoint/pull/84


## [v1.2.2] - 2024-06-28

### Added
- feat(ci): integrate SonarCloud analysis and coverage report closes #18
- fix: Security alert requests closes #30
- doc: Improved Readme.md
