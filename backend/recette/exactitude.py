"""Recette d'exactitude (dossier v1.0, page 8) : 30 parcelles stratifiées sur les 54 communes, comparées
AUTOMATIQUEMENT aux sources officielles EN LIGNE, puis rapport des écarts.

  python -m recette.exactitude [--graine recette-v1] [--sortie docs/rapports/exactitude.md]

Échantillon : tirage déterministe (empreinte md5 de l'identifiant et de la graine), strate par strate,
une commune différente par parcelle tant que possible. Rejouer avec la même graine sur la même base
redonne les mêmes 30 parcelles ; les sources en ligne, elles, sont relues à chaque exécution.

Comparaisons, toutes calculées par le script (aucune lecture à l'œil) :
- identifiant et contenance : API Carto, module cadastre (IGN, PCI) ; en cas d'écart, le fichier
  Etalab « latest » de la commune (source de l'import) départage source et base ;
- superficie géométrique : surface en Lambert-93 de la géométrie API Carto ;
- zonage : API Carto, module GPU (``/gpu/municipality`` pour le RNU, ``/gpu/zone-urba`` sur l'emprise),
  zones recalculées sur la géométrie de la base avec le même seuil de bruit que l'import ;
- bâti : WFS de la Géoplateforme (IGN) — BD TOPO bâtiment et PCI Express bâtiment ;
- risque inondation : Géorisques — WFS des cartes TRI et des périmètres PPRI (parcelle et commune),
  API v1 ``gaspar/tri`` (liste des TRI de la commune, à titre d'information) ;
- ventes : DVF géolocalisé (Etalab, files.data.gouv.fr), fichiers départementaux des années importées :
  mutations, date, valeur (une fois par mutation), nombre de parcelles.

Codes de sortie : 0 aucun écart inexpliqué ; 1 au moins un écart inexpliqué (voir le rapport) ;
2 une comparaison n'a pas pu se faire (source en ligne indisponible) — jamais comptée conforme.
"""

from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import shapely
from pyproj import Transformer
from shapely import wkb
from shapely.geometry import shape
from shapely.ops import unary_union
from sqlalchemy import text

from ingestion.parametres import SEUIL_BRUIT_M2, SEUIL_BRUIT_PCT
from ingestion.sources.gpu import famille_zone
from recette.commun import RACINE_DEPOT, Http, SourceEnLigneIndisponible, fr, md, moteur

API_CADASTRE = "https://apicarto.ign.fr/api/cadastre/parcelle"
API_GPU = "https://apicarto.ign.fr/api/gpu"
WFS_GEOPF = "https://data.geopf.fr/wfs/ows"
WFS_TRI = "https://www.georisques.gouv.fr/services"
WFS_PPR = "https://mapsref.brgm.fr/wxs/georisques/risques"
API_GEORISQUES_TRI = "https://georisques.gouv.fr/api/v1/gaspar/tri"
ETALAB_PARCELLES = ("https://cadastre.data.gouv.fr/data/etalab-cadastre/latest/geojson/communes/{dep}/{insee}/"
                    "cadastre-{insee}-parcelles.json.gz")
DVF_DEPARTEMENT = "https://files.data.gouv.fr/geo-dvf/latest/csv/{annee}/departements/{dep}.csv.gz"
SCENARIOS_TRI = {"ALEA_SYNT_01_01FOR_FXX": "frequent", "ALEA_SYNT_01_02MOY_FXX": "moyen",
                 "ALEA_SYNT_01_04FAI_FXX": "extreme"}
FORMAT_GEOJSON_GEORISQUES = "application/json; subtype=geojson; charset=utf-8"

_L93 = Transformer.from_crs(4326, 2154, always_xy=True)
_WGS84 = Transformer.from_crs(2154, 4326, always_xy=True)


def _projeter(transformateur: Transformer, g):
    def f(xy: np.ndarray) -> np.ndarray:
        x, y = transformateur.transform(xy[:, 0], xy[:, 1])
        return np.column_stack([x, y])
    return shapely.transform(g, f)


def vers_l93(g):
    return _projeter(_L93, g)


def vers_wgs84(g):
    return _projeter(_WGS84, g)

# Tolérances (documentées dans le rapport).
TOL_SURFACE_M2, TOL_SURFACE_PCT = 1.0, 0.5  # superficie géométrique, et surface U/AU
TOL_EMPRISE_PTS = 2.0  # part bâtie, en points de %

CONFORME, ECART, EXPLIQUE, NON_VERIFIABLE = "conforme", "écart", "écart expliqué", "non vérifiable"
SYMBOLE = {CONFORME: "✅", ECART: "❌", EXPLIQUE: "⚠️", NON_VERIFIABLE: "❔"}

