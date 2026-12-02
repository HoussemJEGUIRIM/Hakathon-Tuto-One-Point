"""Repository-level detectors: assets, committed directories, dependencies, committed env files."""

from __future__ import annotations

import json
import re
from functools import cache
from importlib import resources
from pathlib import PurePosixPath
from typing import Any

from auditor.detectors.base import CONFIDENT, LIKELY, RepoDetector, make_finding
from auditor.explore.models import DependencyManifest, FileKind, RepoInventory, SourceFile
from auditor.models import Axis, Finding, Severity

KB = 1024
MB = 1024 * KB


@cache
def load_data(name: str) -> dict[str, Any]:
    """Load a JSON table shipped in ``auditor/data``."""
    with resources.files("auditor").joinpath("data", name).open(encoding="utf-8") as handle:
        return json.load(handle)


def find_line(file: SourceFile | None, needle: str) -> int | None:
    """Return the first 1-based line of ``file`` containing ``needle``, if any."""
    if file is None or file.content is None:
        return None
    for number, line in enumerate(file.content.split("\n"), start=1):
        if needle in line:
            return number
    return None


def _get_file(inventory: RepoInventory, path: str) -> SourceFile | None:
    """Return the inventoried file at ``path``, or ``None``."""
    try:
        return inventory.get(path)
    except KeyError:
        return None


class LargeAssetDetector(RepoDetector):
    """Heavy images and media, and raster images in legacy formats."""

    name = "large-assets"

    IMAGE_MINOR = 200 * KB
    IMAGE_MAJOR = 1 * MB
    MEDIA_MAJOR = 5 * MB
    FORMAT_MIN = 100 * KB
    LEGACY_FORMATS = frozenset({".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tif", ".tiff"})

    def detect(self, inventory: RepoInventory) -> list[Finding]:
        """Report images above 200 KB (major above 1 MB), media above 5 MB and heavy legacy formats."""
        findings = []
        for file in inventory.files:
            size_kb = file.size_bytes // KB
            if file.kind is FileKind.IMAGE and file.size_bytes > self.IMAGE_MINOR:
                severity = Severity.MAJOR if file.size_bytes > self.IMAGE_MAJOR else Severity.MINOR
                findings.append(make_finding(
                    axis=Axis.GREEN_IT, rule_id="GREEN-HEAVY-ASSET", severity=severity, file=file.path,
                    title=f"Image lourde ({size_kb} Ko)", evidence=f"{file.path} : {size_kb} Ko",
                    recommendation="Redimensionner l'image à sa taille d'affichage et la compresser "
                                   "(viser moins de 200 Ko), proposer srcset pour les écrans.",
                    confidence=CONFIDENT,
                ))
            if file.kind is FileKind.MEDIA and file.size_bytes > self.MEDIA_MAJOR:
                findings.append(make_finding(
                    axis=Axis.GREEN_IT, rule_id="GREEN-HEAVY-ASSET", severity=Severity.MAJOR, file=file.path,
                    title=f"Média lourd ({size_kb // KB} Mo)", evidence=f"{file.path} : {size_kb} Ko",
                    recommendation="Compresser le média, réduire sa résolution, ne pas le lancer "
                                   "automatiquement (preload=\"none\").",
                    confidence=CONFIDENT,
                ))
            suffix = PurePosixPath(file.path).suffix.lower()
            legacy = suffix in self.LEGACY_FORMATS
            if file.kind is FileKind.IMAGE and legacy and file.size_bytes > self.FORMAT_MIN:
                findings.append(make_finding(
                    axis=Axis.GREEN_IT, rule_id="GREEN-IMG-FORMAT", severity=Severity.MINOR, file=file.path,
                    title=f"Image dans un format peu efficace ({suffix.lstrip('.').upper()})",
                    evidence=f"{file.path} : {size_kb} Ko",
                    recommendation="Convertir en WebP ou AVIF, généralement 30 à 50 % plus légers.",
                    confidence=LIKELY,
                ))
        return findings


