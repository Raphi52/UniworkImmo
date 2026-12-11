"""Filtres de recherche sur le territoire synthétique : bornes, zones mixtes, risques, inconnus, doublons, tri."""

from __future__ import annotations

import pytest

from tests.api.conftest import chercher, ids

pytestmark = pytest.mark.db

P = "99001000AA000"  # préfixe des parcelles de la commune 99001
LACUNAIRE = "99002000AB0001"  # bâti, risques et DVF INCONNUS


def test_sans_filtre_toutes_les_parcelles_une_fois(connecte):
    r = chercher(connecte)
    assert r["total"] == 9 and len(ids(r)) == 9 == len(set(ids(r)))
    assert r["colonnes"][0] == "id" and set(r["colonnes"]) == set(r["resultats"][0])
    assert r["version"]["donnees"].startswith("sv-") and r["poids"]["version"] == "defaut-v1"


def test_bornes_500_et_5000_incluses(connecte):
    r = chercher(connecte, communes=["99001"], surface={"min_m2": 500, "max_m2": 5000})
    trouves = set(ids(r))
    assert {P + "1", P + "3"} <= trouves  # 500 et 5 000 m² : bornes incluses
    assert P + "2" not in trouves and P + "4" not in trouves  # 499 et 5 001 m²
    assert all(500 <= l["contenance_m2"] <= 5000 for l in r["resultats"])
    assert set(ids(chercher(connecte, communes=["99001"], surface={"min_m2": 5000}))) == {P + "3", P + "4", P + "5"}
    assert set(ids(chercher(connecte, communes=["99001"], surface={"max_m2": 499}))) == {P + "2", P + "8"}


def test_zones_mixtes_intersection_et_couverture(connecte):
    c = connecte
    # 0005 = U 1 000 + AU 4 000 + N 1 000 m² ; 0006 ne touche l'AU que par un contact de 0,8 m².
    assert ids(chercher(c, communes=["99001"], zonage={"familles": ["AU"]})) == [P + "5"]
    assert set(ids(chercher(c, communes=["99001"], zonage={"familles": ["N"]}))) == {P + "5", P + "6"}
    assert ids(chercher(c, communes=["99001"], zonage={"sous_zones": ["1AU"]})) == [P + "5"]
    u_au = {"familles": ["U", "AU"], "mode": "couverture"}
    cent = set(ids(chercher(c, communes=["99001"], zonage={**u_au, "couverture_min_pct": 100})))
    assert P + "5" not in cent and P + "6" not in cent and P + "1" in cent  # 0005 : 83,3 % en U/AU
    assert P + "5" in set(ids(chercher(c, communes=["99001"], zonage={**u_au, "couverture_min_pct": 80})))
    inter = set(ids(chercher(c, communes=["99001"], zonage={"familles": ["U", "AU"]})))
    assert cent < inter and P + "5" in inter
    ligne = next(l for l in chercher(c, references=[P + "5"])["resultats"])
    assert ligne["part_u_au_pct"] == pytest.approx(83.3, abs=0.1)
    assert sorted(z["famille"] for z in ligne["zones"]) == ["AU", "N", "U"]


def test_risque_contact_ou_recouvrement(connecte):
    c = connecte
    inondation = {"type": "zone_risque", "categorie": "inondation", "presence": "exclure"}
    hors_recouvrement = set(ids(chercher(c, communes=["99001"], contraintes=[inondation])))
    assert P + "3" not in hors_recouvrement  # 20 % en crue moyenne
    assert P + "1" in hors_recouvrement  # simple contact de 0,5 m² : pas un recouvrement
    hors_contact = set(ids(chercher(c, communes=["99001"], contraintes=[{**inondation, "seuil": "contact"}])))
    assert P + "1" not in hors_contact and P + "3" not in hors_contact
    dedans = ids(chercher(c, contraintes=[{**inondation, "presence": "exiger"}]))
    assert dedans == [P + "3"]
    assert ids(chercher(c, contraintes=[{**inondation, "presence": "exiger", "niveaux": ["frequent"]}])) == []


def test_bati_et_ventes(connecte):
    c = connecte
    avec = set(ids(chercher(c, communes=["99001"], bati="avec")))
    assert avec == {P + "7"}  # 0001 ne touche un bâtiment léger que par contact
    assert P + "7" not in set(ids(chercher(c, communes=["99001"], bati="sans")))
    assert set(ids(chercher(c, communes=["99001"], ventes="avec"))) == {P + "1", P + "2", P + "3", P + "7"}


def test_inconnus_exclus_en_strict_gardes_en_exploration(connecte):
    c = connecte
    for filtre in ({"bati": "sans"}, {"ventes": "sans"},
                   {"contraintes": [{"type": "zone_risque", "categorie": "inondation"}]}):
        strict = chercher(c, **filtre)
        assert LACUNAIRE not in ids(strict), filtre
        explo = chercher(c, mode="exploration", **filtre)
        assert LACUNAIRE in ids(explo), filtre
        ligne = next(l for l in explo["resultats"] if l["id"] == LACUNAIRE)
        assert any(a.startswith("gardée malgré une donnée INCONNUE") for a in ligne["avertissements"])
        assert any("mode exploration" in a for a in explo["avertissements"])
        assert explo["total"] == strict["total"] + 1
    ligne = next(l for l in chercher(c, references=[LACUNAIRE])["resultats"])
    assert ligne["bati"] == "inconnu" and ligne["risque_inondation"] == "inconnu" and ligne["ventes"] is None
    couverture = {x["code_insee"]: x for x in chercher(c)["couverture"]}
    assert couverture["99002"]["criteres"]["bati"] == "INCONNU"
    assert couverture["99001"]["criteres"]["bati"] == "connu"


def test_aucun_doublon_et_pagination_complete(connecte):
    c = connecte
    filtres = {"zonage": {"familles": ["U", "AU", "N"]}, "mode": "exploration"}
    total = chercher(c, **filtres, taille=1)["total"]
    vus = []
    for page in range(1, total + 2):
        r = chercher(c, **filtres, page=page, taille=2)
        assert r["total"] == total and r["pages"] == (total + 1) // 2
        vus += ids(r)
    assert len(vus) == len(set(vus)) == total  # la parcelle mixte (3 zones) n'apparaît qu'une fois
    assert chercher(c, **filtres, page=total + 5)["resultats"] == []


def test_tri_stable_note_puis_surface_puis_identifiant(connecte):
    r1 = chercher(connecte, taille=200)
    assert ids(r1) == ids(chercher(connecte, taille=200))
    cles = [(-l["note"], -(l["surface_u_au_m2"] or 0), l["id"]) for l in r1["resultats"]]
    assert cles == sorted(cles)


def test_emprise_et_references(connecte):
    c = connecte
    centre = next(l for l in chercher(c, references=[P + "7"])["resultats"])
    boite = {"ouest": centre["lon"] - 1e-5, "sud": centre["lat"] - 1e-5,
             "est": centre["lon"] + 1e-5, "nord": centre["lat"] + 1e-5}
    assert ids(chercher(c, emprise=boite)) == [P + "7"]
    assert set(ids(chercher(c, references=[P + "1", P + "4"]))) == {P + "1", P + "4"}
    assert chercher(c, emprise={"ouest": 10, "sud": 10, "est": 10.1, "nord": 10.1})["total"] == 0
