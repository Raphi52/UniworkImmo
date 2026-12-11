"""IGN BD TOPO® — bâtiments, par le WFS de la Géoplateforme (data.geopf.fr), sans clé.

Accès vérifié sans clé le 11/12/2026 (BDTOPO_V3:batiment). Les bâtiments « En projet » ne sont
pas des constructions existantes : ils sont écartés et comptés.
"""

from __future__ import annotations

import geopandas as gpd

from ingestion.brut import SourceIndisponible
from ingestion.parametres import WFS_PAGE
from ingestion.sources import ContexteCommune, Indisponible, Lot

COUCHES = ("batiment_bdtopo",)
WFS = "https://data.geopf.fr/wfs/ows"
TYPENAME = "BDTOPO_V3:batiment"
LICENCE = "Licence Ouverte 2.0 (Etalab)"
ATTRIBUTION = "IGN — BD TOPO® (Géoplateforme, service WFS)"


def extraire(ctx: ContexteCommune) -> list[Lot | Indisponible]:
    nom = f"bdtopo-batiment-{ctx.insee}.json.gz"
    try:
        brut = ctx.entrepot.cache_ou_none("ign_bdtopo", nom)
        if brut:
            features = brut.lire_json()["features"]
        else:
            x0, y0, x1, y1 = ctx.bbox_l93()
            features, depart, attendus = [], 0, None
            while True:
                rep = ctx.entrepot.requete(WFS, {
                    "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "TYPENAMES": TYPENAME,
                    "OUTPUTFORMAT": "application/json", "SRSNAME": "EPSG:2154", "SORTBY": "cleabs",
                    "BBOX": f"{x0},{y0},{x1},{y1},urn:ogc:def:crs:EPSG::2154",
                    "COUNT": WFS_PAGE, "STARTINDEX": depart,
                })
                try:
                    fc = rep.json()
                except ValueError as exc:
                    raise SourceIndisponible(f"{WFS} : réponse non JSON ({rep.text[:150]!r})") from exc
                page = fc.get("features", [])
                attendus = fc.get("numberMatched", attendus)
                features.extend(page)
                if len(page) < WFS_PAGE:
                    break
                depart += WFS_PAGE
            if attendus is not None and len(features) != int(attendus):
                raise SourceIndisponible(f"{WFS} : {len(features)} bâtiments reçus pour {attendus} annoncés")
            brut = ctx.entrepot.enregistrer_json("ign_bdtopo", nom, {"type": "FeatureCollection", "features": features},
                                                 WFS, {"typename": TYPENAME, "bbox_l93": [x0, y0, x1, y1],
                                                       "annonces": attendus})
    except SourceIndisponible as exc:
        return [Indisponible("batiment_bdtopo", str(exc), WFS)]
    gdf = gpd.GeoDataFrame.from_features(features, crs=2154) if features else gpd.GeoDataFrame(geometry=[], crs=2154)
    en_projet = int((gdf.get("etat_de_l_objet") == "En projet").sum()) if len(gdf) else 0
    if len(gdf):
        gdf = gdf[gdf["etat_de_l_objet"] != "En projet"]
    gdf = ctx.garde_dans_commune(gdf)
    gdf = gdf.assign(
        id_source=gdf.get("cleabs"), code_insee=ctx.insee, origine="bdtopo", nature=gdf.get("nature"),
        construction_legere=gdf.get("construction_legere"),
        date_source=[str(d)[:10] if isinstance(d, str) and d else None
                     for d in gdf.get("date_modification", [None] * len(gdf))],
    )
    # pandas range une date absente en NaN (flottant) : seules les chaînes sont des dates.
    dates = [d for d in gdf["date_source"] if isinstance(d, str) and d]
    return [Lot("batiment_bdtopo", gdf, [brut], WFS, LICENCE, ATTRIBUTION,
                millesime=max(dates) if dates else brut.telecharge_le.date().isoformat(), crs_source="EPSG:2154",
                compteurs={"en_projet_ecartes": en_projet},
                remarques=["millésime = date de dernière modification la plus récente des objets"])]
