"""Fonctions des scripts de recette : seuil de bruit, tolérances, p95, tuiles, couverture, lecture des bilans.

  python -m pytest backend/recette
"""

from __future__ import annotations

import shapely

from recette.couverture import _critere, statut_cellule
from recette.exactitude import STRATES, etat_intersection, intersections, tolere
from recette.perf import charge_a_cote, p95, tuile
from recette.rapport_tests import Suite, analyser


def test_seuil_de_bruit_identique_a_l_import():
    # Exemples de ingestion/parametres.py : 0,8 m² / 300 m² contact ; 30 m² / 5 000 m² recouvrement ; 20 m² / 5 000 contact.
    assert etat_intersection(0.8, 0.8 / 300 * 100) == "contact"
    assert etat_intersection(30, 0.6) == "recouvrement"
    assert etat_intersection(20, 0.4) == "contact"


def test_intersections_parts_et_etats():
    parcelle = shapely.box(0, 0, 100, 50)  # 5 000 m²
    objets = [("dedans", shapely.box(10, 10, 20, 20)), ("bord", shapely.box(99.9, 0, 120, 50)),
              ("loin", shapely.box(200, 200, 210, 210))]
    sortie = {cle: (round(m2, 1), round(part, 2), etat) for cle, m2, part, etat in intersections(parcelle, objets)}
    assert sortie["dedans"] == (100.0, 2.0, "recouvrement")
    assert sortie["bord"][2] == "contact"  # 5 m² mais 0,1 % : sous le seuil en part
    assert "loin" not in sortie


def test_tolerance_surface():
    assert tolere(0.9, 50)  # 1 m² minimum
    assert tolere(20, 5000)  # 0,5 % de 5 000 = 25 m²
    assert not tolere(30, 5000)


def test_p95_rang_le_plus_proche():
    valeurs = [i / 100 for i in range(1, 101)]  # 0,01 à 1,00
    assert p95(valeurs) == 0.95
    assert p95([3.0]) == 3.0
    assert p95([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 100]) == 19


def test_tuile_slippy_map():
    # Tours (0,6867 ; 47,3961) au zoom 14 : tuile 8223/5736 (mesure du lot 2, docs/rapports/api-tours.md).
    assert tuile(0.6867, 47.3961, 14) == (8223, 5736)


def test_strates_nombreuses_de_trente():
    assert sum(n for _, n, _ in STRATES) == 30
    assert len({lib for lib, _, _ in STRATES}) == len(STRATES)


def test_statut_couverture():
    assert statut_cellule(None) == "manquant"
    assert statut_cellule({"statut": "disponible"}) == "à jour"
    assert statut_cellule({"statut": "version_precedente"}) == "version précédente"
    assert statut_cellule({"statut": "INCONNU"}) == "INCONNU"
    assert _critere(0, 10) == "connu"
    assert _critere(10, 10).startswith("**INCONNU**")


def test_bilans_pytest_et_playwright():
    s = Suite("backend", [], None, "")
    analyser(s, "...\nFAILED tests/test_x.py::test_y - assert 1 == 2\n==== 1 failed, 140 passed, 2 skipped in 98.2s ====\n")
    assert s.compte == {"failed": 1, "passed": 140, "skipped": 2}
    assert s.echecs == ["tests/test_x.py::test_y - assert 1 == 2"]
    e = Suite("e2e", [], None, "")
    analyser(e, "  1) [mobile] › e2e\\mobile.spec.ts:15:1 › 390 px\n\n  1 failed\n  31 passed (4.2m)\n")
    assert e.compte == {"passed": 31, "failed": 1}
    assert e.echecs == ["[mobile] › e2e\\mobile.spec.ts:15:1 › 390 px"]


def test_charge_a_cote_en_coeurs_sans_les_programmes_de_la_mesure():
    avant = {"jeu": 100.0, "postgres": 10.0, "python": 5.0, "navigateur": 50.0}
    apres = {"jeu": 160.0, "postgres": 90.0, "python": 60.0, "navigateur": 51.0, "nouveau": 25.0}
    texte = charge_a_cote(avant, apres, 10.0)
    assert texte.startswith("8,6 cœurs occupés")  # jeu 6 + nouveau 2,5 + navigateur 0,1 ; base et API exclues
    assert "jeu 6,0, nouveau 2,5) : les temps mesurés en sont allongés" in texte
    assert "navigateur" not in texte  # sous un quart de cœur : pas nommé
    faible = charge_a_cote({"navigateur": 0.0}, {"navigateur": 6.0}, 10.0)
    assert faible == "0,6 cœur occupé en moyenne par d'autres programmes pendant la mesure (navigateur 0,6) : charge faible"
    assert charge_a_cote(avant, {**avant, "postgres": 99.0}, 10.0).startswith("aucun autre programme")
    assert charge_a_cote({}, apres, 10.0).startswith("non mesurée")
