"""Territoire synthétique (Lambert-93, près de Tours) et sources factices pour les tests base.

Les sources factices respectent le contrat des vrais connecteurs (``COUCHES`` +
``extraire(ctx)``) : les tests passent par le vrai pipeline (transit, contrôles, publication
atomique, croisements, note), seul le téléchargement est remplacé.

Commune 99001, carré de 1 000 m : zone U (x 0-600), AU (600-800), N (800-1000).
"""

from __future__ import annotations

from typing import Any

import geopandas as gpd
import pandas as pd
import shapely
from shapely.geometry import Polygon

from ingestion.sources import ContexteCommune, Indisponible, Lot
from ingestion.sources.dvf import construire_lots

X0, Y0 = 525_000.0, 6_700_000.0
DATE = "2026-12-01"


def rect(x0: float, y0: float, x1: float, y1: float) -> Polygon:
    return shapely.box(X0 + x0, Y0 + y0, X0 + x1, Y0 + y1)


def gdf(lignes: list[dict[str, Any]], crs: int = 2154) -> gpd.GeoDataFrame:
    return gpd.GeoDataFrame(lignes, geometry="geometry", crs=crs)


PARCELLES = {  # id : (contenance, géométrie)
    "99001000AA0001": (500, rect(10, 10, 30, 35)),          # 500 m², borne basse
    "99001000AA0002": (499, rect(40, 10, 60, 34.95)),       # 499 m²
    "99001000AA0003": (5000, rect(100, 100, 150, 200)),     # 5 000 m², borne haute
    "99001000AA0004": (5001, rect(200, 100, 250, 200.02)),  # 5 001 m²
    "99001000AA0005": (6000, rect(550, 500, 850, 520)),     # mixte U 1000 / AU 4000 / N 1000
    "99001000AA0006": (600, rect(799.96, 600, 830, 620)),   # AU 0,8 m² (contact) + N
    "99001000AA0007": (1600, rect(300, 300, 340, 340)),     # bâti 200 m² (12,5 %)
    "99001000AA0008": (150, Polygon([(X0 + 400, Y0 + 400), (X0 + 420, Y0 + 420), (X0 + 420, Y0 + 400),
                                     (X0 + 400, Y0 + 420), (X0 + 400, Y0 + 400)])),  # papillon invalide
}


def lignes_dvf() -> pd.DataFrame:
    def centre(pid: str) -> tuple[float, float]:
        c = gpd.GeoSeries([PARCELLES[pid][1].centroid], crs=2154).to_crs(4326).iloc[0]
        return c.x, c.y

    def l(mut, pid, valeur, nature="Vente", surface=None, type_local=None, culture="S"):
        lon, lat = centre(pid)
        return {"id_mutation": mut, "date_mutation": "2024-06-01", "numero_disposition": "000001",
                "nature_mutation": nature, "valeur_fonciere": valeur, "code_commune": "99001", "id_parcelle": pid,
                "lot1_numero": None, "code_type_local": "1" if type_local else None, "type_local": type_local,
                "surface_reelle_bati": 120 if type_local else None, "code_nature_culture": culture,
                "code_nature_culture_speciale": None, "surface_terrain": surface, "longitude": lon, "latitude": lat}

    return pd.DataFrame([
        l("M1", "99001000AA0001", 100000, surface=500),            # multi-parcelles
        l("M1", "99001000AA0002", 100000, surface=300),
        l("M1", "99001000AA0002", 100000, surface=199, culture="J"),
        l("M2", "99001000AA0003", 500000, nature="Vente terrain à bâtir", surface=5000),  # fiable, 100 €/m²
        l("M3", "99001000AA0007", 300000, surface=1600, type_local="Maison"),             # avec bâti
    ])


class SourceFactice:
    """Source de test : couche -> données, ou Exception pour simuler une source indisponible."""

    def __init__(self, nom: str, couches: dict[str, Any], compteurs: dict[str, dict] | None = None):
        self.__name__ = f"tests.{nom}"
        self.couches = couches
        self.COUCHES = tuple(c for k in couches for c in (("mutation", "mutation_parcelle") if k == "dvf" else (k,)))
        self.compteurs = compteurs or {}

    def extraire(self, ctx: ContexteCommune) -> list[Lot | Indisponible]:
        sortie: list[Lot | Indisponible] = []
        for couche, donnees in self.couches.items():
            if isinstance(donnees, Exception):
                sortie.append(Indisponible(couche, str(donnees), "synthetique://" + couche))
                continue
            if couche == "commune":
                ctx.geom_l93 = donnees.geometry.iloc[0]
                ctx.geom_wgs84 = donnees.to_crs(4326).geometry.iloc[0]
            if couche == "dvf":
                sortie.extend(construire_lots(donnees, ctx.insee, [], "synthetique://dvf", DATE, {}))
                continue
            sortie.append(Lot(couche, donnees, [], "synthetique://" + couche, "test", "données synthétiques", DATE,
                              "EPSG:2154", compteurs=dict(self.compteurs.get(couche, {}))))
        return sortie


