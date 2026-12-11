// Lot 8 : lisibilité. Échelle de couleur relative au résultat (tuiles, points, légende, pastilles, PDF), nombres à la
// française, libellé long des zones, date des sources sur la couverture, une seule redirection vers la connexion.
// Captures réelles dans docs\captures\lot8\ (« apres-… » ; les « avant-… » ont été prises par ce même fichier sur le
// commit af5f3bb, avant le lot). Lancer : npx playwright test --project=lot8
import { chromium, expect, test, type Page } from "@playwright/test";
import { mkdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { CORPS_REFERENCE, attendreCarte, attendreListe, saisirScenarioReference, seConnecter } from "./aide";
import { RACINE } from "./compte";
import { nettoyerCompte } from "./quotidien-aide";

const DOSSIER = path.join(RACINE, "docs", "captures", "lot8");
const AR703 = "37261000AR0703";
mkdirSync(DOSSIER, { recursive: true });
const capturer = (page: Page, nom: string) => page.screenshot({ path: path.join(DOSSIER, `apres-${nom}.png`) });
const fr1 = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 });

async function scenario(page: Page) {
  await seConnecter(page);
  await nettoyerCompte(page);
  await page.reload(); // la carte relit le suivi du compte remis à zéro
  await attendreListe(page);
  await saisirScenarioReference(page);
  await attendreListe(page);
  await attendreCarte(page);
}

/** Classes affichées par la légende : bornes (texte), effectif et couleur, de la plus haute à la plus basse. */
async function classes(page: Page) {
  return page.locator(".legende .classe-note").evaluateAll((lis) =>
    lis.map((li) => ({
      bornes: li.querySelector(".bornes")!.textContent!,
      effectif: Number(li.querySelector(".effectif")?.textContent?.replace(/\D/g, "") ?? NaN),
      couleur: getComputedStyle(li.querySelector(".carre")!).backgroundColor,
    })),
  );
}

test("scénario de Tours : échelle relative au résultat, zoom 12 et zoom des contours, fiche AR 703, fiche PDF", async ({ page }) => {
  await scenario(page);
  // Notes du résultat resserrées (436 parcelles, de 75,8 à 100 le 11/12/2026) : l'échelle relative est choisie d'office.
  const api = await (await page.request.post("/api/parcelles/points", { data: CORPS_REFERENCE })).json();
  const notes: number[] = api.points.map((p: [string, number]) => p[1]);
  const legende = page.locator(".legende");
  await expect(page.locator(".legende")).toHaveAttribute("data-echelle", "relative");
  await expect(page.getByRole("button", { name: "relative au résultat" })).toHaveAttribute("aria-pressed", "true");
  const relatives = await classes(page);
  expect(relatives.length).toBeGreaterThanOrEqual(4);
  expect(new Set(relatives.map((c) => c.couleur)).size).toBe(relatives.length);
  // Bornes réelles : chaque borne est une note du résultat ; la plus haute et la plus basse y sont ; effectifs complets.
  const presentes = new Set(notes.map((n) => fr1.format(n)));
  for (const c of relatives) for (const b of c.bornes.split(" – ")) expect(presentes, `borne ${b}`).toContain(b);
  expect(relatives[0].bornes.endsWith(fr1.format(Math.max(...notes)))).toBe(true);
  expect(relatives.at(-1)!.bornes.startsWith(fr1.format(Math.min(...notes)))).toBe(true);
  expect(relatives.reduce((s, c) => s + c.effectif, 0)).toBe(notes.length);
  // La pastille de la liste prend la couleur de la classe de la carte.
  const premiere = page.locator(".ligne").first();
  await expect(premiere).toHaveAttribute("data-id", AR703);
  await expect(premiere.locator(".badge-note")).toHaveCSS("background-color", relatives[0].couleur);
  await capturer(page, "01-tours-zoom12");

  // Bascule absolue (0-100) : cinq classes fixes, tout le résultat dans 80 – 100 ; puis retour à la relative.
  await legende.getByRole("button", { name: "absolue (0-100)" }).click();
  await expect(page.locator(".legende")).toHaveAttribute("data-echelle", "absolue");
  const absolues = await classes(page);
  expect(absolues.map((c) => c.bornes)).toEqual(["80 – 100", "60 – 80", "40 – 60", "20 – 40", "0 – 20"]);
  expect(absolues[0].effectif).toBe(notes.filter((n) => n >= 80).length);
  await attendreCarte(page);
  await capturer(page, "01b-tours-zoom12-echelle-absolue");
  await legende.getByRole("button", { name: "relative au résultat" }).click();
  await expect(page.locator(".legende")).toHaveAttribute("data-echelle", "relative");

  // Libellé long de la zone en infobulle au survol du code dans la liste.
  const code = premiere.locator(".code-zone").first();
  await expect(code).toContainText("UP");
  await code.hover();
  await expect(code.locator(".libelle-zone")).toBeVisible();
  await expect(code.locator(".libelle-zone")).toContainText("Zone d'intérêt paysagers des coteaux de la Loire et du Cher");
  await capturer(page, "05-liste-infobulle-zone");

  await premiere.click();
  const fiche = page.getByTestId("fiche");
  await expect(fiche.locator(".verdict li")).toHaveCount(3);
  await page.getByRole("button", { name: "Fermer la fiche" }).click();
  await page.getByRole("button", { name: "Zoom out" }).click();
  await attendreCarte(page);
  await capturer(page, "02-tours-zoom15");

  await premiere.click();
  await expect(fiche.locator(".verdict")).toContainText("UP « Zone d'intérêt paysagers des coteaux de la Loire et du Cher » 100 %");
  await attendreCarte(page);
  await capturer(page, "03a-fiche-AR703-verdict");
  await fiche.locator("summary", { hasText: "Détail de la note" }).click();
  const detail = fiche.locator(".detail-note");
  await expect(detail).toContainText("(100 % de la parcelle)");
  await expect(detail).toContainText("UP (U) 100 %");
  await expect(detail).not.toContainText(/\d\.\d/);
  await attendreCarte(page);
  await capturer(page, "03-fiche-AR703-detail-note");
  await fiche.locator("summary", { hasText: "Détail de la note" }).click();
  await fiche.locator("summary", { hasText: "Zonage et règlement" }).click();
  await expect(fiche.locator(".tableau")).toContainText("Zone d'intérêt paysagers des coteaux de la Loire et du Cher");
  await capturer(page, "04-fiche-AR703-zonage");

  // Fiche PDF : même échelle que la carte (paramètre echelle), parcelle dans la couleur de sa classe.
  const lien = fiche.getByRole("link", { name: "PDF" });
  expect(new URL((await lien.getAttribute("href"))!, "http://x").searchParams.get("echelle")).toMatch(/^[\d.]+-[\d.]+(;[\d.]+-[\d.]+){3,4}$/);
  const [telechargement] = await Promise.all([page.waitForEvent("download"), lien.click()]);
  const fichier = path.join(DOSSIER, `apres-07-fiche-${AR703}.pdf`);
  await telechargement.saveAs(fichier);
  expect(readFileSync(fichier).subarray(0, 5).toString()).toBe("%PDF-");
  // Visionneuse PDF de Chromium (la version complète : la version « shell » des tests n'en a pas).
  const navigateur = await chromium.launch({ channel: "chromium" });
  try {
    const p = await navigateur.newPage({ viewport: { width: 1600, height: 960 } });
    await p.goto(pathToFileURL(fichier).href);
    await p.waitForTimeout(4_000); // rendu des pages par la visionneuse (aucun signal à attendre de l'extérieur)
    await p.screenshot({ path: path.join(DOSSIER, "apres-07-fiche-pdf.png") });
  } finally {
    await navigateur.close();
  }
});

