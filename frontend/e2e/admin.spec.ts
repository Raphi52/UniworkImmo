// Tableau de bord des usages (/admin, cahier des charges pages 2 et 3) sur la démonstration fictive (python -m app demo) :
// un administrateur voit la vue d'ensemble (4 indicateurs, fenêtres d'actifs, courbe, histogramme, segments, clients,
// comptes), un utilisateur client est renvoyé vers la carte, un clic sur la barre « Exports » filtre la liste, la période
// et les filtres restent dans l'URL, les trois états sans données sont distincts ; page Usages ; captures en Blanc et Noir
// (dossier du test, test-results). Les nombres affichés sont comparés à ceux de l'API.
//
// La démonstration est recréée au début avec le mot de passe des tests (.local\e2e-demo.json, ignoré par git, jamais
// affiché) ; si elle n'existait pas, elle est retirée à la fin. Lancer : npx playwright test --project=admin
// (UNIWORK_API_PORT et UNIWORK_E2E_PORT pour ne pas toucher aux serveurs déjà ouverts sur 8000 et 3000).
import { expect, test, type Page } from "@playwright/test";
import { spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { RACINE, lireCompte } from "./compte";

const FICHIER_DEMO = path.join(RACINE, ".local", "e2e-demo.json");
const ADMIN = "claire.martin.demo";

function python(args: string[], entree?: string) {
  const env = path.join(RACINE, ".local", "env");
  const exe = path.join(env, process.platform === "win32" ? "python.exe" : "bin/python");
  const sep = process.platform === "win32" ? ";" : ":";
  return spawnSync(exe, args, {
    cwd: RACINE,
    input: entree,
    encoding: "utf8",
    env: {
      ...process.env,
      PYTHONPATH: path.join(RACINE, "backend"),
      PYTHONUTF8: "1",
      PATH: [env, path.join(env, "Library", "bin"), process.env.PATH].join(sep),
    },
  });
}

function motDePasseDemo(): string {
  if (existsSync(FICHIER_DEMO)) return (JSON.parse(readFileSync(FICHIER_DEMO, "utf8")) as { mot_de_passe: string }).mot_de_passe;
  const mdp = randomBytes(18).toString("base64url");
  mkdirSync(path.dirname(FICHIER_DEMO), { recursive: true });
  writeFileSync(FICHIER_DEMO, JSON.stringify({ identifiant: ADMIN, mot_de_passe: mdp }), "utf8");
  return mdp;
}

let demoDejaLa = false;

test.beforeAll(() => {
  const compte = python([
    "-c",
    "from sqlalchemy import text\nfrom db import creer_moteur\nwith creer_moteur().connect() as c:\n" +
      "    print(c.execute(text(\"SELECT count(*) FROM app.compte WHERE identifiant LIKE '%.demo'\")).scalar())",
  ]);
  if (compte.status !== 0) throw new Error(`base injoignable (code ${compte.status}) : ${compte.stderr.trim()}`);
  demoDejaLa = compte.stdout.trim() !== "0";
  const r = python(["-m", "app", "demo", "--mot-de-passe-stdin"], `${motDePasseDemo()}\n`);
  if (r.status !== 0) throw new Error(`démonstration impossible (code ${r.status}) : ${r.stderr.trim()}`);
});

test.afterAll(() => {
  if (!demoDejaLa) python(["-m", "app", "demo", "--retirer"]);
});

async function connecter(page: Page, identifiant: string, motDePasse: string, suite: string) {
  await page.goto(`/connexion?suite=${encodeURIComponent(suite)}`);
  await page.getByLabel("Identifiant").fill(identifiant);
  await page.getByLabel("Mot de passe").fill(motDePasse);
  await page.getByRole("button", { name: "Se connecter" }).click();
  await page.waitForURL((u) => u.pathname === suite);
}

const connecterAdmin = (page: Page, suite = "/admin") => connecter(page, ADMIN, motDePasseDemo(), suite);

/** Réponse de l'API lue avec la session de la page (relais /api de Next). */
async function api<T>(page: Page, chemin: string): Promise<T> {
  const r = await page.request.get(`/api${chemin}`);
  expect(r.status(), chemin).toBe(200);
  return (await r.json()) as T;
}

/** Écran au repos : toutes les lectures de la période et des filtres affichés sont arrivées. */
async function auRepos(page: Page) {
  await expect(page.locator(".admin")).toHaveAttribute("data-chargement", "non");
}

/** Jour civil de Paris décalé de `n` jours, au format AAAA-MM-JJ. */
function jourParis(n: number): string {
  const aujourdHui = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Paris" }).format(new Date());
  const d = new Date(`${aujourdHui}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

interface Resume {
  clients: { actifs: number; eligibles: number };
  utilisateurs: { actifs: number; eligibles: number };
  sessions: { valeur: number };
  actions: { valeur: number };
  fenetres: { jours: number; actifs: number }[];
  segments: { comptes: Record<string, number> };
  invitations_en_attente: number;
}

async function choisirTheme(page: Page, libelle: string) {
  await page.getByTestId("utilisateur").click();
  await page.getByRole("dialog", { name: "Compte" }).getByRole("menuitemradio", { name: libelle }).click();
  await page.keyboard.press("Escape");
}

/** Capture de tout l'écran : la page défile dans .page-corps, la fenêtre est agrandie à sa hauteur le temps de la prise. */
async function capturer(page: Page, chemin: string) {
  await page.mouse.move(5, 5);
  const taille = page.viewportSize()!;
  const hauteur = await page.locator(".page-corps").evaluate((el) => Math.ceil(el.getBoundingClientRect().top + el.scrollHeight));
  await page.setViewportSize({ width: taille.width, height: Math.max(taille.height, hauteur) });
  await page.screenshot({ path: chemin });
  await page.setViewportSize(taille);
}

const couleur = (page: Page, selecteur: string, propriete: "fill" | "stroke") =>
  page.locator(selecteur).first().evaluate((el, p) => getComputedStyle(el)[p], propriete);

test("un utilisateur client est renvoyé vers la carte et l'API lui refuse les indicateurs", async ({ page }) => {
  const { identifiant, mot_de_passe } = lireCompte();
  await connecter(page, identifiant, mot_de_passe, "/");
  await page.goto("/admin");
  await page.waitForURL((u) => u.pathname === "/");
  expect((await page.request.get("/api/admin/usage/summary")).status()).toBe(403);
  // Pas de lien « Tableau de bord » dans son menu du compte.
  await page.getByTestId("utilisateur").click();
  const menu = page.getByRole("dialog", { name: "Compte" });
  await expect(menu.getByRole("menuitemradio", { name: "Blanc" })).toBeVisible();
  await expect(menu.getByRole("menuitem", { name: "Tableau de bord" })).toHaveCount(0);
});

test("l'administrateur voit la vue d'ensemble : indicateurs, courbe, histogramme, segments, clients", async ({ page }, info) => {
  await connecterAdmin(page, "/");
  // Accès par le menu du compte.
  await page.getByTestId("utilisateur").click();
  await page.getByRole("dialog", { name: "Compte" }).getByRole("menuitem", { name: "Tableau de bord" }).click();
  await page.waitForURL((u) => u.pathname === "/admin");
  await auRepos(page);

  // Navigation : Clients, Utilisateurs et Journal arrivent avec la gestion des comptes ; « Créer un accès » visible.
  const nav = page.getByRole("navigation", { name: "Tableau de bord" });
  await expect(nav.getByRole("link", { name: "Vue d’ensemble" })).toHaveAttribute("aria-current", "page");
  await expect(nav.getByRole("link", { name: "Usages" })).toBeVisible();
  for (const o of ["Clients", "Utilisateurs", "Journal"]) await expect(nav.getByText(o, { exact: true })).toHaveAttribute("aria-disabled", "true");
  await expect(page.getByRole("button", { name: "Créer un accès" })).toBeVisible();

  // Période par défaut : 28 derniers jours complets, fraîcheur et fuseau écrits.
  await expect(page.getByRole("group", { name: "Période" }).getByRole("button", { name: "28 jours" })).toHaveAttribute("aria-pressed", "true");
  const cadre = page.getByTestId("fraicheur");
  await expect(cadre).toContainText(`Du ${jourParis(-28).split("-").reverse().join("/")} au ${jourParis(-1).split("-").reverse().join("/")} · 28 jours`);
  await expect(cadre).toContainText("Calculé le");
  await expect(cadre).toContainText("Europe/Paris");

  // Les 4 indicateurs, comparés à l'API.
  const r = await api<Resume>(page, "/admin/usage/summary");
  await expect(page.getByTestId("indicateur-clients")).toContainText(`${r.clients.actifs} sur ${r.clients.eligibles}`);
  await expect(page.getByTestId("indicateur-utilisateurs")).toContainText(`${r.utilisateurs.actifs} sur ${r.utilisateurs.eligibles}`);
  await expect(page.getByTestId("indicateur-jours")).toContainText("par actif");
  await expect(page.getByTestId("indicateur-sessions").locator(".valeur-indicateur")).toHaveText(String(r.sessions.valeur));
  for (const id of ["clients", "utilisateurs", "jours", "sessions"]) await expect(page.getByTestId(`indicateur-${id}`).locator(".evolution")).toBeVisible();
  // Fenêtres jour, semaine, mois écrites en clair.
  const fenetres = page.getByTestId("fenetres");
  for (const [nom, f] of [["jour", 1], ["semaine", 7], ["mois", 30]] as const) {
    const n = r.fenetres.find((x) => x.jours === f)!.actifs;
    await expect(fenetres.locator("div").filter({ hasText: `Actifs ${nom}` }).locator("dd")).toHaveText(String(n));
  }

  // Courbe : un point par jour, et son tableau.
  const courbe = page.getByTestId("bloc-courbe");
  await expect(courbe.getByTestId("courbe-actifs")).toBeVisible();
  await expect(courbe.locator(".jour-courbe")).toHaveCount(28);
  await courbe.getByRole("button", { name: "Voir en tableau" }).click();
  await expect(courbe.locator("tbody tr")).toHaveCount(28);
  await courbe.getByRole("button", { name: "Voir le graphique" }).click();

  // Histogramme horizontal : six fonctions, actions et utilisateurs distincts.
  const fonctions = page.getByTestId("bloc-fonctions").getByRole("listitem");
  await expect(fonctions).toHaveCount(6);
  await expect(fonctions.filter({ hasText: "Exports" })).toContainText(/\d+ actions? · \d+ utilisateurs?/);

  // Segments sur 28 jours et invitations à part.
  const segments = page.getByTestId("segments");
  for (const [id, libelle] of [["inactif", "Inactif"], ["occasionnel", "Occasionnel"], ["regulier", "Régulier"], ["frequent", "Fréquent"]]) {
    const n = r.segments.comptes[id];
    await expect(segments.locator(`[data-segment="${id}"]`)).toContainText(`${libelle}`);
    await expect(segments.locator(`[data-segment="${id}"] strong`)).toHaveText(`${n} compte${n > 1 ? "s" : ""}`);
  }
  await expect(segments.getByRole("button", { name: /Invitations non acceptées/ })).toContainText(`${r.invitations_en_attente} compte`);

  // Tableau des clients : la maquette de la page 2 (Atlas 3 / 4, Rive 1 / 2, Orme 0 / 1 « Jamais »).
  const clients = page.getByTestId("tableau-clients");
  await expect(clients.locator("tr", { hasText: "Atlas" })).toContainText("3 / 4");
  await expect(clients.locator("tr", { hasText: "Atlas" })).toContainText("Recherche");
  await expect(clients.locator("tr", { hasText: "Atlas" })).toContainText("Hier");
  await expect(clients.locator("tr", { hasText: "Rive" })).toContainText("1 / 2");
  await expect(clients.locator("tr", { hasText: "Rive" })).toContainText("Il y a 9 jours");
  await expect(clients.locator("tr", { hasText: "Orme" })).toContainText("0 / 1");
  await expect(clients.locator("tr", { hasText: "Orme" })).toContainText("Jamais");

  await capturer(page, info.outputPath("admin-blanc.png"));
});

test("un clic sur la barre Exports filtre la liste des comptes, la puce le retire", async ({ page }) => {
  await connecterAdmin(page);
  await auRepos(page);
  const total = page.getByTestId("total-comptes");
  const tous = (await api<{ total: number }>(page, "/admin/users?taille=1")).total;
  const avecExports = (await api<{ total: number }>(page, "/admin/users?taille=1&feature=exports")).total;
  expect(avecExports).toBeLessThan(tous);
  await expect(total).toHaveText(`${tous} comptes`);

  const exports = page.getByTestId("bloc-fonctions").getByRole("button", { name: /^Exports/ });
  await exports.click();
  await page.waitForURL((u) => u.searchParams.get("action") === "exports");
  await auRepos(page);
  await expect(exports).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("group", { name: "Filtres actifs" })).toContainText("Type d’action : Exports");
  await expect(total).toHaveText(`${avecExports} compte${avecExports > 1 ? "s" : ""} pour ces filtres`);
  await expect(page.getByTestId("liste-comptes").locator("tbody tr")).toHaveCount(avecExports);

  await page.getByRole("button", { name: "Retirer le filtre Type d’action" }).click();
  await page.waitForURL((u) => !u.searchParams.has("action"));
  await auRepos(page);
  await expect(total).toHaveText(`${tous} comptes`);
  await expect(exports).toHaveAttribute("aria-pressed", "false");
});

test("la période et les filtres restent dans l'URL : onglet Usages, retour arrière, rechargement", async ({ page }) => {
  await connecterAdmin(page);
  await auRepos(page);
  const periode = page.getByRole("group", { name: "Période" });
  await periode.getByRole("button", { name: "7 jours" }).click();
  await page.waitForURL((u) => u.searchParams.get("periode") === "7");
  await auRepos(page);
  await expect(page.getByTestId("fraicheur")).toContainText("· 7 jours");
  await page.getByTestId("segments").locator('[data-segment="frequent"]').click();
  await page.waitForURL((u) => u.searchParams.get("frequence") === "frequent");
  await auRepos(page);

  // L'onglet Usages garde la période (et le filtre pour le retour).
  await page.getByRole("navigation", { name: "Tableau de bord" }).getByRole("link", { name: "Usages" }).click();
  await page.waitForURL((u) => u.pathname === "/admin/usages" && u.searchParams.get("periode") === "7");
  await auRepos(page);
  await expect(page.getByRole("group", { name: "Période" }).getByRole("button", { name: "7 jours" })).toHaveAttribute("aria-pressed", "true");
  await page.reload();
  await auRepos(page);
  await expect(page.getByTestId("fraicheur")).toContainText("· 7 jours");

  // Retour arrière : la vue d'ensemble revient avec sa période et son filtre.
  await page.goBack();
  await page.waitForURL((u) => u.pathname === "/admin");
  await auRepos(page);
  expect(new URL(page.url()).searchParams.get("periode")).toBe("7");
  await expect(page.getByRole("group", { name: "Période" }).getByRole("button", { name: "7 jours" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByTestId("segments").locator('[data-segment="frequent"]')).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("group", { name: "Filtres actifs" })).toContainText("Fréquence : Fréquent");
  await page.getByRole("button", { name: "Tout effacer" }).click();
  await page.waitForURL((u) => !u.searchParams.has("frequence") && u.searchParams.get("periode") === "7");
});

test("trois états distincts : collecte indisponible, aucune activité, aucun résultat pour ces filtres", async ({ page }) => {
  await connecterAdmin(page);
  // Avant toute collecte : jamais lu comme une absence d'usage.
  await page.goto("/admin?periode=perso&du=2020-01-01&au=2020-01-31");
  await auRepos(page);
  await expect(page.locator('[data-etat="collecte"]')).toContainText("Collecte indisponible");
  await expect(page.getByTestId("indicateur-clients")).toHaveCount(0);

  // Un jour sans action dans la démonstration (4 jours avant aujourd'hui) : « Aucune activité » si l'API n'y voit rien.
  const jour = jourParis(-4);
  const r = await api<Resume>(page, `/admin/usage/summary?from=${jour}&to=${jour}`);
  await page.goto(`/admin?periode=perso&du=${jour}&au=${jour}`);
  await auRepos(page);
  const courbe = page.getByTestId("bloc-courbe");
  if (r.actions.valeur === 0) await expect(courbe.locator('[data-etat="vide"]')).toContainText("Aucune activité");
  else await expect(courbe.locator('[data-etat="vide"]')).toHaveCount(0);
  await expect(page.getByTestId("indicateur-sessions")).toBeVisible(); // les indicateurs restent : 0 est un vrai nombre

  // Orme n'a aucun compte fréquent : la liste des comptes dit « Aucun résultat pour ces filtres » et propose d'effacer.
  const orme = (await api<{ elements: { id: number; libelle: string }[] }>(page, "/admin/clients?taille=200")).elements.find((c) => c.libelle === "Orme")!;
  await page.goto(`/admin?client=${orme.id}&frequence=frequent`);
  await auRepos(page);
  const vide = page.locator('[data-etat="filtres"]').last();
  await expect(vide).toContainText("Aucun résultat pour ces filtres");
  await vide.getByRole("button", { name: "Effacer les filtres" }).click();
  await page.waitForURL((u) => !u.searchParams.has("client") && !u.searchParams.has("frequence"));
});

test("page Usages : volume, part, utilisateurs, dernière utilisation, évolution, PDF et listes séparés", async ({ page }, info) => {
  await connecterAdmin(page, "/admin/usages");
  await auRepos(page);
  const f = await api<{ recherches: { taux_vides: number }; fonctions: { fonction: string; volume: number; types: { type: string; volume: number }[] }[] }>(
    page,
    "/admin/usage/features",
  );
  const tableau = page.getByTestId("tableau-usages");
  await expect(tableau.locator("thead")).toContainText("Volume");
  await expect(tableau.locator("thead")).toContainText("Part");
  await expect(tableau.locator("thead")).toContainText("Utilisateurs distincts");
  await expect(tableau.locator("thead")).toContainText("Dernière utilisation");
  await expect(tableau.locator("thead")).toContainText("Évolution");
  const exports = f.fonctions.find((x) => x.fonction === "exports")!;
  await expect(tableau.locator('tr[data-fonction="exports"] td.nombre').first()).toHaveText(String(exports.volume));
  for (const t of ["pdf_created", "list_export"]) {
    const v = exports.types.find((x) => x.type === t)!.volume;
    await expect(tableau.locator(`tr[data-type="${t}"] td.nombre`).first()).toHaveText(String(v));
  }
  await expect(tableau.locator('tr[data-type="pdf_created"]')).toContainText("Fiches PDF créées");
  await expect(tableau.locator('tr[data-type="list_export"]')).toContainText("Exports de listes");
  const taux = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 }).format(f.recherches.taux_vides * 100);
  await expect(page.getByTestId("resume-usages")).toContainText(`${taux} %`);
  // « Créer un accès » n'est pas sur la page Usages.
  await expect(page.getByRole("button", { name: "Créer un accès" })).toHaveCount(0);
  // Un clic sur une barre limite le tableau à la fonction.
  await page.getByTestId("bloc-fonctions").getByRole("button", { name: /^Exports/ }).click();
  await page.waitForURL((u) => u.searchParams.get("action") === "exports");
  await auRepos(page);
  await expect(tableau.locator("tr[data-fonction]")).toHaveCount(1);
  await page.goto("/admin/usages");
  await auRepos(page);
  await capturer(page, info.outputPath("usages-blanc.png"));
});

test("thème Noir : les graphiques prennent les couleurs du thème ; captures", async ({ page }, info) => {
  await connecterAdmin(page);
  await auRepos(page);
  // Blanc : courbe à l'accent, barres en anthracite (globals.css).
  expect(await couleur(page, ".courbe", "stroke")).toBe("rgb(27, 27, 25)");
  expect(await couleur(page, ".valeur-barre", "fill")).toBe("rgb(61, 61, 56)");
  await choisirTheme(page, "Noir");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "noir");
  expect(await couleur(page, ".courbe", "stroke")).toBe("rgb(237, 237, 234)");
  expect(await couleur(page, ".valeur-barre", "fill")).toBe("rgb(207, 207, 202)");
  await capturer(page, info.outputPath("admin-noir.png"));
  await page.getByTestId("bloc-fonctions").getByRole("button", { name: /^Exports/ }).click();
  await page.waitForURL((u) => u.searchParams.get("action") === "exports");
  await auRepos(page);
  await capturer(page, info.outputPath("admin-noir-filtre-exports.png"));
  await page.goto("/admin/usages");
  await auRepos(page);
  await capturer(page, info.outputPath("usages-noir.png"));
  await choisirTheme(page, "Blanc");
});
