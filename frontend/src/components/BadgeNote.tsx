"use client";

import { createContext, useContext, useMemo, useState } from "react";
import { note as formatNote } from "@/lib/format";
import { ECHELLE_ABSOLUE, couleurNote, echelleDuResultat, texteSurCouleur, type Echelle, type ModeEchelle } from "@/lib/notes";
import type { Point } from "@/lib/types";

/** Échelle de couleur de l'écran (celle de la carte), lue par chaque pastille de note de la liste et de la fiche. */
export const EchelleNote = createContext<Echelle>(ECHELLE_ABSOLUE);

/**
 * Échelle du résultat affiché : relative par défaut quand ses notes sont resserrées, absolue sinon ; le choix fait
 * dans la légende vaut ensuite pour toutes les recherches de l'écran.
 */
export function useEchelleDuResultat(points: Point[] | null) {
  const [choix, setChoix] = useState<ModeEchelle | null>(null);
  const echelle = useMemo(() => echelleDuResultat(points?.map((p) => p[1]) ?? null, choix), [points, choix]);
  return { echelle, choisir: setChoix };
}

/** Note sur 100 dans la couleur de sa classe : la même que sur la carte et dans la légende. */
export default function BadgeNote({ note }: { note: number }) {
  const couleur = couleurNote(note, useContext(EchelleNote));
  return (
    <span className="badge-note" style={{ background: couleur, color: texteSurCouleur(couleur) }} aria-label={`Note ${formatNote(note)} sur 100`}>
      {formatNote(note)}
    </span>
  );
}

/**
 * Note d'une ligne de la liste (écran Atlas) : grand chiffre au trait du texte, la couleur de sa classe passe sur
 * le liseré gauche de la ligne. Deux cellules de la grille de .ligne.
 */
export function NoteLigne({ note }: { note: number }) {
  const couleur = couleurNote(note, useContext(EchelleNote));
  return (
    <>
      <span className="lisere-note" style={{ background: couleur }} aria-hidden="true" />
      <span className="note-ligne" aria-label={`Note ${formatNote(note)} sur 100`}>
        {formatNote(note)}
      </span>
    </>
  );
}
