"use client";

import maplibregl, { type GeoJSONSource, type StyleSpecification } from "maplibre-gl";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { decouperId, note as formatNote, nombre } from "@/lib/format";
import { ECHELLE_ABSOLUE, bornes, expressionCouleur, type Echelle, type ModeEchelle } from "@/lib/notes";
import { STATUTS, libelleStatut } from "@/lib/suivi";
import type { Commune, Point, StatutSuivi, SuiviCarte } from "@/lib/types";
import Icone from "./Icone";
import { IconeSuivi } from "./SuiviParcelle";

// Fonds de la Géoplateforme IGN : WMTS public, sans clé, données IGN sous Licence Ouverte Etalab 2.0
// (vérifié le 11/12/2026 : GetTile 200 sans clé, GetCapabilities « Fees: none », CGU https://cartes.gouv.fr/cgu).
const WMTS = "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&STYLE=normal&TILEMATRIXSET=PM";
const ATTRIBUTION_IGN =
  '© <a href="https://www.ign.fr/" target="_blank" rel="noopener">IGN</a> – Géoplateforme, ' +
  '<a href="https://www.etalab.gouv.fr/licence-ouverte-open-licence/" target="_blank" rel="noopener">Licence Ouverte 2.0</a>';
const ATTRIBUTION_DONNEES = "Cadastre DGFiP · Géoportail de l’urbanisme · Géorisques · DVF";
export const ZOOM_TUILES = 14; // l'API ne sert pas de tuile de parcelles en dessous (204)

const COUCHE = { source: "parcelles", sourceLayer: "parcelles" } as const;
const VIDE: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };

/** Parcelle sous la souris (état « survol » des tuiles, posé par survoler). */
const SURVOL = ["boolean", ["feature-state", "survol"], false];

/** Couleur des parcelles du résultat (état « r » des tuiles) ; hors résultat, transparente, grisée au survol. */
const couleurTuiles = (echelle: Echelle) => [
  "case",
  ["boolean", ["feature-state", "r"], false],
  expressionCouleur(echelle, ["to-number", ["feature-state", "note"], 0]),
  SURVOL,
  "rgba(20,20,20,0.14)",
  "rgba(0,0,0,0)",
];
const couleurPoints = (echelle: Echelle) => expressionCouleur(echelle, ["get", "note"]);
/** Rond survolé : couleur de sa note ; blanc sous un signe de suivi hors résultat (pas de note). */
const couleurSurvol = (echelle: Echelle) => ["case", ["has", "note"], couleurPoints(echelle), "#fff"];
/** Rayon du rond survolé et de son anneau blanc. */
const RAYON_SURVOL = ["interpolate", ["linear"], ["zoom"], 9, 6, 12, 8, 15, 10.5, 18, 12];

/** Rond à mettre en évidence : sa position, et sa note quand la parcelle est dans le résultat. */
interface Rond {
  coordonnees: [number, number];
  note?: number;
}

/**
 * Parcelle sous la souris : l'objet le plus haut de `fs` (signe de suivi, point du résultat ou parcelle). Un point ou
 * un signe donne aussi son rond, avec la note du point du résultat de la même parcelle.
 */
function sousLaSouris(fs: maplibregl.MapGeoJSONFeature[]): [string | null, Rond | null] {
  const f = fs[0];
  const id = typeof f?.properties?.id === "string" ? f.properties.id : null;
  if (!id || f.geometry.type !== "Point") return [id, null];
  const note = fs.find((x) => x.layer.id === "resultats-points" && x.properties?.id === id)?.properties.note;
  return [id, { coordonnees: f.geometry.coordinates as [number, number], note }];
}

/**
 * Mise en évidence d'une parcelle survolée, sur la carte ou dans la liste : état « survol » des tuiles (zoom 14 et
 * plus) et, s'il y en a un, son rond redessiné, agrandi et cerclé de noir, au-dessus des autres (source « survol »
 * d'un seul point : un état posé sur la couche des points le laisserait sous ses voisins). `id` null = plus rien de
 * survolé. Ne fait rien si la parcelle n'a pas changé (rend false). L'identifiant est recopié dans data-survol (tests).
 */
function survoler(m: maplibregl.Map, etat: { current: string | null }, el: HTMLElement | null, id: string | null, rond: Rond | null): boolean {
  if (id === etat.current) return false;
  if (etat.current) m.setFeatureState({ ...COUCHE, id: etat.current }, { survol: false });
  etat.current = id;
  if (id) m.setFeatureState({ ...COUCHE, id }, { survol: true });
  (m.getSource("survol") as GeoJSONSource).setData(
    rond
      ? {
          type: "FeatureCollection",
          features: [{ type: "Feature", geometry: { type: "Point", coordinates: rond.coordonnees }, properties: rond.note == null ? {} : { note: rond.note } }],
        }
      : VIDE,
  );
  el?.setAttribute("data-survol", id ?? "");
  return true;
}

