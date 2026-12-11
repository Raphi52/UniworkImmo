// Lot 5, sur téléphone (390 × 844, tactile) : toute l'interface utilisable, vue « autour de moi » par la position
// du navigateur ou par une adresse (API Adresse). Captures réelles dans docs\captures\ (23 à 29).
import { expect, test, type Page } from "@playwright/test";
import { attendreCarte, attendreListe, ouvrirPastille, saisirScenarioReference, seConnecter, total } from "./aide";
import { capturer, dansLaFenetre, nettoyerCompte, poserSuivi, sansDebordement } from "./quotidien-aide";

const AR703 = "37261000AR0703";

async function position(page: Page, id: string): Promise<{ longitude: number; latitude: number }> {
  const r = await page.request.post("/api/parcelles/search", { data: { references: [id] } });
  const l = (await r.json()).resultats[0];
  return { longitude: l.lon, latitude: l.lat };
}

test("390 px : connexion, filtres, liste, carte et fiche avec suivi, sans débordement", async ({ page }) => {
  await page.goto("/connexion");
  await sansDebordement(page);
  await seConnecter(page);
  await nettoyerCompte(page);
  await page.reload(); // la carte relit le suivi du compte remis à zéro
  await attendreListe(page);
  await sansDebordement(page);

  // Filtres : une pastille s'ouvre dans l'écran.
  let d = await ouvrirPastille(page, "Surface");
  await dansLaFenetre(page, d);
  await page.keyboard.press("Escape");
  await saisirScenarioReference(page);
  await attendreListe(page);
  await sansDebordement(page);
  expect(await total(page)).toBeGreaterThan(0);
  d = await ouvrirPastille(page, "Poids");
  await dansLaFenetre(page, d);
  await page.keyboard.press("Escape");
  await capturer(page, "23-mobile-liste");

  // Carte : la bascule montre la carte (même résultat coloré par note).
  await page.getByRole("group", { name: "Affichage" }).getByRole("button", { name: "Carte" }).click();
  await expect(page.getByTestId("carte")).toBeVisible();
  await attendreCarte(page);
  await sansDebordement(page);
  await capturer(page, "24-mobile-carte");

  // Fiche plein écran depuis la liste ; suivi posé du pouce.
  await page.getByRole("group", { name: "Affichage" }).getByRole("button", { name: /^Liste/ }).click();
  await page.locator(".ligne").first().tap();
  const fiche = page.getByTestId("fiche");
  await expect(fiche.locator(".verdict li")).toHaveCount(3);
  const boite = (await fiche.boundingBox())!;
  expect(boite.x).toBe(0);
  expect(boite.width).toBe(390); // plein écran
  await fiche.getByTestId("bloc-suivi").getByRole("button", { name: "À voir" }).tap();
  await expect(fiche.getByTestId("bloc-suivi").getByRole("status")).toContainText("Enregistré le");
  await expect(fiche.getByRole("link", { name: "PDF" })).toBeVisible();
  await capturer(page, "25-mobile-fiche-suivi");
  await fiche.getByRole("button", { name: "Fermer la fiche" }).tap();
  await expect(page.locator(".ligne").first().locator(".suivi-ligne")).toContainText("À voir");

  // Couverture : la page tient dans l'écran, le tableau défile dans son cadre.
  await page.goto("/couverture");
  await expect(page.locator(".tableau-couverture tbody tr").first()).toBeVisible();
  await sansDebordement(page);
});

