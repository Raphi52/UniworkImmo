// Lot 7, recette finale : captures réelles sur les 54 communes, ordinateur (1600 × 960) puis téléphone (390 × 844),
// dans docs\captures\final\. Chaque capture vérifie d'abord ce qu'elle doit montrer (total, fiche, couverture).
// Lancer : npx playwright test --project=final
import { expect, test, type Page } from "@playwright/test";
import path from "node:path";
import { attendreCarte, attendreListe, ouvrirPastille, saisirScenarioReference, seConnecter, total } from "./aide";
import { RACINE } from "./compte";
import { nettoyerCompte, sansDebordement } from "./quotidien-aide";

const DOSSIER = path.join(RACINE, "docs", "captures", "final");
const capturer = (page: Page, nom: string) => page.screenshot({ path: path.join(DOSSIER, `${nom}.png`) });
const RNU = "37056"; // La Chapelle-aux-Naux : commune au RNU, zonage INCONNU
const SANS_CARTE_RISQUE = "37250"; // Sorigny : ni carte TRI ni PPRI, risque INCONNU

/** Toutes les communes : aucune cochée (« aucune cochée = toutes »), comme le ferait l'utilisateur. */
async function toutesLesCommunes(page: Page) {
  const d = await ouvrirPastille(page, "Communes");
  await d.getByRole("button", { name: "Effacer" }).click();
  await d.getByRole("button", { name: "Appliquer" }).click();
  await attendreListe(page);
}

async function uneCommune(page: Page, insee: string) {
  const d = await ouvrirPastille(page, "Communes");
  await d.getByRole("button", { name: "Effacer" }).click();
  await d.getByLabel("Chercher une commune").fill(insee);
  await d.locator("label.choix", { hasText: insee }).locator("input").check();
  await d.getByRole("button", { name: "Appliquer" }).click();
  await attendreListe(page);
}

/** Total affiché = total de l'API pour les mêmes filtres (54 communes, scénario de référence). */
async function totalApi(page: Page, corps: object): Promise<number> {
  const r = await page.request.post("/api/parcelles/search", { data: { ...corps, taille: 1 } });
  expect(r.ok()).toBeTruthy();
  return (await r.json()).total;
}

const SCENARIO = {
  surface: { min_m2: 500, max_m2: 5000 },
  zonage: { familles: ["U", "AU"], mode: "couverture", couverture_min_pct: 100 },
  bati: "sans",
  contraintes: [{ type: "zone_risque", categorie: "inondation", presence: "exclure" }],
};

test.describe("ordinateur", () => {
  test("54 communes : scénario de référence, carte et liste, fiche de la première parcelle", async ({ page }) => {
    await seConnecter(page);
    await nettoyerCompte(page);
    await attendreListe(page);
    await toutesLesCommunes(page);
    await attendreCarte(page);
    const tout = await total(page);
    expect(tout).toBe(await totalApi(page, {}));
    expect(tout).toBeGreaterThan(300_000); // les 307 530 parcelles des 54 communes
    await capturer(page, "01-54-communes-toutes-parcelles");

    await saisirScenarioReference(page);
    await attendreListe(page);
    await attendreCarte(page);
    expect(await total(page)).toBe(await totalApi(page, SCENARIO));
    await capturer(page, "02-54-communes-scenario-reference");

    await page.locator(".ligne").first().click();
    const fiche = page.getByTestId("fiche");
    await expect(fiche.locator(".verdict li")).toHaveCount(3);
    await fiche.locator("summary", { hasText: "Détail de la note" }).click();
    await expect(fiche.locator(".detail-note li").first()).toBeVisible();
    await attendreCarte(page);
    await capturer(page, "03-54-communes-fiche-premiere-parcelle");
  });

  test("données INCONNUES : commune au RNU et commune sans carte de risque, en mode exploration", async ({ page }) => {
    await seConnecter(page);
    await attendreListe(page);
    // Commune au RNU : zonage U demandé ; en strict, aucune parcelle (zonage INCONNU), en exploration elles reviennent.
    // (Le scénario complet n'y laisse rien : la commune est presque entièrement dans le périmètre du PPRI.)
    await uneCommune(page, RNU);
    const z = await ouvrirPastille(page, "Zonage");
    await z.getByRole("checkbox", { name: "U", exact: true }).check();
    await z.getByRole("button", { name: "Appliquer" }).click();
    await attendreListe(page);
    expect(await total(page)).toBe(0);
    await page.getByRole("button", { name: "Exploration", exact: true }).click();
    await attendreListe(page);
    await expect(page.locator(".ligne").first().locator(".inconnu")).toContainText("zonage INCONNU");
    await page.locator(".ligne").first().click();
    const fiche = page.getByTestId("fiche");
    await expect(fiche.locator(".verdict li")).toHaveCount(3);
    await fiche.locator("summary", { hasText: "Détail de la note" }).click();
    await expect(fiche.locator(".detail-note")).toContainText("INCONNU");
    await attendreCarte(page);
    await capturer(page, "04-rnu-zonage-inconnu-exploration");

    // Commune sans carte TRI ni PPRI : scénario de référence en exploration, risque INCONNU signalé.
    await page.getByRole("button", { name: "Fermer la fiche" }).click();
    await uneCommune(page, SANS_CARTE_RISQUE);
    await saisirScenarioReference(page);
    await attendreListe(page);
    expect(await total(page)).toBeGreaterThan(0);
    await expect(page.locator(".ligne").first().locator(".inconnu")).toContainText("INCONNU");
    // « gardée malgré une donnée INCONNUE : risque inondation » passe sur deux lignes : sa puce grandit au lieu de
    // déborder sur l'étiquette au-dessus (recette du lot 7 : hauteur fixe de 20 px, accents coupés).
    const puce = page.locator(".ligne").first().locator(".puce").first();
    await expect(puce).toContainText("risque inondation");
    expect(await puce.evaluate((e) => e.scrollHeight <= e.clientHeight)).toBe(true);
    await page.locator(".ligne").first().click();
    await fiche.locator("summary", { hasText: "Détail de la note" }).click();
    await expect(fiche.locator(".detail-note")).toContainText("INCONNU");
    await attendreCarte(page);
    await capturer(page, "05-sans-carte-risque-inconnu-exploration");
  });

  test("poids de la note ouverts sur le scénario des 54 communes", async ({ page }) => {
    await seConnecter(page);
    await attendreListe(page);
    await toutesLesCommunes(page);
    await saisirScenarioReference(page);
    await attendreListe(page);
    const d = await ouvrirPastille(page, "Poids");
    await expect(d).toBeVisible();
    await attendreCarte(page);
    await capturer(page, "06-54-communes-poids-ouverts");
  });

  test("couverture des 54 communes", async ({ page }) => {
    await seConnecter(page, "/couverture");
    await expect(page.locator(".tableau-couverture tbody tr")).toHaveCount(54);
    await capturer(page, "07-couverture-54-communes");
    await page.getByRole("button", { name: "Avec INCONNU" }).click();
    await expect(page.locator(".tableau-couverture tbody tr").first()).toBeVisible();
    await capturer(page, "08-couverture-communes-avec-inconnu");
  });
});

