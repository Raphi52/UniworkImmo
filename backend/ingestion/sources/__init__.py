"""Connecteurs de sources publiques.

Contrat : chaque module expose ``COUCHES`` (couches qu'il produit) et
``extraire(ctx) -> list[Lot | Indisponible]``. Un connecteur ne touche jamais la base : il
télécharge (fichier brut + empreinte via ``ctx.entrepot``), lit et normalise vers les colonnes
déclarées dans ``ingestion.couches``. Une source muette ou au format changé donne un
``Indisponible`` (ou lève ``SourceIndisponible``) : la couche sera marquée INCONNUE, l'import continue.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd
import shapely
from shapely.geometry.base import BaseGeometry

from ingestion.brut import Entrepot, FichierBrut


@dataclass
class Lot:
    couche: str
    donnees: pd.DataFrame | None
    brut: list[FichierBrut]
    url: str
    licence: str
    attribution: str
    millesime: str | None
    crs_source: str | None
    compteurs: dict[str, Any] = field(default_factory=dict)
    remarques: list[str] = field(default_factory=list)


@dataclass
class Indisponible:
    couche: str
    raison: str
    url: str | None = None
    # La source CONFIRME que l'objet n'existe pas (commune au RNU : aucun zonage) : le critère reste INCONNU dans
    # la note et la couverture, mais ce n'est pas une panne (l'import n'est pas « partiel » pour autant).
    par_nature: bool = False


@dataclass
class ContexteCommune:
    insee: str
    entrepot: Entrepot
    nom: str | None = None
    code_epci: str | None = None
    geom_l93: BaseGeometry | None = None
    geom_wgs84: BaseGeometry | None = None

    @property
    def departement(self) -> str:
        return self.insee[:3] if self.insee.startswith("97") else self.insee[:2]

    def bbox_wgs84(self) -> tuple[float, float, float, float]:
        assert self.geom_wgs84 is not None, "géométrie communale requise"
        return tuple(self.geom_wgs84.bounds)  # type: ignore[return-value]

    def bbox_l93(self) -> tuple[float, float, float, float]:
        assert self.geom_l93 is not None, "géométrie communale requise"
        return tuple(self.geom_l93.bounds)  # type: ignore[return-value]

    def bbox_geojson_wgs84(self) -> dict[str, Any]:
        x0, y0, x1, y1 = self.bbox_wgs84()
        return {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}

    def emprise_wkt(self) -> str | None:
        return None if self.geom_l93 is None else shapely.box(*self.geom_l93.bounds).wkt

    def garde_dans_commune(self, gdf, crs_l93: bool = True):
        """Filtre les objets qui touchent la commune (couches tirées d'une boîte englobante)."""
        if gdf is None or len(gdf) == 0:
            return gdf
        geom = self.geom_l93 if crs_l93 else self.geom_wgs84
        shapely.prepare(geom)
        return gdf[shapely.intersects(geom, gdf.geometry.values)].copy()
