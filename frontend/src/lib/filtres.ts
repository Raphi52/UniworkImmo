// État des filtres dans l'interface, et sa traduction en corps de POST /parcelles/search.

import { nombre } from "./format";
import type { Commune, FiltreContrainte, Filtres, Mode, Poids } from "./types";

export type Famille = "U" | "AU" | "A" | "N";
export const FAMILLES: Famille[] = ["U", "AU", "A", "N"];
/** Niveau de zone inondable en clair (« perimetre » → « périmètre de PPRI »). */
export function libelleNiveau(code: string | null): string {
  const n = NIVEAUX_INONDATION.find((x) => x.code === code);
  return n ? n.court : (code ?? "niveau inconnu");
}

export const NIVEAUX_INONDATION: { code: string; libelle: string; court: string }[] = [
  { code: "frequent", libelle: "Fréquent (TRI)", court: "fréquent" },
  { code: "moyen", libelle: "Moyen (TRI)", court: "moyen" },
  { code: "extreme", libelle: "Extrême (TRI)", court: "extrême" },
  { code: "perimetre", libelle: "Périmètre de PPRI", court: "périmètre de PPRI" },
];

export interface EtatFiltres {
  communes: string[];
  surfaceMin: number | null;
  surfaceMax: number | null;
  familles: Famille[];
  sousZones: string;
  zonageMode: "intersection" | "couverture";
  couvertureMin: number;
  bati: "tous" | "sans" | "avec";
  inondation: "indifferent" | "exclure" | "exiger";
  inondationNiveaux: string[];
  inondationSeuil: "recouvrement" | "contact";
  servitudesExclues: string;
  ventes: "toutes" | "avec" | "sans";
  mode: Mode;
}

export function filtresVides(communes: string[]): EtatFiltres {
  return {
    communes,
    surfaceMin: null,
    surfaceMax: null,
    familles: [],
    sousZones: "",
    zonageMode: "couverture",
    couvertureMin: 100,
    bati: "tous",
    inondation: "indifferent",
    inondationNiveaux: [],
    inondationSeuil: "recouvrement",
    servitudesExclues: "",
    ventes: "toutes",
    mode: "strict",
  };
}

/** Scénario initial de référence (dossier, page 3) sur les communes choisies. */
export function scenarioReference(communes: string[]): EtatFiltres {
  return {
    ...filtresVides(communes),
    surfaceMin: 500,
    surfaceMax: 5000,
    familles: ["U", "AU"],
    zonageMode: "couverture",
    couvertureMin: 100,
    bati: "sans",
    inondation: "exclure",
  };
}

const liste = (s: string) =>
  s
    .split(/[,;\s]+/)
    .map((x) => x.trim())
    .filter(Boolean);

export function versApi(e: EtatFiltres, poids: Poids | null): Filtres {
  const contraintes: FiltreContrainte[] = [];
  if (e.inondation !== "indifferent") {
    contraintes.push({
      type: "zone_risque",
      categorie: "inondation",
      niveaux: e.inondationNiveaux.length ? e.inondationNiveaux : null,
      presence: e.inondation === "exclure" ? "exclure" : "exiger",
      seuil: e.inondationSeuil,
    });
  }
  for (const code of liste(e.servitudesExclues)) {
    contraintes.push({ type: "servitude", categorie: code.toUpperCase(), presence: "exclure", seuil: "recouvrement" });
  }
  const sousZones = liste(e.sousZones);
  return {
    communes: e.communes,
    surface: e.surfaceMin != null || e.surfaceMax != null ? { min_m2: e.surfaceMin, max_m2: e.surfaceMax } : null,
    zonage:
      e.familles.length || sousZones.length
        ? { familles: e.familles, sous_zones: sousZones, mode: e.zonageMode, couverture_min_pct: e.couvertureMin }
        : null,
    bati: e.bati === "tous" ? null : e.bati,
    contraintes,
    ventes: e.ventes === "toutes" ? null : e.ventes,
    mode: e.mode,
    poids,
  };
}

// --- résumés affichés dans les pastilles (null = filtre inactif) ---------------------------------

export function resumeCommunes(e: EtatFiltres, communes: Commune[]): string {
  if (!e.communes.length) return "toutes";
  if (e.communes.length === 1) return communes.find((c) => c.code_insee === e.communes[0])?.nom ?? e.communes[0];
  return `${e.communes.length} communes`;
}

export function resumeSurface(e: EtatFiltres): string | null {
  if (e.surfaceMin == null && e.surfaceMax == null) return null;
  if (e.surfaceMax == null) return `≥ ${nombre(e.surfaceMin)} m²`;
  if (e.surfaceMin == null) return `≤ ${nombre(e.surfaceMax)} m²`;
  return `${nombre(e.surfaceMin)} – ${nombre(e.surfaceMax)} m²`;
}

export function resumeZonage(e: EtatFiltres): string | null {
  const zones = [...e.familles, ...liste(e.sousZones)];
  if (!zones.length) return null;
  const mode = e.zonageMode === "couverture" ? `≥ ${nombre(e.couvertureMin)} %` : "· intersection";
  return `${zones.join(", ")} ${mode}`;
}

export function resumeBati(e: EtatFiltres): string | null {
  return e.bati === "sans" ? "sans" : e.bati === "avec" ? "avec" : null;
}

export function resumeRisques(e: EtatFiltres): string | null {
  const morceaux: string[] = [];
  if (e.inondation === "exclure") morceaux.push("hors inondable");
  if (e.inondation === "exiger") morceaux.push("inondable");
  const sup = liste(e.servitudesExclues);
  if (sup.length) morceaux.push(`sans ${sup.join(", ").toUpperCase()}`);
  return morceaux.length ? morceaux.join(" · ") : null;
}

export function resumeVentes(e: EtatFiltres): string | null {
  return e.ventes === "avec" ? "avec" : e.ventes === "sans" ? "aucune" : null;
}

export function nbFiltresActifs(e: EtatFiltres): number {
  return [resumeSurface(e), resumeZonage(e), resumeBati(e), resumeRisques(e), resumeVentes(e)].filter(Boolean).length;
}
