// Types des réponses de l'API (miroir de auditor/web et de auditor/report/models.py).

export type Axis = "accessibility" | "security" | "green_it";
export type Severity = "critical" | "major" | "minor";
export type Source = "static" | "llm" | "external";
export type Counts = Partial<Record<Axis, Partial<Record<Severity, number>>>>;

export const AXES: Axis[] = ["accessibility", "security", "green_it"];
export const SEVERITIES: Severity[] = ["critical", "major", "minor"];

export const AXIS_LABELS: Record<Axis, string> = {
  accessibility: "Accessibilité",
  security: "Sécurité",
  green_it: "Green IT",
};
export const SEVERITY_LABELS: Record<Severity, string> = {
  critical: "Critique",
  major: "Majeure",
  minor: "Mineure",
};
export const SOURCE_LABELS: Record<Source, string> = {
  static: "analyse statique",
  llm: "LLM",
  external: "outil externe",
};

export interface Health {
  version: string;
  providers: string[];
  axes: Axis[];
  allowed_roots: string[];
  limits: { max_upload_mb: number; max_files: number };
}

export interface RunSummary {
  id: string;
  repo_name: string;
  report_dir: string;
  started_at: string;
  finished_at: string;
  duration_s: number;
  partial: boolean;
  partial_reason: string;
  providers_used: string[];
  model: string;
  llm_calls: number;
  counts: Counts;
  reported: number;
  low_confidence: number;
  files_total: number;
  has_markdown: boolean;
}

export interface Location {
  file: string;
  line?: number | null;
  end_line?: number | null;
}

export interface Finding {
  id: string;
  axis: Axis;
  rule_id: string;
  title: string;
  severity: Severity;
  location: Location;
  evidence?: string;
  recommendation?: string;
  sources: Source[];
  confidence: number;
  occurrences?: Location[];
}

export interface AuditReport {
  meta: {
    repo_name: string;
    repo_commit?: string | null;
    started_at: string;
    finished_at: string;
    providers_used: string[];
    model: string;
    llm_calls: number;
    llm_failures: number;
    partial: boolean;
    partial_reason: string;
  };
  coverage: {
    files_total: number;
    files_static_scanned: number;
    chunks_analyzed_by_axis: Record<string, number>;
    chunks_skipped_by_axis: Record<string, number>;
    skipped_items: string[];
    skipped_dirs: string[];
    external_tools: string[];
    errors: string[];
    llm_enabled: boolean;
  };
  findings: { reported: Finding[]; low_confidence: Finding[]; counts: Counts };
}

export interface FolderListing {
  path: string | null;
  parent: string | null;
  dirs: { name: string; path: string }[];
}

export interface UploadInfo {
  upload_id: string;
  name: string;
  files: number;
  bytes: number;
  skipped: number;
  created_at: string;
}

export type JobState = "queued" | "running" | "done" | "failed" | "cancelled";

export interface Progress {
  files_read: number;
  files_total: number;
  static_done: number;
  llm_enabled: boolean;
  llm_done: number;
  llm_scheduled: number;
  llm_queued: number;
  llm_failures: number;
  by_provider: Record<string, number>;
  raw_findings: number;
  eta: string | null;
  deadline: string | null;
}

export interface Job {
  id: string;
  repo_name: string;
  source: "local" | "upload";
  axes: Axis[];
  use_llm: boolean;
  state: JobState;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  progress: Progress | null;
  report_id: string | null;
  partial: boolean;
  error: string;
  log?: string[];
}

export type AuditSource = { type: "local"; path: string } | { type: "upload"; upload_id: string };

export interface AuditCreate {
  source: AuditSource;
  axes: Axis[];
  use_llm: boolean;
  max_llm_calls?: number | null;
}
