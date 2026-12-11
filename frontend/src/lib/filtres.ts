// État des filtres dans l'interface, et sa traduction en corps de POST /parcelles/search.

import { nombre } from "./format";
import { FILTRES_SUIVI } from "./suivi";
import type { Commune, FiltreContrainte, FiltreSuivi, Filtres, Mode, Poids } from "./types";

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
  suivi: FiltreSuivi[];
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
    suivi: [],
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
    ...(e.suivi.length ? { suivi: e.suivi } : {}),
  };
}

/** Filtres de l'API (recherche enregistrée) → état de l'interface et poids. Inverse de versApi. */
export function depuisApi(f: Filtres): { etat: EtatFiltres; poids: Poids | null } {
  const e = filtresVides(f.communes ?? []);
  if (f.surface) {
    e.surfaceMin = f.surface.min_m2 ?? null;
    e.surfaceMax = f.surface.max_m2 ?? null;
  }
  if (f.zonage) {
    e.familles = [...f.zonage.familles];
    e.sousZones = f.zonage.sous_zones.join(", ");
    e.zonageMode = f.zonage.mode;
    e.couvertureMin = f.zonage.couverture_min_pct;
  }
  e.bati = f.bati ?? "tous";
  for (const c of f.contraintes ?? []) {
    if (c.type === "zone_risque" && c.categorie === "inondation") {
      e.inondation = c.presence;
      e.inondationNiveaux = c.niveaux ?? [];
      e.inondationSeuil = c.seuil;
    } else if (c.type === "servitude" && c.presence === "exclure") {
      e.servitudesExclues = [e.servitudesExclues, c.categorie].filter(Boolean).join(", ");
    }
  }
  e.ventes = f.ventes ?? "toutes";
  e.mode = f.mode ?? "strict";
  e.suivi = [...(f.suivi ?? [])];
  return { etat: e, poids: f.poids ?? null };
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

export function resumeSuivi(e: EtatFiltres): string | null {
  if (!e.suivi.length) return null;
  return e.suivi.map((s) => FILTRES_SUIVI.find((x) => x.code === s)?.libelle.toLowerCase() ?? s).join(", ");
}

export function nbFiltresActifs(e: EtatFiltres): number {
  return [resumeSurface(e), resumeZonage(e), resumeBati(e), resumeRisques(e), resumeVentes(e), resumeSuivi(e)].filter(Boolean).length;
}
