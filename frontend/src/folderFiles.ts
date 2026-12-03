import type { FolderFile } from "./api/client";

/**
 * Dossiers jamais envoyés : contrôle de version (supprimés de toute façon par le serveur) et dossiers
 * de dépendances ou de build, que l'auditeur ne lit pas. Ils alourdiraient l'envoi pour rien.
 */
const SKIPPED_DIRS = new Set([
  ".git", ".hg", ".svn", "node_modules", "bower_components", ".venv", "venv", "__pycache__",
  ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox", ".gradle", ".idea", ".vscode", ".next",
  ".nuxt", ".svelte-kit", ".parcel-cache", "dist", "build", "coverage", "target", "vendor",
]);

export function isSkipped(path: string): boolean {
  return path.split("/").slice(0, -1).some((part) => SKIPPED_DIRS.has(part));
}

/** Fichiers choisis avec <input webkitdirectory> : le chemin relatif est fourni par le navigateur. */
export function filesFromInput(list: FileList): FolderFile[] {
  return Array.from(list)
    .map((file) => ({ path: file.webkitRelativePath || file.name, file }))
    .filter(({ path }) => !isSkipped(path));
}

/** Fichiers d'un dossier déposé par glisser-déposer (parcours récursif, sans suivre les dossiers ignorés). */
export async function filesFromDrop(items: DataTransferItemList): Promise<{ files: FolderFile[]; zip?: File }> {
  const entries = Array.from(items)
    .map((item) => item.webkitGetAsEntry?.())
    .filter((entry): entry is FileSystemEntry => !!entry);
  if (entries.length === 1 && entries[0].isFile && entries[0].name.toLowerCase().endsWith(".zip")) {
    return { files: [], zip: await fileOf(entries[0] as FileSystemFileEntry) };
  }
  const files: FolderFile[] = [];
  for (const entry of entries) await walk(entry, "", files);
  return { files };
}

async function walk(entry: FileSystemEntry, prefix: string, out: FolderFile[]): Promise<void> {
  const path = prefix ? `${prefix}/${entry.name}` : entry.name;
  if (entry.isFile) {
    out.push({ path, file: await fileOf(entry as FileSystemFileEntry) });
    return;
  }
  if (SKIPPED_DIRS.has(entry.name)) return;
  const reader = (entry as FileSystemDirectoryEntry).createReader();
  // readEntries renvoie les enfants par lots : on lit jusqu'à un lot vide.
  for (;;) {
    const batch = await new Promise<FileSystemEntry[]>((resolve, reject) => reader.readEntries(resolve, reject));
    if (batch.length === 0) break;
    for (const child of batch) await walk(child, path, out);
  }
}

function fileOf(entry: FileSystemFileEntry): Promise<File> {
  return new Promise((resolve, reject) => entry.file(resolve, reject));
}
