"""Géorisques : zones inondables en périmètres géographiques.

- Cartes des territoires à risque important d'inondation (TRI, directive inondation),
  débordement de cours d'eau, trois scénarios : fréquent (01For), moyen (02Moy, crue de
  référence ~centennale), extrême (04Fai). Service WFS www.georisques.gouv.fr/services.
  La couverture TRI de la commune est lue dans la couche LIMITETRI_FXX.
- Périmètres des PPR inondation (PPRN_PERIMETRE_INOND), WFS mapsref.brgm.fr.
- Atlas des zones inondables (AZI) : l'API Géorisques ne publie que la LISTE des AZI par
  commune, sans géométrie (constaté le 11/12/2026). La liste est conservée (couche « azi »,
  information) ; la géométrie est marquée indisponible dans la couverture.
"""

from __future__ import annotations

import re
from typing import Any

import geopandas as gpd
import pandas as pd

from ingestion.brut import SourceIndisponible
from ingestion.parametres import WFS_PAGE
from ingestion.sources import ContexteCommune, Indisponible, Lot

COUCHES = ("zone_inondable_tri", "zone_inondable_ppri", "azi")
WFS_DI = "https://www.georisques.gouv.fr/services"
WFS_PPR = "https://mapsref.brgm.fr/wxs/georisques/risques"
API_AZI = "https://www.georisques.gouv.fr/api/v1/gaspar/azi"
LICENCE = "Licence Ouverte 2.0 (Etalab)"
ATTRIBUTION = "Géorisques (Ministère de la Transition écologique, BRGM)"
SCENARIOS_TRI = {
    "ALEA_SYNT_01_01FOR_FXX": ("frequent", "crue fréquente"),
    "ALEA_SYNT_01_02MOY_FXX": ("moyen", "crue moyenne (référence)"),
    "ALEA_SYNT_01_04FAI_FXX": ("extreme", "crue extrême"),
}
FORMAT_GEOJSON = "application/json; subtype=geojson; charset=utf-8"


def _wfs(ctx: ContexteCommune, base: str, couche: str, nom: str) -> tuple[Any, gpd.GeoDataFrame]:
    """Toutes les pages d'une couche WFS sur la boîte englobante communale (Lambert-93)."""
    cache = ctx.entrepot.cache_ou_none("georisques", nom)
    if cache:
        fc = cache.lire_json()
        return cache, _gdf(fc["features"])
    x0, y0, x1, y1 = ctx.bbox_l93()
    features: list[dict] = []
    depart = 0
    comptage = None
    while True:
        params = {
            "service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": f"ms:{couche}",
            "outputFormat": FORMAT_GEOJSON, "srsName": "EPSG:2154",
            "bbox": f"{x0},{y0},{x1},{y1},urn:ogc:def:crs:EPSG::2154", "count": WFS_PAGE, "startIndex": depart,
        }
        rep = ctx.entrepot.requete(base, params)
        if not rep.content.strip():
            # Constaté le 11/12/2026 (montée à 6 communes) : sans objet dans l'emprise, ces WFS
            # MapServer rendent HTTP 200 et un corps VIDE, pas une collection vide. « Aucun objet »
            # n'est retenu que si le comptage du service (resultType=hits) l'annonce.
            comptage = _comptage(ctx, base, params)
            if comptage == 0 or (comptage is not None and 0 < depart and comptage <= depart):
                break
            annonce = "un nombre illisible" if comptage is None else str(comptage)
            raise SourceIndisponible(f"{base} {couche} : réponse vide alors que le comptage du service "
                                     f"annonce {annonce} objet(s)")
        try:
            fc = rep.json()
        except ValueError as exc:
            raise SourceIndisponible(f"{base} {couche} : réponse non GeoJSON ({rep.text[:150]!r})") from exc
        page = fc.get("features", [])
        features.extend(page)
        if len(page) < WFS_PAGE:
            break
        depart += WFS_PAGE
    meta = {"couche": couche, "bbox_l93": [x0, y0, x1, y1]}
    if comptage is not None:
        meta["reponse_vide_comptage_hits"] = comptage
    brut = ctx.entrepot.enregistrer_json("georisques", nom, {"type": "FeatureCollection", "features": features},
                                         base, meta)
    return brut, _gdf(features)


def _comptage(ctx: ContexteCommune, base: str, params: dict[str, Any]) -> int | None:
    """Nombre d'objets annoncé par le WFS (``resultType=hits``), None s'il est illisible."""
    p = {k: v for k, v in params.items() if k not in ("outputFormat", "count", "startIndex")}
    p["resultType"] = "hits"
    m = re.search(r'numberMatched="(\d+)"', ctx.entrepot.requete(base, p).text)
    return int(m.group(1)) if m else None


def _gdf(features: list[dict]) -> gpd.GeoDataFrame:
    if not features:
        return gpd.GeoDataFrame(geometry=[], crs=2154)
    return gpd.GeoDataFrame.from_features(features, crs=2154)


COLONNES = ["id_source", "code_insee", "categorie", "type_zone", "niveau", "libelle", "code_source", "date_source"]