const MARGE_FLECHE = 26; // px entre le bord de la partie libre et le centre de la flèche

/**
 * Flèche vers une parcelle hors de la partie visible de la carte (hors de l'écran ou sous un panneau flottant, voir
 * appliquerMarges) : posée au bord de la partie libre, sur la droite qui va du centre de cette partie à la parcelle,
 * et tournée vers elle (angle en degrés, 0 = vers la droite). null quand la parcelle est visible.
 */
function flecheVers(m: maplibregl.Map, lon: number, lat: number): { x: number; y: number; angle: number } | null {
  const { x, y } = m.project([lon, lat]);
  const { left = 0, right = 0, top = 0, bottom = 0 } = m.getPadding();
  const { clientWidth, clientHeight } = m.getContainer();
  const [gauche, droite, haut, bas] = [left, clientWidth - right, top, clientHeight - bottom];
  if (x >= gauche && x <= droite && y >= haut && y <= bas) return null;
  const [g, d, h, b] = [gauche + MARGE_FLECHE, droite - MARGE_FLECHE, haut + MARGE_FLECHE, bas - MARGE_FLECHE];
  const [cx, cy] = [(g + d) / 2, (h + b) / 2];
  const [dx, dy] = [x - cx, y - cy];
  // Fraction du trajet centre → parcelle où il sort du rectangle des flèches (bord vertical ou horizontal, le premier atteint).
  const k = Math.min(dx ? ((dx > 0 ? d : g) - cx) / dx : Infinity, dy ? ((dy > 0 ? b : h) - cy) / dy : Infinity);
  return { x: cx + k * dx, y: cy + k * dy, angle: (Math.atan2(dy, dx) * 180) / Math.PI };
}

/**
 * Place (ou cache, `f` null) la flèche dessinée en HTML au-dessus de la carte. `vers` : « survol » (ligne survolée,
 * la souris est sur la liste) ou « selection » (parcelle sélectionnée : bouton qui ramène la carte sur elle).
 */
function placerFleche(el: HTMLButtonElement | null, f: ReturnType<typeof flecheVers>, vers: "survol" | "selection") {
  if (!el) return;
  el.hidden = !f;
  if (!f) return;
  el.dataset.vers = vers;
  el.tabIndex = vers === "selection" ? 0 : -1;
  el.title = vers === "selection" ? "Revenir à la parcelle sélectionnée" : "";
  el.setAttribute("aria-label", vers === "selection" ? "Revenir à la parcelle sélectionnée" : "Parcelle de la ligne survolée");
  el.style.left = `${f.x}px`;
  el.style.top = `${f.y}px`;
  el.style.transform = `translate(-50%, -50%) rotate(${f.angle}deg)`;
}

/**
 * Infobulle près de la souris sur la carte (`texte` null : cachée) : titre (commune et référence) en gras, détail
 * dessous ; passe à gauche du curseur près du bord droit de la partie libre, pour ne pas finir sous la fiche ou hors
 * de l'écran.
 */
function placerInfobulle(el: HTMLElement | null, texte: { titre: string; detail: string } | null, m: maplibregl.Map, x = 0, y = 0) {
  if (!el) return;
  el.hidden = !texte;
  if (!texte) return;
  const [titre, detail] = [document.createElement("strong"), document.createElement("span")];
  titre.textContent = texte.titre;
  detail.textContent = texte.detail;
  el.replaceChildren(titre, detail);
  const aGauche = x > m.getContainer().clientWidth - (m.getPadding().right ?? 0) - 220;
  el.style.left = `${x}px`;
  el.style.top = `${y}px`;
  el.style.transform = aGauche ? "translate(calc(-100% - 12px), 14px)" : "translate(14px, 14px)";
}

/**
 * Signe d'un statut de suivi, dessiné au canevas (aucune police ni image distante : le style n'a pas de « glyphs »).
 * Mêmes formes que IconeSuivi (SuiviParcelle.tsx) : cible = à voir, coche = visitée, croix grise = écartée.
 */