# Strates : (libellé, nombre, condition sur la ligne de sélection). L'ordre compte : les strates rares
# d'abord, pour qu'elles prennent leur commune avant les strates abondantes.
STRATES: list[tuple[str, int, Any]] = [
    ("zonage INCONNU — commune au RNU", 2, lambda r: r.zonage == "inconnu" and r.code_insee in ("37056", "37200")),
    ("zonage INCONNU — hors de toute zone du PLU", 1,
     lambda r: r.zonage == "inconnu" and r.code_insee not in ("37056", "37200")),
    ("risque INCONNU — commune sans carte TRI ni PPRI", 2, lambda r: r.risque == "inconnu"),
    ("inondable — TRI crue fréquente", 1, lambda r: "frequent" in r.niveaux),
    ("inondable — TRI crue moyenne", 1, lambda r: "moyen" in r.niveaux and "frequent" not in r.niveaux),
    ("inondable — TRI crue extrême seule", 1, lambda r: set(r.niveaux) == {"extreme"}),
    ("inondable — périmètre de PPRI", 1, lambda r: "perimetre" in r.niveaux),
    ("simple contact avec une zone inondable", 1, lambda r: r.risque_contact and not r.niveaux),
    ("zonage mixte U + A", 2, lambda r: {"U", "A"} <= set(r.familles)),
    ("zonage mixte U + N", 1, lambda r: {"U", "N"} <= set(r.familles)),
    ("zonage mixte avec AU", 1, lambda r: "AU" in r.familles and len(r.familles) >= 2),
    ("zone AU seule", 1, lambda r: list(r.familles) == ["AU"]),
    ("zone A seule", 1, lambda r: list(r.familles) == ["A"]),
    ("zone N seule", 1, lambda r: list(r.familles) == ["N"]),
    ("petite parcelle U (< 200 m²)", 2,
     lambda r: list(r.familles) == ["U"] and r.contenance_m2 is not None and r.contenance_m2 < 200),
    ("grande parcelle (> 20 000 m²)", 2, lambda r: r.contenance_m2 is not None and r.contenance_m2 > 20_000),
    ("500–5 000 m² en U, non bâtie", 1,
     lambda r: list(r.familles) == ["U"] and r.bati == "absent" and 500 <= (r.contenance_m2 or 0) <= 5000),
    ("bâtie (emprise ≥ 25 %)", 2, lambda r: r.bati == "present" and (r.bati_pct or 0) >= 25),
    ("bâtie partiellement (emprise < 10 %)", 1, lambda r: r.bati == "present" and 0 < (r.bati_pct or 0) < 10),
    ("vente — terrain nu mono-parcelle (lien fiable)", 1, lambda r: "fiable" in r.qualites),
    ("vente — mutation multi-parcelles", 1, lambda r: "multi_parcelles" in r.qualites),
    ("vente — avec bâti", 1, lambda r: "avec_bati" in r.qualites),
    ("note maximale (100)", 1, lambda r: float(r.note) >= 100),
    ("contenance ≠ surface géométrique (> 10 %)", 1,
     lambda r: r.contenance_m2 and abs(r.contenance_m2 - r.surface_geom_m2) > 0.1 * r.contenance_m2),
]

SELECTION = """
SELECT p.id, p.code_insee, c.nom AS commune, p.section, p.numero, p.prefixe, p.contenance_m2, p.surface_geom_m2,
       n.note, n.composantes->'surface_utile'->>'etat' AS zonage, n.composantes->'absence_bati'->>'etat' AS bati,
       (n.composantes->'absence_bati'->>'valeur')::float AS bati_pct, n.composantes->'risques'->>'etat' AS risque,
       coalesce(z.fam, '{}') AS familles, coalesce(r.niv, '{}') AS niveaux, coalesce(r.contact, false) AS risque_contact,
       coalesce(v.qual, '{}') AS qualites, md5(p.id || :graine) AS h
FROM parcelle p JOIN commune c USING (code_insee)
JOIN parcelle_note n ON n.parcelle_id = p.id AND n.poids_version = 'defaut-v1'
LEFT JOIN (SELECT parcelle_id, array_agg(DISTINCT famille ORDER BY famille) FILTER (WHERE etat = 'recouvrement') fam
           FROM parcelle_zone GROUP BY 1) z ON z.parcelle_id = p.id
LEFT JOIN (SELECT parcelle_id, array_agg(DISTINCT niveau ORDER BY niveau) FILTER (WHERE etat = 'recouvrement') niv,
                  bool_or(etat = 'contact') contact
           FROM parcelle_contrainte WHERE type_objet = 'zone_risque' GROUP BY 1) r ON r.parcelle_id = p.id
LEFT JOIN (SELECT parcelle_id, array_agg(DISTINCT qualite_lien ORDER BY qualite_lien) qual
           FROM mutation_parcelle GROUP BY 1) v ON v.parcelle_id = p.id
"""


@dataclass
class Verdict:
    statut: str
    resume: str
    detail: str = ""


@dataclass
class Fiche:
    """Une parcelle de l'échantillon : ce que dit la base, puis le verdict de chaque comparaison."""

    id: str
    code_insee: str
    commune: str
    strates: list[str]
    base: dict[str, Any] = field(default_factory=dict)
    verdicts: dict[str, Verdict] = field(default_factory=dict)


# --- échantillon ---------------------------------------------------------------------------------------

def tirer_echantillon(conn, graine: str) -> list[Fiche]:
    df = pd.read_sql_query(text(SELECTION), conn, params={"graine": graine}).sort_values("h")
    for col in ("familles", "niveaux", "qualites"):
        df[col] = df[col].apply(lambda v: list(v) if v is not None else [])
    deja: dict[str, Fiche] = {}
    communes: set[str] = set()
    for libelle, nombre, condition in STRATES:
        candidats = df[[bool(condition(r)) for r in df.itertuples()]]
        pris = 0
        # D'abord une commune encore absente de l'échantillon ; à défaut (strate concentrée), n'importe laquelle.
        for passe in (0, 1):
            for r in candidats.itertuples():
                if pris >= nombre:
                    break
                if r.id in deja or (passe == 0 and r.code_insee in communes):
                    continue
                deja[r.id] = Fiche(r.id, r.code_insee, r.commune, [libelle])
                communes.add(r.code_insee)
                pris += 1
        if pris < nombre:
            print(f"[exactitude] strate « {libelle} » : {pris}/{nombre} parcelle(s) disponible(s)", file=sys.stderr)
    # Une parcelle tirée pour une strate peut en illustrer d'autres : on les note toutes.
    lignes = {r.id: r for r in df[df["id"].isin(list(deja))].itertuples()}
    for f in deja.values():
        for libelle, _, condition in STRATES:
            if libelle not in f.strates and bool(condition(lignes[f.id])):
                f.strates.append(libelle)
    return list(deja.values())


# --- lecture de la base ---------------------------------------------------------------------------------

