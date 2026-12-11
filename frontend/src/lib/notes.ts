// Échelle de couleur de la note : la seule couleur de l'interface, partagée par la carte (tuiles et points), la
// légende, la liste, la fiche et la fiche PDF. Classes séquentielles ColorBrewer YlGnBu (lisibles par les
// daltoniens, https://colorbrewer2.org) : plus la note est haute, plus la teinte est foncée.
//
// Deux échelles :
// - ABSOLUE : cinq classes fixes de 20 points (0-20 … 80-100) ;
// - RELATIVE AU RÉSULTAT : classes par quantiles des notes de la recherche courante, bornes réelles. Choisie par
//   défaut quand les notes sont resserrées (sur Tours, les 436 parcelles du scénario de référence tiennent entre
//   93 et 100 : l'échelle absolue les peint toutes du même bleu).

export type ModeEchelle = "relative" | "absolue";

export interface ClasseNote {
  /** Note minimale de la classe (incluse) : seuil de couleur. */
  min: number;
  /** Note maximale : 100 en absolu, plus haute note réelle de la classe en relatif. */
  max: number;
  couleur: string;
  /** Parcelles du résultat dans la classe (absent sans résultat). */
  effectif?: number;
}

export interface Echelle {
  mode: ModeEchelle;
  /** Classes de la plus basse à la plus haute. */
  classes: ClasseNote[];
}

/** ColorBrewer YlGnBu, de 1 à 5 classes (2 classes : extrêmes de la gamme à 3). */
const PALETTES: Record<number, string[]> = {
  1: ["#253494"],
  2: ["#edf8b1", "#2c7fb8"],
  3: ["#edf8b1", "#7fcdbb", "#2c7fb8"],
  4: ["#ffffcc", "#a1dab4", "#41b6c4", "#225ea8"],
  5: ["#ffffcc", "#a1dab4", "#41b6c4", "#2c7fb8", "#253494"],
};
const NB_CLASSES = 5;
/** Largeur d'une classe absolue : en dessous, l'échelle absolue ne départage plus 80 % du résultat. */
const LARGEUR_ABSOLUE = 20;

const CLASSES_NOTE: ClasseNote[] = PALETTES[NB_CLASSES].map((couleur, i) => ({
  min: i * LARGEUR_ABSOLUE,
  max: (i + 1) * LARGEUR_ABSOLUE,
  couleur,
}));
export const ECHELLE_ABSOLUE: Echelle = { mode: "absolue", classes: CLASSES_NOTE };

function triees(notes: number[]): number[] {
  return [...notes].sort((a, b) => a - b);
}

/** Note au rang p (0-1) des notes triées, sans interpolation (une note qui existe). */
function quantile(t: number[], p: number): number {
  return t[Math.min(t.length - 1, Math.floor(p * t.length))];
}

/**
 * Notes resserrées : 80 % du résultat (du 10e au 90e centile) tiennent dans moins d'une classe absolue (20 points).
 * L'échelle absolue n'y montrerait qu'une ou deux couleurs.
 */
function notesResserrees(notes: number[]): boolean {
  if (notes.length < 2) return false;
  const t = triees(notes);
  return t[0] !== t[t.length - 1] && quantile(t, 0.9) - quantile(t, 0.1) < LARGEUR_ABSOLUE;
}

/** Effectif de chaque classe (notes triées). */
function avecEffectifs(classes: ClasseNote[], t: number[]): ClasseNote[] {
  return classes.map((c, i) => {
    const suivant = classes[i + 1]?.min ?? Infinity;
    const effectif = t.filter((n) => (i === 0 || n >= c.min) && n < suivant).length;
    return { ...c, effectif };
  });
}

/**
 * Classes par quantiles des notes du résultat (au plus 5, moins s'il y a moins de notes distinctes) ; bornes RÉELLES :
 * plus basse et plus haute note présentes dans chaque classe. Des notes égales restent dans la même classe.
 * Null sans au moins deux notes distinctes.
 */
function echelleRelative(notes: number[]): Echelle | null {
  const t = triees(notes);
  if (t.length < 2 || t[0] === t[t.length - 1]) return null;
  const seuils = [t[0]];
  for (let i = 1; i < NB_CLASSES; i++) {
    const s = quantile(t, i / NB_CLASSES);
    if (s > seuils[seuils.length - 1]) seuils.push(s);
  }
  const palette = PALETTES[seuils.length];
  const classes = seuils.map((min, i) => {
    const suivant = seuils[i + 1] ?? Infinity;
    const dedans = t.filter((n) => n >= min && n < suivant);
    return { min, max: dedans[dedans.length - 1], couleur: palette[i], effectif: dedans.length };
  });
  return { mode: "relative", classes };
}

/** Échelle à appliquer : le choix de l'utilisateur, sinon relative quand les notes sont resserrées. */
export function echelleDuResultat(notes: number[] | null, choix: ModeEchelle | null): Echelle {
  const liste = notes ?? [];
  const mode = choix ?? (notesResserrees(liste) ? "relative" : "absolue");
  const relative = mode === "relative" ? echelleRelative(liste) : null;
  if (relative) return relative;
  return liste.length ? { mode: "absolue", classes: avecEffectifs(CLASSES_NOTE, triees(liste)) } : ECHELLE_ABSOLUE;
}

function classeDe(note: number, echelle: Echelle = ECHELLE_ABSOLUE): ClasseNote {
  const c = echelle.classes;
  for (let i = c.length - 1; i > 0; i--) if (note >= c[i].min) return c[i];
  return c[0];
}

export function couleurNote(note: number, echelle: Echelle = ECHELLE_ABSOLUE): string {
  return classeDe(note, echelle).couleur;
}

/** Texte lisible sur une couleur de classe : blanc sur les teintes foncées (luminance relative WCAG < 0,3). */
export function texteSurCouleur(couleur: string): string {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(couleur.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.3 ? "#ffffff" : "#1c1c1a";
}

/** Expression MapLibre « step » équivalente à couleurNote, appliquée à une valeur numérique. */
export function expressionCouleur(echelle: Echelle, valeur: unknown): unknown[] {
  const e: unknown[] = ["step", valeur, echelle.classes[0].couleur];
  for (const c of echelle.classes.slice(1)) e.push(c.min, c.couleur);
  return e;
}

const note1 = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 });

/** Bornes d'une classe : « 99,6 – 100 », ou la seule note de la classe (« 100 »). */
export function bornes(c: ClasseNote): string {
  return c.min === c.max ? note1.format(c.min) : `${note1.format(c.min)} – ${note1.format(c.max)}`;
}

/** Échelle pour l'API (fiche PDF) : « min-max » par classe, séparés par « ; » (« 93.4-97.8;97.9-100 »). */
export function echelleVersParametre(echelle: Echelle): string | null {
  return echelle.mode === "relative" ? echelle.classes.map((c) => `${c.min}-${c.max}`).join(";") : null;
}
