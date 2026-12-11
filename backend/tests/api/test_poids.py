"""Poids personnalisés : recalcul SQL depuis les composantes stockées, ordre changé, poids invalides refusés,
fiche et points de la carte qui suivent les poids actifs."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest
from sqlalchemy import text

from scoring import calculer_note
from scoring.nombres import fr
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


def test_fiche_suit_les_poids_actifs(connecte):
    """La fiche ouverte depuis une recherche pondérée montre la même note que la liste, et son détail."""
    poids = {"surface_utile": 40, "absence_bati": 10, "risques": 30, "forme": 5, "marche": 15, "penalite_inconnu": 12}
    liste = chercher(connecte, communes=["99002"], taille=200, poids=poids)
    lacunaire = next(l for l in liste["resultats"] if l["id"] == "99002000AB0001")
    r = connecte.get("/parcelles/99002000AB0001", params={"poids": json.dumps(poids)})
    assert r.status_code == 200, r.text
    f = r.json()
    assert f["note"]["valeur"] == lacunaire["note"]
    assert f["note"]["poids_version"] == liste["poids"]["version"] == f["version"]["poids_version"]
    assert f["verdict"][0].startswith(f"Note {fr(lacunaire['note'])}/100 ({liste['poids']['version']})")
    notees = [d for d in f["note"]["detail"] if d["ponderation"] is not None]
    assert {d["critere"]: d["ponderation"] for d in notees} == {k: v for k, v in poids.items()
                                                                  if k != "penalite_inconnu"}
    inconnus = [d for d in notees if d["etat"] == "inconnu"]
    assert len(inconnus) == 3 and all(d["points"] == -12 and "pénalité de 12 points" in d["libelle"]
                                      for d in inconnus)
    assert all(d["source"] and d["date"] for d in notees if d["etat"] != "inconnu")
    total = sum(d["points"] for d in notees)
    assert f["note"]["valeur"] == pytest.approx(max(0, min(100, total)), abs=0.1)
    # Sans poids : le jeu par défaut, inchangé.
    defaut = connecte.get("/parcelles/99002000AB0001").json()
    assert defaut["note"]["poids_version"] == "defaut-v1" and defaut["note"]["valeur"] != f["note"]["valeur"]


def test_fiche_poids_invalides_refuses(connecte):
    for faux in ({**FORME_SEULE, "forme": 90}, {"forme": 100}, "pas du json"):
        valeur = faux if isinstance(faux, str) else json.dumps(faux)
        assert connecte.get("/parcelles/99001000AA0005", params={"poids": valeur}).status_code == 422, faux


def test_points_meme_total_et_meme_ordre_que_la_recherche(connecte):
    filtres = {"communes": ["99001", "99002"], "mode": "exploration", "poids": FORME_SEULE}
    liste = chercher(connecte, taille=200, **filtres)
    r = connecte.post("/parcelles/points", json=filtres)
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["total"] == liste["total"] == len(p["points"]) and p["tri"] == liste["tri"]
    assert [x[0] for x in p["points"]] == ids(liste)
    assert [x[1] for x in p["points"]] == [l["note"] for l in liste["resultats"]]
    assert [(x[2], x[3]) for x in p["points"]] == [(l["lon"], l["lat"]) for l in liste["resultats"]]
    assert p["poids"]["version"] == liste["poids"]["version"]
    vide = connecte.post("/parcelles/points", json={"references": ["99001000AA9999"]}).json()
    assert vide["total"] == 0 and vide["points"] == []
    assert connecte.post("/parcelles/points", json={"page": 2}).status_code == 422  # pas de pagination ici
