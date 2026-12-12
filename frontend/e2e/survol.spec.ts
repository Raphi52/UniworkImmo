// Survol de la carte : le rond d'une parcelle (sous le zoom des contours) puis la parcelle elle-même (à partir de ce
// zoom) sont mis en évidence sous la souris (contour noir sur liseré blanc), avec une infobulle (commune, référence, rang, note) et sa
// ligne dans la liste, qui défile jusqu'à elle ; à l'identique quand la souris survole sa ligne ou que le clavier s'y
// pose (↑/↓), avec une flèche au bord de la carte si la parcelle est hors de la vue ; plus rien quand la souris s'en
// va. Parcelle sélectionnée sortie de la vue : une flèche-bouton ramène la carte sur elle. Le rond et la parcelle
// visés sont pris dans la première page du résultat de l'API, placés à l'écran par la projection de la carte (Web
// Mercator autour de data-centre / data-zoom). Captures avant / pendant le survol dans le dossier du test (test-results).
// Lancer : npx playwright test --project=survol
import { expect, test, type Locator, type Page } from "@playwright/test";
import { writeFileSync } from "node:fs";
import { crc32, deflateSync } from "node:zlib";
import { decouperId } from "../src/lib/format";
import { CORPS_REFERENCE, attendreCarte, attendreListe, saisirScenarioReference, seConnecter } from "./aide";
import { nettoyerCompte } from "./quotidien-aide";

type PointApi = [string, number, number, number]; // id, note, lon, lat

/**
 * Fond de carte remplacé par une image unie (1 × 1 px gris clair, étirée sur chaque tuile) : le survol ne dépend pas du
 * serveur de l'IGN, dont des tuiles sont restées sans réponse dans le navigateur de test le 12/12/2026 (la carte n'était
 * alors jamais « au repos »), et l'écart de pixels mesuré ne vient que de la mise en évidence.
 */