function iconeSuivi(statut: StatutSuivi): ImageData {
  const t = 40;
  const c = document.createElement("canvas");
  c.width = c.height = t;
  const g = c.getContext("2d")!;
  const k = t / 16;
  g.scale(k, k);
  g.lineCap = "round";
  g.lineJoin = "round";
  g.beginPath();
  g.arc(8, 8, 7.2, 0, Math.PI * 2);
  g.fillStyle = statut === "a_voir" ? "#fff" : statut === "visitee" ? "#000" : "#76766f";
  g.fill();
  g.lineWidth = statut === "a_voir" ? 2.2 : 1;
  g.strokeStyle = statut === "a_voir" ? "#000" : "#fff";
  g.stroke();
  g.lineWidth = 2;
  g.strokeStyle = "#fff";
  g.fillStyle = "#000";
  g.beginPath();
  if (statut === "a_voir") {
    g.arc(8, 8, 2.2, 0, Math.PI * 2);
    g.fill();
  } else if (statut === "visitee") {
    g.moveTo(4.6, 8.2);
    g.lineTo(7, 10.6);
    g.lineTo(11.4, 5.6);
    g.stroke();
  } else {
    g.moveTo(5.3, 5.3);
    g.lineTo(10.7, 10.7);
    g.moveTo(10.7, 5.3);
    g.lineTo(5.3, 10.7);
    g.stroke();
  }
  return g.getImageData(0, 0, t, t);
}

function style(origine: string): StyleSpecification {
  return {
    version: 8,
    sources: {
      plan: {
        type: "raster",
        tiles: [`${WMTS}&LAYER=GEOGRAPHICALGRIDSYSTEMS.PLANIGNV2&FORMAT=image/png&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}`],
        tileSize: 256,
        maxzoom: 19,
        attribution: ATTRIBUTION_IGN,
      },
      ortho: {
        type: "raster",
        tiles: [`${WMTS}&LAYER=ORTHOIMAGERY.ORTHOPHOTOS&FORMAT=image/jpeg&TILEMATRIX={z}&TILEROW={y}&TILECOL={x}`],
        tileSize: 256,
        maxzoom: 19,
        attribution: ATTRIBUTION_IGN,
      },
      parcelles: {
        type: "vector",
        tiles: [`${origine}/api/map/tiles/{z}/{x}/{y}`],
        minzoom: ZOOM_TUILES,
        maxzoom: 16,
        promoteId: { parcelles: "id" },
        attribution: ATTRIBUTION_DONNEES,
      },
      resultats: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      suivis: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      survol: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
      position: { type: "geojson", data: { type: "FeatureCollection", features: [] } },
    },
    layers: [
      // Plan IGN en niveaux de gris : la seule couleur de la carte est celle de la note.
      { id: "plan", type: "raster", source: "plan", paint: { "raster-saturation": -1, "raster-contrast": -0.15, "raster-brightness-min": 0.08 } },
      { id: "ortho", type: "raster", source: "ortho", layout: { visibility: "none" }, paint: { "raster-saturation": -0.55, "raster-brightness-max": 0.9 } },
      {
        id: "parcelles-note",
        type: "fill",
        source: "parcelles",
        "source-layer": "parcelles",
        paint: {
          "fill-color": couleurTuiles(ECHELLE_ABSOLUE) as never,
          "fill-opacity": ["case", SURVOL, 0.95, 0.8] as never,
        },
      },
      {
        id: "parcelles-contour",
        type: "line",
        source: "parcelles",
        "source-layer": "parcelles",
        paint: {
          "line-color": ["case", ["boolean", ["feature-state", "r"], false], "rgba(20,20,20,0.55)", "rgba(70,70,70,0.4)"],
          "line-width": ["interpolate", ["linear"], ["zoom"], 14, 0.3, 17, 0.9, 19, 1.4],
        },
      },
      {
        // Parcelle survolée : liseré blanc sous son contour noir, lisible aussi sur les photos aériennes sombres.
        id: "parcelles-survol-halo",
        type: "line",
        source: "parcelles",
        "source-layer": "parcelles",
        paint: {
          "line-color": "#fff",
          "line-width": ["case", SURVOL, 6, 0] as never,
        },
      },
      {
        // Parcelle survolée : contour noir, plus fin que celui de la sélection (dessiné par-dessus).
        id: "parcelles-survol",
        type: "line",
        source: "parcelles",
        "source-layer": "parcelles",
        paint: {
          "line-color": "#000",
          "line-width": ["case", SURVOL, 2.5, 0] as never,
        },
      },
      {
        id: "parcelles-selection",
        type: "line",
        source: "parcelles",
        "source-layer": "parcelles",
        paint: {
          "line-color": "#000",
          "line-width": ["case", ["boolean", ["feature-state", "sel"], false], 3.5, 0],
        },
      },
      {
        id: "resultats-points",
        type: "circle",
        source: "resultats",
        maxzoom: ZOOM_TUILES,
        paint: {
          "circle-color": couleurPoints(ECHELLE_ABSOLUE) as never,
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 2.5, 12, 4, 14, 6],
          "circle-stroke-color": "rgba(20,20,20,0.75)",
          "circle-stroke-width": 0.7,
        },
      },
      {
        // Anneau blanc autour du cercle noir du rond survolé (le trait est posé hors du rayon : 2,5 px noirs, puis
        // 2,5 px blancs), lisible sur les photos aériennes sombres comme sur le plan.
        id: "survol-halo",
        type: "circle",
        source: "survol",
        paint: { "circle-color": "rgba(0,0,0,0)", "circle-radius": RAYON_SURVOL as never, "circle-stroke-color": "#fff", "circle-stroke-width": 5 },
      },
      {
        // Rond survolé (survoler) : agrandi, cerclé de noir, sous l'anneau de la sélection et les signes de suivi.
        id: "survol-rond",
        type: "circle",
        source: "survol",
        paint: {
          "circle-color": couleurSurvol(ECHELLE_ABSOLUE) as never,
          "circle-radius": RAYON_SURVOL as never,
          "circle-stroke-color": "#000",
          "circle-stroke-width": 2.5,
        },
      },
      {
        id: "resultats-selection",
        type: "circle",
        source: "resultats",
        maxzoom: ZOOM_TUILES,
        filter: ["==", ["get", "id"], ""],
        paint: { "circle-radius": 10, "circle-color": "rgba(0,0,0,0)", "circle-stroke-color": "#000", "circle-stroke-width": 3 },
      },
      {
        // Position de l'utilisateur (« autour de moi ») : point noir cerclé de blanc.
        id: "position",
        type: "circle",
        source: "position",
        paint: { "circle-radius": 7, "circle-color": "#000", "circle-stroke-color": "#fff", "circle-stroke-width": 3 },
      },
      {
        // Suivi de l'utilisateur : un signe par parcelle suivie, à tous les zooms, au-dessus de la couleur de la note.
        id: "suivis",
        type: "symbol",
        source: "suivis",
        layout: {
          "icon-image": ["concat", "suivi-", ["get", "statut"]],
          "icon-size": ["interpolate", ["linear"], ["zoom"], 10, 0.55, 15, 0.8, 18, 0.95],
          "icon-allow-overlap": true,
          "icon-ignore-placement": true,
        },
      },
    ],
  };
}

