"""Robust parsing of LLM answers into validated, evidence-checked findings."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ValidationError, field_validator

from auditor.detectors.base import make_finding, snippet
from auditor.detectors.security import find_secret_values, mask_secrets, mask_values
from auditor.models import Axis, Finding, Severity, Source

if TYPE_CHECKING:
    from auditor.agents.base import RuleSpec, WorkItem

logger = logging.getLogger(__name__)

VERIFIED = 0.6
CONFIRMED = 0.85
UNVERIFIED = 0.35
OTHER_RULE_CAP = 0.5
LINE_TOLERANCE = 2

_THINK_RE = re.compile(r"<think>.*?(?:</think>|$)", re.S | re.I)
_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.S | re.I)
_TRAILING_COMMA_RE = re.compile(r",\s*([}\]])")
_SPACES_RE = re.compile(r"\s+")


class LLMFindingItem(BaseModel):
    """One finding as written by the model, before validation against the chunk."""

    rule: str
    line: int | None = None
    severity: str = ""
    evidence: str = ""
    title: str = ""
    fix: str = ""

    @field_validator("line", mode="before")
    @classmethod
    def _coerce_line(cls, value: Any) -> Any:
        """Accept ``"42"`` or ``"L42"`` and ignore unusable values."""
        if isinstance(value, str):
            digits = re.search(r"\d+", value)
            return int(digits.group()) if digits else None
        return value if isinstance(value, int) else None

    @field_validator("rule", "severity", "evidence", "title", "fix", mode="before")
    @classmethod
    def _coerce_text(cls, value: Any) -> Any:
        """Turn ``None`` and numbers into strings."""
        return "" if value is None else str(value)


def extract_json(text: str) -> Any | None:
    """Extract the first JSON object or array from free text; ``None`` if there is none.

    Handles ``<think>`` blocks, Markdown fences, text around the JSON and trailing commas.
    """
    text = _THINK_RE.sub("", text)
    if fence := _FENCE_RE.search(text):
        text = fence.group(1)
    start = min((i for i in (text.find("{"), text.find("[")) if i != -1), default=-1)
    if start == -1:
        return None
    candidate = _balanced(text, start)
    for attempt in (candidate, _TRAILING_COMMA_RE.sub(r"\1", candidate)):
        try:
            return json.loads(attempt)
        except ValueError:
            continue
    return None


def _balanced(text: str, start: int) -> str:
    """Return the text from ``start`` up to the matching closing bracket (or the end)."""
    depth = 0
    in_string = escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "{[":
            depth += 1
        elif char in "}]":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return text[start:]


def _normalise(text: str) -> str:
    """Collapse whitespace for tolerant evidence matching."""
    return _SPACES_RE.sub(" ", text).strip()


class ResponseParser:
    """Turn a model answer into findings, keeping only what the chunk can prove."""

    def parse(self, raw: str, item: WorkItem, rules: Sequence[RuleSpec], axis: Axis) -> list[Finding] | None:
        """Parse a model answer.

        Args:
            raw: Raw model output.
            item: Work item the answer is about.
            rules: Checklist of the agent.
            axis: Axis of the agent.

        Returns:
            The validated findings, or ``None`` when no JSON could be extracted.
        """
        data = extract_json(raw)
        if data is None:
            logger.debug("%s : aucun JSON extractible de la réponse", item.chunk.id)
            return None
        if isinstance(data, dict):
            items = data.get("findings", [data] if "rule" in data else [])
        else:
            items = data
        if not isinstance(items, list):
            return []
        findings = []
        for entry in items:
            if not isinstance(entry, dict):
                continue
            try:
                parsed = LLMFindingItem.model_validate(entry)
            except ValidationError:
                logger.debug("%s : entrée ignorée (format invalide) : %r", item.chunk.id, entry)
                continue
            finding = self._to_finding(parsed, item, rules, axis)
            if finding is not None:
                findings.append(finding)
        return findings

    def _to_finding(
        self, entry: LLMFindingItem, item: WorkItem, rules: Sequence[RuleSpec], axis: Axis
    ) -> Finding | None:
        """Validate one entry against the chunk and the checklist."""
        chunk = item.chunk
        lines = {number: text for number, text in enumerate(chunk.text.split("\n"), start=chunk.start_line)}
        rule_ids = {rule.id: rule for rule in rules}
        rule_id = entry.rule.strip().upper()
        rule = rule_ids.get(rule_id)
        if rule is None:
            rule_id = f"{axis.prefix}-OTHER"

        # The model saw the chunk with its secrets masked, so its evidence may be the masked line.
        chunk_secrets = find_secret_values(chunk.text)
        masked_lines = {number: mask_values(text, chunk_secrets) for number, text in lines.items()}
        line, verified = self._locate(entry, lines, masked_lines)
        if line is None:
            logger.debug("%s : constat %s rejeté (ligne %s hors du morceau, preuve introuvable)",
                         chunk.id, entry.rule, entry.line)
            return None
        if not verified:
            logger.debug("%s : constat %s ligne %d non vérifié (preuve absente du code : %r)",
                         chunk.id, entry.rule, line, entry.evidence[:120])
        if rule is None:
            logger.debug("%s : règle inconnue %r → %s", chunk.id, entry.rule, rule_id)
        if verified:
            confidence = VERIFIED
            if any(
                h.rule_id == rule_id
                and h.location.line is not None
                and abs(h.location.line - line) <= LINE_TOLERANCE
                for h in item.hints
            ):
                confidence = CONFIRMED
        else:
            confidence = UNVERIFIED
        if rule is None:
            confidence = min(confidence, OTHER_RULE_CAP)

        severity = (
            Severity.parse(entry.severity)
            if entry.severity
            else (rule.default_severity if rule else Severity.MINOR)
        )
        evidence = lines[line] if verified else entry.evidence or lines[line]
        # Secrets of the chunk are masked everywhere: the model may copy them alone, out of any
        # assignment that the masking patterns would recognise.
        known_secrets = find_secret_values(f"{chunk.text}\n{entry.evidence}")

        def clean(text: str) -> str:
            """Mask the chunk's secrets, then any other recognisable secret."""
            return mask_secrets(mask_values(text, known_secrets))

        return make_finding(
            axis=axis,
            rule_id=rule_id,
            title=snippet(clean(entry.title)) or (rule.description if rule else "Problème signalé"),
            severity=severity,
            file=chunk.path,
            line=line,
            evidence=clean(evidence),
            recommendation=clean(entry.fix.strip()),
            confidence=confidence,
            source=Source.LLM,
        )

    @staticmethod
    def _locate(
        entry: LLMFindingItem, lines: dict[int, str], masked_lines: dict[int, str] | None = None
    ) -> tuple[int | None, bool]:
        """Return the line of the finding and whether its evidence was found in the chunk.

        The evidence is searched on the given line first, then within the tolerance, then in the
        whole chunk (the model often gets line numbers slightly wrong). It may match either the raw
        line or the line with its secrets masked, which is what the model was shown.
        """
        evidence = _normalise(entry.evidence)
        masked_lines = masked_lines or {}

        def matches(number: int) -> bool:
            """Whether the evidence appears on this line, raw or masked."""
            return evidence in _normalise(lines[number]) or evidence in _normalise(
                masked_lines.get(number, "")
            )

        if evidence:
            if entry.line in lines and matches(entry.line):
                return entry.line, True
            if entry.line is not None:
                for delta in range(1, LINE_TOLERANCE + 1):
                    for candidate in (entry.line - delta, entry.line + delta):
                        if candidate in lines and matches(candidate):
                            return candidate, True
            for number in lines:
                if matches(number):
                    return number, True
        if entry.line in lines:
            return entry.line, False
        return None, False