test("sans session : deux 401 simultanés, une seule redirection vers la connexion", async ({ page }) => {
  const navigations: string[] = [];
  page.on("request", (r) => {
    if (r.isNavigationRequest() && new URL(r.url()).pathname === "/connexion") navigations.push(r.url());
  });
  const refus: string[] = [];
  page.on("response", (r) => {
    if (r.status() === 401) refus.push(new URL(r.url()).pathname);
  });
  await page.goto("/couverture");
  await page.waitForURL(/\/connexion\?suite=%2Fcouverture/);
  await expect(page.getByRole("button", { name: "Se connecter" })).toBeVisible();
  await page.waitForLoadState("networkidle");
  expect(refus.length, `réponses 401 : ${refus.join(", ")}`).toBeGreaterThanOrEqual(2);
  expect(navigations, "navigations vers /connexion").toHaveLength(1);
});

test("couverture : date ou millésime de la source, puis date d'import", async ({ page }) => {
  await seConnecter(page, "/couverture");
  const tours = page.locator('.tableau-couverture tbody tr[data-insee="37261"]');
  await expect(tours).toBeVisible();
  const api = await (await page.request.get("/api/couverture?communes=37261")).json();
  const couche = (nom: string) => api[0].couches.find((c: { couche: string }) => c.couche === nom);
  const jjmmaaaa = (iso: string) => iso.slice(0, 10).split("-").reverse().join("/");
  // Colonnes : commune, critères, puis une par couche (Couverture.tsx, COUCHES) : parcelles 3e, TRI 10e.
  const parcelles = tours.locator("td").nth(2);
  await expect(parcelles.locator(".statut")).toHaveText(jjmmaaaa(couche("parcelle").millesime));
  await expect(parcelles.locator(".date-import")).toHaveText(new Date(couche("parcelle").publie_le).toLocaleDateString("fr-FR"));
  await expect(tours.locator("td").nth(9).locator(".statut")).toHaveText(jjmmaaaa(couche("zone_inondable_tri").millesime));
  // Toutes les colonnes tiennent dans 1600 px, comme avant le lot (pas de défilement horizontal du tableau).
  const cadre = page.locator(".tableau-couverture").locator("..");
  expect(await cadre.evaluate((d) => d.scrollWidth <= d.clientWidth)).toBe(true);
  await capturer(page, "06-couverture");
});

test.describe("téléphone 390 px", () => {
  test.use({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true });

  test("autour de moi : même règle d'échelle que la carte, pastilles comprises", async ({ page, context }) => {
    await seConnecter(page, "/autour");
    await nettoyerCompte(page);
    const r = await page.request.post("/api/parcelles/search", { data: { references: [AR703] } });
    const l = (await r.json()).resultats[0];
    await context.grantPermissions(["geolocation"]);
    await context.setGeolocation({ longitude: l.lon, latitude: l.lat, accuracy: 12 });
    await page.reload();
    await page.getByRole("button", { name: "Utiliser ma position" }).tap();
    await expect(page.locator(".autour-liste")).toHaveAttribute("data-chargement", "non");
    await expect(page.locator(".ligne-proche").first()).toBeVisible();
    await attendreCarte(page);
    // La pastille de la parcelle la plus proche a la couleur de sa classe dans la légende de la carte.
    const cl = await classes(page);
    const note = Number((await page.locator(".ligne-proche .badge-note").first().innerText()).replace(",", "."));
    const sienne = cl.find((c) => {
      const [a, b] = c.bornes.split(" – ").map((x) => Number(x.replace(",", ".")));
      return note >= a && note <= (b ?? a);
    })!;
    await expect(page.locator(".ligne-proche .badge-note").first()).toHaveCSS("background-color", sienne.couleur);
    await capturer(page, "08-mobile-autour");
  });
});
