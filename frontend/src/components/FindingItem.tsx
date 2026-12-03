import { AXIS_LABELS, SOURCE_LABELS, type Finding, type Location } from "../api/types";
import { SeverityBadge } from "./SeverityBadge";

function where(location: Location): string {
  if (!location.line) return location.file;
  const end = location.end_line && location.end_line !== location.line ? `-${location.end_line}` : "";
  return `${location.file}:${location.line}${end}`;
}

/**
 * Un constat dépliable. Tout le contenu vient du rapport (donc, indirectement, du dépôt audité) :
 * il est rendu comme du texte par React, jamais comme du HTML.
 */
export function FindingItem({ finding }: { finding: Finding }) {
  return (
    <li className={`finding finding--${finding.severity}`}>
      <details>
        <summary>
          <SeverityBadge severity={finding.severity} />
          <span className="finding__rule">{finding.rule_id}</span>
          <span className="finding__title">{finding.title}</span>
          <code className="finding__where">{where(finding.location)}</code>
        </summary>
        <div className="finding__body">
          <p className="small muted">
            {AXIS_LABELS[finding.axis]} · source : {finding.sources.map((s) => SOURCE_LABELS[s] ?? s).join(" + ")} ·
            confiance {Math.round(finding.confidence * 100)} %
          </p>
          {finding.evidence && (
            <>
              <h4>Preuve</h4>
              <pre className="code">{finding.evidence}</pre>
            </>
          )}
          {finding.recommendation && (
            <>
              <h4>Correction</h4>
              <p>{finding.recommendation}</p>
            </>
          )}
          {finding.occurrences && finding.occurrences.length > 0 && (
            <>
              <h4>Autres occurrences ({finding.occurrences.length})</h4>
              <ul className="plain-list small">
                {finding.occurrences.map((occurrence, index) => (
                  <li key={index}>
                    <code>{where(occurrence)}</code>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </details>
    </li>
  );
}
