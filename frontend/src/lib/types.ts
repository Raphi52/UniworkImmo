// Contrat de l'API du lot 2 (backend/app/schemas.py, publié dans /openapi.json). Seuls les champs lus ici.

export type Etat3 = "present" | "absent" | "inconnu";
export type StatutSuivi = "a_voir" | "visitee" | "ecartee";
export type FiltreSuivi = StatutSuivi | "aucun";
export type Mode = "strict" | "exploration";

export interface Moi {
  identifiant: string;
  role: "admin" | "utilisateur";
}

export interface Commune {
  code_insee: string;
  nom: string;
  code_epci: string | null;
  parcelles: number;
  emprise: [number, number, number, number] | null;
}

export interface Poids {
  surface_utile: number;
  absence_bati: number;
  risques: number;
  forme: number;
  marche: number;
  penalite_inconnu: number;
}

export interface FiltreContrainte {
  type: "zone_risque" | "servitude" | "prescription";
  categorie: string;
  niveaux?: string[] | null;
  presence: "exclure" | "exiger";
  seuil: "contact" | "recouvrement";
}

export interface Filtres {
  communes: string[];
  surface?: { min_m2: number | null; max_m2: number | null } | null;
  zonage?: {
    familles: ("U" | "AU" | "A" | "N")[];
    sous_zones: string[];
    mode: "intersection" | "couverture";
    couverture_min_pct: number;
  } | null;
  bati?: "sans" | "avec" | null;
  contraintes: FiltreContrainte[];
  ventes?: "avec" | "sans" | null;
  mode: Mode;
  poids?: Poids | null;
  suivi?: FiltreSuivi[];
}

export interface ZonePart {
  libelle: string | null;
  /** Libellé long du PLU (Géoportail de l'urbanisme), quand la source le donne. */
  libelong?: string | null;
  famille: string;
  part_pct: number;
}

export interface Ligne {
  id: string;
  code_insee: string;
  commune: string;
  section: string | null;
  numero: string | null;
  contenance_m2: number | null;
  surface_geom_m2: number | null;
  zonage: Etat3;
  surface_u_au_m2: number | null;
  part_u_au_pct: number | null;
  zones: ZonePart[];
  bati: Etat3;
  bati_emprise_pct: number | null;
  risque_inondation: Etat3;
  risque_niveaux: string | null;
  ventes: number | null;
  note: number;
  lon: number;
  lat: number;
  avertissements: string[];
}

export interface VersionDonnees {
  donnees: string;
  versions_sources: number;
  dernier_import: string | null;
  poids_version: string;
  poids_empreinte: string;
}

export interface PoidsSortie {
  version: string;
  empreinte: string;
  ponderations: Record<string, number>;
  penalite_inconnu: number;
}

export interface ReponseRecherche {
  total: number;
  page: number;
  taille: number;
  pages: number;
  tri: string;
  mode: Mode;
  tolerance_couverture_pct: number;
  resultats: Ligne[];
  version: VersionDonnees;
  poids: PoidsSortie;
  couverture: { code_insee: string; nom: string; criteres: Record<string, "connu" | "INCONNU">; couches_non_a_jour: string[] }[];
  avertissements: string[];
  suivis: Record<string, Suivi>;
}

/** Suivi d'une parcelle par l'utilisateur connecté (lot 5). */
export interface Suivi {
  parcelle_id: string;
  statut: StatutSuivi;
  note_libre: string;
  cree_le: string;
  modifie_le: string;
}

export interface SuiviCarte extends Suivi {
  commune: string | null;
  section: string | null;
  numero: string | null;
  note: number | null;
  lon: number | null;
  lat: number | null;
}

export interface RechercheEnregistree {
  id: number;
  nom: string;
  filtres: Filtres & { references?: string[]; emprise?: unknown };
  cree_le: string;
  modifie_le: string;
  derniere_visite: string;
  total: number;
  nouveaux: number;
  publications: { couche: string; source: string; publie_le: string; communes: number }[];
}

export interface Visite {
  recherche: RechercheEnregistree;
  nouveaux_ids: string[];
}

export interface LigneProche extends Ligne {
  distance_m: number;
}

export interface ReponseProches {
  origine: [number, number];
  rayon_m: number;
  total: number;
  limite: number;
  tri: string;
  resultats: LigneProche[];
  suivis: Record<string, Suivi>;
  poids: PoidsSortie;
  avertissements: string[];
}

export type Point = [id: string, note: number, lon: number, lat: number];

export interface ReponsePoints {
  total: number;
  limite: number;
  tri: string;
  poids: PoidsSortie;
  points: Point[];
}

export interface ZoneFiche {
  libelle: string | null;
  libelong: string | null;
  famille: string;
  typezone: string | null;
  intersection_m2: number;
  part_pct: number;
  etat: "recouvrement" | "contact";
  reglement: string | null;
  url_reglement: string | null;
  date_validation: string | null;
  document: { id: string | null; type_document: string | null; titre: string | null; url: string | null; date_version: string | null } | null;
}

export interface ContrainteFiche {
  type: "zone_risque" | "servitude" | "prescription";
  categorie: string;
  niveau: string | null;
  libelle: string | null;
  intersection_m2: number | null;
  part_pct: number | null;
  longueur_m: number | null;
  etat: "recouvrement" | "contact" | "traverse" | "ponctuel";
  date_source: string | null;
}

export interface LigneNote {
  critere: string;
  etat: string | null;
  valeur: number | null;
  unite: string | null;
  score: number | null;
  ponderation: number | null;
  points: number | null;
  libelle: string;
  source: string;
  date: string | null;
}

export interface Fiche {
  id: string;
  verdict: [string, string, string];
  reference: { code_insee: string; commune: string; prefixe: string | null; section: string | null; numero: string | null };
  surfaces: { contenance_m2: number | null; surface_geom_m2: number | null; surface_u_au_m2: number | null; part_u_au_pct: number | null };
  zones: ZoneFiche[];
  risques: ContrainteFiche[];
  servitudes: ContrainteFiche[];
  prescriptions: ContrainteFiche[];
  bati: {
    etat: Etat3;
    emprise_pct: number | null;
    batiments: { origine: string; nature: string | null; intersection_m2: number; part_pct: number; etat: string; date_source: string | null }[];
  };
  ventes: {
    etat: "connu" | "inconnu";
    mutations: {
      mutation_id: string;
      date: string;
      nature: string;
      valeur_fonciere: number | null;
      nb_parcelles: number;
      qualite_lien: string;
      surface_terrain_m2: number | null;
      prix_m2_terrain: number | null;
      types_locaux: string[];
      avertissement: string | null;
    }[];
  };
  note: { valeur: number; poids_version: string; calcule_le: string | null; detail: LigneNote[] } | null;
  centre: [number, number];
  version: VersionDonnees;
  suivi: Suivi | null;
}

export interface CoucheCouverture {
  couche: string;
  source: string | null;
  statut: "a_jour" | "version_precedente" | "INCONNU" | "manquante";
  millesime: string | null;
  publie_le: string | null;
  dernier_essai_etat: string | null;
  dernier_essai_le: string | null;
  erreur: string | null;
}

export interface CouvertureCommune {
  code_insee: string;
  nom: string;
  complete: boolean;
  criteres: Record<string, "connu" | "INCONNU">;
  couches: CoucheCouverture[];
}
