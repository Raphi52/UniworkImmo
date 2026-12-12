// Tableau de bord des usages (administrateurs) : contrats de l'API (backend/app/schemas.py), état de l'écran tenu dans
// l'URL (période et filtres : conservés au retour d'une fiche, au rechargement, d'un onglet à l'autre), appels et mise
// en forme. Jours civils et heures en Europe/Paris, comme l'API (backend/app/indicateurs.py).

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { lireJson } from "./api";

// --- contrats de l'API -----------------------------------------------------------------------------------------------

export type Fonction = "recherche" | "carte" | "fiches" | "recherches_enregistrees" | "suivi" | "exports";
export type TypeMetier =
  | "search_run"
  | "map_select"
  | "fiche_open"
  | "saved_create"
  | "saved_open"
  | "follow_change"
  | "pdf_created"
  | "list_export";
export type Segment = "inactif" | "occasionnel" | "regulier" | "frequent";
export type StatutCompte = "en_attente" | "actif" | "suspendu";

export interface PeriodeSortie {
  du: string;
  au: string;
  jours: number;
}

export interface Couverture {
  statut: "complete" | "incomplete" | "indisponible";
  debut_collecte: string | null;
  part_couverte: number;
  pertes: number;
}

export interface Cadre {
  periode: PeriodeSortie;
  periode_precedente: PeriodeSortie;
  fuseau: "Europe/Paris";
  fraicheur: { calcule_le: string; dernier_evenement_le: string | null };
  couverture: Couverture;
  couverture_precedente: Couverture;
  comparaison: boolean;
  comparaison_motif: string | null;
}

export interface Evolution {
  disponible: boolean;
  precedent: number | null;
  difference: number | null;
  variation: number | null;
  libelle: "Nouveau" | "Aucun usage" | null;
}

export interface Adoption {
  actifs: number;
  eligibles: number;
  taux: number | null;
  evolution: Evolution;
}

export interface Mesure {
  valeur: number | null;
  evolution: Evolution;
}

export interface FenetreActifs {
  jours: number;
  du: string;
  au: string;
  actifs: number;
}

export interface Recherches {
  executees: number;
  vides: number;
  taux_vides: number | null;
}

export interface ResumeUsage {
  cadre: Cadre;
  clients: Adoption;
  utilisateurs: Adoption;
  utilisateurs_actifs: number;
  jours_actifs_moyens: Mesure;
  sessions: Mesure;
  actions: Mesure;
  connexions: Mesure;
  fenetres: FenetreActifs[];
  segments: { jours: number; du: string; au: string; comptes: Record<Segment, number>; dont_recents: Record<Segment, number> };
  invitations_en_attente: number;
  sans_premiere_action: number;
  a_accompagner: number;
  recherches: Recherches;
}

export interface PointSerie {
  du: string;
  au: string;
  jours: number;
  actifs: number;
  actions: number;
  sessions: number;
}

export interface SerieUsage {
  cadre: Cadre;
  pas: "jour" | "semaine";
  points: PointSerie[];
}

export interface FonctionUsage {
  fonction: Fonction;
  libelle: string;
  volume: number;
  part: number | null;
  utilisateurs: number;
  derniere_utilisation: string | null;
  evolution: Evolution;
  types: { type: TypeMetier; volume: number; utilisateurs: number }[];
}

export interface FonctionsUsage {
  cadre: Cadre;
  total_actions: number;
  actions_filtrees: number;
  fonctions: FonctionUsage[];
  dominante: Fonction[];
  connexions: number;
  recherches: Recherches;
}

export interface ClientUsage {
  id: number;
  libelle: string;
  statut: "actif" | "suspendu";
  comptes: number;
  eligibles: number;
  actifs: number;
  jours_actifs: number;
  sessions: number;
  actions: number;
  fonction_dominante: Fonction[];
  dernier_usage: string | null;
  invitations_en_attente: number;
  a_accompagner: number;
  historique_incomplet: boolean;
}

