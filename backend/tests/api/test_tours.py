"""Données réelles de Tours (INSEE 37261), base ``uniwork`` en LECTURE SEULE.

Scénario de référence du dossier (page 3) : 500 à 5 000 m², zone U ou AU, sans bâti identifié,
hors zone inondable identifiée. Échoue (sans être sauté) si Tours n'est pas importée :
``python -m ingestion run --communes 37261``. L'authentification est remplacée par un
utilisateur fixe : elle est testée à part (test_auth.py) et ces tests n'écrivent rien en base.
"""

from __future__ import annotations

import csv
import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.api.test_tuiles_openapi import tuile_xy

pytestmark = [pytest.mark.db, pytest.mark.tours]

TOURS = "37261"
SCENARIO = {
    "communes": [TOURS], "surface": {"min_m2": 500, "max_m2": 5000},
    "zonage": {"familles": ["U", "AU"], "mode": "couverture", "couverture_min_pct": 100},
    "bati": "sans", "contraintes": [{"type": "zone_risque", "categorie": "inondation", "presence": "exclure"}],
    "mode": "strict",
}


@pytest.fixture(scope="module")
def tours():
    from app.comptes import Utilisateur
    from app.dependances import utilisateur_courant
    from app.main import creer_app
    from db import creer_moteur

    moteur = creer_moteur()
    with moteur.connect() as conn:
        n = conn.execute(text("SELECT count(*) FROM parcelle WHERE code_insee = :c"), {"c": TOURS}).scalar_one()
    if n == 0:
        pytest.fail("Tours absente de la base uniwork : lancer 'python -m ingestion run --communes 37261'")
    app = creer_app(moteur)
    app.dependency_overrides[utilisateur_courant] = lambda: Utilisateur(0, "lecture", "utilisateur")
    with TestClient(app) as c:
        yield c
    moteur.dispose()


def test_scenario_de_reference_classe_avec_detail(tours):
    r = tours.post("/parcelles/search", json={**SCENARIO, "taille": 50})
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["total"] > 0 and len(j["resultats"]) == min(50, j["total"])
    cles = [(-l["note"], -(l["surface_u_au_m2"] or 0), l["id"]) for l in j["resultats"]]
    assert cles == sorted(cles)
    for l in j["resultats"]:
        assert 500 <= l["contenance_m2"] <= 5000 and l["bati"] == "absent"
        assert l["risque_inondation"] == "absent" and l["part_u_au_pct"] >= 99.5
    premiere = tours.get(f"/parcelles/{j['resultats'][0]['id']}").json()
    assert len(premiere["verdict"]) == 3
    assert all(d["source"] and d["date"] for d in premiere["note"]["detail"])
    # Le mode « intersection » retient au moins autant de parcelles que la couverture à 100 %.
    inter = tours.post("/parcelles/search", json={**SCENARIO, "zonage": {"familles": ["U", "AU"]}}).json()
    assert inter["total"] >= j["total"]


def test_tuile_mvt_de_tours_non_vide(tours):
    centre = tours.get("/communes", params={"q": TOURS}).json()[0]["emprise"]
    lon, lat = (centre[0] + centre[2]) / 2, (centre[1] + centre[3]) / 2
    x, y = tuile_xy(lon, lat, 15)
    r = tours.get(f"/map/tiles/15/{x}/{y}")
    assert r.status_code == 200 and len(r.content) > 1_000
    assert b"parcelles" in r.content and b"37261" in r.content
    assert r.headers["content-encoding"] == "gzip" and r.num_bytes_downloaded < len(r.content)
    x13, y13 = tuile_xy(lon, lat, 13)
    assert tours.get(f"/map/tiles/13/{x13}/{y13}").status_code == 204  # sous le zoom minimal (14)


def test_export_csv_meme_total_que_la_recherche(tours):
    total = tours.post("/parcelles/search", json={**SCENARIO, "taille": 1}).json()["total"]
    r = tours.post("/exports", json={"filtres": SCENARIO, "format": "csv"})
    assert r.status_code == 200
    lignes = list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert len(lignes) == total == int(r.headers["x-uniwork-total"])