/**
 * Partie de la carte couverte par les panneaux qui flottent dessus (écran Atlas : barre en haut, liste à gauche,
 * fiche ouverte à droite), lue dans --carte-haut, --carte-gauche et --carte-droite (globals.css, valeurs en px) :
 * la carte cadre et centre dans la partie restée libre. Ailleurs (téléphone, « autour de moi »), les variables sont
 * absentes ou nulles : aucune marge. `duree` : glissement vers les nouvelles marges (fiche ouverte ou fermée).
 */
function appliquerMarges(m: maplibregl.Map, el: HTMLElement, duree = 0) {
  const st = getComputedStyle(el);
  const px = (nom: string) => Number.parseFloat(st.getPropertyValue(nom)) || 0;
  const voulu = { top: px("--carte-haut"), left: px("--carte-gauche"), right: px("--carte-droite"), bottom: 0 };
  const p = m.getPadding();
  if (p.top === voulu.top && p.left === voulu.left && p.right === voulu.right && p.bottom === voulu.bottom) return;
  if (duree > 0) m.easeTo({ padding: voulu, duration: duree });
  else m.setPadding(voulu);
}

export interface Centrage {
  lon: number;
  lat: number;
  cle: number; // change à chaque demande, même pour la même parcelle
}

export default function Carte({
  points,
  echelle,
  choisirEchelle,
  selection,
  emprise,
  centrage,
  chargement,
  surClic,
  survolListe = null,
  surSurvol,
  suivis = [],
  communes = null,
  position = null,
  compacte = false,
}: {
  points: Point[] | null;
  /** Échelle de couleur du résultat (useEchelleDuResultat) : tuiles, points et légende la suivent. */
  echelle: Echelle;
  /** Bascule de la légende entre l'échelle relative au résultat et l'échelle absolue 0-100. */
  choisirEchelle: (mode: ModeEchelle) => void;
  selection: string | null;
  emprise: [number, number, number, number] | null;
  centrage: Centrage | null;
  chargement: boolean;
  /** Parcelle choisie au clic : `origine` « suivi » si c'est le signe d'une parcelle suivie (statistiques d'usage). */
  surClic: (id: string, origine: "carte" | "suivi") => void;
  /**
   * Parcelle de la ligne survolée dans la liste : mise en évidence comme sous la souris, avec une flèche au bord de la
   * carte quand elle est hors de la partie visible.
   */
  survolListe?: string | null;
  /** Parcelle survolée par la souris sur la carte (null quand plus rien) : la liste met sa ligne en évidence. */
  surSurvol?: (id: string | null) => void;
  /** Parcelles suivies par l'utilisateur (signe par statut). */
  suivis?: SuiviCarte[];
  /** Communes (nom par code INSEE) : nom de la commune dans l'infobulle ; sans elles, la référence seule. */
  communes?: Commune[] | null;
  /** Position de l'utilisateur [lon, lat] (vue « autour de moi »). */
  position?: [number, number] | null;
  /** Carte réduite (téléphone) : légende repliée, pas de choix du fond. */
  compacte?: boolean;
}) {
  const conteneur = useRef<HTMLDivElement>(null);
  const carte = useRef<maplibregl.Map | null>(null);
  const [prete, setPrete] = useState(false);
  const [fond, setFond] = useState<"plan" | "ortho">("plan");
  // Téléphone : la légende part repliée (elle couvrirait le tiers de la carte) ; un toucher la déplie.
  const [petitEcran] = useState(() => window.matchMedia("(max-width: 760px)").matches);
  const surClicRef = useRef(surClic);
  const selectionPrecedente = useRef<string | null>(null);
  const survol = useRef<string | null>(null);
  const parLaListe = useRef(false); // la mise en évidence en cours vient d'une ligne de la liste
  const surSurvolRef = useRef(surSurvol);
  const fleche = useRef<HTMLButtonElement>(null);
  const versSelection = useRef<[number, number] | null>(null); // où la flèche « selection » ramène la carte
  const clic = useRef<{ id: string; lon: number; lat: number } | null>(null); // position de la dernière parcelle cliquée
  const infobulle = useRef<HTMLDivElement>(null);
  const rangs = useRef(new Map<string, [number, number]>()); // parcelle du résultat → [rang, note], pour l'infobulle
  const statuts = useRef(new Map<string, StatutSuivi>()); // parcelle suivie → statut, pour l'infobulle
  const nomsCommunes = useRef(new Map<string, string>()); // code INSEE → nom, pour l'infobulle

  useEffect(() => {
    nomsCommunes.current = new Map((communes ?? []).map((c) => [c.code_insee, c.nom]));
  }, [communes]);

  useEffect(() => {
    surClicRef.current = surClic;
    surSurvolRef.current = surSurvol;
  }, [surClic, surSurvol]);

  useEffect(() => {
    if (!conteneur.current) return;
    const m = new maplibregl.Map({
      container: conteneur.current,
      style: style(window.location.origin),
      center: [0.69, 47.39],
      zoom: 12,
      minZoom: 8,
      maxZoom: 19,
      attributionControl: { compact: false },
      dragRotate: false,
      pitchWithRotate: false,
    });
    m.touchZoomRotate.disableRotation();
    m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    m.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-right");
    const noter = () => {
      const c = m.getCenter();
      conteneur.current?.setAttribute("data-centre", `${c.lng.toFixed(6)},${c.lat.toFixed(6)}`);
      conteneur.current?.setAttribute("data-zoom", m.getZoom().toFixed(2));
    };
    // Style prêt (sources et couches créées) : la carte reçoit le résultat sans attendre le fond. L'événement « load »
    // n'arrive qu'une fois TOUTES les tuiles chargées (MapLibre 5.24, ui/map.ts : this.loaded() → style.loaded()) :
    // une seule tuile IGN restée sans réponse (constaté le 12/12/2026) laissait la carte sans ronds ni survol.
    m.once("style.load", () => {
      for (const st of STATUTS) m.addImage(`suivi-${st.code}`, iconeSuivi(st.code), { pixelRatio: 2 });
      if (conteneur.current) appliquerMarges(m, conteneur.current);
      noter();
      setPrete(true);
    });
    m.on("moveend", noter);
    // Fenêtre redimensionnée (ordinateur ⇄ téléphone) : les panneaux flottants changent, les marges suivent.
    m.on("resize", () => {
      if (conteneur.current) appliquerMarges(m, conteneur.current);
    });
    // « au repos » : plus aucune tuile ni transition en cours (les tests et les captures l'attendent).
    m.on("idle", () => conteneur.current?.setAttribute("data-repos", "oui"));
    m.on("dataloading", () => conteneur.current?.setAttribute("data-repos", "non"));
    m.on("movestart", () => conteneur.current?.setAttribute("data-repos", "non"));
    const couches = ["suivis", "parcelles-note", "resultats-points"];
    m.on("click", (e) => {
      const f = m.queryRenderedFeatures(e.point, { layers: couches.filter((c) => m.getLayer(c)) })[0];
      const id = f?.properties?.id;
      if (typeof id !== "string") return;
      // Position gardée pour la flèche de retour (une parcelle hors du résultat n'a pas de point) : son rond, ou le
      // point cliqué dans son contour.
      const [lon, lat] = f.geometry.type === "Point" ? (f.geometry.coordinates as [number, number]) : [e.lngLat.lng, e.lngLat.lat];
      clic.current = { id, lon, lat };
      surClicRef.current(id, f.layer.id === "suivis" ? "suivi" : "carte");
    });
    // Survol à la souris sur la carte : mis en évidence ici, et signalé à la liste à chaque changement de parcelle.
    const survolerALaSouris = (id: string | null, rond: Rond | null) => {
      if (!survoler(m, survol, conteneur.current, id, rond)) return;
      parLaListe.current = false;
      surSurvolRef.current?.(id);
    };
    // Infobulle : commune et référence cadastrale comme sur la ligne de la liste (« Tours · BZ 412 », tirées de
    // l'identifiant), puis rang et note dans le résultat (ou « hors du résultat ») et statut de suivi s'il y en a un.
    const texteInfobulle = (id: string) => {
      const d = decouperId(id);
      const commune = d && nomsCommunes.current.get(d.codeInsee);
      const r = rangs.current.get(id);
      const st = statuts.current.get(id);
      return {
        titre: d ? (commune ? `${commune} · ${d.reference}` : d.reference) : id,
        detail: [r ? `n° ${nombre(r[0])} · note ${formatNote(r[1])}` : "Hors du résultat", ...(st ? [libelleStatut(st)] : [])].join(" · "),
      };
    };
    m.on("mousemove", (e) => {
      const sous = m.queryRenderedFeatures(e.point, { layers: couches.filter((c) => m.getLayer(c)) });
      m.getCanvas().style.cursor = sous.length > 0 ? "pointer" : "";
      const [id, rond] = sousLaSouris(sous);
      survolerALaSouris(id, rond);
      placerInfobulle(infobulle.current, id ? texteInfobulle(id) : null, m, e.point.x, e.point.y);
    });
    m.on("mouseout", () => {
      survolerALaSouris(null, null);
      placerInfobulle(infobulle.current, null, m);
    });
    // Carte qui bouge (glissée, molette, recentrage) : MapLibre ne signale plus la souris pendant un glissement,
    // l'infobulle resterait figée à son ancienne place ; elle revient au mouvement suivant de la souris.
    m.on("movestart", () => placerInfobulle(infobulle.current, null, m));
    carte.current = m;
    return () => {
      m.remove();
      carte.current = null;
      setPrete(false);
    };
  }, []);

  // Résultat : couleur de chaque parcelle (note des poids actifs) et points sous le zoom des tuiles.
  useEffect(() => {
    const m = carte.current;
    if (!m || !prete) return;
    // Nouveau résultat : le survol repart de zéro (le rond survolé peut en être sorti), la liste aussi ; la souris le
    // repose au mouvement suivant, la ligne survolée à l'effet suivant.
    if (survoler(m, survol, conteneur.current, null, null)) surSurvolRef.current?.(null);
    parLaListe.current = false;
    m.removeFeatureState(COUCHE);
    const liste = points ?? [];
    rangs.current = new Map(liste.map(([id, note], i) => [id, [i + 1, note]])); // les points arrivent dans l'ordre du classement
    for (const [id, note] of liste) m.setFeatureState({ ...COUCHE, id }, { r: true, note });
    if (selectionPrecedente.current) m.setFeatureState({ ...COUCHE, id: selectionPrecedente.current }, { sel: true });
    (m.getSource("resultats") as GeoJSONSource).setData({
      type: "FeatureCollection",
      features: liste.map(([id, note, lon, lat], rang) => ({
        type: "Feature",
        id: rang,
        geometry: { type: "Point", coordinates: [lon, lat] },
        properties: { id, note, rang },
      })),
    });
  }, [points, prete]);

  // Ligne survolée dans la liste : même mise en évidence que sous la souris (après l'effet du résultat, qui la remet à
  // zéro). Le rond seulement sous le zoom des contours, là où les ronds sont dessinés ; au-delà, la parcelle seule.
  useEffect(() => {
    const m = carte.current;
    if (!m || !prete) return;
    const p = survolListe ? points?.find((x) => x[0] === survolListe) : undefined;
    // Plus de ligne survolée : ne défaire que ce que la liste avait posé, pas le survol de la souris sur la carte.
    if (!p && !parLaListe.current) return;
    const rond = p && m.getZoom() < ZOOM_TUILES ? { coordonnees: [p[2], p[3]] as [number, number], note: p[1] } : null;
    survoler(m, survol, conteneur.current, p ? p[0] : null, rond);
    parLaListe.current = p != null;
  }, [survolListe, points, prete]);

  // Flèche au bord de la carte vers une parcelle hors de la partie visible : celle de la ligne survolée dans la liste,
  // sinon la parcelle sélectionnée (un clic sur la flèche ramène alors la carte sur elle). Elle suit la carte qui bouge.
  useEffect(() => {
    const m = carte.current;
    if (!m || !prete) return;
    const p = survolListe ? points?.find((x) => x[0] === survolListe) : undefined;
    const s = selection ? points?.find((x) => x[0] === selection) : undefined;
    const sel: [number, number] | null = s ? [s[2], s[3]] : selection && clic.current?.id === selection ? [clic.current.lon, clic.current.lat] : null;
    const cible: [number, number] | null = p ? [p[2], p[3]] : sel;
    versSelection.current = p ? null : sel;
    const suivre = () => placerFleche(fleche.current, cible && flecheVers(m, cible[0], cible[1]), p ? "survol" : "selection");
    suivre();
    m.on("move", suivre);
    m.on("resize", suivre);
    return () => {
      m.off("move", suivre);
      m.off("resize", suivre);
    };
  }, [survolListe, selection, points, prete]);

  const revenirALaSelection = () => {
    const m = carte.current;
    if (m && versSelection.current) m.easeTo({ center: versSelection.current, duration: 500 });
  };

  // Même échelle pour les contours colorés (tuiles) et les points du résultat.
  useEffect(() => {
    const m = carte.current;
    if (!m || !prete) return;
    m.setPaintProperty("parcelles-note", "fill-color", couleurTuiles(echelle));
    m.setPaintProperty("resultats-points", "circle-color", couleurPoints(echelle));
    m.setPaintProperty("survol-rond", "circle-color", couleurSurvol(echelle));
  }, [echelle, prete]);

  useEffect(() => {
    const m = carte.current;
    if (!m || !prete) return;
    statuts.current = new Map(suivis.map((x) => [x.parcelle_id, x.statut]));
    (m.getSource("suivis") as GeoJSONSource).setData({
      type: "FeatureCollection",
      features: suivis
        .filter((x) => x.lon != null && x.lat != null)
        .map((x) => ({ type: "Feature", geometry: { type: "Point", coordinates: [x.lon!, x.lat!] }, properties: { id: x.parcelle_id, statut: x.statut } })),
    });
  }, [suivis, prete]);

  useEffect(() => {
    const m = carte.current;
    if (!m || !prete) return;
    (m.getSource("position") as GeoJSONSource).setData(
      position ? { type: "FeatureCollection", features: [{ type: "Feature", geometry: { type: "Point", coordinates: position }, properties: {} }] } : VIDE,
    );
  }, [position, prete]);

  useEffect(() => {
    const m = carte.current;
    if (!m || !prete) return;
    if (selectionPrecedente.current) m.setFeatureState({ ...COUCHE, id: selectionPrecedente.current }, { sel: false });
    if (selection) m.setFeatureState({ ...COUCHE, id: selection }, { sel: true });
    m.setFilter("resultats-selection", ["==", ["get", "id"], selection ?? ""]);
    selectionPrecedente.current = selection;
  }, [selection, prete]);

  // Après chaque rendu : la fiche a pu s'ouvrir ou se fermer (--carte-droite), la carte glisse vers la partie libre.
  useEffect(() => {
    if (carte.current && prete && conteneur.current) appliquerMarges(carte.current, conteneur.current, 250);
  });

  useEffect(() => {
    const m = carte.current;
    if (!m || !prete || !emprise) return;
    if (conteneur.current) appliquerMarges(m, conteneur.current);
    m.fitBounds(
      [
        [emprise[0], emprise[1]],
        [emprise[2], emprise[3]],
      ],
      { padding: 40, duration: 0, maxZoom: 15 },
    );
  }, [emprise, prete]);

  useEffect(() => {
    const m = carte.current;
    if (!m || !prete || !centrage) return;
    // La fiche qui s'ouvre rétrécit la carte dans ce même rendu : mesurer d'abord, sinon le déplacement
    // vise le centre de l'ancienne largeur et la parcelle finit décalée.
    m.resize();
    if (conteneur.current) appliquerMarges(m, conteneur.current);
    m.easeTo({ center: [centrage.lon, centrage.lat], zoom: Math.max(m.getZoom(), 16.5), duration: 600 });
  }, [centrage, prete]);

  useEffect(() => {
    const m = carte.current;
    if (!m || !prete) return;
    m.setLayoutProperty("plan", "visibility", fond === "plan" ? "visible" : "none");
    m.setLayoutProperty("ortho", "visibility", fond === "ortho" ? "visible" : "none");
  }, [fond, prete]);

  const relativeImpossible = echelle.mode === "absolue" && new Set(points?.map((p) => p[1])).size < 2;
  const statutsVus = STATUTS.filter((st) => suivis.some((x) => x.statut === st.code));
  return (
    <div className="carte-cadre" data-compacte={compacte ? "oui" : "non"}>
      <div ref={conteneur} className="carte" data-testid="carte" aria-label="Carte des parcelles" role="region" />
      {/* Flèche vers une parcelle hors de la vue (ligne survolée ou sélection) : placée et montrée par placerFleche. */}
      <button ref={fleche} type="button" className="fleche-survol" data-testid="fleche-survol" hidden onClick={revenirALaSelection}>
        <Icone nom="fleche" />
      </button>
      {/* Infobulle de la parcelle sous la souris : remplie et placée par placerInfobulle. */}
      <div ref={infobulle} className="infobulle-carte" data-testid="infobulle-carte" role="tooltip" hidden />
      {chargement && (
        <div className="chargement-carte" role="status">
          Chargement des parcelles…
        </div>
      )}
      {!compacte && (
        <Link href="/autour" className="lien-autour">
          <Icone nom="cible" />
          Autour de moi
        </Link>
      )}
      <div className="fonds" hidden={compacte}>
        <div className="segment" role="group" aria-label="Fond de carte">
          <button type="button" aria-pressed={fond === "plan"} onClick={() => setFond("plan")}>
            <Icone nom="plan" />
            Plan IGN
          </button>
          <button type="button" aria-pressed={fond === "ortho"} onClick={() => setFond("ortho")}>
            <Icone nom="photo" />
            Photos aériennes
          </button>
        </div>
      </div>
      <details className="legende" aria-label="Légende" open={!compacte && !petitEcran} data-echelle={echelle.mode}>
        <summary>
          <Icone nom="legende" />
          Note de la parcelle (poids actifs)
        </summary>
        <div className="segment segment-echelle" role="group" aria-label="Échelle de couleur">
          <button type="button" aria-pressed={echelle.mode === "relative"} onClick={() => choisirEchelle("relative")} disabled={relativeImpossible}>
            relative au résultat
          </button>
          <button type="button" aria-pressed={echelle.mode === "absolue"} onClick={() => choisirEchelle("absolue")}>
            absolue (0-100)
          </button>
        </div>
        {/* Répartition du résultat : une bande par classe, de la plus basse à la plus haute, large de son effectif. */}
        <div className="repartition" aria-hidden="true">
          {echelle.classes.map((c) => (
            <span key={c.min} style={{ flexGrow: c.effectif ?? 1, background: c.couleur }} />
          ))}
        </div>
        {/* Ordre du document : la plus haute d'abord (lecteurs d'écran, tests) ; affichée de gauche à droite comme la bande. */}
        <ul className="classes-note" aria-label="Classes de note">
          {[...echelle.classes].reverse().map((c) => (
            <li key={c.min} className="classe-note">
              <span className="carre" style={{ background: c.couleur }} />
              {c.effectif != null && <span className="effectif">{nombre(c.effectif)}</span>}
              <span className="bornes">{bornes(c)}</span>
            </li>
          ))}
        </ul>
        {position && (
          <ul className="cles-carte" aria-label="Signes de la carte">
            <li>
              <span className="rond-position" />
              Votre position
            </li>
          </ul>
        )}
        {statutsVus.length > 0 && (
          <ul className="legende-suivi" aria-label="Mon suivi">
            {statutsVus.map((st) => (
              <li key={st.code}>
                <IconeSuivi statut={st.code} taille={14} />
                {st.libelle}
              </li>
            ))}
          </ul>
        )}
      </details>
    </div>
  );
}
