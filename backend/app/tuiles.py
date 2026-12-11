"""Tuiles vectorielles (Mapbox Vector Tile) produites par PostGIS : ST_TileEnvelope + ST_AsMVT.

Couche ``parcelles`` : géométrie en Web Mercator (EPSG:3857, exigence du format) et deux
attributs, ``id`` (identifiant cadastral) et ``note`` (jeu ``defaut-v1``, null si non notée).
Sous ``ZOOM_MIN`` la tuile est vide (204) : une vue de toute l'agglomération ne charge pas
des centaines de milliers de polygones ; l'interface affiche les parcelles à partir de ce zoom.
Mesuré au centre de Tours (docs/rapports/api-tours.md) : z13 = 885 Ko en 1,9 s, z14 = 385 Ko
en 0,8 s, z15 = 99 Ko en 0,3 s (avant gzip, qui divise la taille par 2) ; d'où ZOOM_MIN = 14.
"""

from __future__ import annotations

from sqlalchemy import Connection, text

from app.recherche import POIDS_DEFAUT

ZOOM_MIN = 14
ZOOM_MAX = 22
COUCHE = "parcelles"
ETENDUE = 4096
MARGE = 64

SQL_TUILE = f"""
WITH b AS (
  SELECT ST_TileEnvelope(:z, :x, :y) AS e3857, ST_Transform(ST_TileEnvelope(:z, :x, :y), 2154) AS e2154
), t AS (
  SELECT p.id, pn.note::float8 AS note,
         ST_AsMVTGeom(ST_Transform(p.geom, 3857), b.e3857, {ETENDUE}, {MARGE}, true) AS geom
  FROM parcelle p CROSS JOIN b
  LEFT JOIN parcelle_note pn ON pn.parcelle_id = p.id AND pn.poids_version = :pv
  WHERE p.geom && b.e2154
)
SELECT ST_AsMVT(t, '{COUCHE}', {ETENDUE}, 'geom') FROM t WHERE t.geom IS NOT NULL
"""


def version_globale(conn: Connection) -> str:
    """Change à chaque publication : sert d'ETag aux tuiles."""
    l = conn.execute(text("SELECT coalesce(max(id), 0), count(*) FROM source_version WHERE etat = 'publiee'")).one()
    return f"{l[0]}-{l[1]}-{POIDS_DEFAUT.version}"


def tuile(conn: Connection, z: int, x: int, y: int) -> bytes:
    if z < ZOOM_MIN:
        return b""
    brut = conn.execute(text(SQL_TUILE), {"z": z, "x": x, "y": y, "pv": POIDS_DEFAUT.version}).scalar_one()
    return bytes(brut or b"")