export interface UtilisateurUsage {
  id: number;
  identifiant: string;
  email: string | null;
  client_id: number | null;
  client: string;
  statut: StatutCompte;
  recent: boolean;
  historique_incomplet: boolean;
  actions: number;
  jours_actifs: number;
  sessions: number;
  segment: Segment | null;
  fonction_dominante: Fonction[];
  dernier_usage: string | null;
  a_accompagner: boolean;
}

export interface Page<T> {
  cadre: Cadre;
  total: number;
  page: number;
  taille: number;
  elements: T[];
}

// --- libellés --------------------------------------------------------------------------------------------------------

/** Fonctions et événements qui les composent (backend/app/usage.py, FONCTIONS), dans l'ordre de l'API. */
export const FONCTIONS: { id: Fonction; libelle: string; types: TypeMetier[] }[] = [
  { id: "recherche", libelle: "Recherche", types: ["search_run"] },
  { id: "carte", libelle: "Carte", types: ["map_select"] },
  { id: "fiches", libelle: "Fiches", types: ["fiche_open"] },
  { id: "recherches_enregistrees", libelle: "Recherches enregistrées", types: ["saved_create", "saved_open"] },
  { id: "suivi", libelle: "Suivi", types: ["follow_change"] },
  { id: "exports", libelle: "Exports", types: ["pdf_created", "list_export"] },
];

export const LIBELLES_TYPES: Record<TypeMetier, string> = {
  search_run: "Recherches lancées",
  map_select: "Parcelles choisies sur la carte",
  fiche_open: "Fiches ouvertes",
  saved_create: "Recherches enregistrées créées",
  saved_open: "Recherches enregistrées rouvertes",
  follow_change: "Changements de suivi",
  pdf_created: "Fiches PDF créées",
  list_export: "Exports de listes",
};

export const SEGMENTS: { id: Segment; libelle: string; jours: string }[] = [
  { id: "inactif", libelle: "Inactif", jours: "0 jour" },
  { id: "occasionnel", libelle: "Occasionnel", jours: "1 à 3 jours" },
  { id: "regulier", libelle: "Régulier", jours: "4 à 11 jours" },
  { id: "frequent", libelle: "Fréquent", jours: "12 jours ou plus" },
];

export const STATUTS: { id: StatutCompte; libelle: string }[] = [
  { id: "actif", libelle: "Actif" },
  { id: "en_attente", libelle: "Invitation non acceptée" },
  { id: "suspendu", libelle: "Suspendu" },
];

export const libelleFonction = (f: string) => FONCTIONS.find((x) => x.id === f)?.libelle ?? LIBELLES_TYPES[f as TypeMetier] ?? f;
export const libelleSegment = (s: Segment | null) => (s ? (SEGMENTS.find((x) => x.id === s)?.libelle ?? s) : "—");
export const libelleStatut = (s: StatutCompte) => STATUTS.find((x) => x.id === s)?.libelle ?? s;
/** Usage dominant : fonctions ex æquo séparées par « et » ; aucune action : « Aucun ». */
export const dominante = (fs: Fonction[]) => (fs.length ? fs.map(libelleFonction).join(" et ") : "Aucun");

// --- état de l'écran dans l'URL --------------------------------------------------------------------------------------

export type Preset = "aujourdhui" | "7" | "28" | "90" | "perso";

export const PRESETS: { id: Preset; libelle: string }[] = [
  { id: "aujourdhui", libelle: "Aujourd’hui" },
  { id: "7", libelle: "7 jours" },
  { id: "28", libelle: "28 jours" },
  { id: "90", libelle: "90 jours" },
  { id: "perso", libelle: "Personnalisé" },
];

export interface EtatAdmin {
  periode: Preset;
  du: string | null; // intervalle personnalisé seulement (AAAA-MM-JJ)
  au: string | null;
  client: number | null;
  utilisateur: number | null;
  statut: StatutCompte | null;
  frequence: Segment | null;
  action: Fonction | TypeMetier | null;
}

