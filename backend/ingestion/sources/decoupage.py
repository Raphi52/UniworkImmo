"""API Découpage administratif (geo.api.gouv.fr) : commune, EPCI, contour."""

from __future__ import annotations

import geopandas as gpd

from ingestion.sources import ContexteCommune, Lot

COUCHES = ("commune",)
URL = "https://geo.api.gouv.fr/communes/{insee}"
LICENCE = "Licence Ouverte 2.0 (Etalab)"
ATTRIBUTION = "API Découpage administratif (geo.api.gouv.fr) — données INSEE et IGN Admin Express"


def extraire(ctx: ContexteCommune) -> list[Lot]:
    url = URL.format(insee=ctx.insee)
    brut = ctx.entrepot.obtenir_json(
        "decoupage_administratif", f"commune-{ctx.insee}.geojson.gz", url,
        {"fields": "nom,code,codeEpci,codeDepartement,population,contour", "format": "geojson",
         "geometry": "contour"},
    )
    donnees = brut.lire_json()
    features = [donnees] if donnees.get("type") == "Feature" else donnees.get("features", [])
    gdf = gpd.GeoDataFrame.from_features(features, crs=4326)
    gdf = gdf.rename(columns={"code": "code_insee", "codeEpci": "code_epci", "codeDepartement": "code_departement"})
    for col in ("code_epci", "code_departement", "population"):
        if col not in gdf:
            gdf[col] = None
    gdf = gdf[gdf["code_insee"] == ctx.insee]
    if len(gdf) == 1:
        ligne = gdf.iloc[0]
        ctx.nom = ligne["nom"]
        ctx.code_epci = ligne["code_epci"]
        ctx.geom_wgs84 = ligne.geometry
        ctx.geom_l93 = gdf.to_crs(2154).geometry.iloc[0]
    return [Lot("commune", gdf, [brut], url, LICENCE, ATTRIBUTION,
                millesime=brut.telecharge_le.date().isoformat(), crs_source="EPSG:4326",
                remarques=["millésime = date de consultation (l'API ne publie pas de date de version)"])]