def sources_99001(parcelles_en_plus: list[dict] | None = None) -> list[SourceFactice]:
    commune = gdf([{"code_insee": "99001", "nom": "Synthèse", "code_epci": "999999999", "code_departement": "99",
                    "population": 1, "geometry": rect(0, 0, 1000, 1000)}])
    lignes = [{"id": pid, "code_insee": "99001", "prefixe": "000", "section": "AA", "numero": pid[-4:],
               "contenance_m2": c, "geometry": g} for pid, (c, g) in PARCELLES.items()]
    lignes.append({**lignes[0]})  # doublon exact de la parcelle 0001
    lignes.append({"id": "99001000AA0009", "code_insee": "99001", "prefixe": "000", "section": "AA",
                   "numero": "0009", "contenance_m2": 400, "geometry": rect(5000, 5000, 5020, 5020)})  # hors emprise
    lignes.extend(parcelles_en_plus or [])
    bati_c = gdf([
        {"id_source": None, "code_insee": "99001", "origine": "cadastre", "nature": "bâti dur",
         "construction_legere": False, "date_source": DATE, "geometry": rect(305, 305, 315, 325)},
        {"id_source": None, "code_insee": "99001", "origine": "cadastre", "nature": "bâti léger",
         "construction_legere": True, "date_source": DATE, "geometry": rect(29.98, 15, 40, 20)},  # contact
    ])
    bati_t = gdf([{"id_source": "BATIMENT01", "code_insee": "99001", "origine": "bdtopo", "nature": "Indifférenciée",
                   "construction_legere": False, "date_source": DATE, "geometry": rect(305, 305, 315, 325)}])
    zones = gdf([
        {"id_source": "Z1", "code_insee": "99001", "document_id": "DOC1", "partition": "DU_99001", "libelle": "UB",
         "libelong": "zone urbaine", "typezone": "U", "famille": "U", "reglement": None, "url_reglement": None,
         "date_validation": "20240101", "geometry": rect(0, 0, 600, 1000)},
        {"id_source": "Z2", "code_insee": "99001", "document_id": "DOC1", "partition": "DU_99001", "libelle": "1AU",
         "libelong": "à urbaniser", "typezone": "AUc", "famille": "AU", "reglement": None, "url_reglement": None,
         "date_validation": "20240101", "geometry": rect(600, 0, 800, 1000)},
        {"id_source": "Z3", "code_insee": "99001", "document_id": "DOC1", "partition": "DU_99001", "libelle": "N",
         "libelong": "naturelle", "typezone": "N", "famille": "N", "reglement": None, "url_reglement": None,
         "date_validation": "20240101", "geometry": rect(800, 0, 1000, 1000)},
    ])
    tri = gdf([
        {"id_source": "A1", "code_insee": "99001", "categorie": "inondation", "type_zone": "tri_alea", "niveau": "moyen",
         "libelle": "TRI test crue moyenne", "code_source": "TRI_TEST", "date_source": DATE,
         "geometry": rect(140, 0, 160, 1000)},
        {"id_source": "A2", "code_insee": "99001", "categorie": "inondation", "type_zone": "tri_alea",
         "niveau": "frequent", "libelle": "TRI test crue fréquente", "code_source": "TRI_TEST", "date_source": DATE,
         "geometry": rect(0, 0, 10.02, 1000)},  # 0,5 m² sur la parcelle 0001 : contact
    ])
    vide_ppri = gpd.GeoDataFrame(
        {c: [] for c in ["id_source", "code_insee", "categorie", "type_zone", "niveau", "libelle", "code_source",
                         "date_source"]}, geometry=[], crs=2154)
    return [
        SourceFactice("decoupage", {"commune": commune}),
        SourceFactice("cadastre", {"parcelle": gdf(lignes), "batiment_cadastre": bati_c}),
        SourceFactice("bdtopo", {"batiment_bdtopo": bati_t}),
        SourceFactice("gpu", {"zone_urba": zones}, {"zone_urba": {"rnu": False}}),
        SourceFactice("georisques", {"zone_inondable_tri": tri, "zone_inondable_ppri": vide_ppri},
                      {"zone_inondable_tri": {"tri_couvrant": ["TRI_TEST"]}, "zone_inondable_ppri": {"ppri": []}}),
        SourceFactice("dvf", {"dvf": lignes_dvf()}),
    ]


def sources_99002_lacunaires() -> list[SourceFactice]:
    """Commune dont le bâti, les risques et DVF sont indisponibles : critères INCONNUS."""
    commune = gdf([{"code_insee": "99002", "nom": "Lacunes", "code_epci": None, "code_departement": "99",
                    "population": 1, "geometry": rect(2000, 0, 3000, 1000)}])
    parcelles = gdf([{"id": "99002000AB0001", "code_insee": "99002", "prefixe": "000", "section": "AB",
                      "numero": "0001", "contenance_m2": 1000, "geometry": rect(2100, 100, 2140, 125)}])
    zones = gdf([{"id_source": "Z9", "code_insee": "99002", "document_id": "DOC2", "partition": "DU_99002",
                  "libelle": "UA", "libelong": None, "typezone": "U", "famille": "U", "reglement": None,
                  "url_reglement": None, "date_validation": None, "geometry": rect(2000, 0, 3000, 1000)}])
    panne = ConnectionError("service injoignable (simulé)")
    return [
        SourceFactice("decoupage", {"commune": commune}),
        SourceFactice("cadastre", {"parcelle": parcelles, "batiment_cadastre": panne}),
        SourceFactice("bdtopo", {"batiment_bdtopo": panne}),
        SourceFactice("gpu", {"zone_urba": zones}),
        SourceFactice("georisques", {"zone_inondable_tri": panne, "zone_inondable_ppri": panne}),
        SourceFactice("dvf", {"mutation": panne, "mutation_parcelle": panne}),
    ]
