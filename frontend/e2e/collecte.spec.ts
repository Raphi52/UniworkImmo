// Tableau de bord des usages : un parcours réel dans l'interface laisse en base EXACTEMENT les événements de ses gestes
// volontaires (connexion, recherches validées, fiche ouverte depuis la liste puis depuis la carte, PDF, export), un par
// geste, sans doublon ni contenu ; les appels techniques (recherche de départ, poids déplacés, points, tuiles,
// survol) n'en laissent aucun. Les événements sont relus dans la base de l'API (python de .local\env).
// Lancer sur une base qui porte la migration 0006, avec une API et une interface à part, par exemple :
//   $env:UNIWORK_E2E_API_PORT = "8030"; $env:UNIWORK_E2E_PORT = "3030"; npx playwright test --project=collecte
import { expect, test, type Locator, type Page } from "@playwright/test";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { attendreCarte, attendreListe, ouvrirPastille, pngUni, seConnecter } from "./aide";
import { RACINE, lireCompte } from "./compte";

type Evenement = [type: string, attributs: Record<string, unknown>, action: string];

// Commune du territoire de test (backend/tests/synthetique.py), aux parcelles assez grandes pour être visées d'un clic
// au zoom de départ. UNIWORK_E2E_COMMUNE pour une autre base : pas Tours (37261), dont les parcelles sont trop serrées
// à ce zoom (le clic tombe sur la voisine, constaté le 12/12/2026).
const COMMUNE = process.env.UNIWORK_E2E_COMMUNE ?? "99001";

/** Requête en lecture sur la base de l'API (UNIWORK_DATABASE_URL, ou .env à la racine du dépôt). */
function enBase<T>(demande: { quoi: "heure" } | { quoi: "evenements"; identifiant: string; depuis: string }): T {
  const env = path.join(RACINE, ".local", "env");
  const python = path.join(env, process.platform === "win32" ? "python.exe" : "bin/python");
  const script = [
    "import json, sys",
    "from sqlalchemy import text",
    "from db import creer_moteur",
    "d = json.load(sys.stdin)",
    "with creer_moteur().connect() as c:",
    "    if d['quoi'] == 'heure':",
    "        print(json.dumps(c.execute(text('SELECT clock_timestamp()::text')).scalar_one()))",
    "    else:",
    "        print(json.dumps([[t, a, str(i)] for t, a, i in c.execute(text(",
    "            'SELECT e.type, e.attributs, e.action_id FROM app.usage_event e JOIN app.compte c ON c.id = e.compte_id '",
    "            'WHERE c.identifiant = :i AND e.horodatage >= CAST(:d AS timestamptz) ORDER BY e.horodatage, e.action_id'),",
    "            {'i': d['identifiant'], 'd': d['depuis']})]))",
  ].join("\n");
  const sep = process.platform === "win32" ? ";" : ":";
  const r = spawnSync(python, ["-c", script], {
    cwd: RACINE,
    input: JSON.stringify(demande),
    encoding: "utf8",
    env: {
      ...process.env,
      PYTHONPATH: path.join(RACINE, "backend"),
      PYTHONUTF8: "1",
      PATH: [env, path.join(env, "Library", "bin"), process.env.PATH].join(sep),
    },
  });
  if (r.status !== 0) throw new Error(`lecture de la base impossible (code ${r.status}) : ${r.stderr.trim()}`);
  return JSON.parse(r.stdout) as T;
}

/** Position écran d'un point : le centre de la carte (data-centre) est au milieu de sa partie libre (Web Mercator). */
async function versEcran(carte: Locator, lon: number, lat: number): Promise<[number, number]> {
  const b = (await carte.boundingBox())!;
  const [haut, gauche, droite] = await carte.evaluate((el) =>
    ["--carte-haut", "--carte-gauche", "--carte-droite"].map((v) => Number.parseFloat(getComputedStyle(el).getPropertyValue(v)) || 0),
  );
  const libre = { x: b.x + gauche, y: b.y + haut, largeur: b.width - gauche - droite, hauteur: b.height - haut };
  const [clon, clat] = (await carte.getAttribute("data-centre"))!.split(",").map(Number);
  const monde = 512 * 2 ** Number(await carte.getAttribute("data-zoom"));
  const x = (l: number) => (l + 180) / 360;
  const y = (p: number) => (180 - (180 / Math.PI) * Math.log(Math.tan(Math.PI / 4 + (p * Math.PI) / 360))) / 360;
  return [libre.x + libre.largeur / 2 + (x(lon) - x(clon)) * monde, libre.y + libre.hauteur / 2 + (y(lat) - y(clat)) * monde];
}

/** Filtre de surface validé comme le ferait l'utilisateur (pastille, saisie, « Appliquer »). */
async function validerSurface(page: Page, minimum: string) {
  const d = await ouvrirPastille(page, "Surface");
  await d.getByLabel("Minimum (m²)").fill(minimum);
  await d.getByRole("button", { name: "Appliquer" }).click();
}