def lire_base(conn, f: Fiche) -> None:
    p = conn.execute(text("""
        SELECT p.contenance_m2, p.surface_geom_m2, p.section, p.numero, p.prefixe, ST_AsBinary(p.geom) AS geom,
               n.note, n.composantes, c.code_departement, ST_AsBinary(c.geom) AS commune_geom
        FROM parcelle p JOIN parcelle_note n ON n.parcelle_id = p.id AND n.poids_version = 'defaut-v1'
        JOIN commune c ON c.code_insee = p.code_insee WHERE p.id = :id"""), {"id": f.id}).mappings().one()
    zones = conn.execute(text("""
        SELECT zu.id_source, zu.libelle, zu.famille, zu.partition, z.intersection_m2, z.part_pct, z.etat
        FROM parcelle_zone z JOIN zone_urba zu ON zu.id = z.zone_id WHERE z.parcelle_id = :id"""),
        {"id": f.id}).mappings().all()
    risques = conn.execute(text("""
        SELECT r.niveau, r.type_zone, c.intersection_m2, c.part_pct, c.etat FROM parcelle_contrainte c
        JOIN zone_risque r ON r.id = c.objet_id WHERE c.parcelle_id = :id AND c.type_objet = 'zone_risque'"""),
        {"id": f.id}).mappings().all()
    bati = conn.execute(text("""
        SELECT b.origine, pb.etat, pb.intersection_m2 FROM parcelle_batiment pb JOIN batiment b ON b.id = pb.batiment_id
        WHERE pb.parcelle_id = :id"""), {"id": f.id}).mappings().all()
    emprise = conn.execute(text("""
        SELECT coalesce(ST_Area(ST_Intersection(p.geom, ST_Union(b.geom))), 0) FROM parcelle p
        JOIN parcelle_batiment pb ON pb.parcelle_id = p.id AND pb.etat = 'recouvrement'
        JOIN batiment b ON b.id = pb.batiment_id WHERE p.id = :id GROUP BY p.geom"""), {"id": f.id}).scalar()
    ventes = conn.execute(text("""
        SELECT m.id, m.date_mutation, m.valeur_fonciere, m.nb_parcelles, m.nature_mutation, mp.qualite_lien,
               (SELECT count(*) FROM mutation m2 WHERE m2.id = m.id) AS lignes_mutation
        FROM mutation_parcelle mp JOIN mutation m ON m.id = mp.mutation_id WHERE mp.parcelle_id = :id
        ORDER BY m.date_mutation"""), {"id": f.id}).mappings().all()
    versions = {r.couche: r for r in conn.execute(text("""
        SELECT couche, millesime, publie_le FROM couverture WHERE perimetre = :insee AND statut <> 'INCONNU'"""),
        {"insee": f.code_insee}).all()}
    f.base = {
        "contenance_m2": p["contenance_m2"], "surface_geom_m2": float(p["surface_geom_m2"]),
        "section": p["section"], "numero": p["numero"], "prefixe": p["prefixe"] or "000",
        "geom": wkb.loads(bytes(p["geom"])), "commune_geom": wkb.loads(bytes(p["commune_geom"])),
        "departement": p["code_departement"] or f.code_insee[:2], "note": float(p["note"]),
        "composantes": p["composantes"], "zones": [dict(z) for z in zones], "risques": [dict(r) for r in risques],
        "bati": [dict(b) for b in bati], "emprise_m2": float(emprise or 0), "ventes": [dict(v) for v in ventes],
        "versions": versions,
    }


# --- géométrie --------------------------------------------------------------------------------------------

def etat_intersection(m2: float, part_pct: float) -> str:
    """Même règle que l'import (ingestion.croisements) : recouvrement au-delà des DEUX seuils de bruit."""
    return "recouvrement" if m2 > SEUIL_BRUIT_M2 and part_pct > SEUIL_BRUIT_PCT else "contact"


def intersections(parcelle_l93, objets: list[tuple[Any, Any]]) -> list[tuple[Any, float, float, str]]:
    """(cle, géométrie L93) -> (cle, m², part %, état) pour les objets qui touchent la parcelle."""
    sortie = []
    aire = parcelle_l93.area
    for cle, g in objets:
        if g is None or g.is_empty or not g.intersects(parcelle_l93):
            continue
        if not g.is_valid:
            g = shapely.make_valid(g)
        m2 = parcelle_l93.intersection(g).area
        part = 100.0 * m2 / aire if aire > 0 else 0.0
        sortie.append((cle, m2, part, etat_intersection(m2, part)))
    return sortie


def bbox_wgs84(g_l93, marge_m: float = 2.0) -> dict:
    x0, y0, x1, y1 = g_l93.buffer(marge_m).bounds
    poly = shapely.box(x0, y0, x1, y1)
    return shapely.geometry.mapping(vers_wgs84(poly))


def bbox_l93(g_l93, marge_m: float = 2.0) -> str:
    x0, y0, x1, y1 = g_l93.buffer(marge_m).bounds
    return f"{x0:.2f},{y0:.2f},{x1:.2f},{y1:.2f},urn:ogc:def:crs:EPSG::2154"


def tolere(ecart_m2: float, aire: float) -> bool:
    return abs(ecart_m2) <= max(TOL_SURFACE_M2, aire * TOL_SURFACE_PCT / 100)


# --- comparaisons -----------------------------------------------------------------------------------------

