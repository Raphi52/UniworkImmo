"""Fiche parcelle : verdict en trois lignes, zones et parts, risques, bâti, ventes, note détaillée avec source et date."""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.db


def fiche(c, pid: str) -> dict:
    r = c.get(f"/parcelles/{pid}")
    assert r.status_code == 200, r.text
    return r.json()


def test_fiche_parcelle_mixte(connecte):
    f = fiche(connecte, "99001000AA0005")
    assert len(f["verdict"]) == 3
    assert f["verdict"][0].startswith("Note ") and "5\u202f000 m² en zone U ou AU" in f["verdict"][0]
    assert "1AU « à urbaniser » 67 %" in f["verdict"][0]  # code du PLU suivi de son libellé long
    assert f["verdict"][2].startswith("À vérifier") and "constructibilité" in f["verdict"][2]
    assert f["reference"] == {"code_insee": "99001", "commune": "Synthèse", "prefixe": "000", "section": "AA",
                              "numero": "0005"}
    assert f["surfaces"]["contenance_m2"] == 6000 and f["surfaces"]["surface_geom_m2"] == pytest.approx(6000, abs=1)
    parts = {z["famille"]: z["part_pct"] for z in f["zones"]}
    assert parts == pytest.approx({"U": 16.7, "AU": 66.7, "N": 16.7}, abs=0.1)
    assert f["surfaces"]["part_u_au_pct"] == pytest.approx(83.3, abs=0.1)
    criteres = [d["critere"] for d in f["note"]["detail"]]
    assert criteres[:5] == ["surface_utile", "absence_bati", "risques", "forme", "marche"]
    for ligne in f["note"]["detail"]:
        assert ligne["source"] and ligne["date"], ligne  # chaque ligne a sa source et sa date
    points = sum(d["points"] for d in f["note"]["detail"] if d["points"] is not None)
    assert f["note"]["valeur"] == pytest.approx(max(0, min(100, points)), abs=0.1)
    assert f["geometrie"]["type"] == "MultiPolygon" and -180 < f["centre"][0] < 180


def test_fiche_risque_bati_et_ventes(connecte):
    f = fiche(connecte, "99001000AA0003")
    assert [r["niveau"] for r in f["risques"] if r["etat"] == "recouvrement"] == ["moyen"]
    assert "zone inondable (crue moyenne)" in f["verdict"][1]  # libellé en clair, pas le code « moyen »
    vente = f["ventes"]["mutations"][0]
    assert vente["qualite_lien"] == "fiable" and vente["prix_m2_terrain"] == pytest.approx(100.0)
    multi = fiche(connecte, "99001000AA0001")["ventes"]["mutations"][0]
    assert multi["nb_parcelles"] == 2 and multi["prix_m2_terrain"] is None and "prix global" in multi["avertissement"]
    bati = fiche(connecte, "99001000AA0007")["bati"]
    assert bati["etat"] == "present" and bati["emprise_pct"] == pytest.approx(12.5, abs=0.1)
    assert {b["origine"] for b in bati["batiments"]} == {"cadastre", "bdtopo"}


def test_fiche_donnees_inconnues(connecte):
    f = fiche(connecte, "99002000AB0001")
    assert f["bati"]["etat"] == "inconnu" and f["ventes"]["etat"] == "inconnu"
    assert "bâti INCONNU" in f["verdict"][1] and "risque inondation INCONNU" in f["verdict"][1]
    assert "données manquantes" in f["verdict"][2]
    inconnus = [d for d in f["note"]["detail"] if d["etat"] == "inconnu"]
    assert len(inconnus) == 3 and all(d["points"] < 0 for d in inconnus)


def test_fiche_absente_ou_mal_formee(connecte):
    assert connecte.get("/parcelles/99001000AA9999").status_code == 404
    assert connecte.get("/parcelles/99001000AA0001%27%20OR%201=1").status_code == 422
