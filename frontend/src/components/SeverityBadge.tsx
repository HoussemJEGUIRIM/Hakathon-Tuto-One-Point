import { SEVERITY_LABELS, type Severity } from "../api/types";

interface Props {
  severity: Severity;
  count?: number;
}

/** Pastille de sévérité : le texte porte l'information, la couleur ne fait que la doubler. */
export function SeverityBadge({ severity, count }: Props) {
  const label = SEVERITY_LABELS[severity];
  if (count === undefined) return <span className={`badge badge--${severity}`}>{label}</span>;
  return (
    <span className={`badge badge--${severity}${count === 0 ? " badge--zero" : ""}`} title={`${count} ${label.toLowerCase()}(s)`}>
      <span className="visually-hidden">{label} : </span>
      {count}
    </span>
  );
}
