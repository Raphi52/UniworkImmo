// Parcours métier du dossier (page 2) : connexion → filtres du scénario de référence → carte et liste
// synchronisées → fiche → poids → export. Sur la vraie base locale, comparé aux réponses de l'API.
import { expect, test, type Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { attendreCarte, attendreListe, CORPS_REFERENCE, ouvrirPastille, saisirScenarioReference, seConnecter, total } from "./aide";
import { lireCompte } from "./compte";

async function centreCarte(page: Page): Promise<[number, number]> {
  const brut = await page.getByTestId("carte").getAttribute("data-centre");
  const [lon, lat] = (brut ?? "").split(",").map(Number);
  return [lon, lat];
}

test("sans session, l'interface renvoie vers la connexion ; un mauvais mot de passe est refusé", async ({ page }) => {
  await page.goto("/couverture");
  await page.waitForURL(/\/connexion\?suite=%2Fcouverture/);
  await page.getByLabel("Identifiant").fill(lireCompte().identifiant);
  await page.getByLabel("Mot de passe").fill("pas-le-bon-mot-de-passe");
  await page.getByRole("button", { name: "Se connecter" }).click();
  await expect(page.locator(".erreur-formulaire")).toHaveText("Identifiant ou mot de passe incorrect.");
  // Le bon mot de passe ramène sur la page demandée.
  await page.getByLabel("Mot de passe").fill(lireCompte().mot_de_passe);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await page.waitForURL((u) => u.pathname === "/couverture");
  await expect(page.locator(".tableau-couverture tbody tr").first()).toBeVisible();
});

// Formulaire affiché mais pas (encore) pris en charge par React — scripts bloqués ou lents avant l'hydratation : le
// navigateur l'envoie lui-même. En GET, il mettait le mot de passe dans l'adresse, donc dans l'historique et le journal
// du serveur (constaté le 12/12/2026 sur le serveur de développement ouvert par 127.0.0.1). form.submit() fait cet
// envoi natif sans passer par onSubmit. Mot de passe témoin : le vrai ne doit atterrir dans aucun journal.
test("envoi du formulaire sans React : le mot de passe ne va jamais dans l'adresse", async ({ page }) => {
  const temoin = "temoin-envoi-natif-7Qx";
  const adresses: string[] = [];
  page.on("request", (r) => adresses.push(r.url()));
  await page.goto("/connexion?suite=%2Fcouverture");
  await page.getByLabel("Identifiant").fill(lireCompte().identifiant);
  await page.getByLabel("Mot de passe").fill(temoin);
  const [envoi] = await Promise.all([
    page.waitForRequest((r) => r.isNavigationRequest()),
    page.locator("form.carte-connexion").evaluate((f) => (f as HTMLFormElement).submit()),
  ]);
  expect(envoi.method(), "le formulaire part dans le corps de la requête").toBe("POST");
  await page.waitForLoadState();
  expect(adresses.filter((u) => u.includes(temoin)), "aucune adresse ne porte le mot de passe").toEqual([]);
  expect(page.url()).not.toContain(temoin);
});

test("parcours : scénario de référence, liste ↔ carte, fiche, poids, export", async ({ page }) => {
  // 1. Connexion.
  await seConnecter(page);
  await expect(page.getByTestId("utilisateur")).toContainText(lireCompte().identifiant);
  await attendreListe(page);

  // 2. Filtres du scénario de référence saisis pastille par pastille : même total que l'API.
  await saisirScenarioReference(page);
  await attendreListe(page);
  const api = await page.request.post("/api/parcelles/search", { data: { ...CORPS_REFERENCE, taille: 50 } });
  expect(api.ok()).toBeTruthy();
  const attendu = await api.json();
  expect(attendu.total).toBeGreaterThan(0);
  expect(await total(page)).toBe(attendu.total);
  const ids = await page.locator(".ligne").evaluateAll((ls) => ls.map((l) => l.getAttribute("data-id")));
  expect(ids).toEqual(attendu.resultats.map((r: { id: string }) => r.id)); // même ordre que l'API
  await expect(page.getByRole("toolbar", { name: "Filtres" }).getByRole("button", { name: /^Surface/ })).toContainText("500 – 5 000 m²");
  await attendreCarte(page);

  // 3. Clic dans la liste : la carte se centre sur la parcelle, la ligne est sélectionnée, la fiche s'ouvre.
  const ligne = page.locator(".ligne").nth(4);
  const id = (await ligne.getAttribute("data-id"))!;
  const lon = Number(await ligne.getAttribute("data-lon"));
  const lat = Number(await ligne.getAttribute("data-lat"));
  await ligne.click();
  await expect(ligne).toHaveAttribute("aria-selected", "true");
  await expect.poll(async () => (await page.getByTestId("carte").getAttribute("data-zoom")) ?? "0").not.toBe("0");
  await expect
    .poll(async () => {
      const [x, y] = await centreCarte(page);
      return Math.abs(x - lon) < 2e-4 && Math.abs(y - lat) < 2e-4;
    })
    .toBe(true);
  expect(Number(await page.getByTestId("carte").getAttribute("data-zoom"))).toBeGreaterThanOrEqual(16);

  // 4. Fiche : verdict en trois lignes, détail de la note ligne par ligne avec source et date, comme l'API.
  const fiche = page.getByTestId("fiche");
  await expect(fiche.locator(".verdict li")).toHaveCount(3);
  await expect(fiche.locator(".verdict")).toContainText("Intérêt");
  await expect(fiche.locator(".verdict")).toContainText("À vérifier");
  await fiche.locator("summary", { hasText: "Détail de la note" }).click();
  const detail = await (await page.request.get(`/api/parcelles/${id}`)).json();
  await expect(fiche.locator(".detail-note > ul > li")).toHaveCount(detail.note.detail.length);
  await expect(fiche.locator(".detail-note .src").first()).toContainText("Source :");
  await expect(fiche.locator(".detail-note .somme")).toContainText(detail.note.valeur.toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 }));

  // 5. Clic sur la carte : la liste revient à la page de la parcelle et la sélectionne.
  await page.getByRole("button", { name: "Suivante ›" }).click();
  await expect(page.locator(".pagination")).toContainText("51–100");
  await attendreCarte(page);
  const carte = page.getByTestId("carte");
  const boite = (await carte.boundingBox())!;
  // La carte est centrée sur la parcelle dans la partie que la barre, la liste et la fiche flottantes laissent libre
  // (--carte-haut, --carte-gauche, --carte-droite de globals.css) : clic au centre de cette partie.
  const [haut, gauche, droite] = await carte.evaluate((el) =>
    ["--carte-haut", "--carte-gauche", "--carte-droite"].map((v) => Number.parseFloat(getComputedStyle(el).getPropertyValue(v)) || 0),
  );
  await page.mouse.click(boite.x + gauche + (boite.width - gauche - droite) / 2, boite.y + haut + (boite.height - haut) / 2);
  await expect(page.locator(".pagination")).toContainText("1–50");
  await expect(page.locator(`.ligne[data-id="${id}"]`)).toHaveAttribute("aria-selected", "true");

  // 6. Poids : effet immédiat sur l'ordre et les notes ; la fiche suit les poids actifs.
  const d = await ouvrirPastille(page, "Poids");
  const curseur = d.getByLabel("Forme compacte");
  await curseur.focus();
  await curseur.press("End"); // forme = 100, les quatre autres à 0
  await expect(d.locator("output").first()).toHaveText("0");
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("version-donnees")).toContainText("poids personnalise-");
  await attendreListe(page);
  const poids = { surface_utile: 0, absence_bati: 0, risques: 0, forme: 100, marche: 0, penalite_inconnu: 8 };
  const pondere = await (await page.request.post("/api/parcelles/search", { data: { ...CORPS_REFERENCE, poids, taille: 50 } })).json();
  const idsPonderes = await page.locator(".ligne").evaluateAll((ls) => ls.map((l) => l.getAttribute("data-id")));
  expect(idsPonderes).toEqual(pondere.resultats.map((r: { id: string }) => r.id));
  expect(idsPonderes).not.toEqual(ids);
  const premiere = page.locator(".ligne").first();
  await premiere.click();
  const notePremiere = (await premiere.locator(".note-ligne").innerText()).trim();
  await expect(fiche.locator(".note-fiche .badge-note")).toHaveText(notePremiere);
  await expect(fiche).toContainText("personnalise-");

  // 7. Export CSV de tout le résultat : même nombre de lignes que la recherche ; XLSX de la sélection.
  await page.getByRole("button", { name: "Fermer la fiche" }).click();
  await page.getByRole("button", { name: "Exporter" }).click();
  const [csv] = await Promise.all([page.waitForEvent("download"), page.getByRole("menuitem", { name: /CSV/ }).first().click()]);
  expect(csv.suggestedFilename()).toMatch(/^uniwork-parcelles-.*\.csv$/);
  const contenu = readFileSync((await csv.path())!, "utf8").replace(/^﻿/, "");
  const lignesCsv = contenu.trim().split(/\r?\n/);
  expect(lignesCsv[0]).toContain("id");
  expect(lignesCsv.length - 1).toBe(attendu.total);
  expect(lignesCsv[1].startsWith(pondere.resultats[0].id)).toBeTruthy(); // ordre des poids actifs
  await expect(page.getByRole("status").filter({ hasText: "exportée" })).toContainText("lignes exportées (CSV)");

  const cases = page.locator(".ligne input[type=checkbox]");
  await cases.nth(0).check();
  await cases.nth(1).check();
  await page.getByRole("button", { name: "Exporter" }).click();
  const [xlsx] = await Promise.all([page.waitForEvent("download"), page.getByRole("menuitem", { name: /Excel/ }).nth(1).click()]);
  expect(xlsx.suggestedFilename()).toMatch(/\.xlsx$/);
  expect(readFileSync((await xlsx.path())!).subarray(0, 2).toString()).toBe("PK"); // classeur OOXML (zip)
  await expect(page.getByRole("status").filter({ hasText: "exportée" })).toContainText("2 lignes exportées (XLSX)");
});

