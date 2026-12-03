import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// En dev (npm run dev), l'API FastAPI tourne à côté : python -m auditor serve (port 8765).
// Le proxy garde une seule origine : pas de CORS à ouvrir côté serveur.
export default defineConfig({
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
});
