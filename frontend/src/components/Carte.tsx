"use client";

import maplibregl, { type GeoJSONSource, type StyleSpecification } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import { CLASSES_NOTE, expressionCouleur } from "@/lib/notes";
import type { Point } from "@/lib/types";

// Fonds de la Géoplateforme IGN : WMTS public, sans clé, données IGN sous Licence Ouverte Etalab 2.0
// (vérifié le 11/12/2026 : GetTile 200 sans clé, GetCapabilities « Fees: none », CGU https://cartes.gouv.fr/cgu).
const WMTS = "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0&STYLE=normal&TILEMATRIXSET=PM";
const ATTRIBUTION_IGN =
  '© <a href="https://www.ign.fr/" target="_blank" rel="noopener">IGN</a> – Géoplateforme, ' +
  '<a href="https://www.etalab.gouv.fr/licence-ouverte-open-licence/" target="_blank" rel="noopener">Licence Ouverte 2.0</a>';
const ATTRIBUTION_DONNEES = "Cadastre DGFiP · Géoportail de l’urbanisme · Géorisques · DVF";
export const ZOOM_TUILES = 14; // l'API ne sert pas de tuile de parcelles en dessous (204)

const COUCHE = { source: "parcelles", sourceLayer: "parcelles" } as const;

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
          "fill-color": [
            "case",
            ["boolean", ["feature-state", "r"], false],
            expressionCouleur(["to-number", ["feature-state", "note"], 0]),
            "rgba(0,0,0,0)",
          ] as never,
          "fill-opacity": 0.8,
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
          "circle-color": expressionCouleur(["get", "note"]) as never,
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 9, 2.5, 12, 4, 14, 6],
          "circle-stroke-color": "rgba(20,20,20,0.75)",
          "circle-stroke-width": 0.7,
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
    ],
  };
}

export interface Centrage {
  lon: number;
  lat: number;
  cle: number; // change à chaque demande, même pour la même parcelle
}

export default function Carte({
  points,
  selection,
  emprise,
  centrage,
  chargement,
  surClic,
}: {
  points: Point[] | null;
  selection: string | null;
  emprise: [number, number, number, number] | null;
  centrage: Centrage | null;
  chargement: boolean;
  surClic: (id: string) => void;
}) {
  const conteneur = useRef<HTMLDivElement>(null);
  const carte = useRef<maplibregl.Map | null>(null);
  const [prete, setPrete] = useState(false);
  const [fond, setFond] = useState<"plan" | "ortho">("plan");
  const [zoom, setZoom] = useState(12);
  const surClicRef = useRef(surClic);
  const selectionPrecedente = useRef<string | null>(null);

  useEffect(() => {
    surClicRef.current = surClic;
  }, [surClic]);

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
      setZoom(m.getZoom());
    };
    m.on("load", () => {
      noter();
      setPrete(true);
    });
    m.on("moveend", noter);
    // « au repos » : plus aucune tuile ni transition en cours (les tests et les captures l'attendent).
    m.on("idle", () => conteneur.current?.setAttribute("data-repos", "oui"));
    m.on("dataloading", () => conteneur.current?.setAttribute("data-repos", "non"));
    m.on("movestart", () => conteneur.current?.setAttribute("data-repos", "non"));
    const couches = ["parcelles-note", "resultats-points"];
    m.on("click", (e) => {
      const f = m.queryRenderedFeatures(e.point, { layers: couches.filter((c) => m.getLayer(c)) })[0];
      const id = f?.properties?.id;
      if (typeof id === "string") surClicRef.current(id);
    });
    m.on("mousemove", (e) => {
      const touche = m.queryRenderedFeatures(e.point, { layers: couches.filter((c) => m.getLayer(c)) }).length > 0;
      m.getCanvas().style.cursor = touche ? "pointer" : "";
    });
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
    m.removeFeatureState(COUCHE);
    const liste = points ?? [];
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

  useEffect(() => {
    const m = carte.current;
    if (!m || !prete) return;
    if (selectionPrecedente.current) m.setFeatureState({ ...COUCHE, id: selectionPrecedente.current }, { sel: false });
    if (selection) m.setFeatureState({ ...COUCHE, id: selection }, { sel: true });
    m.setFilter("resultats-selection", ["==", ["get", "id"], selection ?? ""]);
    selectionPrecedente.current = selection;
  }, [selection, prete]);

  useEffect(() => {
    const m = carte.current;
    if (!m || !prete || !emprise) return;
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
    m.easeTo({ center: [centrage.lon, centrage.lat], zoom: Math.max(m.getZoom(), 16.5), duration: 600 });
  }, [centrage, prete]);

  useEffect(() => {
    const m = carte.current;
    if (!m || !prete) return;
    m.setLayoutProperty("plan", "visibility", fond === "plan" ? "visible" : "none");
    m.setLayoutProperty("ortho", "visibility", fond === "ortho" ? "visible" : "none");
  }, [fond, prete]);

  const sousTuiles = zoom < ZOOM_TUILES;
  return (
    <div className="carte-cadre">
      <div ref={conteneur} className="carte" data-testid="carte" aria-label="Carte des parcelles" role="region" />
      {chargement && (
        <div className="chargement-carte" role="status">
          Chargement des parcelles…
        </div>
      )}
      <div className="fonds">
        <div className="segment" role="group" aria-label="Fond de carte">
          <button type="button" aria-pressed={fond === "plan"} onClick={() => setFond("plan")}>
            Plan IGN
          </button>
          <button type="button" aria-pressed={fond === "ortho"} onClick={() => setFond("ortho")}>
            Photos aériennes
          </button>
        </div>
      </div>
      <aside className="legende" aria-label="Légende">
        <h4>Note de la parcelle (poids actifs)</h4>
        <ul>
          {[...CLASSES_NOTE].reverse().map((c) => (
            <li key={c.min}>
              <span className="carre" style={{ background: c.couleur }} />
              {c.min} – {c.max === 100 ? "100" : `${c.max}`}
            </li>
          ))}
          <li>
            <span className="carre hors" />
            Hors du résultat filtré
          </li>
          <li>
            <span className="carre selection" />
            Parcelle sélectionnée
          </li>
        </ul>
        <p>
          {sousTuiles
            ? `Zoom ${Math.floor(zoom)} : un point par parcelle retenue. Contours visibles à partir du zoom ${ZOOM_TUILES}.`
            : "Contours du cadastre, couleur seulement pour les parcelles retenues."}
        </p>
      </aside>
    </div>
  );
}
