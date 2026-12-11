"""Communes (liste, recherche, EPCI) et couverture par commune."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.db


def test_liste_recherche_et_epci(connecte):
    c = connecte
    toutes = c.get("/communes").json()
    assert [x["code_insee"] for x in toutes] == ["99002", "99001"]  # tri par nom : Lacunes, Synthèse
    synthese = next(x for x in toutes if x["code_insee"] == "99001")
    assert synthese["parcelles"] == 8 and len(synthese["emprise"]) == 4
    assert [x["code_insee"] for x in c.get("/communes", params={"q": "synthese"}).json()] == ["99001"]
    assert [x["code_insee"] for x in c.get("/communes", params={"q": "9900"}).json()] == ["99002", "99001"]
    assert [x["code_insee"] for x in c.get("/communes", params={"epci": "999999999"}).json()] == ["99001"]
    assert c.get("/communes", params={"epci": "abc"}).status_code == 422
    assert c.get("/communes/epci").json() == [{"code_epci": "999999999", "communes": 1}]


def test_couverture_par_commune(connecte):
    r = connecte.get("/couverture", params=[("communes", "99001"), ("communes", "99002")])
    assert r.status_code == 200
    par = {x["code_insee"]: x for x in r.json()}
    couches = {c["couche"]: c for c in par["99002"]["couches"]}
    assert couches["batiment_cadastre"]["statut"] == "INCONNU" and couches["batiment_cadastre"]["erreur"]
    assert couches["parcelle"]["statut"] == "a_jour" and couches["parcelle"]["millesime"]
    assert couches["servitude"]["statut"] == "manquante"  # jamais importée pour ce territoire de test
    assert par["99002"]["criteres"]["bati"] == "INCONNU" and par["99002"]["complete"] is False
    assert par["99001"]["criteres"]["risque_inondation"] == "connu"
    assert connecte.get("/couverture", params={"communes": "99999"}).status_code == 422