def _tri(ctx: ContexteCommune) -> Lot:
    bruts, morceaux = [], []
    brut, limites = _wfs(ctx, WFS_DI, "LIMITETRI_FXX", f"limitetri-{ctx.insee}.json.gz")
    bruts.append(brut)
    limites = ctx.garde_dans_commune(limites)
    tri_couvrant = sorted({str(x) for x in limites.get("id_tri", [])}) if len(limites) else []
    for couche, (niveau, libelle) in SCENARIOS_TRI.items():
        brut, g = _wfs(ctx, WFS_DI, couche, f"{couche.lower()}-{ctx.insee}.json.gz")
        bruts.append(brut)
        g = ctx.garde_dans_commune(g)
        if len(g):
            # Constaté : un scénario = un objet (même « id ») servi en dizaines de polygones
            # (76 pour la crue fréquente à Tours). On les fusionne par objet.
            g = g.dissolve(by=["id"], aggfunc="first", as_index=False) if "id" in g else g
            g = g.assign(
                id_source=g["id"].astype(str) if "id" in g else None, code_insee=ctx.insee, categorie="inondation",
                type_zone="tri_alea", niveau=niveau,
                libelle=[f"TRI {t} — {c} — {libelle}" for t, c in zip(g.get("id_tri", ""), g.get("cours_deau", ""))],
                code_source=g.get("id_tri"), date_source=g.get("datentree"),
            )
            morceaux.append(g[COLONNES + ["geometry"]])
    gdf = (gpd.GeoDataFrame(pd.concat(morceaux, ignore_index=True), crs=2154) if morceaux
           else gpd.GeoDataFrame({c: [] for c in COLONNES}, geometry=[], crs=2154))
    dates = [d for d in gdf.get("date_source", []) if isinstance(d, str) and d]
    return Lot("zone_inondable_tri", gdf, bruts, WFS_DI, LICENCE, ATTRIBUTION + " — cartographie TRI",
               millesime=max(dates) if dates else None, crs_source="EPSG:2154",
               compteurs={"tri_couvrant": tri_couvrant, "par_niveau": gdf["niveau"].value_counts().to_dict()})


def _ppri(ctx: ContexteCommune) -> Lot:
    brut, g = _wfs(ctx, WFS_PPR, "PPRN_PERIMETRE_INOND", f"pprn-perimetre-inond-{ctx.insee}.json.gz")
    g = ctx.garde_dans_commune(g)
    if len(g):
        g = g.assign(
            id_source=g.get("id_sup"), code_insee=ctx.insee, categorie="inondation", type_zone="ppri_perimetre",
            niveau="perimetre",
            libelle=[f"{lib} ({etat})" for lib, etat in zip(g.get("lib_ppr", ""), g.get("libelle_sous_etat", ""))],
            code_source=g.get("id_gaspar"), date_source=g.get("dat_approbation"),
        )[COLONNES + ["geometry"]]
    else:
        g = gpd.GeoDataFrame({c: [] for c in COLONNES}, geometry=[], crs=2154)
    ppr = sorted({f"{c} {l}" for c, l in zip(g["code_source"], g["libelle"])}) if len(g) else []
    # Date de la donnée : approbation la plus récente (jj/mm/aaaa -> ISO) ; à défaut, consultation.
    approbations = sorted(f"{d[6:10]}-{d[3:5]}-{d[0:2]}" for d in g.get("date_source", [])
                          if isinstance(d, str) and len(d) == 10 and d[2] == "/")
    millesime = approbations[-1] if approbations else brut.telecharge_le.date().isoformat()
    return Lot("zone_inondable_ppri", g, [brut], WFS_PPR, LICENCE, ATTRIBUTION + " — périmètres PPRI",
               millesime=millesime, crs_source="EPSG:2154", compteurs={"ppri": ppr},
               remarques=["millésime = date d'approbation la plus récente (date de consultation à défaut)"])


def _azi(ctx: ContexteCommune) -> Lot:
    brut = ctx.entrepot.obtenir_json("georisques", f"azi-{ctx.insee}.json.gz", API_AZI, {"code_insee": ctx.insee})
    d = brut.lire_json()
    if "data" not in d:
        raise SourceIndisponible(f"{API_AZI} : format inattendu {str(d)[:200]}")
    azi = [{"code": a.get("code_national_azi"), "libelle": a.get("libelle_azi"),
            "diffusion": a.get("date_diffusion")} for a in d["data"]]
    return Lot("azi", None, [brut], API_AZI, LICENCE, ATTRIBUTION + " — API GASPAR (AZI)",
               millesime=brut.telecharge_le.date().isoformat(), crs_source=None,
               compteurs={"azi_recenses": azi, "geometrie": "indisponible (non publiée par l'API)"})


def extraire(ctx: ContexteCommune) -> list[Lot | Indisponible]:
    sortie: list[Lot | Indisponible] = []
    for couche, fonction, url in (("zone_inondable_tri", _tri, WFS_DI), ("zone_inondable_ppri", _ppri, WFS_PPR),
                                  ("azi", _azi, API_AZI)):
        try:
            sortie.append(fonction(ctx))
        except SourceIndisponible as exc:
            sortie.append(Indisponible(couche, str(exc), url))
    return sortie
