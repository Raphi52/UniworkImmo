"""Fixtures des tests de l'API (client httpx de Starlette, base PostGIS de test).

Le territoire synthétique du lot 1 (``tests/synthetique.py``) est importé UNE fois pour tout le
paquet par le vrai pipeline : commune 99001 (zones U / AU / N, bornes 500 et 5 000 m², parcelle
mixte, bâti, zone inondable, DVF) et commune 99002 dont le bâti, les risques et DVF sont
INCONNUS. Les tests de l'API ne font que lire ces tables ; seules les tables ``app`` (comptes,
sessions) sont remises à zéro entre les tests.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from tests.conftest import TABLES

MDP = "mot-de-passe-de-test-123"


@pytest.fixture(scope="package")
def territoire(moteur, tmp_path_factory):
    from scoring import charger_poids
    from tests.synthetique import sources_99001, sources_99002_lacunaires
    from tests.test_pipeline_db import importer

    with moteur.begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))
        conn.execute(text("DROP SCHEMA IF EXISTS staging CASCADE"))
        conn.execute(text("CREATE SCHEMA staging"))
    poids = charger_poids()
    assert importer(moteur, "99001", sources_99001(), poids, tmp_path_factory.mktemp("brut1"))["etat"] == "reussi"
    importer(moteur, "99002", sources_99002_lacunaires(), poids, tmp_path_factory.mktemp("brut2"))
    return moteur


@pytest.fixture
def comptes_vides(moteur):
    with moteur.begin() as conn:
        conn.execute(text("TRUNCATE app.session, app.compte RESTART IDENTITY CASCADE"))
    return moteur


@pytest.fixture
def application(territoire, comptes_vides):
    from app.main import creer_app

    return creer_app(territoire)


@pytest.fixture
def client(application):
    with TestClient(application) as c:
        yield c


@pytest.fixture
def connecte(application, comptes_vides):
    """Client avec une session ouverte (compte administrateur « chef »)."""
    from app.comptes import creer_compte

    creer_compte(comptes_vides, "chef", MDP)
    with TestClient(application) as c:
        r = c.post("/auth/connexion", json={"identifiant": "chef", "mot_de_passe": MDP})
        assert r.status_code == 200, r.text
        yield c


def chercher(c: TestClient, **filtres) -> dict:
    r = c.post("/parcelles/search", json=filtres)
    assert r.status_code == 200, r.text
    return r.json()


def ids(reponse: dict) -> list[str]:
    return [l["id"] for l in reponse["resultats"]]