export const ETAT_DEFAUT: EtatAdmin = {
  periode: "28",
  du: null,
  au: null,
  client: null,
  utilisateur: null,
  statut: null,
  frequence: null,
  action: null,
};

/** Clés des filtres (hors période), dans l'ordre des puces. */
export const FILTRES = ["client", "utilisateur", "statut", "frequence", "action"] as const;
export type CleFiltre = (typeof FILTRES)[number];

const JOUR = /^\d{4}-\d{2}-\d{2}$/;
const ACTIONS: readonly string[] = [...FONCTIONS.map((f) => f.id), ...Object.keys(LIBELLES_TYPES)];

function entier(v: string | null): number | null {
  return v && /^[1-9]\d{0,9}$/.test(v) ? Number(v) : null;
}

function parmi<T extends string>(v: string | null, valeurs: readonly T[]): T | null {
  return v !== null && (valeurs as readonly string[]).includes(v) ? (v as T) : null;
}

/** État lu dans l'URL ; une valeur inconnue est ignorée (lien ancien ou modifié à la main). */
export function lireEtat(p: URLSearchParams): EtatAdmin {
  const du = JOUR.test(p.get("du") ?? "") ? p.get("du") : null;
  const au = JOUR.test(p.get("au") ?? "") ? p.get("au") : null;
  let periode = parmi(p.get("periode"), PRESETS.map((x) => x.id)) ?? "28";
  if (periode === "perso" && !(du && au)) periode = "28";
  return {
    periode,
    du: periode === "perso" ? du : null,
    au: periode === "perso" ? au : null,
    client: entier(p.get("client")),
    utilisateur: entier(p.get("utilisateur")),
    statut: parmi(p.get("statut"), STATUTS.map((s) => s.id)),
    frequence: parmi(p.get("frequence"), SEGMENTS.map((s) => s.id)),
    action: parmi(p.get("action"), ACTIONS) as EtatAdmin["action"],
  };
}

/** Paramètres d'URL de l'état ; la période par défaut (28 jours) et les filtres vides n'y figurent pas. */
export function ecrireEtat(e: EtatAdmin): string {
  const p = new URLSearchParams();
  if (e.periode !== "28") p.set("periode", e.periode);
  if (e.periode === "perso" && e.du && e.au) {
    p.set("du", e.du);
    p.set("au", e.au);
  }
  for (const cle of FILTRES) {
    const v = e[cle];
    if (v !== null) p.set(cle, String(v));
  }
  return p.toString();
}

/** Lien vers une page du tableau de bord qui garde la période et les filtres (onglets, fiches). */
export function lienAdmin(chemin: string, e: EtatAdmin): string {
  const q = ecrireEtat(e);
  return q ? `${chemin}?${q}` : chemin;
}

export const filtresActifs = (e: EtatAdmin, cles: readonly CleFiltre[] = FILTRES) => cles.filter((c) => e[c] !== null);

/** Remise à zéro des filtres (la période reste). */
export const SANS_FILTRE: Pick<EtatAdmin, CleFiltre> = { client: null, utilisateur: null, statut: null, frequence: null, action: null };

/**
 * État de l'écran lu dans l'URL, et `changer` qui le réécrit (remplacement : un filtre ne crée pas d'entrée
 * d'historique ; le retour d'une fiche ramène l'URL complète). À rendre sous un <Suspense> (useSearchParams).
 */
export function useEtatAdmin(): { etat: EtatAdmin; changer: (modif: Partial<EtatAdmin>) => void } {
  const params = useSearchParams();
  const router = useRouter();
  const chemin = usePathname();
  const cle = params.toString();
  const etat = useMemo(() => lireEtat(new URLSearchParams(cle)), [cle]);
  const changer = useCallback(
    (modif: Partial<EtatAdmin>) => router.replace(lienAdmin(chemin, { ...etat, ...modif }), { scroll: false }),
    [router, chemin, etat],
  );
  return { etat, changer };
}