test("aucun résultat et donnée inconnue sont affichés comme tels", async ({ page }) => {
  await seConnecter(page);
  await attendreListe(page);
  const d = await ouvrirPastille(page, "Surface");
  await d.getByLabel("Minimum (m²)").fill("2000000");
  await d.getByRole("button", { name: "Appliquer" }).click();
  await expect(page.getByRole("heading", { name: "Aucune parcelle ne correspond" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Exporter" })).toBeDisabled();
  await page.getByRole("button", { name: "Effacer les filtres" }).first().click();
  await attendreListe(page);
  expect(await total(page)).toBeGreaterThan(0);

  // Commune au RNU (zonage INCONNU, lot 4) : le mode strict l'écarte en le disant, l'exploration la garde, signalée.
  let p = await ouvrirPastille(page, "Communes");
  await p.getByRole("button", { name: "Effacer" }).click();
  await p.getByLabel("Chercher une commune").fill("37056");
  await p.getByRole("checkbox").first().check();
  await p.getByRole("button", { name: "Appliquer" }).click();
  p = await ouvrirPastille(page, "Zonage");
  await p.getByRole("checkbox", { name: "U", exact: true }).check();
  await p.getByRole("button", { name: "Appliquer" }).click();
  await attendreListe(page);
  expect(await total(page)).toBe(0);
  await expect(page.locator(".etat")).toContainText("INCONNUES");
  await page.getByRole("button", { name: "Passer en exploration" }).click();
  await attendreListe(page);
  expect(await total(page)).toBeGreaterThan(0);
  await expect(page.locator(".ligne").first().locator(".inconnu")).toContainText("zonage INCONNU");
  await expect(page.locator(".avertissement").first()).toContainText("INCONNUES");
});

// Lot 9 : avec la pastille « Poids personnalisés », « Effacer » était rogné en « Ef » au bout de la bande des
// pastilles, qui défile (captures 08 et 20). Boîte mesurée SANS faire défiler la bande : un clic de Playwright
// la ferait défiler jusqu'au bouton et passerait même quand l'utilisateur ne le voit pas.
for (const largeur of [1440, 1600]) {
  test(`« Effacer » reste entier et cliquable avec des poids personnalisés, à ${largeur} px`, async ({ page }) => {
    await page.setViewportSize({ width: largeur, height: 960 });
    await seConnecter(page);
    await attendreListe(page);
    await saisirScenarioReference(page);
    await attendreListe(page);
    const d = await ouvrirPastille(page, "Poids");
    const curseur = d.getByLabel("Forme compacte");
    await curseur.focus();
    for (let i = 0; i < 3; i++) await curseur.press("PageUp");
    await expect(page.getByTestId("version-donnees")).toContainText("poids personnalise-");
    await page.keyboard.press("Escape");
    await expect(d).toHaveCount(0);

    const bande = page.getByRole("toolbar", { name: "Filtres" });
    await expect(bande.getByRole("button", { name: /^Poids/ })).toContainText("personnalisés");
    const effacer = bande.getByRole("button", { name: "Effacer", exact: true });
    await expect(effacer).toHaveText("Effacer");
    const b = (await effacer.boundingBox())!;
    const v = (await bande.boundingBox())!;
    expect(b.x, "bord gauche dans la bande visible").toBeGreaterThanOrEqual(v.x);
    expect(b.x + b.width, "bord droit dans la bande visible").toBeLessThanOrEqual(v.x + v.width + 0.5);
    expect(b.x + b.width, "bord droit dans la fenêtre").toBeLessThanOrEqual(largeur);
    expect(await effacer.evaluate((e) => e.scrollWidth <= e.clientWidth), "texte non rogné").toBe(true);
    const touche = await effacer.evaluate((e) => {
      const r = e.getBoundingClientRect();
      return [r.left + 2, r.left + r.width / 2, r.right - 2].every((x) => e.contains(document.elementFromPoint(x, r.top + r.height / 2)));
    });
    expect(touche, "le bouton est sous le pointeur sur toute sa largeur").toBe(true);

    await effacer.click();
    await expect(bande.getByRole("button", { name: "Scénario de référence" })).toBeVisible();
  });
}
