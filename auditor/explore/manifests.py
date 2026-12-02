"""Parse dependency manifests (npm, PyPI, Composer, Maven, Go, RubyGems)."""

from __future__ import annotations

import json
import re
import tomllib
import xml.etree.ElementTree as ET
from collections.abc import Callable, Iterable
from typing import Any

from auditor.explore.models import DependencyManifest, SourceFile

LOCKFILES_BY_ECOSYSTEM: dict[str, frozenset[str]] = {
    "npm": frozenset({"package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml",
                      "bun.lock", "bun.lockb"}),
    "pypi": frozenset({"poetry.lock", "pipfile.lock", "uv.lock", "pdm.lock"}),
    "composer": frozenset({"composer.lock"}),
    "rubygems": frozenset({"gemfile.lock"}),
    "go": frozenset({"go.sum"}),
    "maven": frozenset(),
}

_REQUIREMENTS_NAME_RE = re.compile(r"^requirements([-_.][\w.-]+)?\.txt$")
_PEP508_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)\s*(\[[^\]]*\])?\s*(.*?)\s*$")
_GEM_RE = re.compile(r"""^\s*gem\s+['"]([^'"]+)['"](?:\s*,\s*['"]([^'"]+)['"])?""")
_GEM_GROUP_RE = re.compile(r"^\s*group\s+(.+?)\s+do\b")
_GO_REQUIRE_RE = re.compile(r"^\s*([^\s()]+)\s+(v[^\s]+)")

Deps = dict[str, str]


class ManifestParser:
    """Turn a manifest file into a :class:`DependencyManifest`. Parse errors never raise."""

    def parse(self, file: SourceFile, siblings: Iterable[str] = ()) -> DependencyManifest | None:
        """Parse a manifest.

        Args:
            file: Manifest file with its content.
            siblings: Names of the files in the same directory, used to detect a lockfile.

        Returns:
            The parsed manifest, or ``None`` if the file is not a supported manifest.
        """
        name = file.name.lower()
        handler = self._handler(name)
        if handler is None or file.content is None:
            return None
        ecosystem, parse = handler
        lowered = {s.lower() for s in siblings}
        has_lockfile = bool(lowered & LOCKFILES_BY_ECOSYSTEM[ecosystem])
        try:
            deps, dev = parse(file.content)
        except (ValueError, TypeError, AttributeError, tomllib.TOMLDecodeError, ET.ParseError) as exc:
            return DependencyManifest(path=file.path, ecosystem=ecosystem, has_lockfile=has_lockfile,
                                      error=f"{type(exc).__name__}: {exc}")
        return DependencyManifest(path=file.path, ecosystem=ecosystem, dependencies=deps,
                                  dev_dependencies=dev, has_lockfile=has_lockfile)

    def _handler(self, name: str) -> tuple[str, Callable[[str], tuple[Deps, Deps]]] | None:
        """Return the ecosystem and parse function for a manifest file name."""
        if name == "package.json":
            return "npm", _parse_package_json
        if name == "pyproject.toml":
            return "pypi", _parse_pyproject
        if _REQUIREMENTS_NAME_RE.match(name):
            return "pypi", _parse_requirements
        if name == "composer.json":
            return "composer", _parse_composer
        if name == "pom.xml":
            return "maven", _parse_pom
        if name == "go.mod":
            return "go", _parse_go_mod
        if name == "gemfile":
            return "rubygems", _parse_gemfile
        return None


def _string_dict(value: Any) -> Deps:
    """Keep the string entries of a ``{name: version}`` mapping."""
    if not isinstance(value, dict):
        return {}
    return {str(k): v if isinstance(v, str) else "" for k, v in value.items()}


def _parse_package_json(text: str) -> tuple[Deps, Deps]:
    """Parse ``dependencies`` and ``devDependencies`` of a ``package.json``."""
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("package.json n'est pas un objet JSON")
    return _string_dict(data.get("dependencies")), _string_dict(data.get("devDependencies"))


def parse_pep508(spec: str) -> tuple[str, str] | None:
    """Split a PEP 508 requirement into its name and version specifier.

    Args:
        spec: Requirement such as ``"requests[socks]>=2.31 ; python_version>'3.8'"``.

    Returns:
        ``(name, specifier)`` with spaces removed from the specifier, or ``None`` if unparsable.
    """
    spec = spec.split(";", 1)[0].strip()
    if not spec:
        return None
    match = _PEP508_RE.match(spec)
    if match is None:
        return None
    return match.group(1), match.group(3).replace(" ", "")


