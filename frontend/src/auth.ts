// Jeton de session : donné par `python -m auditor serve` dans l'URL (#token=…).
// Le fragment n'est jamais envoyé au serveur ; on le retire aussitôt de la barre d'adresse et de
// l'historique, et on le garde en sessionStorage (effacé à la fermeture de l'onglet).

const KEY = "auditor.token";

export function captureTokenFromUrl(): void {
  const match = window.location.hash.match(/(?:^#|&)token=([A-Za-z0-9_-]+)/);
  if (match) {
    sessionStorage.setItem(KEY, match[1]);
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
  }
}

export function getToken(): string | null {
  return sessionStorage.getItem(KEY);
}

export function setToken(token: string): void {
  sessionStorage.setItem(KEY, token.trim());
}

export function clearToken(): void {
  sessionStorage.removeItem(KEY);
}
