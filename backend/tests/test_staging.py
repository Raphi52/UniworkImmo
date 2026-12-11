"""Transit : types, CRS, géométries 3D, valeurs illisibles (base de test)."""

from __future__ import annotations

from decimal import Decimal

import geopandas as gpd
import pytest
import shapely
from shapely.geometry import Point, Polygon
from sqlalchemy import text

from ingestion import staging
from ingestion.couches import COUCHES
from tests.synthetique import X0, Y0, rect

pytestmark = pytest.mark.db
EMPRISE = shapely.box(X0, Y0, X0 + 1000, Y0 + 1000).wkt


def parcelle(pid, contenance, geom):
    return {"id": pid, "code_insee": "99001", "prefixe": "000", "section": "AA", "numero": "1",
            "contenance_m2": contenance, "geometry": geom}


def test_geometrie_3d_ramenee_en_2d(base):
    # Régression (import réel de Tours) : la BD TOPO livre des polygones avec altitude.
    p3d = Polygon([(X0 + 10, Y0 + 10, 50.0), (X0 + 20, Y0 + 10, 50.0), (X0 + 20, Y0 + 20, 51.0),
                   (X0 + 10, Y0 + 20, 51.0)])
    g = gpd.GeoDataFrame([{"id_source": "B1", "code_insee": "99001", "origine": "bdtopo", "nature": "x",
                           "construction_legere": False, "date_source": None, "geometry": p3d}], crs=2154)
    with base.begin() as conn:
        res = staging.charger(conn, COUCHES["batiment_bdtopo"], "99001", g, EMPRISE)
        assert res.retenus == 1
        assert conn.execute(text("SELECT ST_NDims(geom) FROM staging.batiment_bdtopo_99001")).scalar_one() == 2


def test_reprojection_depuis_wgs84_et_valeurs_illisibles(base):
    wgs = gpd.GeoDataFrame([parcelle("99001000AA0001", "abc", rect(10, 10, 30, 35)),
                            parcelle(None, 300, rect(40, 10, 60, 30))], crs=2154).to_crs(4326)
    with base.begin() as conn:
        res = staging.charger(conn, COUCHES["parcelle"], "99001", wgs, EMPRISE)
        assert res.retenus == 1
        assert res.rejets == {"champ_obligatoire_absent:id": 1}
        assert res.valeurs_illisibles == {"contenance_m2": 1}
        srid, aire, contenance = conn.execute(text(
            "SELECT ST_SRID(geom), ST_Area(geom), contenance_m2 FROM staging.parcelle_99001 WHERE _rejet IS NULL"
        )).one()
        assert srid == 2154 and aire == pytest.approx(500.0, rel=1e-6) and contenance is None


def test_prix_decimal_exact(base):
    # Régression (import réel) : un flottant ne passe pas dans une colonne numeric ; on écrit un décimal exact.
    m = gpd.GeoDataFrame([{"id": "M1", "code_insee": "99001", "date_mutation": "2024-01-02",
                           "nature_mutation": "Vente", "valeur_fonciere": 123456.7, "nb_parcelles": 1,
                           "nb_lignes": 1, "nb_locaux": 0, "types_locaux": [], "surface_terrain_m2": 1000.0,
                           "surface_bati_m2": None, "terrain_nu": True, "prix_m2_terrain": 123.46,
                           "geometry": Point(X0 + 5, Y0 + 5)}], crs=2154)
    with base.begin() as conn:
        res = staging.charger(conn, COUCHES["mutation"], "99001", m, EMPRISE)
        assert res.retenus == 1
        valeur, prix = conn.execute(text("SELECT valeur_fonciere, prix_m2_terrain FROM staging.mutation_99001")).one()
        assert valeur == Decimal("123456.7") and prix == Decimal("123.46")


def test_couche_sans_crs_refusee(base):
    g = gpd.GeoDataFrame([parcelle("99001000AA0001", 500, rect(10, 10, 30, 35))])
    with base.begin() as conn, pytest.raises(ValueError, match="sans système de coordonnées"):
        staging.charger(conn, COUCHES["parcelle"], "99001", g, EMPRISE)


def test_mutation_sans_position_gardee_sans_geometrie(base):
    # Régression (import réel de Tours : 334 mutations) : DVF sans longitude/latitude -> point vide,
    # rejeté « hors emprise » avec son prix. Attendu : ligne gardée, géométrie NULL.
    m = gpd.GeoDataFrame([{"id": "M9", "code_insee": "99001", "date_mutation": "2024-01-02",
                           "nature_mutation": "Vente", "valeur_fonciere": 1000, "nb_parcelles": 1, "nb_lignes": 1,
                           "nb_locaux": 0, "types_locaux": [], "surface_terrain_m2": 10.0, "surface_bati_m2": None,
                           "terrain_nu": True, "prix_m2_terrain": 100, "geometry": Point(float("nan"), float("nan"))}],
                         crs=2154)
    with base.begin() as conn:
        res = staging.charger(conn, COUCHES["mutation"], "99001", m, EMPRISE)
        assert res.retenus == 1 and res.rejets == {}
        assert conn.execute(text("SELECT geom IS NULL FROM staging.mutation_99001")).scalar_one()