def _parse_requirements(text: str) -> tuple[Deps, Deps]:
    """Parse a ``requirements*.txt`` file, ignoring options, includes and comments."""
    deps: Deps = {}
    for raw in text.split("\n"):
        line = raw.split(" #", 1)[0].strip()
        if not line or line.startswith(("#", "-")):
            continue
        parsed = parse_pep508(line)
        if parsed:
            deps[parsed[0]] = parsed[1]
    return deps, {}


def _parse_pep508_list(items: Any) -> Deps:
    """Parse a list of PEP 508 strings."""
    deps: Deps = {}
    for item in items if isinstance(items, list) else []:
        parsed = parse_pep508(item) if isinstance(item, str) else None
        if parsed:
            deps[parsed[0]] = parsed[1]
    return deps


def _poetry_deps(table: Any) -> Deps:
    """Parse a Poetry dependency table, whose values are strings or ``{version = ...}`` tables."""
    deps: Deps = {}
    if not isinstance(table, dict):
        return deps
    for name, value in table.items():
        if name.lower() == "python":
            continue
        if isinstance(value, dict):
            value = value.get("version", "")
        deps[name] = value if isinstance(value, str) else ""
    return deps


def _parse_pyproject(text: str) -> tuple[Deps, Deps]:
    """Parse PEP 621, PEP 735 and Poetry dependencies of a ``pyproject.toml``."""
    data = tomllib.loads(text)
    project = data.get("project", {})
    deps = _parse_pep508_list(project.get("dependencies"))
    dev: Deps = {}
    for group in (project.get("optional-dependencies") or {}).values():
        dev.update(_parse_pep508_list(group))
    for group in (data.get("dependency-groups") or {}).values():
        dev.update(_parse_pep508_list(group))

    poetry = data.get("tool", {}).get("poetry", {})
    deps.update(_poetry_deps(poetry.get("dependencies")))
    dev.update(_poetry_deps(poetry.get("dev-dependencies")))
    for group in (poetry.get("group") or {}).values():
        dev.update(_poetry_deps(group.get("dependencies") if isinstance(group, dict) else None))
    return deps, dev


def _parse_composer(text: str) -> tuple[Deps, Deps]:
    """Parse ``require`` and ``require-dev`` of a ``composer.json``, without PHP and extensions."""
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("composer.json n'est pas un objet JSON")

    def keep(deps: Deps) -> Deps:
        """Drop the PHP version and PHP extensions."""
        return {k: v for k, v in deps.items() if k != "php" and not k.startswith("ext-")}

    return keep(_string_dict(data.get("require"))), keep(_string_dict(data.get("require-dev")))


def _parse_pom(text: str) -> tuple[Deps, Deps]:
    """Parse the ``<dependency>`` elements of a Maven ``pom.xml``; test scope goes to dev."""
    root = ET.fromstring(text)
    ns = root.tag.split("}", 1)[0] + "}" if root.tag.startswith("{") else ""
    deps: Deps = {}
    dev: Deps = {}
    for dep in root.iter(f"{ns}dependency"):
        group = (dep.findtext(f"{ns}groupId") or "").strip()
        artifact = (dep.findtext(f"{ns}artifactId") or "").strip()
        if not artifact:
            continue
        version = (dep.findtext(f"{ns}version") or "").strip()
        scope = (dep.findtext(f"{ns}scope") or "").strip()
        target = dev if scope == "test" else deps
        target[f"{group}:{artifact}" if group else artifact] = version
    return deps, dev


def _parse_go_mod(text: str) -> tuple[Deps, Deps]:
    """Parse the ``require`` directives of a ``go.mod``, single-line and block forms."""
    deps: Deps = {}
    in_block = False
    for raw in text.split("\n"):
        line = raw.split("//", 1)[0].strip()
        if in_block:
            if line == ")":
                in_block = False
            elif match := _GO_REQUIRE_RE.match(line):
                deps[match.group(1)] = match.group(2)
        elif line.startswith("require ("):
            in_block = True
        elif line.startswith("require ") and (match := _GO_REQUIRE_RE.match(line[len("require "):])):
            deps[match.group(1)] = match.group(2)
    return deps, {}


def _parse_gemfile(text: str) -> tuple[Deps, Deps]:
    """Parse ``gem`` lines of a ``Gemfile``; gems in development or test groups go to dev."""
    deps: Deps = {}
    dev: Deps = {}
    dev_group = False
    for raw in text.split("\n"):
        line = raw.split("#", 1)[0]
        if group := _GEM_GROUP_RE.match(line):
            dev_group = "development" in group.group(1) or "test" in group.group(1)
            continue
        if line.strip() == "end":
            dev_group = False
            continue
        if match := _GEM_RE.match(line):
            (dev if dev_group else deps)[match.group(1)] = match.group(2) or ""
    return deps, dev
