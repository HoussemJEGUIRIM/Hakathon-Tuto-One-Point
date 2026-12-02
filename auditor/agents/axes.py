"""The three axis agents and their checklists (rule ids shared with the static detectors)."""

from __future__ import annotations

from auditor.agents.base import AxisAgent, RuleSpec
from auditor.explore.models import FileKind
from auditor.models import Axis, Severity


class AccessibilityAgent(AxisAgent):
    """Accessibility agent (RGAA / WCAG)."""

    axis = Axis.ACCESSIBILITY
    role = "web accessibility (WCAG 2.2)"
    relevant_kinds = frozenset({FileKind.MARKUP, FileKind.STYLE})
    rules = (
        RuleSpec(id="A11Y-IMG-ALT", description='image without alt text (alt="" is fine if decorative)'),
        RuleSpec(id="A11Y-FORM-LABEL", description="form field without an associated label or aria-label"),
        RuleSpec(
            id="A11Y-KEYBOARD",
            description="clickable element that is not a button/link and cannot be used with a keyboard",
        ),
        RuleSpec(id="A11Y-LINK-TEXT", description="link or button without accessible text (icon only)"),
        RuleSpec(
            id="A11Y-HEADINGS",
            description="heading levels skipped or used only for styling",
            default_severity=Severity.MINOR,
        ),
        RuleSpec(id="A11Y-CONTRAST", description="text color with insufficient contrast on its background"),
        RuleSpec(id="A11Y-LANG", description="html element without a lang attribute"),
    )


class SecurityAgent(AxisAgent):
    """Security agent (OWASP Top 10)."""

    axis = Axis.SECURITY
    role = "application security (OWASP Top 10)"
    relevant_kinds = frozenset({FileKind.SCRIPT, FileKind.CONFIG, FileKind.MARKUP})
    rules = (
        RuleSpec(
            id="SEC-SQL-INJECTION",
            description="user input concatenated into a SQL query",
            default_severity=Severity.CRITICAL,
        ),
        RuleSpec(
            id="SEC-CMD-INJECTION",
            description="user input passed to a shell command",
            default_severity=Severity.CRITICAL,
        ),
        RuleSpec(id="SEC-XSS", description="untrusted data written to HTML (innerHTML, v-html, echo, eval)"),
        RuleSpec(id="SEC-INPUT-VALIDATION", description="request data used without any validation"),
        RuleSpec(
            id="SEC-AUTH", description="sensitive route or action without authentication or authorization"
        ),
        RuleSpec(id="SEC-PERMISSIVE-CONFIG", description="CORS *, debug mode, disabled TLS checks"),
        RuleSpec(
            id="SEC-SECRET",
            description="hard-coded password, token or API key",
            default_severity=Severity.CRITICAL,
        ),
    )


class GreenITAgent(AxisAgent):
    """Green IT agent (eco-design best practices)."""

    axis = Axis.GREEN_IT
    role = "green software / web eco-design"
    relevant_kinds = frozenset({FileKind.SCRIPT, FileKind.MARKUP, FileKind.STYLE})
    rules = (
        RuleSpec(id="GREEN-REQUEST-IN-LOOP", description="network request repeated in a loop, or polling"),
        RuleSpec(
            id="GREEN-COSTLY-LOOP",
            description="database query in a loop (N+1) or nested loops over the same data",
            default_severity=Severity.MINOR,
        ),
        RuleSpec(
            id="GREEN-NO-CACHE",
            description="same data fetched or computed repeatedly without caching",
            default_severity=Severity.MINOR,
        ),
        RuleSpec(
            id="GREEN-DOM-IN-LOOP",
            description="DOM updated element by element inside a loop",
            default_severity=Severity.MINOR,
        ),
        RuleSpec(
            id="GREEN-HEAVY-DEP",
            description="whole heavy library imported for one or two functions",
            default_severity=Severity.MINOR,
        ),
        RuleSpec(
            id="GREEN-THIRD-PARTY",
            description="third-party script, font or tracker loaded",
            default_severity=Severity.MINOR,
        ),
        RuleSpec(
            id="GREEN-IMG-LAZY",
            description='image loaded eagerly without loading="lazy"',
            default_severity=Severity.MINOR,
        ),
    )


def default_agents(axes: list[Axis] | None = None) -> dict[Axis, AxisAgent]:
    """Return one agent per requested axis (all axes by default)."""
    agents: dict[Axis, AxisAgent] = {
        Axis.ACCESSIBILITY: AccessibilityAgent(),
        Axis.SECURITY: SecurityAgent(),
        Axis.GREEN_IT: GreenITAgent(),
    }
    return {axis: agent for axis, agent in agents.items() if axes is None or axis in axes}
