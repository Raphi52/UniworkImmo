// Captures réelles de chaque écran (ordinateur, 1600 × 960) dans docs\captures\, sur la base locale.
// Lancer : npx playwright test --project=captures
import { expect, test, type Page } from "@playwright/test";
import path from "node:path";
import { attendreCarte, attendreListe, ouvrirPastille, saisirScenarioReference, seConnecter } from "./aide";
import { RACINE } from "./compte";

const DOSSIER = path.join(RACINE, "docs", "captures");
const capturer = (page: Page, nom: string) => page.screenshot({ path: path.join(DOSSIER, `${nom}.png`) });

async function scenario(page: Page) {
  await seConnecter(page);
  await attendreListe(page);
  await saisirScenarioReference(page);
  await attendreListe(page);
  await attendreCarte(page);
}

test("01 connexion", async ({ page }) => {
  await page.goto("/");
  await page.waitForURL(/\/connexion/);
  await expect(page.getByRole("button", { name: "Se connecter" })).toBeVisible();
  await capturer(page, "01-connexion");
});

test("02 connexion refusée", async ({ page }) => {
  await page.goto("/connexion");
  await page.getByLabel("Identifiant").fill("compte-inexistant");
  await page.getByLabel("Mot de passe").fill("mauvais-mot-de-passe");
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.locator(".erreur-formulaire")).toContainText("incorrect");
  await capturer(page, "02-connexion-erreur");
});

test("03 vue d'ensemble de Tours : un point par parcelle retenue", async ({ page }) => {
  await scenario(page);
  await capturer(page, "03-tours-vue-ensemble-points");
});

test("04 carte colorée par note et liste classée", async ({ page }) => {
  await scenario(page);
  await page.locator(".ligne").first().click();
  await expect(page.getByTestId("fiche").locator(".verdict")).toBeVisible();
  await page.getByRole("button", { name: "Fermer la fiche" }).click();
  await page.getByRole("button", { name: "Zoom out" }).click();
  await attendreCarte(page);
  await capturer(page, "04-tours-carte-par-note-et-liste");
  await page.getByRole("button", { name: "Photos aériennes" }).click();
  await expect(page.getByRole("button", { name: "Photos aériennes" })).toHaveAttribute("aria-pressed", "true");
  await attendreCarte(page);
  await capturer(page, "04b-tours-fond-photos-aeriennes");
});

test("05 fiche parcelle et détail de la note", async ({ page }) => {
  await scenario(page);
  await page.locator(".ligne").first().click();
  const fiche = page.getByTestId("fiche");
  await expect(fiche.locator(".verdict li")).toHaveCount(3);
  await fiche.locator("summary", { hasText: "Détail de la note" }).click();
  await expect(fiche.locator(".detail-note li").first()).toBeVisible();
  await attendreCarte(page);
  await capturer(page, "05-fiche-verdict-et-detail-note");
  await fiche.locator("summary", { hasText: "Détail de la note" }).click();
  await fiche.locator("summary", { hasText: "Zonage et règlement" }).click();
  await fiche.locator("summary", { hasText: "Ventes DVF" }).click();
  await capturer(page, "06-fiche-zonage-reglement-ventes");
});

test("07 filtre en pastille ouvert", async ({ page }) => {
  await scenario(page);
  await ouvrirPastille(page, "Zonage");
  await capturer(page, "07-filtre-zonage");
});

test("08 poids de la note réglés", async ({ page }) => {
  await scenario(page);
  const d = await ouvrirPastille(page, "Poids");
  const curseur = d.getByLabel("Forme compacte");
  await curseur.focus();
  for (let i = 0; i < 3; i++) await curseur.press("PageUp");
  await expect(curseur).toHaveValue("40");
  await expect(page.getByTestId("version-donnees")).toContainText("poids personnalise-");
  await attendreListe(page);
  await attendreCarte(page);
  await capturer(page, "08-poids-reglage-immediat");
});

test("09 export de la sélection", async ({ page }) => {
  await scenario(page);
  const cases = page.locator(".ligne input[type=checkbox]");
  await cases.nth(0).check();
  await cases.nth(2).check();
  await page.getByRole("button", { name: "Exporter" }).click();
  await expect(page.getByRole("menu")).toBeVisible();
  await capturer(page, "09-export");
});

test("10 aucun résultat", async ({ page }) => {
  await seConnecter(page);
  await attendreListe(page);
  const d = await ouvrirPastille(page, "Surface");
  await d.getByLabel("Minimum (m²)").fill("2000000");
  await d.getByRole("button", { name: "Appliquer" }).click();
  await expect(page.getByRole("heading", { name: "Aucune parcelle ne correspond" })).toBeVisible();
  await attendreCarte(page);
  await capturer(page, "10-aucun-resultat");
});

test("11 donnée inconnue (commune au RNU, mode exploration)", async ({ page }) => {
  await seConnecter(page);
  await attendreListe(page);
  let d = await ouvrirPastille(page, "Communes");
  await d.getByRole("button", { name: "Effacer" }).click();
  await d.getByLabel("Chercher une commune").fill("37056");
  await d.getByRole("checkbox").first().check();
  await d.getByRole("button", { name: "Appliquer" }).click();
  d = await ouvrirPastille(page, "Zonage");
  await d.getByRole("checkbox", { name: "U", exact: true }).check();
  await d.getByRole("checkbox", { name: "AU", exact: true }).check();
  await d.getByRole("button", { name: "Appliquer" }).click();
  await attendreListe(page);
  await capturer(page, "11-strict-donnee-inconnue-aucun-resultat");
  await page.getByRole("button", { name: "Exploration", exact: true }).click();
  await attendreListe(page);
  await page.locator(".ligne").first().click();
  await expect(page.getByTestId("fiche").locator(".verdict li")).toHaveCount(3);
  await attendreCarte(page);
  await capturer(page, "12-exploration-donnee-inconnue-fiche");
});

test("13 chargement", async ({ page }) => {
  // Réponses de l'API retenues 5 s : la liste et la carte montrent leur état de chargement.
  await page.route("**/api/parcelles/*", async (route) => {
    await new Promise((r) => setTimeout(r, 5000));
    await route.continue().catch(() => undefined);
  });
  await seConnecter(page);
  await expect(page.getByRole("status", { name: "Chargement des parcelles" })).toBeVisible();
  await expect(page.locator(".chargement-carte")).toBeVisible();
  await capturer(page, "13-chargement");
});

test("14 erreur : API injoignable", async ({ page }) => {
  await seConnecter(page);
  await attendreListe(page);
  await page.route("**/api/parcelles/**", (route) => route.abort("connectionrefused"));
  await page.getByRole("button", { name: "Exploration", exact: true }).click();
  await expect(page.locator(".etat-erreur")).toContainText("API injoignable");
  await capturer(page, "14-erreur-api");
});

test("15 couverture des données par commune", async ({ page }) => {
  await seConnecter(page, "/couverture");
  await expect(page.locator(".tableau-couverture tbody tr").first()).toBeVisible();
  await capturer(page, "15-couverture");
  await page.getByRole("button", { name: "Avec INCONNU" }).click();
  await capturer(page, "16-couverture-inconnu");
});
