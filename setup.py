# SPDX-FileCopyrightText: 2026 Stichting Health-RI
#
# SPDX-License-Identifier: AGPL-3.0-only

# Everything about the package is in pyproject.toml, except what it cannot say. The ckanext namespace: CKAN creates
# the `ckanext` module from its own nspkg.pth, and a plain (not editable) install is only found when the extension's
# own nspkg.pth, which `namespace_packages` writes, extends it. The packages are found here and not in pyproject.toml
# because setuptools checks the namespace against the packages before it reads the pyproject.toml table.
from setuptools import find_packages, setup

setup(
    packages=find_packages(exclude=["contrib", "docs", "tests*"]),
    namespace_packages=["ckanext"],
)