test("autour de moi (390 px) : position du navigateur, parcelles triées par distance puis note, fiche", async ({ page, context }) => {
  await seConnecter(page, "/autour");
  await nettoyerCompte(page);
  const ici = await position(page, AR703);
  await context.grantPermissions(["geolocation"]);
  await context.setGeolocation({ ...ici, accuracy: 12 });
  await poserSuivi(page, AR703, "visitee", "Visitée : terrain en friche, accès par le chemin à l’est");
  await page.reload();

  await expect(page.getByRole("heading", { name: "Où êtes-vous ?" })).toBeVisible();
  await sansDebordement(page);
  await page.getByRole("button", { name: "Utiliser ma position" }).tap();
  await expect(page.getByTestId("origine")).toContainText("Votre position (précision 12 m)");
  await expect(page.locator(".autour-liste")).toHaveAttribute("data-chargement", "non");
  const lignes = page.locator(".ligne-proche");
  await expect(lignes.first()).toBeVisible();

  // Même ordre que l'API : distance au bord croissante, puis note décroissante.
  const api = await (
    await page.request.post("/api/parcelles/proches", { data: { lon: ici.longitude, lat: ici.latitude, rayon_m: 500, limite: 50, filtres: { communes: [], contraintes: [], mode: "strict", suivi: ["a_voir", "visitee", "aucun"] } } })
  ).json();
  const ids = await lignes.evaluateAll((ls) => ls.map((l) => l.getAttribute("data-id")));
  expect(ids).toEqual(api.resultats.map((r: { id: string }) => r.id));
  expect(ids[0]).toBe(AR703); // le téléphone est dans la parcelle
  await expect(lignes.first()).toContainText("vous y êtes");
  await expect(lignes.first().locator(".suivi-ligne")).toContainText("Visitée");
  const cles = api.resultats.map((r: { distance_m: number; note: number }) => [r.distance_m, -r.note]);
  expect(cles).toEqual([...cles].sort((a: number[], b: number[]) => a[0] - b[0] || a[1] - b[1]));
  await expect(page.locator(".autour-carte .carte")).toBeVisible();
  await attendreCarte(page);
  // Carte centrée sur la position, au zoom des contours de parcelles.
  expect(Number(await page.getByTestId("carte").getAttribute("data-zoom"))).toBeGreaterThanOrEqual(16);
  await sansDebordement(page);
  await capturer(page, "26-mobile-autour-de-moi");

  // Fiche adaptée au téléphone : plein écran, distance, suivi et PDF à portée de pouce.
  await lignes.nth(1).tap();
  const fiche = page.getByTestId("fiche");
  await sansDebordement(page);
  await expect(fiche.locator(".fiche-distance")).toContainText(/de votre position|Vous êtes sur la parcelle/);
  await expect(fiche.locator(".verdict li")).toHaveCount(3);
  expect((await fiche.boundingBox())!.width).toBe(390);
  await fiche.getByTestId("bloc-suivi").getByRole("button", { name: "Écartée" }).tap();
  await expect(fiche.getByTestId("bloc-suivi").getByRole("status")).toContainText("Enregistré le");
  await capturer(page, "27-mobile-autour-fiche");
  await fiche.getByRole("button", { name: "Fermer la fiche" }).tap();
  // « Masquer les écartées » (coché par défaut) : la parcelle écartée sort de la liste au prochain calcul.
  await page.getByLabel("Rayon").selectOption("250");
  await expect(page.locator(".autour-liste")).toHaveAttribute("data-chargement", "non");
  await expect(page.locator(`.ligne-proche[data-id="${ids[1]}"]`)).toHaveCount(0);
});

test("autour de moi (390 px) : sans position, repli sur une adresse (API Adresse, sans clé)", async ({ page, context }) => {
  await context.clearPermissions(); // position refusée
  await seConnecter(page, "/autour");
  await page.getByRole("button", { name: "Utiliser ma position" }).tap();
  await expect(page.locator("p.avertissement[role=status]")).toContainText("saisissez une adresse");
  await page.getByLabel("Adresse").fill("8 rue Nationale Tours");
  const suggestion = page.getByRole("listbox", { name: "Adresses proposées" }).getByRole("option", { name: /8 Rue Nationale 37000 Tours/ });
  await expect(suggestion).toBeVisible({ timeout: 15_000 });
  await capturer(page, "28-mobile-autour-adresse-suggestions");
  await suggestion.tap();
  await expect(page.getByTestId("origine")).toContainText("8 Rue Nationale 37000 Tours");
  await expect(page.locator("p.avertissement[role=status]")).toHaveCount(0); // l'adresse remplace la position refusée
  await expect(page.locator(".autour-liste")).toHaveAttribute("data-chargement", "non");
  await expect(page.locator(".ligne-proche").first()).toBeVisible();
  const distances = await page.locator(".ligne-proche").evaluateAll((ls) => ls.map((l) => Number(l.getAttribute("data-distance"))));
  expect(distances).toEqual([...distances].sort((a, b) => a - b));
  if (distances[0] === 0) await expect(page.locator(".ligne-proche").first()).toContainText("à l’adresse"); // pas « vous y êtes »
  await attendreCarte(page);
  await sansDebordement(page);
  await capturer(page, "29-mobile-autour-adresse");
});
