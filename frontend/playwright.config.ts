import { defineConfig } from "@playwright/test";

// Parcours de bout en bout sur la vraie base locale (Tours importée par les lots 1 et 4).
// Prérequis : « .\scripts\env.ps1 start ». L'API (port 8000) et l'interface compilée (port 3000) sont lancées ici
// si elles ne tournent pas déjà. UNIWORK_E2E_API_PORT et UNIWORK_E2E_PORT : une API et une interface à part (copie de
// travail, base privée de son .env), sans réutiliser celles déjà ouvertes sur le poste.
const PORT_API = process.env.UNIWORK_E2E_API_PORT ?? "8000";
const PORT = process.env.UNIWORK_E2E_PORT ?? "3000";

export default defineConfig({
  testDir: "e2e",
  timeout: 120_000,
  expect: { timeout: 20_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  globalSetup: "./e2e/compte.ts",
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    viewport: { width: 1600, height: 960 },
    deviceScaleFactor: 1,
    locale: "fr-FR",
    timezoneId: "Europe/Paris",
    acceptDownloads: true,
    trace: "retain-on-failure",
  },
  projects: [
    { name: "parcours", testMatch: /parcours\.spec\.ts/ },
    { name: "captures", testMatch: /captures\.spec\.ts/ },
    // Lot 5 : suivi, recherches enregistrées, PDF (ordinateur) ; téléphone 390 × 844 et « autour de moi ».
    { name: "quotidien", testMatch: /quotidien\.spec\.ts/ },
    {
      name: "mobile",
      testMatch: /mobile\.spec\.ts/,
      use: { viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true },
    },
    // Lot 8 : lisibilité (échelle de couleur relative au résultat, nombres et zones en clair, date des sources).
    { name: "lot8", testMatch: /lot8\.spec\.ts/ },
    // Lot 7 : captures finales sur les 54 communes, ordinateur puis téléphone (docs\captures\final\).
    { name: "final", testMatch: /final\.spec\.ts/ },
    // Survol de la carte : rond et parcelle mis en évidence (carte, liste, clavier), infobulle, flèches au bord.
    { name: "survol", testMatch: /survol\.spec\.ts/ },
    // Tableau de bord des usages (/admin) sur la démonstration (python -m app demo) ; captures en Blanc et Noir.
    { name: "admin", testMatch: /admin\.spec\.ts/ },
    // Thèmes de couleur du menu du compte : Blanc, Noir, Bleu, Vert, Violet ; une capture par thème.
    { name: "themes", testMatch: /themes\.spec\.ts/ },
    // Tableau de bord : un parcours réel laisse en base exactement ses événements d'usage (connexion, recherche, fiches,
    // exports), sans doublon ni contenu.
    { name: "collecte", testMatch: /collecte\.spec\.ts/ },
  ],
  webServer: [
    {
      command: "node e2e/serveur-api.mjs",
      url: `http://127.0.0.1:${PORT_API}/health`,
      env: { UNIWORK_API_PORT: PORT_API },
      reuseExistingServer: true,
      timeout: 120_000,
    },
    {
      command: `npm run build && node scripts/next-prod.mjs start --hostname 127.0.0.1 --port ${PORT}`,
      url: `http://127.0.0.1:${PORT}/connexion`,
      // Relais /api de Next vers l'API de ce port (sinon UNIWORK_API_URL ou le poste, next.config.ts).
      env: process.env.UNIWORK_E2E_API_PORT ? { UNIWORK_API_URL: `http://127.0.0.1:${PORT_API}` } : {},
      reuseExistingServer: true,
      timeout: 300_000,
    },
  ],
});
