import path from "node:path";
import type { NextConfig } from "next";

// L'API FastAPI (lot 2) pose un cookie httpOnly SameSite=Lax : l'interface la sert sous /api, même origine,
// au lieu d'ouvrir CORS. UNIWORK_API_URL : adresse de l'API vue du serveur Next (défaut : poste local).
const API = process.env.UNIWORK_API_URL ?? "http://127.0.0.1:8000";

const config: NextConfig = {
  reactStrictMode: true,
  poweredByHeader: false,
  // Racine explicite : un package.json plus haut dans l'arborescence ne doit pas être pris pour celle du projet.
  turbopack: { root: path.resolve(__dirname) },
  async rewrites() {
    return [{ source: "/api/:chemin*", destination: `${API}/:chemin*` }];
  },
};

export default config;
