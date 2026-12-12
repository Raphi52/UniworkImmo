import { defineConfig } from "@playwright/test";

// Parcours de bout en bout sur la vraie base locale (Tours importée par les lots 1 et 4).
// Prérequis : « .\scripts\env.ps1 start ». L'API (port 8000) et l'interface compilée (port 3000) sont lancées ici
// si elles ne tournent pas déjà.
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
    baseURL: "http://127.0.0.1:3000",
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
    // Thèmes de couleur du menu du compte : Blanc, Noir, Bleu, Vert, Violet ; une capture par thème.
    { name: "themes", testMatch: /themes\.spec\.ts/ },
  ],
  webServer: [
    {
      command: "node e2e/serveur-api.mjs",
      url: "http://127.0.0.1:8000/health",
      reuseExistingServer: true,
      timeout: 120_000,
    },
    {
      command: "npm run build && npm run start",
      url: "http://127.0.0.1:3000/connexion",
      reuseExistingServer: true,
      timeout: 300_000,
    },
  ],
});
