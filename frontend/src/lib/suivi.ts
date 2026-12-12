// Suivi des parcelles (lot 5) : statut à voir / visitée / écartée et note libre, propres à chaque utilisateur.

import { lireJson, appel } from "./api";
import type { FiltreSuivi, StatutSuivi, Suivi } from "./types";

export const STATUTS: { code: StatutSuivi; libelle: string; court: string }[] = [
  { code: "a_voir", libelle: "À voir", court: "à voir" },
  { code: "visitee", libelle: "Visitée", court: "visitée" },
  { code: "ecartee", libelle: "Écartée", court: "écartée" },
];

export const FILTRES_SUIVI: { code: FiltreSuivi; libelle: string }[] = [...STATUTS.map((s) => ({ code: s.code as FiltreSuivi, libelle: s.libelle })), { code: "aucun", libelle: "Non suivie" }];

export function libelleStatut(s: StatutSuivi): string {
  return STATUTS.find((x) => x.code === s)?.libelle ?? s;
}

/** `action` : identifiant du geste (nouvelleAction) ; l'API ne compte qu'une modification effective. */
export function poserSuivi(id: string, statut: StatutSuivi, note_libre: string, action?: string): Promise<Suivi> {
  return lireJson<Suivi>(`/suivi/${encodeURIComponent(id)}`, { method: "PUT", json: { statut, note_libre }, action });
}

export async function retirerSuivi(id: string, action?: string): Promise<void> {
  await appel(`/suivi/${encodeURIComponent(id)}`, { method: "DELETE", action });
}
