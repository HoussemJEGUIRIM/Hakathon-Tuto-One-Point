"""List of active detectors, built once per process (worker processes included)."""

from __future__ import annotations

from functools import lru_cache

from auditor.detectors.accessibility import (
    ContrastDetector,
    FocusOutlineDetector,
    FormLabelDetector,
    HeadingOrderDetector,
    HtmlLangDetector,
    ImgAltDetector,
    KeyboardDetector,
)
from auditor.detectors.base import Detector, RepoDetector
from auditor.detectors.green import (
    CostlyLoopDetector,
    ImgLazyDetector,
    RequestInLoopDetector,
    ThirdPartyResourceDetector,
)
from auditor.detectors.repo_level import (
    CommittedEnvDetector,
    DependencyDetector,
    LargeAssetDetector,
    VendoredDirDetector,
)
from auditor.detectors.security import (
    CommandInjectionDetector,
    InsecureHttpDetector,
    PermissiveConfigDetector,
    SecretDetector,
    SqlInjectionDetector,
    XssSinkDetector,
)


@lru_cache(maxsize=1)
def file_detectors() -> tuple[Detector, ...]:
    """Return one instance of every file-level detector."""
    return (
        ImgAltDetector(), FormLabelDetector(), HeadingOrderDetector(), HtmlLangDetector(),
        KeyboardDetector(), ContrastDetector(), FocusOutlineDetector(),
        SecretDetector(), SqlInjectionDetector(), CommandInjectionDetector(), XssSinkDetector(),
        PermissiveConfigDetector(), InsecureHttpDetector(),
        ImgLazyDetector(), ThirdPartyResourceDetector(), RequestInLoopDetector(), CostlyLoopDetector(),
    )


@lru_cache(maxsize=1)
def repo_detectors() -> tuple[RepoDetector, ...]:
    """Return one instance of every repository-level detector."""
    return (LargeAssetDetector(), VendoredDirDetector(), DependencyDetector(), CommittedEnvDetector())
