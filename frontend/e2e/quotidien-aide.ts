// Gestes communs aux tests du lot 5 (suivi, recherches enregistrées, autour de moi, PDF).
import { expect, type Page } from "@playwright/test";
import path from "node:path";
import { RACINE } from "./compte";

export const DOSSIER_CAPTURES = path.join(RACINE, "docs", "captures");
export const capturer = (page: Page, nom: string) => page.screenshot({ path: path.join(DOSSIER_CAPTURES, `${nom}.png`) });

/** Le compte de test repart sans suivi ni recherche enregistrée : chaque test est rejouable. */
export async function nettoyerCompte(page: Page) {
  const suivis = await page.request.get("/api/suivi");
  expect(suivis.ok()).toBeTruthy();
  for (const s of (await suivis.json()) as { parcelle_id: string }[]) {
    expect((await page.request.delete(`/api/suivi/${s.parcelle_id}`)).status()).toBe(204);
  }
  const recherches = await page.request.get("/api/recherches");
  expect(recherches.ok()).toBeTruthy();
  for (const r of (await recherches.json()) as { id: number }[]) {
    expect((await page.request.delete(`/api/recherches/${r.id}`)).status()).toBe(204);
  }
}

export async function poserSuivi(page: Page, id: string, statut: "a_voir" | "visitee" | "ecartee", note_libre = "") {
  const r = await page.request.put(`/api/suivi/${id}`, { data: { statut, note_libre } });
  expect(r.ok(), await r.text()).toBeTruthy();
}

/**
 * Aucune barre de défilement horizontale : la page tient dans la largeur de l'APPAREIL. En émulation mobile, la
 * fenêtre s'élargit avec un contenu trop large (innerWidth passe de 390 à 404) : on compare donc aux deux.
 */
export async function sansDebordement(page: Page) {
  const appareil = page.viewportSize()!.width;
  const [largeur, fenetre] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  expect(fenetre, `la fenêtre s'est élargie à ${fenetre} px (contenu trop large)`).toBe(appareil);
  expect(largeur, `la page déborde : ${largeur} px pour ${appareil} px`).toBeLessThanOrEqual(appareil);
}

/** Un élément tient entièrement dans la fenêtre (pas coupé à droite ni à gauche). */
export async function dansLaFenetre(page: Page, selecteur: ReturnType<Page["locator"]>) {
  const b = (await selecteur.boundingBox())!;
  const largeur = page.viewportSize()!.width;
  expect(b.x).toBeGreaterThanOrEqual(0);
  expect(b.x + b.width).toBeLessThanOrEqual(largeur + 0.5);
}
