"""Poids personnalisés : recalcul SQL depuis les composantes stockées, ordre changé, poids invalides refusés."""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import text

from scoring import calculer_note
from scoring.poids import depuis_dict
from tests.api.conftest import chercher, ids

pytestmark = pytest.mark.db

FORME_SEULE = {"surface_utile": 0, "absence_bati": 0, "risques": 0, "forme": 100, "marche": 0, "penalite_inconnu": 0}


def test_poids_personnalises_changent_l_ordre(connecte):
    defaut = chercher(connecte, communes=["99001"], taille=200)
    forme = chercher(connecte, communes=["99001"], taille=200, poids=FORME_SEULE)
    assert set(ids(defaut)) == set(ids(forme)) and ids(defaut) != ids(forme)
    assert forme["poids"]["version"].startswith("personnalise-") and forme["poids"]["ponderations"]["forme"] == 100
    assert forme["version"]["poids_version"] == forme["poids"]["version"]
    # Avec la forme seule, l'ordre suit la compacité.
    notes = [l["note"] for l in forme["resultats"]]
    assert notes == sorted(notes, reverse=True)


def test_note_recalculee_identique_au_calcul_python(connecte, territoire):
    poids = {"surface_utile": 40, "absence_bati": 10, "risques": 30, "forme": 5, "marche": 15, "penalite_inconnu": 12}
    r = chercher(connecte, taille=200, poids=poids)
    jeu = depuis_dict({"version": "x", "ponderations": {k: v for k, v in poids.items() if k != "penalite_inconnu"},
                       "penalite_inconnu": poids["penalite_inconnu"]})
    with territoire.connect() as conn:
        composantes = dict(conn.execute(text(
            "SELECT parcelle_id, composantes FROM parcelle_note WHERE poids_version = 'defaut-v1'")).all())
    for l in r["resultats"]:
        assert Decimal(str(l["note"])) == calculer_note(composantes[l["id"]], jeu), l["id"]
    # La parcelle aux trois critères INCONNUS perd 3 x 12 points de pénalité.
    lacunaire = next(l for l in r["resultats"] if l["id"] == "99002000AB0001")
    assert lacunaire["note"] < 60


def test_poids_invalides_refuses(connecte):
    faux = {**FORME_SEULE, "forme": 90}
    r = connecte.post("/parcelles/search", json={"poids": faux})
    assert r.status_code == 422 and "100" in r.text
    assert connecte.post("/parcelles/search", json={"poids": {**FORME_SEULE, "forme": -5}}).status_code == 422
    assert connecte.post("/parcelles/search", json={"poids": {"forme": 100}}).status_code == 422
