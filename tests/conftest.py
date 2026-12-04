import shutil
from pathlib import Path

import pytest

from audit.inventory import build_inventory

FIXTURES = Path(__file__).parent / "fixtures"


def copy_site(dest: Path) -> Path:
    """Copy of tests/fixtures/site with its package.json. The file is stored as package.fixture.json so that
    GitHub's dependency graph does not report the deliberately outdated versions of the fixture."""
    shutil.copytree(FIXTURES / "site", dest)
    (dest / "package.fixture.json").rename(dest / "package.json")
    return dest


@pytest.fixture(scope="session")
def site_dir(tmp_path_factory):
    return copy_site(tmp_path_factory.mktemp("fixture") / "site")


@pytest.fixture(scope="session")
def site(site_dir):
    """Small site with one known problem per rule (see tests/fixtures/site)."""
    return build_inventory(site_dir)


@pytest.fixture(scope="session")
def clean():
    """The same site with every problem fixed: no rule should fire."""
    return build_inventory(FIXTURES / "clean")


def by_rule(findings):
    out = {}
    for f in findings:
        out.setdefault(f.rule, []).append(f)
    return out
