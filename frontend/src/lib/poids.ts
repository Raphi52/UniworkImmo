// Poids de la note : cinq pondérations entières qui font toujours 100 (exigé par l'API), plus la pénalité
// d'un critère INCONNU. Bouger un curseur répartit la différence sur les quatre autres, en proportion.

import type { Poids } from "./types";

export const CRITERES = ["surface_utile", "absence_bati", "risques", "forme", "marche"] as const;
export type Critere = (typeof CRITERES)[number];

export const LIBELLES_CRITERES: Record<string, string> = {
  surface_utile: "Surface en zone U ou AU",
  absence_bati: "Absence de bâti",
  risques: "Hors zone inondable",
  forme: "Forme compacte",
  marche: "Ventes de terrain proches",
};

/** Jeu defaut-v1 (backend/scoring/poids/defaut-v1.json) ; remplacé par celui que rend l'API au premier appel. */
export const POIDS_DEFAUT: Poids = {
  surface_utile: 30,
  absence_bati: 25,
  risques: 20,
  forme: 10,
  marche: 15,
  penalite_inconnu: 8,
};

export function memesPoids(a: Poids, b: Poids): boolean {
  return CRITERES.every((c) => a[c] === b[c]) && a.penalite_inconnu === b.penalite_inconnu;
}

/** Fixe `critere` à `valeur` (0-100) et répartit 100 − valeur sur les autres, au prorata, en entiers. */
export function reglerPoids(poids: Poids, critere: Critere, valeur: number): Poids {
  const v = Math.max(0, Math.min(100, Math.round(valeur)));
  const autres = CRITERES.filter((c) => c !== critere);
  const reste = 100 - v;
  const somme = autres.reduce((s, c) => s + poids[c], 0);
  const bruts = autres.map((c) => (somme === 0 ? reste / autres.length : (poids[c] * reste) / somme));
  const entiers = bruts.map(Math.floor);
  let manque = reste - entiers.reduce((s, x) => s + x, 0);
  // Plus forts restes d'abord (à égalité, l'ordre des critères) : la somme fait exactement 100.
  const ordre = bruts.map((b, i) => [b - Math.floor(b), i] as const).sort((x, y) => y[0] - x[0] || x[1] - y[1]);
  for (const [, i] of ordre) {
    if (manque <= 0) break;
    entiers[i] += 1;
    manque -= 1;
  }
  const sortie: Poids = { ...poids, [critere]: v };
  autres.forEach((c, i) => (sortie[c] = entiers[i]));
  return sortie;
}