class Comparateur:
    def __init__(self, http: Http):
        self.http = http
        self.rnu: dict[str, bool] = {}
        self.etalab: dict[str, dict[str, dict]] = {}
        self.etalab_millesime: dict[str, str | None] = {}
        self.risque_commune: dict[str, dict] = {}
        self.dvf: pd.DataFrame | None = None
        self.dvf_annees: list[int] = []
        self.sources: dict[str, str] = {}

    # identifiant, contenance, superficie
    def cadastre(self, f: Fiche) -> tuple[Verdict, Verdict]:
        b = f.base
        # Identifiant cadastral = INSEE (5) + préfixe (3) + section (2) + numéro (4) : API Carto veut la
        # section sur 2 caractères et le numéro sur 4, alors que la base les garde sans zéros (Etalab).
        params = {"code_insee": f.code_insee, "com_abs": f.id[5:8], "section": f.id[8:10], "numero": f.id[10:14]}
        d = self.http.json(API_CADASTRE, params)
        self.sources["API Carto cadastre"] = API_CADASTRE + " (IGN, PCI)"
        feats = [x for x in d.get("features", []) if x["properties"].get("idu") == f.id]
        if not feats:
            autres = [x["properties"].get("idu") for x in d.get("features", [])]
            section = self.http.json(API_CADASTRE, {k: v for k, v in params.items() if k != "numero"} | {"_limit": 1000})
            numeros = sorted(x["properties"].get("numero") or "" for x in section.get("features", []))
            publie = f" ; API Carto publie la section {f.id[8:10]} jusqu'au n° {numeros[-1]}" if numeros else ""
            v = self._departager_cadastre(
                f, f"absente de l'API Carto (réponse : {autres or 'aucune parcelle'}{publie})", None)
            ref = self._etalab(f.code_insee, b["departement"]).get(f.id)
            if ref is None:
                return v, Verdict(v.statut, "superficie non comparable (parcelle absente des deux publications)")
            # Repli : la superficie se compare au cadastre Etalab en ligne, seule publication qui la porte.
            g_ref = vers_l93(shape(ref["geometry"]))
            sym = b["geom"].symmetric_difference(g_ref).area
            texte = (f"absente de l'API Carto ; Etalab {self.etalab_millesime.get(f.code_insee)} {fr(g_ref.area, 1)} m², "
                     f"base {fr(b['surface_geom_m2'], 1)} m² (différence symétrique {fr(sym, 1)} m²)")
            ok = tolere(b["surface_geom_m2"] - g_ref.area, g_ref.area) and sym <= max(TOL_SURFACE_M2, g_ref.area * 0.01)
            return v, Verdict(EXPLIQUE if ok else ECART, texte,
                              "comparée au cadastre Etalab faute de publication API Carto" if ok else "")
        props = feats[0]["properties"]
        g_ligne = vers_l93(shape(feats[0]["geometry"]))
        cont_ligne = props.get("contenance")
        if cont_ligne == b["contenance_m2"]:
            v_id = Verdict(CONFORME, f"{f.id}, contenance {fr(cont_ligne)} m²")
        else:
            v_id = self._departager_cadastre(
                f, f"contenance base {fr(b['contenance_m2'])} m² ≠ API Carto {fr(cont_ligne)} m²", "contenance")
        aire_ligne = g_ligne.area
        ecart = b["surface_geom_m2"] - aire_ligne
        sym = b["geom"].symmetric_difference(g_ligne).area
        texte = (f"base {fr(b['surface_geom_m2'], 1)} m², API Carto {fr(aire_ligne, 1)} m² "
                 f"(écart {fr(ecart, 1)} m², différence symétrique {fr(sym, 1)} m²)")
        if tolere(ecart, aire_ligne) and sym <= max(TOL_SURFACE_M2, aire_ligne * 0.01):
            v_surf = Verdict(CONFORME, texte)
        else:
            v_surf = self._departager_cadastre(f, texte, "geom")
        return v_id, v_surf

    def _departager_cadastre(self, f: Fiche, constat: str, quoi: str | None) -> Verdict:
        """API Carto (PCI IGN) et Etalab (DGFiP) sont deux publications du plan cadastral, à des
        millésimes différents. Si le fichier Etalab « latest » (source de l'import) redonne la valeur de la
        base, l'écart vient de la source en ligne, pas de l'import."""
        b = f.base
        ref = self._etalab(f.code_insee, b["departement"]).get(f.id)
        mill_base = b["versions"].get("parcelle").millesime if b["versions"].get("parcelle") else None
        mill_ligne = self.etalab_millesime.get(f.code_insee)
        if ref is None:
            if mill_ligne and mill_base and mill_ligne > mill_base:
                return Verdict(EXPLIQUE, constat, f"parcelle absente du cadastre Etalab {mill_ligne} "
                                                  f"(base au {mill_base}) : modifiée depuis l'import")
            return Verdict(ECART, constat, f"parcelle absente du cadastre Etalab {mill_ligne} lui-même")
        if quoi == "contenance" or quoi is None:
            fidele = ref["contenance"] == b["contenance_m2"]
            detail_ref = f"Etalab {mill_ligne} : contenance {fr(ref['contenance'])} m²"
        else:
            g_ref = vers_l93(shape(ref["geometry"]))
            fidele = b["geom"].symmetric_difference(g_ref).area <= max(TOL_SURFACE_M2, g_ref.area * 0.01)
            detail_ref = f"Etalab {mill_ligne} : {fr(g_ref.area, 1)} m², géométrie {'identique' if fidele else 'différente'}"
        if fidele:
            return Verdict(EXPLIQUE, constat, f"{detail_ref} = base : écart entre les deux publications officielles "
                                              "du cadastre (PCI IGN d'API Carto et Etalab DGFiP), pas d'erreur d'import")
        if mill_ligne and mill_base and mill_ligne > mill_base:
            return Verdict(EXPLIQUE, constat, f"{detail_ref} ; base au millésime {mill_base} : modifiée depuis l'import")
        return Verdict(ECART, constat, f"{detail_ref} ≠ base, au même millésime {mill_base}")

    def _etalab(self, insee: str, dep: str) -> dict[str, dict]:
        if insee not in self.etalab:
            url = ETALAB_PARCELLES.format(dep=dep, insee=insee)
            chemin = self.http.fichier_du_jour(url, f"etalab-{insee}-parcelles.json.gz")
            finale = str(self.http.client.head(url).url)
            m = re.search(r"/(\d{4}-\d{2}-\d{2})/", finale)
            self.etalab_millesime[insee] = m.group(1) if m else None
            with gzip.open(chemin, "rt", encoding="utf-8") as fh:
                d = json.load(fh)
            self.etalab[insee] = {x["properties"]["id"]: {"contenance": x["properties"].get("contenance"),
                                                          "geometry": x["geometry"]} for x in d["features"]}
            self.sources["cadastre Etalab"] = ETALAB_PARCELLES.split("{dep}")[0] + "… (départage)"
        return self.etalab[insee]

    # zonage
    def zonage(self, f: Fiche) -> Verdict:
        b = f.base
        comp = b["composantes"]["surface_utile"]
        if f.code_insee not in self.rnu:
            d = self.http.json(f"{API_GPU}/municipality", {"insee": f.code_insee})
            self.rnu[f.code_insee] = any(x["properties"].get("is_rnu") for x in d.get("features", []))
        self.sources["API Carto GPU"] = API_GPU + " (municipality, zone-urba)"
        d = self.http.json(f"{API_GPU}/zone-urba", {"geom": json.dumps(bbox_wgs84(b["geom"]))})
        feats = [x for x in d.get("features", []) if x["properties"].get("gpu_status", "production") == "production"]
        objets = [(x["properties"], vers_l93(shape(x["geometry"]))) for x in feats if x.get("geometry")]
        lignes = intersections(b["geom"], [(i, g) for i, (_, g) in enumerate(objets)])
        en_ligne = {}
        for i, m2, part, etat in lignes:
            props = objets[i][0]
            en_ligne[str(props.get("gid"))] = {"libelle": props.get("libelle"), "famille": famille_zone(props.get("typezone")),
                                               "m2": m2, "part": part, "etat": etat, "partition": props.get("partition"),
                                               "maj": props.get("gpu_timestamp")}
        rec_ligne = {k: v for k, v in en_ligne.items() if v["etat"] == "recouvrement"}
        rec_base = {z["id_source"]: z for z in b["zones"] if z["etat"] == "recouvrement"}

        def lib(zs: dict) -> str:
            return ", ".join(f"{z['libelle']} ({z['famille']}) {fr(z.get('part', z.get('part_pct')), 1)} %"
                             for z in sorted(zs.values(), key=lambda z: -(z.get("part") or z.get("part_pct") or 0))) or "aucune"

        if self.rnu[f.code_insee]:
            if comp["etat"] == "inconnu" and not rec_base:
                return Verdict(CONFORME, "commune au RNU selon le GPU ; base : zonage INCONNU")
            return Verdict(ECART, f"commune au RNU selon le GPU mais base : {comp['etat']} ({lib(rec_base)})")
        if not rec_ligne:
            if comp["etat"] == "inconnu" and not rec_base:
                return Verdict(CONFORME, "aucune zone du PLU sur la parcelle (GPU) ; base : zonage INCONNU (hors zone)")
            return Verdict(ECART, f"GPU : aucune zone en recouvrement ; base : {lib(rec_base)}")
        su_ligne = sum(z["m2"] for z in rec_ligne.values() if z["famille"] in ("U", "AU"))
        su_base = comp.get("valeur")
        texte = f"GPU : {lib(rec_ligne)} ; base : {lib(rec_base)}"
        memes_zones = set(rec_ligne) == set(rec_base)
        if comp["etat"] == "inconnu":
            return Verdict(ECART, texte, "la base dit zonage INCONNU alors que le GPU publie des zones sur la parcelle")
        surface_ok = tolere((su_base or 0) - su_ligne, b["surface_geom_m2"])
        if memes_zones and surface_ok:
            return Verdict(CONFORME, texte + f" ; U/AU {fr(su_ligne, 1)} m² (base {fr(su_base or 0, 1)} m²)")
        # Un PLU republié change les identifiants (gid) : comparer alors libellés, familles et surfaces.
        mill = b["versions"].get("zone_urba").millesime if b["versions"].get("zone_urba") else None
        maj = max((z["maj"] or "")[:10] for z in rec_ligne.values())
        memes_libelles = ({(z["libelle"], z["famille"]) for z in rec_ligne.values()}
                          == {(z["libelle"], z["famille"]) for z in rec_base.values()})
        if memes_libelles and surface_ok:
            return Verdict(EXPLIQUE, texte, f"mêmes zones et surfaces, identifiants GPU différents : document "
                                            f"republié (mise à jour GPU {maj}, base au {mill})")
        if mill and maj > mill:
            return Verdict(EXPLIQUE, texte + f" ; U/AU {fr(su_ligne, 1)} m² (base {fr(su_base or 0, 1)} m²)",
                           f"document mis à jour sur le GPU le {maj}, après l'import (base au {mill})")
        return Verdict(ECART, texte + f" ; U/AU {fr(su_ligne, 1)} m² (base {fr(su_base or 0, 1)} m²)")

    # bâti
    def bati(self, f: Fiche) -> Verdict:
        b = f.base
        comp = b["composantes"]["absence_bati"]
        objets: list[tuple[str, Any]] = []
        for typename, origine in (("BDTOPO_V3:batiment", "bdtopo"), ("CADASTRALPARCELS.PARCELLAIRE_EXPRESS:batiment",
                                                                      "cadastre")):
            d = self.http.json(WFS_GEOPF, {
                "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": typename,
                "OUTPUTFORMAT": "application/json", "SRSNAME": "EPSG:2154", "BBOX": bbox_l93(b["geom"]), "COUNT": 5000})
            for x in d.get("features", []):
                if x["properties"].get("etat_de_l_objet") == "En projet" or not x.get("geometry"):
                    continue
                objets.append((origine, shapely.force_2d(shape(x["geometry"]))))
        self.sources["Géoplateforme WFS"] = WFS_GEOPF + " (BDTOPO_V3:batiment, PARCELLAIRE_EXPRESS:batiment)"
        lignes = intersections(b["geom"], [(i, g) for i, (_, g) in enumerate(objets)])
        rec = [i for i, _, _, e in lignes if e == "recouvrement"]
        origines = sorted({objets[i][0] for i in rec})
        if rec:
            union = unary_union([shapely.make_valid(objets[i][1]) for i in rec])
            emprise = b["geom"].intersection(union).area
        else:
            emprise = 0.0
        pct_ligne = 100.0 * emprise / b["surface_geom_m2"] if b["surface_geom_m2"] else 0.0
        etat_ligne = "present" if rec else "absent"
        pct_base = comp.get("valeur") or 0.0
        texte = (f"en ligne : {len(rec)} bâtiment(s) {'/'.join(origines) or ''} emprise {fr(pct_ligne, 1)} % ; "
                 f"base : {comp['etat']} {fr(pct_base, 1)} % ({len([x for x in b['bati'] if x['etat'] == 'recouvrement'])} objet(s))")
        if comp["etat"] == etat_ligne and abs(pct_ligne - pct_base) <= TOL_EMPRISE_PTS:
            return Verdict(CONFORME, texte)
        return Verdict(ECART, texte)

    # risque inondation
    def _wfs_georisques(self, base: str, couche: str, bbox: str) -> list[dict]:
        params = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": f"ms:{couche}",
                  "outputFormat": FORMAT_GEOJSON_GEORISQUES, "srsName": "EPSG:2154", "bbox": bbox, "count": 5000}
        rep = self.http.get(base, params)
        if not rep.content.strip():
            # Constaté à l'import : ces WFS rendent un corps VIDE sans objet ; on le vérifie par le comptage.
            p = {k: v for k, v in params.items() if k not in ("outputFormat", "count")}
            p["resultType"] = "hits"
            m = re.search(r'numberMatched="(\d+)"', self.http.get(base, p).text)
            if m and int(m.group(1)) == 0:
                return []
            raise SourceEnLigneIndisponible(f"{base} {couche} : réponse vide, comptage {m.group(1) if m else '?'}")
        try:
            return rep.json().get("features", [])
        except ValueError as exc:
            raise SourceEnLigneIndisponible(f"{base} {couche} : réponse non GeoJSON") from exc

    def _couverture_risque(self, f: Fiche) -> dict:
        if f.code_insee not in self.risque_commune:
            g = f.base["commune_geom"]
            bb = bbox_l93(g, 0)
            limites = [shape(x["geometry"]) for x in self._wfs_georisques(WFS_TRI, "LIMITETRI_FXX", bb) if x.get("geometry")]
            tri = any(l.intersects(g) for l in limites)
            ppri = [x for x in self._wfs_georisques(WFS_PPR, "PPRN_PERIMETRE_INOND", bb)
                    if x.get("geometry") and shape(x["geometry"]).intersects(g)]
            liste = self.http.json(API_GEORISQUES_TRI, {"code_insee": f.code_insee}).get("data", [])
            self.risque_commune[f.code_insee] = {
                "tri_carte": tri, "ppri": len(ppri),
                "tri_gaspar": sorted({t.get("libelle_tri") for t in liste if t.get("libelle_tri")})}
        return self.risque_commune[f.code_insee]

    def risque(self, f: Fiche) -> Verdict:
        b = f.base
        comp = b["composantes"]["risques"]
        self.sources["Géorisques"] = (f"{WFS_TRI} (cartes TRI), {WFS_PPR} (PPRI), {API_GEORISQUES_TRI}")
        couv = self._couverture_risque(f)
        connu = couv["tri_carte"] or couv["ppri"] > 0
        objets: list[tuple[str, Any]] = []
        bb = bbox_l93(b["geom"])
        for couche, niveau in SCENARIOS_TRI.items():
            objets += [(niveau, shape(x["geometry"])) for x in self._wfs_georisques(WFS_TRI, couche, bb) if x.get("geometry")]
        objets += [("perimetre", shape(x["geometry"])) for x in self._wfs_georisques(WFS_PPR, "PPRN_PERIMETRE_INOND", bb)
                   if x.get("geometry")]
        lignes = intersections(b["geom"], [(i, g) for i, (_, g) in enumerate(objets)])
        niv_ligne = sorted({objets[i][0] for i, _, _, e in lignes if e == "recouvrement"})
        contact_ligne = sorted({objets[i][0] for i, _, _, e in lignes if e == "contact"} - set(niv_ligne))
        niv_base = sorted({r["niveau"] for r in b["risques"] if r["etat"] == "recouvrement"})
        info_tri = ("TRI GASPAR : " + ", ".join(couv["tri_gaspar"])) if couv["tri_gaspar"] else "aucun TRI GASPAR"
        commune = (f"commune : carte TRI {'oui' if couv['tri_carte'] else 'non'}, PPRI {couv['ppri']} ; {info_tri}")
        if not connu:
            if comp["etat"] == "inconnu":
                return Verdict(CONFORME, f"aucune carte TRI ni PPRI sur la commune ; base : INCONNU ({commune})")
            return Verdict(ECART, f"aucune carte en ligne mais base : {comp['etat']} ({commune})")
        attendu = "present" if niv_ligne else "absent"
        texte = (f"en ligne : {', '.join(niv_ligne) or 'hors zone'}"
                 + (f" (contact : {', '.join(contact_ligne)})" if contact_ligne else "")
                 + f" ; base : {comp['etat']} {', '.join(niv_base)} ({commune})")
        if comp["etat"] == attendu and niv_ligne == niv_base:
            return Verdict(CONFORME, texte)
        return Verdict(ECART, texte)

    # ventes DVF
    def _charger_dvf(self, dep: str, annees: list[int]) -> pd.DataFrame:
        if self.dvf is None:
            tables = []
            for annee in annees:
                url = DVF_DEPARTEMENT.format(annee=annee, dep=dep)
                chemin = self.http.fichier_du_jour(url, f"dvf-{annee}-{dep}.csv.gz")
                df = pd.read_csv(chemin, compression="gzip", low_memory=False,
                                 usecols=["id_mutation", "date_mutation", "numero_disposition", "nature_mutation",
                                          "valeur_fonciere", "id_parcelle"],
                                 dtype={"id_mutation": str, "numero_disposition": str, "id_parcelle": str})
                tables.append(df)
            self.dvf = pd.concat(tables, ignore_index=True)
            self.dvf_annees = annees
            self.sources["DVF géolocalisé"] = DVF_DEPARTEMENT.format(annee="{" + ",".join(map(str, annees)) + "}", dep=dep)
        return self.dvf

    def ventes(self, f: Fiche, annees: list[int]) -> Verdict:
        b = f.base
        dvf = self._charger_dvf(b["departement"], annees)
        ids = sorted(set(dvf.loc[dvf["id_parcelle"] == f.id, "id_mutation"]))
        en_ligne = {}
        for i in ids:
            l = dvf[dvf["id_mutation"] == i]
            valeur = pd.to_numeric(l.groupby("numero_disposition")["valeur_fonciere"].max(), errors="coerce").sum(min_count=1)
            en_ligne[i] = {"date": str(l["date_mutation"].iloc[0]), "valeur": None if pd.isna(valeur) else float(valeur),
                           "nb_parcelles": int(l["id_parcelle"].dropna().nunique()), "lignes": len(l)}
        base = {v["id"]: v for v in b["ventes"]}
        if not en_ligne and not base:
            return Verdict(CONFORME, f"aucune vente {annees[0]}–{annees[-1]} en ligne ni en base")
        ecarts = []
        for i in sorted(set(en_ligne) | set(base)):
            o, m = en_ligne.get(i), base.get(i)
            if o is None:
                ecarts.append(f"{i} en base, absente en ligne")
                continue
            if m is None:
                ecarts.append(f"{i} du {o['date']} en ligne, absente de la base")
                continue
            if str(m["date_mutation"]) != o["date"]:
                ecarts.append(f"{i} date base {m['date_mutation']} ≠ {o['date']}")
            vb = float(m["valeur_fonciere"]) if m["valeur_fonciere"] is not None else None
            if (vb is None) != (o["valeur"] is None) or (vb is not None and abs(vb - o["valeur"]) > 0.01):
                ecarts.append(f"{i} valeur base {fr(vb)} € ≠ {fr(o['valeur'])} €")
            if m["nb_parcelles"] != o["nb_parcelles"]:
                ecarts.append(f"{i} parcelles base {m['nb_parcelles']} ≠ {o['nb_parcelles']}")
            if m["lignes_mutation"] != 1:
                ecarts.append(f"{i} présente {m['lignes_mutation']} fois dans la table des mutations (prix dupliqué)")
        resume = "; ".join(f"{i} {o['date']} {fr(o['valeur'])} € {o['nb_parcelles']} parcelle(s)"
                           for i, o in sorted(en_ligne.items(), key=lambda kv: kv[1]["date"]))
        if not ecarts:
            return Verdict(CONFORME, f"{len(en_ligne)} mutation(s) identiques (date, valeur comptée une fois, "
                                     f"nombre de parcelles) : {resume}")
        return Verdict(ECART, "; ".join(ecarts), f"en ligne : {resume or 'aucune'}")


