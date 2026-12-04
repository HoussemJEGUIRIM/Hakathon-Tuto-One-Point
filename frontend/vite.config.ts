import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

// En dev (npm run dev), l'API FastAPI tourne à côté : python -m auditor serve (port 8765).
// Le proxy garde une seule origine : pas de CORS à ouvrir côté serveur.
// VITE_BASE : sous-chemin de publication derrière un reverse proxy, ex. « /hakathon_one_point/ ».
// Défaut « / » : servi à la racine (python -m auditor serve, docker compose).
export default defineConfig(({ mode }) => ({
  base: loadEnv(mode, ".", "VITE_").VITE_BASE || "/",
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: { "/api": { target: "http://127.0.0.1:8765", changeOrigin: false } },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
    // Aucun script inline : compatible avec la CSP stricte du serveur (script-src 'self').
    modulePreload: { polyfill: false },
  },
}));
