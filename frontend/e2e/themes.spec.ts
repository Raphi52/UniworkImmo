// Thèmes de couleur (menu du compte) : Blanc par défaut, Noir, Bleu, Vert, Violet. Chaque choix change tout de suite
// les fonds et l'accent de l'écran Atlas, reste coché dans le menu et survit au rechargement de la page. Captures dans
// le dossier du test (test-results) : l'écran par thème, le menu ouvert, puis en Noir la fiche, une fenêtre de filtre,
// la couverture et la connexion. Lancer : npx playwright test --project=themes
import { expect, test, type Page } from "@playwright/test";
import { attendreCarte, attendreListe, ouvrirPastille, pngUni, seConnecter } from "./aide";

/** Couleurs attendues (globals.css) : surface des panneaux et accent du bouton enfoncé, en rgb() calculé. */
const THEMES = [
  { id: "blanc", libelle: "Blanc", surface: "rgb(255, 255, 255)", accent: "rgb(27, 27, 25)" },
  { id: "noir", libelle: "Noir", surface: "rgb(25, 25, 27)", accent: "rgb(237, 237, 234)" },
  { id: "bleu", libelle: "Bleu", surface: "rgb(246, 249, 255)", accent: "rgb(29, 78, 216)" },
  { id: "vert", libelle: "Vert", surface: "rgb(245, 251, 247)", accent: "rgb(21, 128, 61)" },
  { id: "violet", libelle: "Violet", surface: "rgb(249, 247, 255)", accent: "rgb(109, 40, 217)" },
] as const;
const NOIR = THEMES[1];

const fond = (page: Page, selecteur: string) => page.locator(selecteur).first().evaluate((el) => getComputedStyle(el).backgroundColor);
const couleur = (page: Page, selecteur: string) => page.locator(selecteur).first().evaluate((el) => getComputedStyle(el).color);

/**
 * Vrai fond IGN sur les captures, mais une tuile restée sans réponse 8 s (constaté ici le 12/12/2026, comme dans
 * survol.spec.ts) est servie en gris uni : abandonnée, elle laissait la carte à jamais hors du repos (MapLibre ne
 * redessine pas après une tuile en erreur, l'événement « idle » ne vient plus).
 */
async function fondIgnBorne(page: Page) {
  await page.route(/data\.geopf\.fr\/wmts/, async (route) => {
    try {
      await route.fulfill({ response: await route.fetch({ timeout: 8_000 }) });
    } catch {
      await route.fulfill({ status: 200, contentType: "image/png", body: pngUni(0xe8) });
    }
  });
}

async function ouvrirMenuCompte(page: Page) {
  await page.getByTestId("utilisateur").click();
  return page.getByRole("dialog", { name: "Compte" });
}

/** Souris sur le pied de la liste : aucune ligne ni parcelle survolée sur la capture. */
const souris = (page: Page) => page.mouse.move(200, 925);

test("thèmes : cinq choix dans le menu du compte, appliqués tout de suite et gardés au rechargement", async ({ page }, info) => {
  await fondIgnBorne(page);
  await seConnecter(page);
  await attendreListe(page);
  await attendreCarte(page);

  let menu = await ouvrirMenuCompte(page);
  const choix = menu.getByRole("menuitemradio");
  await expect(choix).toHaveText(THEMES.map((t) => t.libelle));
  await expect(menu.getByRole("menuitemradio", { name: "Blanc" })).toHaveAttribute("aria-checked", "true");

  for (const t of THEMES) {
    await menu.getByRole("menuitemradio", { name: t.libelle }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", t.id);
    // Le menu reste ouvert : seul le thème choisi est coché.
    for (const autre of THEMES) {
      await expect(menu.getByRole("menuitemradio", { name: autre.libelle })).toHaveAttribute("aria-checked", String(autre.id === t.id));
    }
    expect(await fond(page, "section.panneau-liste")).toBe(t.surface);
    expect(await fond(page, '.fonds .segment button[aria-pressed="true"]')).toBe(t.accent);
    if (t.id === "violet") await page.screenshot({ path: info.outputPath("menu-ouvert.png") });
    await page.keyboard.press("Escape");
    await souris(page);
    await page.screenshot({ path: info.outputPath(`theme-${t.id}.png`) });
    menu = await ouvrirMenuCompte(page);
  }
  await page.keyboard.press("Escape");

  // Rechargement : le dernier thème choisi (Violet) est reposé avant l'affichage, et coché dans le menu.
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "violet");
  await attendreListe(page);
  expect(await fond(page, '.fonds .segment button[aria-pressed="true"]')).toBe("rgb(109, 40, 217)");
  menu = await ouvrirMenuCompte(page);
  await expect(menu.getByRole("menuitemradio", { name: "Violet" })).toHaveAttribute("aria-checked", "true");

  // Blanc remet les couleurs d'origine.
  await menu.getByRole("menuitemradio", { name: "Blanc" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "blanc");
  expect(await fond(page, "section.panneau-liste")).toBe("rgb(255, 255, 255)");
});

test("thème Noir : fiche, fenêtre de filtre, couverture et connexion sur fond sombre", async ({ page }, info) => {
  await fondIgnBorne(page);
  await seConnecter(page);
  await attendreListe(page);
  const menu = await ouvrirMenuCompte(page);
  await menu.getByRole("menuitemradio", { name: "Noir" }).click();
  await page.keyboard.press("Escape");

  // Fiche de la première parcelle du résultat.
  await page.locator(".ligne").first().click();
  await expect(page.getByTestId("fiche")).toBeVisible();
  await attendreCarte(page);
  expect(await fond(page, '[data-testid="fiche"]')).toBe(NOIR.surface);
  expect(await couleur(page, ".fiche-entete h2")).toBe("rgb(237, 237, 234)");
  await souris(page);
  await page.screenshot({ path: info.outputPath("noir-fiche.png") });

  // Fenêtre d'un filtre ouverte.
  const d = await ouvrirPastille(page, "Surface");
  expect(await fond(page, ".popover")).toBe(NOIR.surface);
  await page.screenshot({ path: info.outputPath("noir-filtre.png") });
  await d.press("Escape");

  // Couverture des sources.
  await page.goto("/couverture");
  await expect(page.locator(".tableau-couverture")).toBeVisible();
  expect(await fond(page, "body")).toBe("rgb(15, 15, 16)");
  await page.screenshot({ path: info.outputPath("noir-couverture.png") });

  // Connexion (hors session) : le thème gardé vaut aussi avant de se connecter.
  await page.context().clearCookies();
  await page.goto("/connexion");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "noir");
  await expect(page.locator(".carte-connexion")).toBeVisible();
  expect(await fond(page, ".carte-connexion")).toBe(NOIR.surface);
  await page.screenshot({ path: info.outputPath("noir-connexion.png") });
});
