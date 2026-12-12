"""Tuiles MVT servies par la base (synthétique) et contrat OpenAPI complet."""

from __future__ import annotations

import math

import pytest

pytestmark = pytest.mark.db

ROUTES = {
    "/auth/connexion": {"post"}, "/auth/deconnexion": {"post"}, "/auth/moi": {"get"},
    "/communes": {"get"}, "/communes/epci": {"get"}, "/couverture": {"get"},
    "/parcelles/search": {"post"}, "/parcelles/points": {"post"}, "/parcelles/{parcelle_id}": {"get"},
    "/exports": {"post"},
    "/map/tiles/{z}/{x}/{y}": {"get"}, "/health": {"get"}, "/admin/imports": {"get"},
    # lot 5 : suivi, recherches enregistrées, autour de moi, fiche PDF
    "/parcelles/proches": {"post"}, "/parcelles/{parcelle_id}/pdf": {"get"},
    "/suivi": {"get"}, "/suivi/{parcelle_id}": {"put", "delete"},
    "/recherches": {"get", "post"}, "/recherches/{recherche_id}": {"put", "delete"},
    "/recherches/{recherche_id}/visite": {"post"},
    # tableau de bord des usages (administrateurs)
    "/admin/usage/summary": {"get"}, "/admin/usage/series": {"get"}, "/admin/usage/features": {"get"},
    "/admin/clients": {"get"}, "/admin/clients/{id}/usage": {"get"},
    "/admin/users": {"get"}, "/admin/users/{id}/usage": {"get"}, "/admin/audit": {"get"},
    # collecte des usages : geste visuel de la carte (map_select)
    "/usage/evenement": {"post"},
}
PUBLIQUES = {"/health", "/auth/connexion", "/auth/deconnexion"}


def tuile_xy(lon: float, lat: float, z: int) -> tuple[int, int]:
    n = 2 ** z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return x, y


def test_tuile_mvt_non_vide_et_cache(connecte):
    c = connecte
    centre = c.post("/parcelles/search", json={"references": ["99001000AA0005"]}).json()["resultats"][0]
    x, y = tuile_xy(centre["lon"], centre["lat"], 16)
    r = c.get(f"/map/tiles/16/{x}/{y}")
    assert r.status_code == 200 and r.headers["content-type"] == "application/vnd.mapbox-vector-tile"
    assert b"parcelles" in r.content and b"99001000AA0005" in r.content and b"note" in r.content
    assert "max-age" in r.headers["cache-control"] and r.headers["etag"]
    assert c.get(f"/map/tiles/16/{x}/{y}", headers={"If-None-Match": r.headers["etag"]}).status_code == 304
    assert c.get(f"/map/tiles/10/{x >> 6}/{y >> 6}").status_code == 204  # sous le zoom minimal
    assert c.get("/map/tiles/16/0/0").status_code == 204  # aucune parcelle
    assert c.get("/map/tiles/3/8/0").status_code == 422  # hors grille
    assert c.get("/map/tiles/23/0/0").status_code == 422


def test_openapi_liste_toutes_les_routes_et_leur_securite(client):
    schema = client.get("/openapi.json").json()
    assert {p: set(m) for p, m in schema["paths"].items()} == ROUTES
    assert schema["components"]["securitySchemes"]["APIKeyCookie"] == {
        "type": "apiKey", "in": "cookie", "name": "uniwork_session",
        "description": "Cookie httpOnly posé par POST /auth/connexion"}
    for chemin, methodes in schema["paths"].items():
        for methode, op in methodes.items():
            assert op.get("summary") and op.get("tags"), (chemin, methode)
            if chemin not in PUBLIQUES:
                assert op.get("security") == [{"APIKeyCookie": []}], chemin
                assert "401" in op["responses"], chemin
    corps = schema["paths"]["/parcelles/search"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    assert corps == {"$ref": "#/components/schemas/Recherche"}
    tuile = schema["paths"]["/map/tiles/{z}/{x}/{y}"]["get"]["responses"]["200"]["content"]
    assert "application/vnd.mapbox-vector-tile" in tuile
    pdf = schema["paths"]["/parcelles/{parcelle_id}/pdf"]["get"]["responses"]["200"]["content"]
    assert set(pdf) == {"application/pdf"}
    export = schema["paths"]["/exports"]["post"]["responses"]["200"]["content"]
    assert set(export) == {"text/csv; charset=utf-8",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
    assert client.get("/docs").status_code == 200
