// Échelle de couleur de la note : la seule couleur de l'interface, partagée par la carte, la légende,
// la liste et la fiche. Cinq classes séquentielles (ColorBrewer YlGnBu, lisible par les daltoniens) :
// plus la note est haute, plus la teinte est foncée.

export const CLASSES_NOTE: { min: number; max: number; couleur: string }[] = [
  { min: 0, max: 20, couleur: "#ffffcc" },
  { min: 20, max: 40, couleur: "#a1dab4" },
  { min: 40, max: 60, couleur: "#41b6c4" },
  { min: 60, max: 80, couleur: "#2c7fb8" },
  { min: 80, max: 100, couleur: "#253494" },
];

export function couleurNote(note: number): string {
  for (let i = CLASSES_NOTE.length - 1; i >= 0; i--) {
    if (note >= CLASSES_NOTE[i].min) return CLASSES_NOTE[i].couleur;
  }
  return CLASSES_NOTE[0].couleur;
}

/** Texte lisible sur la pastille de couleur (clair sur les deux classes foncées). */
export function texteSurNote(note: number): string {
  return note >= 60 ? "#ffffff" : "#1c1c1a";
}

/** Expression MapLibre « step » équivalente à couleurNote, appliquée à une valeur numérique. */
export function expressionCouleur(valeur: unknown): unknown[] {
  const e: unknown[] = ["step", valeur, CLASSES_NOTE[0].couleur];
  for (const c of CLASSES_NOTE.slice(1)) e.push(c.min, c.couleur);
  return e;
}
