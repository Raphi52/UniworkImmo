// Gestes communs aux tests : connexion, attente de la carte, filtres du scénario de référence.
import { expect, type Page } from "@playwright/test";
import { crc32, deflateSync } from "node:zlib";
import { lireCompte } from "./compte";

export const TOURS = "37261";

/** Image PNG de 1 × 1 px en niveau de gris `gris` (0-255) : tuile de fond unie servie à la place d'une tuile IGN. */
export function pngUni(gris: number): Buffer {
  const bloc = (type: string, donnees: Buffer) => {
    const corps = Buffer.concat([Buffer.from(type, "ascii"), donnees]);
    const entete = Buffer.alloc(4);
    entete.writeUInt32BE(donnees.length);
    const controle = Buffer.alloc(4);
    controle.writeUInt32BE(crc32(corps));
    return Buffer.concat([entete, corps, controle]);
  };
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(1, 0); // largeur
  ihdr.writeUInt32BE(1, 4); // hauteur
  ihdr[8] = 8; // 8 bits, niveaux de gris (type 0)
  const signature = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
  return Buffer.concat([signature, bloc("IHDR", ihdr), bloc("IDAT", deflateSync(Buffer.from([0, gris]))), bloc("IEND", Buffer.alloc(0))]);
}

export async function seConnecter(page: Page, suite = "/") {
  const { identifiant, mot_de_passe } = lireCompte();
  await page.goto(`/connexion?suite=${encodeURIComponent(suite)}`);
  await page.getByLabel("Identifiant").fill(identifiant);
  await page.getByLabel("Mot de passe").fill(mot_de_passe);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await page.waitForURL((u) => u.pathname === suite);
}

/** Liste chargée (total affiché) pour la requête en cours. */
export async function attendreListe(page: Page) {
  await expect(page.locator("section.panneau-liste")).toHaveAttribute("data-chargement", "non");
  await expect(page.getByTestId("total").locator("strong")).toBeVisible();
}

/** Carte au repos : tuiles chargées, plus de transition, points du résultat reçus. */
export async function attendreCarte(page: Page) {
  await expect(page.locator(".chargement-carte")).toHaveCount(0, { timeout: 60_000 });
  await expect(page.getByTestId("carte")).toHaveAttribute("data-repos", "oui", { timeout: 60_000 });
}

export async function total(page: Page): Promise<number> {
  const t = await page.getByTestId("total").locator("strong").innerText();
  return Number(t.replace(/\D/g, ""));
}

export async function ouvrirPastille(page: Page, libelle: string) {
  await page.getByRole("toolbar", { name: "Filtres" }).getByRole("button", { name: new RegExp(`^${libelle}`) }).click();
  return page.getByRole("dialog", { name: libelle });
}

/** Scénario de référence (dossier, page 3) saisi pastille par pastille, comme le ferait l'utilisateur. */
export async function saisirScenarioReference(page: Page) {
  let d = await ouvrirPastille(page, "Surface");
  await d.getByLabel("Minimum (m²)").fill("500");
  await d.getByLabel("Maximum (m²)").fill("5000");
  await d.getByRole("button", { name: "Appliquer" }).click();

  d = await ouvrirPastille(page, "Zonage");
  await d.getByRole("checkbox", { name: "U", exact: true }).check();
  await d.getByRole("checkbox", { name: "AU", exact: true }).check();
  await d.getByRole("radio", { name: /Couverture minimale/ }).check();
  await d.getByLabel(/Part minimale/).fill("100");
  await d.getByRole("button", { name: "Appliquer" }).click();

  d = await ouvrirPastille(page, "Bâti");
  await d.getByRole("radio", { name: "Sans bâtiment identifié" }).check();
  await page.keyboard.press("Escape");

  d = await ouvrirPastille(page, "Risques");
  await d.getByRole("radio", { name: "Hors zone inondable identifiée" }).check();
  await d.getByRole("button", { name: "Appliquer" }).click();
}

/** Corps de recherche du scénario de référence, pour comparer l'écran à la réponse de l'API. */
export const CORPS_REFERENCE = {
  communes: [TOURS],
  surface: { min_m2: 500, max_m2: 5000 },
  zonage: { familles: ["U", "AU"], sous_zones: [], mode: "couverture", couverture_min_pct: 100 },
  bati: "sans",
  contraintes: [{ type: "zone_risque", categorie: "inondation", niveaux: null, presence: "exclure", seuil: "recouvrement" }],
  mode: "strict",
};