class VendoredDirDetector(RepoDetector):
    """Dependencies or build artefacts committed to the repository."""

    name = "vendored-dirs"

    _DEPENDENCY_DIRS = frozenset({"node_modules", "bower_components", "vendor", ".venv", "venv"})

    def detect(self, inventory: RepoInventory) -> list[Finding]:
        """Report every skipped directory: dependencies are major, build outputs minor."""
        findings = []
        for skipped in inventory.skipped_dirs:
            name = PurePosixPath(skipped.path).name
            is_dependency = name in self._DEPENDENCY_DIRS
            size_mb = skipped.size_bytes / MB
            findings.append(make_finding(
                axis=Axis.GREEN_IT,
                rule_id="GREEN-VENDORED",
                severity=Severity.MAJOR if is_dependency else Severity.MINOR,
                file=skipped.path,
                title=(f"Dépendances présentes dans le dépôt ({name})" if is_dependency
                       else f"Artefacts de build présents dans le dépôt ({name})"),
                evidence=f"{skipped.path}/ : {skipped.file_count} fichiers, {size_mb:.1f} Mo",
                recommendation=f"Ne pas versionner {name}/ : l'ajouter au .gitignore et le régénérer "
                               "à l'installation ou au build.",
                confidence=CONFIDENT,
            ))
        return findings


_VERSION_RE = re.compile(r"\d+(?:\.\d+)*")
_EXACT_VERSION_RE = re.compile(r"^(?:==|=)?v?\d+(?:\.\d+)*$")
_UNPINNED_VALUES = frozenset({"", "*", "latest", "x", "next"})


def parse_version(spec: str) -> tuple[int, ...] | None:
    """Return the first version number of a specifier as a tuple, e.g. ``"^4.17.1"`` → ``(4, 17, 1)``."""
    match = _VERSION_RE.search(spec)
    return tuple(int(part) for part in match.group().split(".")) if match else None


def version_below(version: tuple[int, ...], bound: tuple[int, ...]) -> bool:
    """Compare two versions, padding the shorter one with zeros."""
    width = max(len(version), len(bound))
    return version + (0,) * (width - len(version)) < bound + (0,) * (width - len(bound))


