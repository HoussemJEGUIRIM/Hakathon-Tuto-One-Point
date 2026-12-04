"""LLM agents: one agent per audit axis, one call per (axis, chunk) work item."""

from __future__ import annotations

import hashlib
import logging
from abc import ABC
from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field

from auditor.agents.parser import ResponseParser
from auditor.detectors.security import find_secret_values, mask_values
from auditor.explore.models import Chunk, FileKind
from auditor.llm.client import LLMClient
from auditor.models import Axis, Finding, Severity

logger = logging.getLogger(__name__)

JSON_REMINDER ="Your previous answer was not valid JSON. Reply with the JSON object only."


def reminder_messages(messages: list[dict[str, str]], previous: str) -> list[dict[str, str]]:
    """Build the follow-up conversation asking again for JSON.

    An empty previous answer is not replayed as an assistant turn: some providers (Mistral) reject an
    assistant message without content with HTTP 400. The reminder then goes into the last user message,
    which also avoids two consecutive user messages.

    Args:
        messages: The first conversation (system, user).
        previous: The model's answer, which was not valid JSON.

    Returns:
        The messages of the second call.
    """
    if previous.strip():
        return [*messages, {"role": "assistant", "content": previous},
                {"role": "user", "content": JSON_REMINDER}]
    *head, last = messages
    return [*head, {**last, "content": f"{last['content']}\n\n{JSON_REMINDER}"}]


class RuleSpec(BaseModel):
    """A rule of an agent checklist.

    Attributes:
        id: Rule identifier, shared with the static detectors.
        description: One-line description given to the model, in English.
        default_severity: Severity used when the model gives none.
    """

    model_config = ConfigDict(frozen=True)

    id: str
    description: str
    default_severity: Severity = Severity.MAJOR


class WorkItem(BaseModel):
    """One LLM task: analyse one chunk for one axis.

    Attributes:
        id: Stable identifier, used to skip completed items on resume.
        priority: Lower is more urgent.
        axis: Axis to check.
        chunk: Code to analyse.
        file_sha1: Hash of the file content, so that a modified file is analysed again.
        hints: Static hints located in the chunk.
        attempts: Failed attempts so far.
    """

    id: str
    priority: int = 0
    axis: Axis
    chunk: Chunk
    file_sha1: str = ""
    hints: list[Finding] = Field(default_factory=list)
    attempts: int = 0

    @staticmethod
    def make_id(chunk: Chunk, axis: Axis, file_sha1: str) -> str:
        """Return the stable identifier of a (chunk, axis, file version) triple."""
        return hashlib.sha1(f"{chunk.id}|{axis.value}|{file_sha1}".encode()).hexdigest()[:16]


class AgentResult(BaseModel):
    """Outcome of one agent call.

    Attributes:
        item: Analysed work item.
        findings: Validated findings.
        raw: Raw text of the last model answer.
        parse_ok: Whether the answer could be parsed as JSON.
        provider: Provider that answered.
        latency_s: Total latency, retries included.
        calls: Number of LLM calls made (2 when the JSON reminder was needed).
    """

    item: WorkItem
    findings: list[Finding] = Field(default_factory=list)
    raw: str = ""
    parse_ok: bool = True
    provider: str = ""
    latency_s: float = 0.0
    calls: int = 1


class AxisAgent(ABC):
    """Agent auditing chunks for one axis with a short checklist and a strict JSON answer.

    Args:
        parser: Response parser; defaults to :class:`ResponseParser`.
        max_tokens: Maximum completion tokens per call.
    """

    axis: ClassVar[Axis]
    role: ClassVar[str]
    rules: ClassVar[tuple[RuleSpec, ...]]
    relevant_kinds: ClassVar[frozenset[FileKind]]

    def __init__(self, parser: ResponseParser | None = None, max_tokens: int = 800) -> None:
        """Store the parser and the token limit."""
        self.parser = parser or ResponseParser()
        self.max_tokens = max_tokens

    def is_relevant(self, chunk: Chunk) -> bool:
        """Return whether the chunk's file kind matters for this axis."""
        return chunk.kind in self.relevant_kinds

    def system_prompt(self) -> str:
        """Return the system prompt: role, checklist and JSON contract."""
        checklist = "\n".join(f"- {rule.id}: {rule.description}" for rule in self.rules)
        return (
            f"You are an expert {self.role} auditor reviewing source code.\n"
            "Analyze ONLY the code snippet given by the user.\n"
            f"Check ONLY these rules:\n{checklist}\n"
            "Reply with a JSON object only, no text before or after, in this exact shape:\n"
            '{"findings":[{"rule":"<rule id>","line":<line number shown in the snippet>,'
            '"severity":"critical|major|minor","evidence":"<code copied exactly from that line>",'
            '"title":"<short title in French>","fix":"<how to fix it, in French>"}]}\n'
            "Report only real problems visible in the snippet. "
            'If nothing matches, reply {"findings":[]}.'
        )

    def build_messages(self, item: WorkItem) -> list[dict[str, str]]:
        """Return the chat messages for a work item."""
        chunk = item.chunk
        parts = [f"File: {chunk.path} (lines {chunk.start_line}-{chunk.end_line})"]
        if item.hints:
            suspects = ", ".join(f"line {h.location.line} {h.rule_id}" for h in item.hints)
            parts.append(f"Static analysis suspects: {suspects}")
        # Secrets never leave the machine: they are found on the raw text (the line-number prefix
        # would hide assignments from the patterns) and masked in the numbered text sent to the model.
        parts += ["Code:", mask_values(chunk.numbered(), find_secret_values(chunk.text))]
        return [
            {"role": "system", "content": self.system_prompt()},
            {"role": "user", "content": "\n".join(parts)},
        ]

    async def analyze(self, client: LLMClient, item: WorkItem) -> AgentResult:
        """Ask the model about one work item, with one JSON reminder if the answer is not JSON.

        Args:
            client: LLM client to call.
            item: Work item to analyse.

        Returns:
            The parsed result; ``parse_ok`` is ``False`` if both answers were unusable.

        Raises:
            LLMError: The call itself failed (network, authentication, timeout...).
        """
        messages = self.build_messages(item)
        logger.debug("%s %s : analyse (priorité %d, %d indice(s) statique(s))",
                     self.axis.value, item.chunk.id, item.priority, len(item.hints))
        response = await client.complete(messages, json_mode=True, max_tokens=self.max_tokens)
        latency = response.latency_s
        logger.debug("%s %s : réponse brute de %s :\n%s",
                     self.axis.value, item.chunk.id, response.provider, response.content[:2000])
        findings = self.parser.parse(response.content, item, self.rules, self.axis)
        calls = 1
        if findings is None:
            logger.warning("%s %s : réponse non JSON de %s, relance avec un rappel",
                           self.axis.value, item.chunk.id, response.provider)
            retry = reminder_messages(messages, response.content)
            response = await client.complete(retry, json_mode=True, max_tokens=self.max_tokens)
            latency += response.latency_s
            findings = self.parser.parse(response.content, item, self.rules, self.axis)
            calls = 2
            if findings is None:
                logger.warning("%s %s : toujours pas de JSON après le rappel, morceau sans constat LLM",
                               self.axis.value, item.chunk.id)
        logger.info("%s %s : %d constat(s) LLM en %.1f s (%s)", self.axis.value, item.chunk.id,
                    len(findings or []), latency, response.provider)
        return AgentResult(
            item=item,
            findings=findings or [],
            raw=response.content,
            parse_ok=findings is not None,
            provider=response.provider,
            latency_s=latency,
            calls=calls,
        )
