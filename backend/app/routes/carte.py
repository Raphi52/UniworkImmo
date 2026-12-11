"""Tuiles vectorielles de parcelles, servies par PostGIS."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Path, Response

from app.dependances import REPONSES_AUTH, Conn, Connecte
from app.schemas import Erreur
from app.tuiles import COUCHE, ZOOM_MAX, ZOOM_MIN, tuile, version_globale

routeur = APIRouter(tags=["carte"])
TYPE_MVT = "application/vnd.mapbox-vector-tile"


@routeur.get(
    "/map/tiles/{z}/{x}/{y}", summary="Tuile vectorielle des parcelles (MVT)",
    description=(f"Tuile XYZ (Web Mercator) au format Mapbox Vector Tile produite par `ST_AsMVT` : couche "
                 f"`{COUCHE}`, attributs `id` et `note` (defaut-v1). Sous le zoom {ZOOM_MIN} : 204 (tuile vide). "
                 "Cache HTTP privé de 10 minutes avec ETag (version des données publiées) : 304 si inchangée."),
    response_class=Response,
    responses={
        200: {"description": "Tuile", "content": {TYPE_MVT: {"schema": {"type": "string", "format": "binary"}}},
              "headers": {"ETag": {"schema": {"type": "string"}, "description": "Version des données et tuile"},
                          "Cache-Control": {"schema": {"type": "string"}, "description": "private, max-age=600"}}},
        204: {"description": f"Tuile vide (zoom < {ZOOM_MIN} ou aucune parcelle)"},
        304: {"description": "Inchangée depuis l'ETag fourni"},
        **REPONSES_AUTH,
        422: {"model": Erreur, "description": "Coordonnées de tuile invalides"},
    },
)
def tuile_parcelles(
    z: Annotated[int, Path(ge=0, le=ZOOM_MAX)], x: Annotated[int, Path(ge=0)], y: Annotated[int, Path(ge=0)],
    _: Connecte, conn: Conn,
    si_differente: Annotated[str | None, Header(alias="If-None-Match", include_in_schema=False)] = None,
) -> Response:
    if x >= 2 ** z or y >= 2 ** z:
        raise HTTPException(422, f"tuile hors grille : x et y doivent être < {2 ** z} au zoom {z}")
    etag = f'W/"{version_globale(conn)}-{z}-{x}-{y}"'
    en_tetes = {"Cache-Control": "private, max-age=600", "ETag": etag, "Vary": "Cookie"}
    if si_differente == etag:
        return Response(status_code=304, headers=en_tetes)
    contenu = tuile(conn, z, x, y)
    if not contenu:
        return Response(status_code=204, headers=en_tetes)
    return Response(content=contenu, media_type=TYPE_MVT, headers=en_tetes)
