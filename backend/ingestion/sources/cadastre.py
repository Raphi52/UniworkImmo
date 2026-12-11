"""Cadastre Etalab (DGFiP) : parcelles et bâtiments, GeoJSON par commune."""

from __future__ import annotations

import re

import geopandas as gpd

from ingestion.brut import FichierBrut, SourceIndisponible
from ingestion.sources import ContexteCommune, Indisponible, Lot

COUCHES = ("parcelle", "batiment_cadastre")
URL = "https://cadastre.data.gouv.fr/data/etalab-cadastre/latest/geojson/communes/{dep}/{insee}/cadastre-{insee}-{couche}.json.gz"
LICENCE = "Licence Ouverte 2.0 (Etalab)"
ATTRIBUTION = "Cadastre Etalab — DGFiP, plan cadastral informatisé (cadastre.data.gouv.fr)"


def _millesime_url(url: str) -> str | None:
    m = re.search(r"/(\d{4}-\d{2}-\d{2})/", url)
    return m.group(1) if m else None


def _millesime(brut: FichierBrut) -> str | None:
    return _millesime_url(brut.meta.get("url_finale", ""))


def jeton(ctx: ContexteCommune) -> dict[str, str]:
    """Millésime que donnerait un import, lu sans télécharger (redirection de « latest »)."""
    url = URL.format(dep=ctx.departement, insee=ctx.insee, couche="parcelles")
    finale = ctx.entrepot.resoudre(url)
    millesime = _millesime_url(finale)
    if millesime is None:
        raise SourceIndisponible(f"{url} : millésime illisible dans la redirection {finale}")
    return {c: millesime for c in COUCHES}


def _lire(brut: FichierBrut) -> gpd.GeoDataFrame:
    gdf = gpd.read_file(f"/vsigzip/{brut.chemin.as_posix()}", engine="pyogrio")
    if gdf.crs is None:
        gdf = gdf.set_crs(4326)  # GeoJSON RFC 7946 : WGS84 par définition
    return gdf


def extraire(ctx: ContexteCommune) -> list[Lot | Indisponible]:
    sortie: list[Lot | Indisponible] = []
    for couche, fichier in (("parcelle", "parcelles"), ("batiment_cadastre", "batiments")):
        url = URL.format(dep=ctx.departement, insee=ctx.insee, couche=fichier)
        try:
            brut = ctx.entrepot.telecharger("cadastre_etalab", url, f"cadastre-{ctx.insee}-{fichier}.json.gz")
            gdf = _lire(brut)
        except SourceIndisponible as exc:
            sortie.append(Indisponible(couche, str(exc), url))
            continue
        crs = gdf.crs.to_string()
        if couche == "parcelle":
            attendu = {"id", "commune", "prefixe", "section", "numero", "contenance"}
            if not attendu <= set(gdf.columns):
                sortie.append(Indisponible(couche, f"format changé : colonnes {sorted(gdf.columns)}", url))
                continue
            gdf = gdf.rename(columns={"commune": "code_insee", "contenance": "contenance_m2"})
        else:
            attendu = {"type", "commune"}
            if not attendu <= set(gdf.columns):
                sortie.append(Indisponible(couche, f"format changé : colonnes {sorted(gdf.columns)}", url))
                continue
            gdf = gdf.rename(columns={"commune": "code_insee"})
            gdf["id_source"] = None  # le GeoJSON Etalab des bâtiments ne porte pas d'identifiant
            gdf["origine"] = "cadastre"
            gdf["nature"] = gdf["type"].map({"01": "bâti dur", "02": "bâti léger"}).fillna(gdf["type"])
            gdf["construction_legere"] = gdf["type"] == "02"
            gdf["date_source"] = gdf.get("updated")
        sortie.append(Lot(couche, gdf, [brut], url, LICENCE, ATTRIBUTION, _millesime(brut), crs))
    return sortie