// --- période ---------------------------------------------------------------------------------------------------------

const JOUR_PARIS = new Intl.DateTimeFormat("en-CA", { timeZone: "Europe/Paris", year: "numeric", month: "2-digit", day: "2-digit" });

/** Date civile du jour à Paris (AAAA-MM-JJ), comme `jour_local` de l'API. */
export const aujourdHuiParis = () => JOUR_PARIS.format(new Date());

export function decalerJour(jour: string, n: number): string {
  const d = new Date(`${jour}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

/** Bornes envoyées à l'API ; 28 jours : aucune borne, l'API prend les 28 derniers jours complets. */
export function bornes(e: EtatAdmin): { du: string; au: string } | null {
  const aujourdHui = aujourdHuiParis();
  if (e.periode === "aujourdhui") return { du: aujourdHui, au: aujourdHui };
  if (e.periode === "perso" && e.du && e.au) return { du: e.du, au: e.au };
  if (e.periode === "7" || e.periode === "90") {
    const hier = decalerJour(aujourdHui, -1);
    return { du: decalerJour(hier, 1 - Number(e.periode)), au: hier };
  }
  return null;
}

type Portee = "periode" | "client" | "utilisateur" | "action" | "statut" | "frequence";

/** Requête de l'API pour l'état : période et les filtres demandés (chaque route n'en accepte qu'une partie). */
export function requete(e: EtatAdmin, portee: readonly Portee[], extra: Record<string, string | number> = {}): string {
  const p = new URLSearchParams();
  const b = portee.includes("periode") ? bornes(e) : null;
  if (b) {
    p.set("from", b.du);
    p.set("to", b.au);
  }
  if (portee.includes("client") && e.client !== null) p.set("client_id", String(e.client));
  if (portee.includes("utilisateur") && e.utilisateur !== null) p.set("user_id", String(e.utilisateur));
  if (portee.includes("action") && e.action !== null) p.set("feature", e.action);
  if (portee.includes("statut") && e.statut !== null) p.set("statut", e.statut);
  if (portee.includes("frequence") && e.frequence !== null) p.set("segment", e.frequence);
  for (const [k, v] of Object.entries(extra)) p.set(k, String(v));
  const q = p.toString();
  return q ? `?${q}` : "";
}

/** Filtres admis par les lectures agrégées (résumé, courbe, fonctions, clients). */
export const PORTEE_AGREGATS: readonly Portee[] = ["periode", "client", "utilisateur", "action"];
/** Liste des comptes : tous les filtres, statut et fréquence compris. */
export const PORTEE_COMPTES: readonly Portee[] = [...PORTEE_AGREGATS, "statut", "frequence"];

// --- lectures --------------------------------------------------------------------------------------------------------

export interface Lecture<T> {
  donnees: T | null;
  /** Vrai tant que la réponse du chemin demandé n'est pas arrivée (les données affichées sont alors les précédentes). */
  chargement: boolean;
  erreur: string | null;
  reessayer: () => void;
}

/**
 * Lecture GET d'un chemin de l'API, relancée quand le chemin change. Les données de l'ancien chemin restent affichées
 * pendant le chargement du nouveau (la page ne clignote pas à chaque filtre) ; une réponse dépassée est ignorée.
 * `chemin` null : rien à lire.
 */
export function useLecture<T>(chemin: string | null): Lecture<T> {
  const [etat, setEtat] = useState<{ chemin: string | null; donnees: T | null; erreur: string | null }>({ chemin: null, donnees: null, erreur: null });
  const [essai, setEssai] = useState(0);
  useEffect(() => {
    if (chemin === null) return;
    const ctrl = new AbortController();
    lireJson<T>(chemin, { signal: ctrl.signal }).then(
      (donnees) => setEtat({ chemin, donnees, erreur: null }),
      (e: Error) => {
        if (e.name !== "AbortError") setEtat((x) => ({ chemin, donnees: x.donnees, erreur: e.message }));
      },
    );
    return () => ctrl.abort();
  }, [chemin, essai]);
  return {
    donnees: etat.donnees,
    chargement: chemin !== null && etat.chemin !== chemin,
    erreur: etat.chemin === chemin ? etat.erreur : null,
    reessayer: () => setEssai((x) => x + 1),
  };
}

// --- mise en forme ---------------------------------------------------------------------------------------------------

const entierFr = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
const dixiemeFr = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 });
const HEURE_PARIS = new Intl.DateTimeFormat("fr-FR", {
  timeZone: "Europe/Paris",
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export const nombreFr = (x: number | null | undefined) => (x == null ? "—" : entierFr.format(x));
export const dixieme = (x: number | null | undefined) => (x == null ? "—" : dixiemeFr.format(x));
export const pourcent = (x: number | null | undefined) => (x == null ? "—" : `${dixiemeFr.format(x * 100)} %`);
const signe = (x: number) => (x > 0 ? "+" : x < 0 ? "−" : "");

/** « 14/11/2026 » pour un jour AAAA-MM-JJ ; « 14/11 » en court. */
export function jourFr(jour: string, court = false): string {
  const [a, m, j] = jour.split("-");
  return court ? `${j}/${m}` : `${j}/${m}/${a}`;
}

/** Instant ISO rendu à l'heure de Paris : « 11/12/2026 17:07 ». */
export const heureParis = (x: string | null | undefined) => (x ? HEURE_PARIS.format(new Date(x)).replace(",", "") : "—");

/** Dernier usage relatif au jour présent (Paris) : « Aujourd’hui », « Hier », « Il y a 9 jours » ; absent : « Jamais ». */
export function depuis(x: string | null): string {
  if (!x) return "Jamais";
  const jours = Math.round(
    (Date.parse(`${aujourdHuiParis()}T00:00:00Z`) - Date.parse(`${JOUR_PARIS.format(new Date(x))}T00:00:00Z`)) / 86_400_000,
  );
  if (jours <= 0) return "Aujourd’hui";
  if (jours === 1) return "Hier";
  return `Il y a ${jours} jours`;
}

/**
 * Évolution face à la période précédente de même durée. `unite` : écart en nombre (« +1 client », « −0,5 jour ») ;
 * sans unité : variation en pourcentage (« +12 % »). Référence nulle : « Nouveau » ou « Aucun usage » (API).
 */
export function texteEvolution(e: Evolution, unite?: [string, string]): string {
  if (!e.disponible) return "Comparaison indisponible";
  if (e.libelle) return e.libelle;
  if (unite) {
    const d = e.difference ?? 0;
    if (d === 0) return "Stable";
    return `${signe(d)}${dixiemeFr.format(Math.abs(d))} ${Math.abs(d) >= 2 ? unite[1] : unite[0]}`;
  }
  const v = Math.round((e.variation ?? 0) * 100);
  return v === 0 ? "Stable" : `${signe(v)}${entierFr.format(Math.abs(v))} %`;
}

export const sensEvolution = (e: Evolution): "hausse" | "baisse" | "stable" =>
  !e.disponible || e.difference == null || e.difference === 0 ? "stable" : e.difference > 0 ? "hausse" : "baisse";

/**
 * État des données d'une période : la collecte absente n'est jamais lue comme une absence d'usage ; une absence
 * d'action se dit « Aucune activité » sans filtre, « Aucun résultat pour ces filtres » avec.
 */
export type EtatDonnees = "ok" | "collecte" | "vide" | "filtres";

export function etatDonnees(cadre: Cadre, vide: boolean, filtre: boolean): EtatDonnees {
  if (cadre.couverture.statut === "indisponible") return "collecte";
  if (!vide) return "ok";
  return filtre ? "filtres" : "vide";
}
