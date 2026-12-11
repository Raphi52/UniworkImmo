// Lot 5, sur ordinateur (1600 × 960) : suivi par parcelle, recherches enregistrées et badge « nouveau »,
// fiche en PDF. Sur la vraie base locale ; captures réelles dans docs\captures\ (17 à 23).
import { chromium, expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { attendreCarte, attendreListe, ouvrirPastille, saisirScenarioReference, seConnecter, total } from "./aide";
import { DOSSIER_CAPTURES, capturer, nettoyerCompte, poserSuivi } from "./quotidien-aide";

const NOTE_VISITE = "Visitée le 11/12 : terrain en friche derrière les maisons, accès par le chemin à l’est. Propriétaire à identifier en mairie.";

/** La réponse (réussie) de la requête que déclenche un geste : on lit l'API après elle, pas avant. */
function reponse(page: Page, methode: string, chemin: string) {
  return page.waitForResponse((r) => r.request().method() === methode && new URL(r.url()).pathname.startsWith(chemin) && r.ok());
}

async function scenario(page: Page) {
  await seConnecter(page);
  await nettoyerCompte(page);
  await attendreListe(page);
  await saisirScenarioReference(page);
  await attendreListe(page);
  await attendreCarte(page);
}

test("suivi : statut et note libre dans la fiche, la liste et sur la carte, filtre par statut", async ({ page }) => {
  await scenario(page);
  const premiere = page.locator(".ligne").first();
  const id = (await premiere.getAttribute("data-id"))!;
  await premiere.click();
  const fiche = page.getByTestId("fiche");
  const bloc = fiche.getByTestId("bloc-suivi");
  await expect(bloc).toContainText("parcelle non suivie");

  // Statut posé d'un clic (enregistré aussitôt), puis note libre.
  await bloc.getByRole("button", { name: "Visitée" }).click();
  await expect(bloc.getByRole("button", { name: "Visitée" })).toHaveAttribute("aria-pressed", "true");
  await expect(bloc.getByRole("status")).toContainText("Enregistré le");
  await bloc.getByLabel("Note libre (visible de vous seul)").fill(NOTE_VISITE);
  await Promise.all([reponse(page, "PUT", "/api/suivi/"), bloc.getByRole("button", { name: "Enregistrer la note" }).click()]);
  await expect(bloc.getByRole("button", { name: "Enregistrer la note" })).toBeDisabled();
  const api = await (await page.request.get(`/api/parcelles/${id}`)).json();
  expect(api.suivi.statut).toBe("visitee");
  expect(api.suivi.note_libre).toBe(NOTE_VISITE);

  // Liste : la ligne porte le statut et le début de la note.
  await expect(premiere.locator(".suivi-ligne")).toContainText("Visitée");
  await expect(premiere.locator(".suivi-ligne")).toContainText("terrain en friche");

  // Deux autres parcelles du résultat : une à voir, une écartée (signes différents sur la carte).
  const ids = await page.locator(".ligne").evaluateAll((ls) => ls.map((l) => l.getAttribute("data-id")!));
  await poserSuivi(page, ids[1], "a_voir", "Voir l'accès depuis la rue");
  await poserSuivi(page, ids[2], "ecartee", "Trop enclavée");

  // Carte : la légende liste les statuts suivis ; la parcelle visitée porte son signe (couche « suivis »).
  await page.reload();
  await attendreListe(page);
  await saisirScenarioReference(page);
  await attendreListe(page);
  await page.locator(`.ligne[data-id="${id}"]`).click();
  await attendreCarte(page);
  const legende = page.locator(".legende-suivi");
  await expect(legende).toContainText("À voir");
  await expect(legende).toContainText("Visitée");
  await expect(legende).toContainText("Écartée");
  await expect(page.getByTestId("fiche").getByTestId("bloc-suivi").getByRole("button", { name: "Visitée" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("fiche").getByLabel("Note libre (visible de vous seul)")).toHaveValue(NOTE_VISITE);
  await capturer(page, "17-suivi-parcelle-visitee-fiche-liste-carte");

  // Filtre par statut : seulement les visitées (liste, total, carte).
  const d = await ouvrirPastille(page, "Suivi");
  await d.getByRole("checkbox", { name: "Visitée" }).check();
  await d.getByRole("button", { name: "Appliquer" }).click();
  await attendreListe(page);
  expect(await total(page)).toBe(1);
  await expect(page.locator(".ligne")).toHaveCount(1);
  await expect(page.locator(".ligne").first()).toHaveAttribute("data-id", id);
  await expect(page.getByRole("toolbar", { name: "Filtres" }).getByRole("button", { name: /^Suivi/ })).toContainText("visitée");
  await expect(legende).toContainText("Visitée");
  await expect(legende).not.toContainText("Écartée");
  await attendreCarte(page);
  await capturer(page, "18-filtre-suivi-visitees");
});

test("recherches enregistrées : nom, filtres et poids, badge « nouveau depuis ta dernière visite »", async ({ page }) => {
  await scenario(page);
  const totalReference = await total(page);

  // 1. Enregistrer le scénario de référence avec des poids personnalisés.
  const poids = await ouvrirPastille(page, "Poids");
  await poids.locator("#poids-marche").fill("40");
  await page.keyboard.press("Escape");
  await attendreListe(page);
  let menu = page.getByTestId("recherches");
  await menu.click();
  let dialogue = page.getByRole("dialog", { name: "Recherches enregistrées" });
  await expect(dialogue).toContainText("Aucune recherche enregistrée");
  await dialogue.getByLabel("Nom de la recherche").fill("Tours — scénario de référence");
  await Promise.all([reponse(page, "POST", "/api/recherches"), dialogue.getByRole("button", { name: "Enregistrer" }).click()]);
  await expect(dialogue).toHaveCount(0);

  // 2. Une seconde recherche : les parcelles « à voir » du même scénario (vide aujourd'hui).
  const s = await ouvrirPastille(page, "Suivi");
  await s.getByRole("checkbox", { name: "À voir" }).check();
  await s.getByRole("button", { name: "Appliquer" }).click();
  await attendreListe(page);
  expect(await total(page)).toBe(0);
  await menu.click();
  dialogue = page.getByRole("dialog", { name: "Recherches enregistrées" });
  await dialogue.getByLabel("Nom de la recherche").fill("Tours — mes parcelles à voir");
  await Promise.all([reponse(page, "POST", "/api/recherches"), dialogue.getByRole("button", { name: "Enregistrer" }).click()]);

  // Filtres et poids enregistrés tels quels.
  const liste = (await (await page.request.get("/api/recherches")).json()) as { nom: string; filtres: { poids: { marche: number }; suivi: string[] }; total: number; nouveaux: number }[];
  const reference = liste.find((r) => r.nom === "Tours — scénario de référence")!;
  expect(reference.filtres.poids.marche).toBe(40);
  expect(reference.total).toBe(totalReference);
  expect(liste.find((r) => r.nom === "Tours — mes parcelles à voir")!.filtres.suivi).toEqual(["a_voir"]);

  // 3. Depuis la visite, trois parcelles du scénario passent « à voir » : elles apparaissent dans la seconde recherche.
  const ids = (await (await page.request.post("/api/parcelles/search", { data: { ...reference.filtres, taille: 3 } })).json()).resultats.map((r: { id: string }) => r.id);
  for (const id of ids) await poserSuivi(page, id, "a_voir");
  await page.reload();
  await attendreListe(page);
  await attendreCarte(page);
  menu = page.getByTestId("recherches");
  await expect(menu.locator(".badge-nouveaux")).toHaveText("3");
  await menu.click();
  dialogue = page.getByRole("dialog", { name: "Recherches enregistrées" });
  const item = dialogue.locator(".recherche-item", { hasText: "Tours — mes parcelles à voir" });
  await expect(item.locator(".badge-nouveaux")).toHaveText("3 nouvelles");
  await expect(dialogue.locator(".recherche-item", { hasText: "Tours — scénario de référence" }).locator(".badge-nouveaux")).toHaveCount(0);
  await capturer(page, "19-recherches-enregistrees-badge-nouveau");

  // 4. Ouvrir la recherche : filtres rétablis, parcelles nouvelles signalées, compteur remis à zéro.
  await Promise.all([reponse(page, "POST", "/api/recherches/"), item.locator(".recherche-ouvrir").click()]);
  await expect(page.getByTestId("recherche-ouverte")).toContainText("« Tours — mes parcelles à voir » : 3 nouvelles parcelles depuis votre visite du");
  await attendreListe(page);
  expect(await total(page)).toBe(3);
  await expect(page.locator(".ligne .puce-nouveau")).toHaveCount(3);
  await expect(page.getByRole("toolbar", { name: "Filtres" }).getByRole("button", { name: /^Suivi/ })).toContainText("à voir");
  await expect(page.getByRole("toolbar", { name: "Filtres" }).getByRole("button", { name: /^Surface/ })).toContainText("500 – 5 000 m²");
  await expect(menu.locator(".badge-nouveaux")).toHaveCount(0);
  await attendreCarte(page);
  await capturer(page, "20-recherche-ouverte-parcelles-nouvelles");

  // 5. La recherche de référence rouvre aussi ses poids.
  await menu.click();
  await Promise.all([
    reponse(page, "POST", "/api/recherches/"),
    page.getByRole("dialog", { name: "Recherches enregistrées" }).locator(".recherche-item", { hasText: "Tours — scénario de référence" }).locator(".recherche-ouvrir").click(),
  ]);
  await expect(page.getByTestId("recherche-ouverte")).toContainText("« Tours — scénario de référence » : rien de nouveau");
  await attendreListe(page);
  expect(await total(page)).toBe(totalReference);
  await expect(page.getByRole("toolbar", { name: "Filtres" }).getByRole("button", { name: /^Poids/ })).toContainText("personnalisés");
});

test("fiche PDF : téléchargée depuis la fiche, puis ouverte", async ({ page }) => {
  await scenario(page);
  const premiere = page.locator(".ligne").first();
  const id = (await premiere.getAttribute("data-id"))!;
  await premiere.click();
  await poserSuivi(page, id, "visitee", NOTE_VISITE);
  const fiche = page.getByTestId("fiche");
  await expect(fiche.locator(".verdict li")).toHaveCount(3);
  const [telechargement] = await Promise.all([page.waitForEvent("download"), fiche.getByRole("link", { name: "PDF" }).click()]);
  expect(telechargement.suggestedFilename()).toMatch(new RegExp(`^uniwork-fiche-${id}-\\d{8}-\\d{4}\\.pdf$`));
  const fichier = path.join(DOSSIER_CAPTURES, `21-fiche-${id}.pdf`);
  await telechargement.saveAs(fichier);
  const octets = readFileSync(fichier);
  expect(octets.subarray(0, 5).toString()).toBe("%PDF-");
  expect(octets.length).toBeGreaterThan(10_000);

  // Ouvert dans la visionneuse PDF de Chromium (la version complète : la version « shell » des tests n'en a pas).
  const navigateur = await chromium.launch({ channel: "chromium" });
  try {
    const p = await navigateur.newPage({ viewport: { width: 1600, height: 960 } });
    await p.goto(pathToFileURL(fichier).href);
    await p.waitForTimeout(4_000); // rendu des pages par la visionneuse (aucun signal à attendre de l'extérieur)
    await p.screenshot({ path: path.join(DOSSIER_CAPTURES, "22-fiche-pdf-ouverte.png") });
  } finally {
    await navigateur.close();
  }
});