# --- rapport ------------------------------------------------------------------------------------------------

CONTROLES = [("cadastre", "Identifiant et contenance"), ("superficie", "Superficie géométrique"), ("zonage", "Zonage"),
             ("bati", "Bâti"), ("risque", "Risque inondation"), ("ventes", "Ventes DVF")]


def rapport(fiches: list[Fiche], graine: str, debut: datetime, duree_s: float, sources: dict[str, str],
            appels: int, annees: list[int]) -> str:
    comptes = {c: {s: 0 for s in SYMBOLE} for c, _ in CONTROLES}
    for f in fiches:
        for c, _ in CONTROLES:
            comptes[c][f.verdicts[c].statut] += 1
    total = {s: sum(comptes[c][s] for c, _ in CONTROLES) for s in SYMBOLE}
    communes = sorted({f.code_insee for f in fiches})
    strates = sorted({s for f in fiches for s in f.strates})
    avec_vente = sum(1 for f in fiches if f.base["ventes"])
    o = [
        "# Recette d'exactitude — 30 parcelles comparées aux sources officielles en ligne",
        "",
        f"Produit par `python -m recette.exactitude --graine {graine}` le {debut:%d/%m/%Y à %H:%M} "
        f"({fr(duree_s)} s, {appels} appels aux services en ligne). Base locale `uniwork` (54 communes) ; "
        "rejouer la commande refait le tirage (identique pour la même graine et la même base) et relit les sources.",
        "",
        "## Résultat",
        "",
        f"- **{len(fiches)} parcelles**, {len(communes)} communes différentes, {len(strates)} strates ; "
        f"{avec_vente} avec vente DVF, {len(fiches) - avec_vente} sans.",
        f"- **{len(fiches) * len(CONTROLES)} comparaisons** : {total[CONFORME]} conformes, "
        f"{total[EXPLIQUE]} écarts expliqués par la source (millésime), **{total[ECART]} écarts inexpliqués**, "
        f"{total[NON_VERIFIABLE]} non vérifiables (source en ligne indisponible).",
        "",
        md(["contrôle", "✅ conforme", "⚠️ expliqué", "❌ écart", "❔ non vérifiable"],
           [[lib, comptes[c][CONFORME], comptes[c][EXPLIQUE], comptes[c][ECART], comptes[c][NON_VERIFIABLE]]
            for c, lib in CONTROLES]),
        "",
        "## Échantillon et verdicts",
        "",
        md(["#", "parcelle", "commune", "strates", "note"] + [lib.split(" ")[0] for _, lib in CONTROLES],
           [[i + 1, f"`{f.id}`", f"{f.commune} ({f.code_insee})", " ; ".join(f.strates), fr(f.base["note"], 1)]
            + [SYMBOLE[f.verdicts[c].statut] for c, _ in CONTROLES] for i, f in enumerate(fiches)]),
        "",
        "## Écarts et cas expliqués",
        "",
    ]
    rien = True
    for f in fiches:
        for c, lib in CONTROLES:
            v = f.verdicts[c]
            if v.statut == CONFORME:
                continue
            rien = False
            o.append(f"- {SYMBOLE[v.statut]} **{v.statut}** — `{f.id}` ({f.commune}), {lib.lower()} : {v.resume}"
                     + (f". {v.detail}" if v.detail else ""))
    if rien:
        o.append("Aucun : les 180 comparaisons sont conformes.")
    o += ["", "## Détail par parcelle", ""]
    for i, f in enumerate(fiches):
        o.append(f"### {i + 1}. `{f.id}` — {f.commune} ({f.code_insee})")
        o.append(f"Strates : {' ; '.join(f.strates)}. Note de la base : {fr(f.base['note'], 1)} (defaut-v1).")
        o.append("")
        for c, lib in CONTROLES:
            v = f.verdicts[c]
            o.append(f"- {SYMBOLE[v.statut]} {lib} : {v.resume}" + (f" — {v.detail}" if v.detail else ""))
        o.append("")
    o += [
        "## Méthode",
        "",
        "- **Tirage** : chaque parcelle de la base reçoit l'empreinte md5(identifiant + graine) ; pour chaque strate, "
        "dans l'ordre ci-dessous, les parcelles qui la remplissent sont prises par empreinte croissante, une commune "
        "encore absente de l'échantillon d'abord. Une parcelle porte toutes les strates qu'elle remplit.",
        "- **Strates** : " + " ; ".join(f"{lib} ({n})" for lib, n, _ in STRATES) + ".",
        f"- **Seuil de bruit** (identique à l'import) : une intersection est un recouvrement au-delà de "
        f"{fr(SEUIL_BRUIT_M2)} m² ET {fr(SEUIL_BRUIT_PCT, 1)} % de la parcelle ; sinon un simple contact.",
        f"- **Tolérances** : superficie et surface U/AU ±max({fr(TOL_SURFACE_M2)} m², {fr(TOL_SURFACE_PCT, 1)} %) et "
        f"différence symétrique ≤ 1 % ; emprise bâtie ±{fr(TOL_EMPRISE_PTS)} points ; contenance, zones (identifiant "
        "GPU), niveaux d'aléa, mutations (identifiant, date, valeur au centime, nombre de parcelles) : égalité stricte.",
        "- **Écart expliqué** : seulement quand une preuve en ligne l'explique — le fichier Etalab « latest » redonne "
        "la valeur de la base (deux publications du cadastre à des millésimes différents), ou la source a été mise "
        "à jour après l'import (date GPU ou millésime Etalab postérieurs). Tout le reste est un écart inexpliqué.",
        "- **Zonage** : zones du GPU « en production » sur l'emprise de la parcelle, intersectées avec la géométrie "
        "de la BASE (on contrôle les zones et leur croisement, pas le cadastre). Commune au RNU (`is_rnu`) : le "
        "zonage attendu est INCONNU.",
        "- **Bâti** : union des bâtiments BD TOPO (hors « En projet ») et PCI Express en recouvrement — mêmes deux "
        "familles de sources que l'import (BD TOPO et cadastre).",
        "- **Risque** : critère attendu INCONNU si aucune carte TRI ni aucun périmètre de PPRI ne touche la commune "
        "(règle de l'import : une parcelle « hors zone » ne prouve rien sans carte) ; sinon niveaux recouvrant la "
        "parcelle. La liste GASPAR des TRI est donnée à titre d'information.",
        f"- **DVF** : fichiers départementaux geo-dvf des années {annees[0]} à {annees[-1]} ; valeur = somme des "
        "dispositions distinctes (le prix est répété sur chaque ligne d'une disposition).",
        "",
        "Sources interrogées :",
        "",
        *[f"- {k} : {v}" for k, v in sorted(sources.items())],
        "",
    ]
    return "\n".join(o)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--graine", default="recette-v1")
    ap.add_argument("--sortie", default=str(RACINE_DEPOT / "docs" / "rapports" / "exactitude.md"))
    args = ap.parse_args(argv)
    debut = datetime.now()
    t0 = time.monotonic()
    engine = moteur()
    http = Http()
    comp = Comparateur(http)
    with engine.connect() as conn:
        fiches = tirer_echantillon(conn, args.graine)
        for f in fiches:
            lire_base(conn, f)
        annees = [int(a) for a in conn.execute(text(
            "SELECT DISTINCT extract(year FROM date_mutation)::int FROM mutation ORDER BY 1")).scalars()]
    print(f"[exactitude] {len(fiches)} parcelles tirées dans {len({f.code_insee for f in fiches})} communes")
    for n, f in enumerate(fiches, 1):
        for cle, fonction in (("cadastre", None), ("zonage", comp.zonage), ("bati", comp.bati),
                              ("risque", comp.risque), ("ventes", lambda x: comp.ventes(x, annees))):
            try:
                if cle == "cadastre":
                    f.verdicts["cadastre"], f.verdicts["superficie"] = comp.cadastre(f)
                else:
                    f.verdicts[cle] = fonction(f)
            except SourceEnLigneIndisponible as exc:
                v = Verdict(NON_VERIFIABLE, f"source en ligne indisponible : {exc}")
                f.verdicts[cle] = v
                if cle == "cadastre":
                    f.verdicts["superficie"] = v
        etats = " ".join(SYMBOLE[f.verdicts[c].statut] for c, _ in CONTROLES)
        print(f"[exactitude] {n:2d}/{len(fiches)} {f.id} {f.commune:<28} {etats}", flush=True)
    texte = rapport(fiches, args.graine, debut, time.monotonic() - t0, comp.sources, http.appels, annees)
    sortie = Path(args.sortie)
    sortie.parent.mkdir(parents=True, exist_ok=True)
    sortie.write_text(texte, encoding="utf-8", newline="\n")
    statuts = [f.verdicts[c].statut for f in fiches for c, _ in CONTROLES]
    print(f"[exactitude] rapport : {sortie} — " + ", ".join(f"{s} {statuts.count(s)}" for s in SYMBOLE))
    if NON_VERIFIABLE in statuts:
        return 2
    return 1 if ECART in statuts else 0


if __name__ == "__main__":
    raise SystemExit(main())