test("parcours réel : chaque geste volontaire laisse un seul événement, les appels techniques aucun", async ({ page }) => {
  await page.route("https://data.geopf.fr/**", (r) => r.fulfill({ contentType: "image/png", body: pngUni(235) }));
  const depuis = enBase<string>({ quoi: "heure" });

  // Connexion, puis recherche de départ ouverte par l'application (pas une validation : rien).
  await seConnecter(page);
  await attendreListe(page);
  await attendreCarte(page);

  // Trois validations volontaires de filtres : une commune choisie, aucun résultat, filtres effacés.
  const communes = await ouvrirPastille(page, "Communes");
  await communes.getByRole("button", { name: "Effacer" }).click();
  await communes.getByLabel("Chercher une commune").fill(COMMUNE);
  await communes.locator("label.choix", { hasText: COMMUNE }).locator("input").check();
  await communes.getByRole("button", { name: "Appliquer" }).click();
  await attendreListe(page);
  await expect(page.locator(".ligne")).not.toHaveCount(1);
  await validerSurface(page, "1000000");
  await expect(page.getByText("Aucune parcelle ne correspond")).toBeVisible();
  await page.getByRole("button", { name: "Effacer les filtres" }).click();
  await attendreListe(page);

  // Reclassement par d'autres poids (tri) : la liste suit, sans nouvelle recherche comptée.
  const poids = await ouvrirPastille(page, "Poids");
  await poids.locator("#poids-marche").fill("40");
  await page.keyboard.press("Escape");
  await expect(page.getByRole("toolbar", { name: "Filtres" }).getByRole("button", { name: /^Poids/ })).toContainText("personnalisés");
  await attendreListe(page);
  await attendreCarte(page);

  // Survol de la carte (rien), puis fiche d'une parcelle ouverte d'un clic sur la carte ; puis fiche d'une autre
  // parcelle ouverte depuis la liste. Une fiche n'est comptée qu'une fois chargée (sa référence affichée).
  const lignes = page.locator(".ligne");
  const [premiere, autre] = [(await lignes.nth(0).getAttribute("data-id"))!, (await lignes.nth(1).getAttribute("data-id"))!];
  // Position de la parcelle : requête technique de l'API (sans identifiant de geste, donc jamais comptée).
  const r = await page.request.post("/api/parcelles/points", { data: { communes: [COMMUNE] } });
  expect(r.ok()).toBeTruthy();
  const point = ((await r.json()) as { points: [string, number, number, number][] }).points.find((p) => p[0] === autre)!;
  expect(point, "parcelle de la deuxième ligne parmi les points de la carte").toBeTruthy();
  const carte = page.getByTestId("carte");
  const [x, y] = await versEcran(carte, point[2], point[3]);
  await page.mouse.move(x, y);
  await expect(carte).toHaveAttribute("data-survol", autre);
  await page.mouse.click(x, y);
  await expect(page.locator(`.ligne[data-id="${autre}"]`)).toHaveAttribute("aria-selected", "true");
  const fiche = page.getByTestId("fiche");
  await expect(fiche.locator(".note-fiche")).toContainText(autre);

  await lignes.nth(0).click();
  await expect(fiche.locator(".note-fiche")).toContainText(premiere);
  await expect(fiche.locator(".verdict li")).toHaveCount(3);

  // Fiche en PDF, puis export de la liste en CSV : deux exports comptés à part. Le PDF téléchargé par l'interface
  // garde l'échelle de couleur de l'écran (paramètre echelle, posé en échelle relative : 2 à 5 classes) et reste un
  // vrai PDF. Choisir l'échelle dans la légende n'est pas un geste compté.
  const relative = page.getByRole("button", { name: "relative au résultat" });
  await relative.click();
  await expect(relative).toHaveAttribute("aria-pressed", "true");
  const lienPdf = fiche.getByRole("link", { name: "PDF" });
  expect(new URL((await lienPdf.getAttribute("href"))!, "http://x").searchParams.get("echelle")).toMatch(/^[\d.]+-[\d.]+(;[\d.]+-[\d.]+){1,4}$/);
  const [pdf] = await Promise.all([page.waitForEvent("download"), lienPdf.click()]);
  expect(pdf.suggestedFilename()).toMatch(new RegExp(`^uniwork-fiche-${premiere}-\\d{8}-\\d{4}\\.pdf$`));
  expect(readFileSync(await pdf.path()).subarray(0, 5).toString()).toBe("%PDF-");
  await page.getByRole("button", { name: /^Exporter/ }).click();
  const [csv] = await Promise.all([page.waitForEvent("download"), page.getByRole("menuitem", { name: /^CSV/ }).first().click()]);
  expect(csv.suggestedFilename()).toMatch(/^uniwork-parcelles-\d{8}-\d{6}\.csv$/);
  await expect(page.getByRole("status").filter({ hasText: "exportée" })).toBeVisible();

  const evenements = enBase<Evenement[]>({ quoi: "evenements", identifiant: lireCompte().identifiant, depuis });
  expect(evenements.map(([t, a]) => [t, a])).toEqual([
    ["login_ok", {}],
    ["search_run", { resultat_vide: false }],
    ["search_run", { resultat_vide: true }],
    ["search_run", { resultat_vide: false }],
    ["fiche_open", { origine: "carte" }],
    ["fiche_open", { origine: "liste" }],
    ["pdf_created", {}],
    ["list_export", {}],
  ]);
  // Un identifiant par geste (UUID v4 posé par l'interface, ou tiré par l'API pour la connexion) ; aucun contenu.
  expect(new Set(evenements.map(([, , action]) => action)).size).toBe(evenements.length);
  for (const [, attributs] of evenements) {
    expect(Object.keys(attributs).every((k) => k === "resultat_vide" || k === "origine")).toBeTruthy();
    expect(JSON.stringify(attributs)).not.toMatch(new RegExp(`${premiere}|${autre}|\\d{5}`));
  }
});