function pngUni(gris: number): Buffer {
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
const FOND = pngUni(0xe8);

/** Rectangle de la carte laissé libre par la barre, la liste et la fiche flottantes (--carte-haut, -gauche, -droite). */
async function partieLibre(carte: Locator) {
  const b = (await carte.boundingBox())!;
  const [haut, gauche, droite] = await carte.evaluate((el) =>
    ["--carte-haut", "--carte-gauche", "--carte-droite"].map((v) => Number.parseFloat(getComputedStyle(el).getPropertyValue(v)) || 0),
  );
  return { x: b.x + gauche, y: b.y + haut, largeur: b.width - gauche - droite, hauteur: b.height - haut };
}

/** Position écran d'un point : le centre de la carte (data-centre) est au milieu de la partie libre. */
async function versEcran(carte: Locator, lon: number, lat: number): Promise<[number, number]> {
  const libre = await partieLibre(carte);
  const [clon, clat] = (await carte.getAttribute("data-centre"))!.split(",").map(Number);
  const monde = 512 * 2 ** Number(await carte.getAttribute("data-zoom"));
  const x = (l: number) => (l + 180) / 360;
  const y = (p: number) => (180 - (180 / Math.PI) * Math.log(Math.tan(Math.PI / 4 + (p * Math.PI) / 360))) / 360;
  return [libre.x + libre.largeur / 2 + (x(lon) - x(clon)) * monde, libre.y + libre.hauteur / 2 + (y(lat) - y(clat)) * monde];
}

/** Nombre de pixels qui changent entre deux captures de la même zone (décodées par le navigateur). */
function pixelsChanges(page: Page, a: Buffer, b: Buffer): Promise<number> {
  return page.evaluate(
    async ([a64, b64]) => {
      const lire = async (s: string) => {
        const octets = Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
        const img = await createImageBitmap(new Blob([octets], { type: "image/png" }));
        const g = new OffscreenCanvas(img.width, img.height).getContext("2d")!;
        g.drawImage(img, 0, 0);
        return g.getImageData(0, 0, img.width, img.height).data;
      };
      const [x, y] = await Promise.all([lire(a64), lire(b64)]);
      let n = 0;
      for (let i = 0; i < x.length; i += 4) if (Math.abs(x[i] - y[i]) + Math.abs(x[i + 1] - y[i + 1]) + Math.abs(x[i + 2] - y[i + 2]) > 30) n++;
      return n;
    },
    [a.toString("base64"), b.toString("base64")],
  );
}

/** Nombre de pixels blancs (liseré du survol : le fond gris et les couleurs de note n'en ont pas). */
function pixelsBlancs(page: Page, png: Buffer): Promise<number> {
  return page.evaluate(async (s) => {
    const octets = Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
    const img = await createImageBitmap(new Blob([octets], { type: "image/png" }));
    const g = new OffscreenCanvas(img.width, img.height).getContext("2d")!;
    g.drawImage(img, 0, 0);
    const d = g.getImageData(0, 0, img.width, img.height).data;
    let n = 0;
    for (let i = 0; i < d.length; i += 4) if (d[i] >= 248 && d[i + 1] >= 248 && d[i + 2] >= 248) n++;
    return n;
  }, png.toString("base64"));
}

/** Captures de la carte sous la souris sans l'infobulle, absente quand le survol vient de la liste (comparaisons). */
const SANS_INFOBULLE = ".infobulle-carte { display: none !important; }";

/** La souris quitte la carte et les lignes (posée sur le total de la liste) : plus rien de survolé, carte au repos. */
async function sortir(page: Page, carte: Locator) {
  await page.getByTestId("total").hover();
  await expect(carte).not.toHaveAttribute("data-survol", /./); // vide, ou absent si la souris n'est jamais venue
  await expect(page.getByTestId("infobulle-carte")).toBeHidden();
  await expect(carte).toHaveAttribute("data-repos", "oui");
}

test("survol : rond et parcelle mis en évidence avec infobulle et ligne (défilée), dans les deux sens et au clavier, flèche vers une parcelle hors de la vue, retour à la sélection, rien après la sortie", async ({ page }, info) => {
  await page.route("https://data.geopf.fr/**", (r) => r.fulfill({ contentType: "image/png", body: FOND }));
  await seConnecter(page);
  await nettoyerCompte(page); // aucun signe de suivi ne couvre les ronds
  await page.reload();
  await attendreListe(page);
  await saisirScenarioReference(page);
  await attendreListe(page);
  await attendreCarte(page);
  const carte = page.getByTestId("carte");
  expect(Number(await carte.getAttribute("data-zoom")), "vue d'ensemble : des ronds, pas encore les contours").toBeLessThan(14);
  // Légende : ni repères « hors résultat » / « sélectionnée », ni paragraphe d'explication sous les classes.
  const legende = page.locator(".legende");
  await expect(legende.locator(".classe-note").first()).toBeVisible();
  await expect(legende).not.toContainText("Hors du résultat filtré");
  await expect(legende).not.toContainText("Parcelle sélectionnée");
  await expect(legende.locator("p")).toHaveCount(0);
  await legende.screenshot({ path: info.outputPath("legende.png") });

  // Commune et référence de l'infobulle tirées de l'identifiant (decouperId) : identiques, sur chaque ligne de la
  // première page, à celles que la liste tient de la base (colonnes section et numéro, nom de la commune).
  const communes: { code_insee: string; nom: string }[] = await (await page.request.get("/api/communes")).json();
  const nomCommune = new Map(communes.map((c) => [c.code_insee, c.nom]));
  const titreInfobulle = (i: string) => {
    const d = decouperId(i);
    return d ? `${nomCommune.get(d.codeInsee)} · ${d.reference}` : i;
  };
  const titresListe = await page.locator(".ligne").evaluateAll((els) => els.map((el) => [el.getAttribute("data-id")!, el.querySelector(".ligne-titre > span")!.textContent!.trim()]));
  expect(titresListe.length, "une page pleine de lignes").toBeGreaterThan(20);
  for (const [i, titre] of titresListe) expect(titreInfobulle(i), `référence tirée de ${i}`).toBe(titre);

  // Rond visé : sur la première page de la liste (les points arrivent dans l'ordre du classement), le plus proche du
  // milieu de la partie libre, sans autre rond à moins de 16 px, posé sur la carte elle-même (pas sous la légende,
  // les fonds ou les boutons de zoom).
  const points: PointApi[] = (await (await page.request.post("/api/parcelles/points", { data: CORPS_REFERENCE })).json()).points;
  const libre = await partieLibre(carte);
  const ecran = await Promise.all(points.map(async (p) => ({ p, xy: await versEcran(carte, p[2], p[3]) })));
  const milieu = [libre.x + libre.largeur / 2, libre.y + libre.hauteur / 2];
  const dist = (a: number[], b: number[]) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  const lignesPremierePage = await page.locator(".ligne").count();
  const candidats = ecran
    .slice(0, lignesPremierePage)
    .filter(({ xy }) => xy[0] > libre.x + 60 && xy[0] < libre.x + libre.largeur - 60 && xy[1] > libre.y + 60 && xy[1] < libre.y + libre.hauteur - 60)
    .filter((a) => ecran.every((b) => b === a || dist(a.xy, b.xy) > 16))
    .sort((a, b) => dist(a.xy, milieu) - dist(b.xy, milieu));
  let cible: { p: PointApi; xy: [number, number] } | undefined;
  for (const c of candidats) {
    const surCarte = await page.evaluate(([x, y]) => document.elementFromPoint(x, y)?.tagName === "CANVAS", c.xy);
    if (surCarte) {
      cible = c;
      break;
    }
  }
  expect(cible, "un rond isolé visible dans la partie libre").toBeDefined();
  const [id] = cible!.p;
  const [x, y] = cible!.xy;
  const zone = { x: x - 60, y: y - 60, width: 120, height: 120 };

  const ligne = page.locator(`.ligne[data-id="${id}"]`);
  const lignesSurvolees = page.locator(".ligne[data-survolee]");

  // 1. Rond : agrandi et cerclé de noir sous la souris, sa ligne mise en évidence dans la liste, tout rendu tel quel à
  // la sortie.
  await sortir(page, carte);
  const rondAvant = await page.screenshot({ clip: zone });
  await page.mouse.move(x, y);
  await expect(carte).toHaveAttribute("data-survol", id);
  await expect(carte).toHaveAttribute("data-repos", "oui");
  const rondSurvole = await page.screenshot({ clip: zone, style: SANS_INFOBULLE });
  writeFileSync(info.outputPath("rond-avant.png"), rondAvant);
  writeFileSync(info.outputPath("rond-survole.png"), rondSurvole);
  expect(await pixelsChanges(page, rondAvant, rondSurvole), "le rond survolé change à l'écran").toBeGreaterThan(80);
  expect((await pixelsBlancs(page, rondSurvole)) - (await pixelsBlancs(page, rondAvant)), "anneau blanc autour du cercle noir").toBeGreaterThan(40);
  // Infobulle près de la souris : rang dans le résultat et note, comme sur la ligne.
  const infobulle = page.getByTestId("infobulle-carte");
  const rang = points.findIndex((p) => p[0] === id) + 1;
  const noteTexte = new Intl.NumberFormat("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(cible!.p[1]);
  // Commune et référence en titre, comme sur sa ligne de la liste ; rang et note dessous.
  await expect(infobulle.locator("strong")).toHaveText((await ligne.locator(".ligne-titre > span").first().textContent())!.trim());
  await expect(infobulle.locator("span")).toHaveText(`n° ${rang} · note ${noteTexte}`);
  const bulle = (await infobulle.boundingBox())!;
  expect(bulle.x - x, "à droite du curseur").toBeGreaterThan(8);
  expect(bulle.y - y, "sous le curseur").toBeGreaterThan(8);
  await page.screenshot({ clip: { x: x - 40, y: y - 40, width: 220, height: 90 }, path: info.outputPath("infobulle.png") });
  await expect(ligne).toHaveAttribute("data-survolee", "oui");
  await expect(lignesSurvolees).toHaveCount(1);
  await expect(ligne).toHaveCSS("box-shadow", /inset/);
  await ligne.screenshot({ path: info.outputPath("ligne-survolee-par-la-carte.png") });
  await sortir(page, carte);
  expect(await pixelsChanges(page, rondAvant, await page.screenshot({ clip: zone })), "plus rien après la sortie").toBeLessThan(5);
  await expect(lignesSurvolees).toHaveCount(0);

  // 1 bis. Sa ligne survolée dans la liste : le même rond mis en évidence sur la carte, plus rien quand la souris en part.
  await ligne.hover();
  await expect(carte).toHaveAttribute("data-survol", id);
  await expect(carte).toHaveAttribute("data-repos", "oui");
  await expect(lignesSurvolees).toHaveCount(0); // la liste ne se renvoie pas son propre survol
  const rondParLaListe = await page.screenshot({ clip: zone });
  writeFileSync(info.outputPath("rond-par-la-liste.png"), rondParLaListe);
  expect(await pixelsChanges(page, rondSurvole, rondParLaListe), "même rendu que le survol sur la carte").toBeLessThan(10);
  await sortir(page, carte);
  expect(await pixelsChanges(page, rondAvant, await page.screenshot({ clip: zone })), "plus rien après la sortie de la ligne").toBeLessThan(5);

  // 1 ter. Rond dont la ligne est plus bas dans la liste, hors de vue : la liste défile jusqu'à elle au survol.
  // Hauteur de la ligne cachée hors de la zone de défilement de la liste, en px (0 : toute visible).
  const partieCachee = (i: string) =>
    page.locator(`.ligne[data-id="${i}"]`).evaluate((el) => {
      const l = el.closest(".lignes")!.getBoundingClientRect();
      const r = el.getBoundingClientRect();
      return Math.min(r.height, Math.max(0, l.top - r.top, r.bottom - l.bottom));
    });
  const hauteurLigne = (i: string) => page.locator(`.ligne[data-id="${i}"]`).evaluate((el) => el.getBoundingClientRect().height);
  await page.locator(".lignes").evaluate((el) => el.scrollTo(0, 0));
  let basse: (typeof candidats)[number] | undefined;
  for (const c of candidats) {
    if (c.p[0] === id || (await partieCachee(c.p[0])) < (await hauteurLigne(c.p[0]))) continue; // ligne toute cachée
    if (await page.evaluate(([u, v]) => document.elementFromPoint(u, v)?.tagName === "CANVAS", c.xy)) {
      basse = c;
      break;
    }
  }
  expect(basse, "un rond isolé dont la ligne est hors de vue").toBeDefined();
  const ligneBasse = page.locator(`.ligne[data-id="${basse!.p[0]}"]`);
  await page.mouse.move(...basse!.xy);
  await expect(carte).toHaveAttribute("data-survol", basse!.p[0]);
  await expect(ligneBasse).toHaveAttribute("data-survolee", "oui");
  // À 1,5 px près : défilée au plus juste, la ligne a déjà été mesurée rognée d'une fraction de pixel au bord.
  await expect.poll(() => partieCachee(basse!.p[0]), "la liste a défilé jusqu'à la ligne").toBeLessThan(1.5);
  await page.locator("section.panneau-liste").screenshot({ path: info.outputPath("liste-defilee.png") });
  await sortir(page, carte);
  await page.locator(".lignes").evaluate((el) => el.scrollTo(0, 0));

  // 2. Parcelle : zoom à la molette sur le rond jusqu'aux contours, puis survol de la même parcelle.
  await page.mouse.move(x, y);
  for (let i = 0; i < 15 && Number(await carte.getAttribute("data-zoom")) < 17; i++) {
    const avant = await carte.getAttribute("data-zoom");
    await page.mouse.wheel(0, -300);
    await expect.poll(() => carte.getAttribute("data-zoom")).not.toBe(avant);
    await expect(carte).toHaveAttribute("data-repos", "oui");
  }
  await sortir(page, carte);
  const [px, py] = await versEcran(carte, cible!.p[2], cible!.p[3]);
  const zoneParcelle = { x: px - 90, y: py - 90, width: 180, height: 180 };
  const parcelleAvant = await page.screenshot({ clip: zoneParcelle });
  await page.mouse.move(px, py);
  await expect(carte).toHaveAttribute("data-survol", id);
  await expect(carte).toHaveAttribute("data-repos", "oui");
  const parcelleSurvolee = await page.screenshot({ clip: zoneParcelle, style: SANS_INFOBULLE });
  writeFileSync(info.outputPath("parcelle-avant.png"), parcelleAvant);
  writeFileSync(info.outputPath("parcelle-survolee.png"), parcelleSurvolee);
  expect(await pixelsChanges(page, parcelleAvant, parcelleSurvolee), "la parcelle survolée change à l'écran").toBeGreaterThan(80);
  expect((await pixelsBlancs(page, parcelleSurvolee)) - (await pixelsBlancs(page, parcelleAvant)), "liseré blanc le long du contour noir").toBeGreaterThan(40);
  await expect(page.getByTestId("infobulle-carte").locator("strong")).toHaveText(titreInfobulle(id));
  await expect(page.getByTestId("infobulle-carte").locator("span")).toHaveText(`n° ${rang} · note ${noteTexte}`);
  await expect(ligne).toHaveAttribute("data-survolee", "oui");
  await sortir(page, carte);
  await expect(lignesSurvolees).toHaveCount(0);
  expect(await pixelsChanges(page, parcelleAvant, await page.screenshot({ clip: zoneParcelle })), "plus rien après la sortie").toBeLessThan(5);

  // 2 bis. Au zoom des contours, sa ligne survolée met la parcelle en évidence comme la souris sur la carte.
  await ligne.hover();
  await expect(carte).toHaveAttribute("data-survol", id);
  await expect(carte).toHaveAttribute("data-repos", "oui");
  const parcelleParLaListe = await page.screenshot({ clip: zoneParcelle });
  writeFileSync(info.outputPath("parcelle-par-la-liste.png"), parcelleParLaListe);
  expect(await pixelsChanges(page, parcelleSurvolee, parcelleParLaListe), "même rendu que le survol sur la carte").toBeLessThan(10);
  await sortir(page, carte);
  expect(await pixelsChanges(page, parcelleAvant, await page.screenshot({ clip: zoneParcelle })), "plus rien après la sortie de la ligne").toBeLessThan(5);

  // 3. Ligne dont la parcelle est hors de la vue : une flèche au bord de la partie libre, tournée vers elle ; aucune pour
  // une parcelle visible ; plus rien quand la souris quitte la ligne.
  const fleche = page.getByTestId("fleche-survol");
  await ligne.hover();
  await expect(carte).toHaveAttribute("data-survol", id);
  await expect(fleche, "parcelle visible : pas de flèche").toBeHidden();
  const libreZoom = await partieLibre(carte);
  const dans = ([u, v]: number[]) => u >= libreZoom.x && u <= libreZoom.x + libreZoom.largeur && v >= libreZoom.y && v <= libreZoom.y + libreZoom.hauteur;
  let loin: { p: PointApi; xy: [number, number] } | undefined;
  for (const p of points.slice(0, lignesPremierePage)) {
    const xy = await versEcran(carte, p[2], p[3]);
    if (!dans(xy)) {
      loin = { p, xy };
      break;
    }
  }
  expect(loin, "une parcelle de la première page hors de la vue").toBeDefined();
  await page.locator(`.ligne[data-id="${loin!.p[0]}"]`).hover();
  await expect(carte).toHaveAttribute("data-survol", loin!.p[0]);
  await expect(fleche).toBeVisible();
  await page.screenshot({ path: info.outputPath("fleche.png") });
  const b = (await fleche.boundingBox())!;
  const f = [b.x + b.width / 2, b.y + b.height / 2];
  // Au bord : à 26 px (MARGE_FLECHE de Carte.tsx) du bord le plus proche de la partie libre.
  const auBord = Math.min(f[0] - libreZoom.x, libreZoom.x + libreZoom.largeur - f[0], f[1] - libreZoom.y, libreZoom.y + libreZoom.hauteur - f[1]);
  expect(auBord).toBeGreaterThan(23);
  expect(auBord).toBeLessThan(29);
  // Tournée vers la parcelle : flèche et parcelle dans la même direction depuis le centre de la partie libre, et
  // rotation de la flèche égale à cette direction (à 3° près).
  const centre = [libreZoom.x + libreZoom.largeur / 2, libreZoom.y + libreZoom.hauteur / 2];
  const direction = (a: number[]) => (Math.atan2(a[1] - centre[1], a[0] - centre[0]) * 180) / Math.PI;
  const ecart = (a: number, c: number) => Math.abs((((a - c) % 360) + 540) % 360 - 180);
  const rotation = Number((await fleche.evaluate((el) => el.style.transform)).match(/rotate\((-?[\d.]+)deg\)/)![1]);
  expect(ecart(direction(f), direction(loin!.xy)), "flèche entre le centre et la parcelle").toBeLessThan(3);
  expect(ecart(rotation, direction(loin!.xy)), "flèche tournée vers la parcelle").toBeLessThan(3);
  await sortir(page, carte);
  await expect(fleche).toBeHidden();

  // 3 bis. Clavier : la ligne qui a le focus met sa parcelle en évidence ; ↓ et ↑ passent à la ligne voisine ; plus
  // rien quand le focus quitte la liste.
  const [premiere, deuxieme] = [page.locator(".ligne").nth(0), page.locator(".ligne").nth(1)];
  await premiere.focus();
  await expect(carte).toHaveAttribute("data-survol", (await premiere.getAttribute("data-id"))!);
  await page.keyboard.press("ArrowDown");
  await expect(deuxieme).toBeFocused();
  await expect(carte).toHaveAttribute("data-survol", (await deuxieme.getAttribute("data-id"))!);
  await page.keyboard.press("ArrowUp");
  await expect(premiere).toBeFocused();
  await expect(carte).toHaveAttribute("data-survol", (await premiere.getAttribute("data-id"))!);
  await premiere.evaluate((el) => (el as HTMLElement).blur());
  await expect(carte).not.toHaveAttribute("data-survol", /./);
  await expect(fleche).toBeHidden();

  // 4. Le clic garde son effet : la parcelle survolée puis cliquée a sa ligne sélectionnée et sa fiche ouverte.
  await page.mouse.click(px, py);
  await expect(page.locator(`.ligne[data-id="${id}"]`)).toHaveAttribute("aria-selected", "true");
  await expect(page.getByTestId("fiche")).toBeVisible();

  // 5. Parcelle sélectionnée sortie de la vue (carte glissée de toute la largeur de la partie libre vers la gauche, la
  // parcelle passe sous la liste) : une flèche-bouton au bord, un clic ramène la carte sur elle, au centre de la
  // partie libre ; plus de flèche ensuite. La souris est lâchée sur la carte : lâchée au-dessus d'un panneau, MapLibre
  // (5.24, ui/handler/mouse.ts : mouseup écouté sur la carte seule) ne clôt le glissement qu'au mouvement suivant.
  await expect(carte).toHaveAttribute("data-repos", "oui");
  await expect(fleche, "parcelle sélectionnée visible : pas de flèche").toBeHidden();
  const libreFiche = await partieLibre(carte);
  const cy = libreFiche.y + libreFiche.hauteur / 2;
  await page.mouse.move(libreFiche.x + libreFiche.largeur - 20, cy);
  await expect(page.getByTestId("infobulle-carte")).toBeVisible();
  await page.mouse.down();
  await page.mouse.move(libreFiche.x + 20, cy, { steps: 12 });
  await page.mouse.up();
  await expect(carte).toHaveAttribute("data-repos", "oui");
  // L'infobulle ne reste pas figée là où le glissement a commencé (MapLibre ne signale pas la souris pendant).
  await expect(page.getByTestId("infobulle-carte")).toBeHidden();
  await expect(fleche).toBeVisible();
  await expect(fleche).toHaveAttribute("data-vers", "selection");
  await expect(fleche).toHaveAccessibleName("Revenir à la parcelle sélectionnée");
  await page.screenshot({ path: info.outputPath("fleche-selection.png") });
  await fleche.click();
  await expect(fleche).toBeHidden();
  await expect(carte).toHaveAttribute("data-repos", "oui");
  const [sx, sy] = await versEcran(carte, cible!.p[2], cible!.p[3]);
  const libreApres = await partieLibre(carte);
  const ecartCentre = Math.hypot(sx - (libreApres.x + libreApres.largeur / 2), sy - (libreApres.y + libreApres.hauteur / 2));
  expect(ecartCentre, "parcelle sélectionnée au centre de la partie libre").toBeLessThan(4);
  await expect(page.getByTestId("fiche")).toBeVisible();
});

// Fond IGN incomplet (le 12/12/2026, des tuiles du serveur WMTS restaient sans réponse) : une tuile ne répond jamais.
// La carte montre quand même le résultat et réagit au survol ; elle n'attend pas que tout le fond soit arrivé.
test("fond de carte incomplet : une tuile IGN sans réponse ne bloque ni le résultat ni le survol", async ({ page }, info) => {
  let bloquee = false;
  await page.route("https://data.geopf.fr/**", (r) => {
    if (!bloquee) {
      bloquee = true; // première tuile demandée : laissée sans réponse, comme celles du serveur IGN
      return;
    }
    return r.fulfill({ contentType: "image/png", body: FOND });
  });
  await seConnecter(page);
  await attendreListe(page);
  const carte = page.getByTestId("carte");
  await expect(carte, "carte démarrée (centre noté)").toHaveAttribute("data-centre", /\d/);
  expect(bloquee, "une tuile est bien restée sans réponse").toBe(true);
  await expect(page.locator(".chargement-carte")).toHaveCount(0, { timeout: 60_000 });
  const ligne = page.locator(".ligne").first();
  await ligne.hover();
  await expect(carte).toHaveAttribute("data-survol", (await ligne.getAttribute("data-id"))!);
  await expect(carte, "le fond reste incomplet").toHaveAttribute("data-repos", "non");
  await page.screenshot({ path: info.outputPath("fond-incomplet.png") });
});