test.describe("téléphone", () => {
  test.use({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });

  test("390 px : 54 communes, liste, carte, fiche, couverture", async ({ page }) => {
    await seConnecter(page);
    await nettoyerCompte(page);
    await attendreListe(page);
    await toutesLesCommunes(page);
    await saisirScenarioReference(page);
    await attendreListe(page);
    await sansDebordement(page);
    expect(await total(page)).toBe(await totalApi(page, SCENARIO));
    await capturer(page, "11-mobile-54-communes-liste");

    await page.getByRole("group", { name: "Affichage" }).getByRole("button", { name: "Carte" }).click();
    await expect(page.getByTestId("carte")).toBeVisible();
    await attendreCarte(page);
    await sansDebordement(page);
    await capturer(page, "12-mobile-54-communes-carte");

    await page.getByRole("group", { name: "Affichage" }).getByRole("button", { name: /^Liste/ }).click();
    await page.locator(".ligne").first().tap();
    const fiche = page.getByTestId("fiche");
    await expect(fiche.locator(".verdict li")).toHaveCount(3);
    expect((await fiche.boundingBox())!.width).toBe(390);
    await sansDebordement(page);
    await capturer(page, "13-mobile-fiche");
    await fiche.getByRole("button", { name: "Fermer la fiche" }).tap();

    await page.goto("/couverture");
    await expect(page.locator(".tableau-couverture tbody tr")).toHaveCount(54);
    await sansDebordement(page);
    // En-tête sur deux lignes : la marque reste à gauche et le titre commence sous l'en-tête (recette du lot 7 :
    // la rangée de 52 px faisait déborder la navigation sur le titre, et la marque partait à droite).
    const barre = (await page.locator("header.barre").boundingBox())!;
    const titre = (await page.getByRole("heading", { level: 1 }).boundingBox())!;
    expect(titre.y).toBeGreaterThanOrEqual(barre.y + barre.height);
    expect((await page.locator(".marque").boundingBox())!.x).toBeLessThan(40);
    await capturer(page, "14-mobile-couverture");
  });

  test("390 px : autour de moi hors de Tours (Montlouis-sur-Loire)", async ({ page, context }) => {
    await seConnecter(page, "/autour");
    const r = await page.request.post("/api/parcelles/search", { data: { communes: ["37156"], ...SCENARIO, taille: 1 } });
    const l = (await r.json()).resultats[0];
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation({ longitude: l.lon, latitude: l.lat, accuracy: 15 });
    await page.reload();
    await page.getByRole("button", { name: "Utiliser ma position" }).tap();
    await expect(page.locator(".autour-liste")).toHaveAttribute("data-chargement", "non");
    await expect(page.locator(".ligne-proche").first()).toBeVisible();
    await expect(page.locator(".ligne-proche").first()).toContainText("Montlouis");
    await attendreCarte(page);
    await sansDebordement(page);
    await capturer(page, "15-mobile-autour-de-moi-montlouis");
  });
});