class DependencyDetector(RepoDetector):
    """Vulnerable, unpinned and heavy dependencies declared in manifests."""

    name = "dependencies"

    def detect(self, inventory: RepoInventory) -> list[Finding]:
        """Check every parsed manifest."""
        findings = []
        for manifest in inventory.manifests:
            if manifest.error:
                continue
            file = _get_file(inventory, manifest.path)
            findings += self._vulnerable(manifest, file)
            findings += self._unpinned(manifest, file)
            findings += self._heavy(manifest, file)
        return findings

    @staticmethod
    def _all_deps(manifest: DependencyManifest) -> dict[str, str]:
        """Return runtime and development dependencies together."""
        return {**manifest.dev_dependencies, **manifest.dependencies}

    def _vulnerable(self, manifest: DependencyManifest, file: SourceFile | None) -> list[Finding]:
        """Report dependencies whose (minimum) version is listed as vulnerable."""
        table = load_data("vulnerable_versions.json").get(manifest.ecosystem, {})
        findings = []
        for name, spec in self._all_deps(manifest).items():
            version = parse_version(spec)
            if version is None:
                continue
            for advisory in table.get(name.lower(), []):
                if not version_below(version, parse_version(advisory["below"]) or ()):
                    continue
                exact = bool(_EXACT_VERSION_RE.match(spec.strip()))
                findings.append(make_finding(
                    axis=Axis.SECURITY, rule_id="SEC-VULN-DEP", severity=Severity.MAJOR, file=manifest.path,
                    line=find_line(file, f'"{name}"') or find_line(file, name),
                    title=f"Dépendance vulnérable : {name} {spec} ({advisory['id']})",
                    evidence=f"{name} {spec} — {advisory['summary']}",
                    recommendation=f"Mettre à jour {name} en version {advisory['below']} ou supérieure"
                                   + ("" if exact else " et figer la version avec un lockfile") + ".",
                    confidence=0.85 if exact else 0.5,
                ))
        return findings

    def _unpinned(self, manifest: DependencyManifest, file: SourceFile | None) -> list[Finding]:
        """Report wildcard versions and a missing lockfile."""
        findings = []
        deps = self._all_deps(manifest)
        for name, spec in deps.items():
            unpinned = spec.strip().lower() in _UNPINNED_VALUES
            if manifest.ecosystem == "pypi" and PurePosixPath(manifest.path).name.startswith("requirements"):
                unpinned = not spec.startswith("==")
            if unpinned:
                findings.append(make_finding(
                    axis=Axis.SECURITY, rule_id="SEC-UNPINNED-DEP", severity=Severity.MINOR,
                    file=manifest.path, line=find_line(file, f'"{name}"') or find_line(file, name),
                    title=f"Version de dépendance non figée : {name} « {spec or 'aucune'} »",
                    evidence=f"{name} {spec}".strip(),
                    recommendation="Figer les versions (version exacte ou plage bornée) et versionner un "
                                   "lockfile pour des installations reproductibles (OWASP A06/A08).",
                    confidence=0.8,
                ))
        lockfile_expected = manifest.ecosystem in {"npm", "composer", "rubygems", "go"} or (
            manifest.ecosystem == "pypi" and PurePosixPath(manifest.path).name == "pyproject.toml"
        )
        if deps and lockfile_expected and not manifest.has_lockfile:
            findings.append(make_finding(
                axis=Axis.SECURITY, rule_id="SEC-UNPINNED-DEP", severity=Severity.MINOR, file=manifest.path,
                title="Aucun lockfile versionné à côté du manifeste",
                evidence=f"{manifest.path} sans lockfile ({manifest.ecosystem})",
                recommendation="Générer et commiter le lockfile (package-lock.json, poetry.lock, "
                               "composer.lock...) pour figer les versions réellement installées.",
                confidence=0.8,
            ))
        return findings

    def _heavy(self, manifest: DependencyManifest, file: SourceFile | None) -> list[Finding]:
        """Report runtime dependencies known to be heavy."""
        table = load_data("heavy_packages.json").get(manifest.ecosystem, {})
        return [
            make_finding(
                axis=Axis.GREEN_IT, rule_id="GREEN-HEAVY-DEP", severity=Severity.MINOR, file=manifest.path,
                line=find_line(file, f'"{name}"') or find_line(file, name),
                title=f"Dépendance lourde : {name}", evidence=f"{name} {spec}".strip(),
                recommendation=f"Remplacer par une alternative plus légère : {table[name.lower()]}.",
                confidence=LIKELY,
            )
            for name, spec in manifest.dependencies.items()
            if name.lower() in table
        ]


_ENV_FILE_RE = re.compile(r"^\.env(\..+)?$")
_ENV_TEMPLATE_RE = re.compile(r"(?i)\.(example|sample|template|dist|defaults?)$")


class CommittedEnvDetector(RepoDetector):
    """Environment files committed to the repository."""

    name = "committed-env"

    def detect(self, inventory: RepoInventory) -> list[Finding]:
        """Report ``.env`` files other than templates (``.env.example``...)."""
        return [
            make_finding(
                axis=Axis.SECURITY, rule_id="SEC-ENV-COMMITTED", severity=Severity.CRITICAL, file=file.path,
                title=f"Fichier d'environnement versionné ({file.name})",
                evidence=f"{file.path} présent dans le dépôt",
                recommendation="Retirer le fichier du dépôt et de l'historique, l'ajouter au .gitignore, "
                               "révoquer les secrets qu'il contient et fournir un .env.example sans valeurs.",
                confidence=0.95,
            )
            for file in inventory.files
            if _ENV_FILE_RE.match(file.name) and not _ENV_TEMPLATE_RE.search(file.name)
        ]
