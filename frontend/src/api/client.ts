import { clearToken, getToken } from "../auth";
import type {
  AuditCreate,
  AuditReport,
  FolderListing,
  Health,
  Job,
  RunSummary,
  UploadInfo,
} from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

/** Appelé quand le serveur refuse le jeton (redémarrage du serveur, jeton périmé). */
let onUnauthorized: () => void = () => {};
export function setUnauthorizedHandler(handler: () => void): void {
  onUnauthorized = handler;
}

/** Préfixe de publication (« / » ou « /sous-chemin/ »), fixé au build par VITE_BASE. */
const BASE = import.meta.env.BASE_URL.replace(/\/$/, "");

function authHeaders(): Record<string, string> {
  const token = getToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function errorFrom(response: Response): Promise<ApiError> {
  let message = `erreur ${response.status}`;
  try {
    const body = await response.json();
    if (typeof body?.detail === "string") message = body.detail;
    else if (Array.isArray(body?.detail)) message = "requête invalide";
  } catch {
    /* corps non JSON */
  }
  if (response.status === 401) {
    clearToken();
    onUnauthorized();
  }
  return new ApiError(message, response.status);
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(BASE + path, {
    ...init,
    headers: { ...authHeaders(), ...(init.headers ?? {}) },
    credentials: "omit",
    cache: "no-store",
  });
  if (!response.ok) throw await errorFrom(response);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

function json(body: unknown): RequestInit {
  return { method: "POST", body: JSON.stringify(body), headers: { "Content-Type": "application/json" } };
}

/** Envoi multipart avec progression (fetch ne donne pas la progression d'upload). */
function upload(form: FormData, onProgress?: (ratio: number) => void): Promise<UploadInfo> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${BASE}/api/uploads`);
    const token = getToken();
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.responseType = "json";
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) onProgress(event.loaded / event.total);
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(xhr.response as UploadInfo);
        return;
      }
      const detail = (xhr.response as { detail?: unknown } | null)?.detail;
      if (xhr.status === 401) {
        clearToken();
        onUnauthorized();
      }
      reject(new ApiError(typeof detail === "string" ? detail : `erreur ${xhr.status}`, xhr.status));
    };
    xhr.onerror = () => reject(new ApiError("serveur injoignable", 0));
    xhr.send(form);
  });
}

export interface FolderFile {
  path: string; // chemin relatif, ex. « monrepo/src/app.js »
  file: File;
}

export const api = {
  health: () => request<Health>("/api/health"),
  history: () => request<RunSummary[]>("/api/history"),
  run: (id: string) => request<AuditReport>(`/api/history/${encodeURIComponent(id)}`),
  deleteRun: (id: string) => request<void>(`/api/history/${encodeURIComponent(id)}`, { method: "DELETE" }),
  browse: (path = "") => request<FolderListing>(`/api/fs?path=${encodeURIComponent(path)}`),
  createAudit: (body: AuditCreate) => request<Job>("/api/audits", json(body)),
  jobs: () => request<Job[]>("/api/audits"),
  job: (id: string) => request<Job>(`/api/audits/${encodeURIComponent(id)}`),
  cancelJob: (id: string) => request<Job>(`/api/audits/${encodeURIComponent(id)}`, { method: "DELETE" }),

  uploadZip(file: File, onProgress?: (ratio: number) => void): Promise<UploadInfo> {
    const form = new FormData();
    form.append("archive", file, file.name);
    return upload(form, onProgress);
  },

  uploadFolder(files: FolderFile[], name: string, onProgress?: (ratio: number) => void): Promise<UploadInfo> {
    const form = new FormData();
    form.append("name", name);
    for (const { path, file } of files) {
      form.append("paths", path);
      form.append("files", file, file.name);
    }
    return upload(form, onProgress);
  },

  /** Télécharge AUDIT.md (le jeton passe en en-tête, donc pas de simple lien). */
  async downloadMarkdown(id: string, repoName: string): Promise<void> {
    const response = await fetch(`${BASE}/api/history/${encodeURIComponent(id)}/audit.md`, {
      headers: authHeaders(),
      credentials: "omit",
    });
    if (!response.ok) throw await errorFrom(response);
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = `AUDIT-${repoName.replace(/[^A-Za-z0-9._-]+/g, "-")}.md`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
};
