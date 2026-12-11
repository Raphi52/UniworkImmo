"""Note : fonctions pures (aucune base)."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from scoring import ABSENT, INCONNU, PRESENT, EntreeParcelle, Intersection, calculer_note, dans_bornes, noter
from scoring.composantes import score_surface, surface_utile
from scoring.poids import FICHIER_DEFAUT, PoidsInvalides, depuis_dict


def entree(**kw) -> EntreeParcelle:
    base = dict(parcelle_id="37261000AB0001", contenance_m2=1000, surface_geom_m2=1000.0, compacite=0.785,
                zonage_connu=True, zones=[Intersection("U", "UA", 1000.0, 100.0, "recouvrement")],
                bati_connu=True, bati=[], risque_connu=True, risques=[], marche_connu=True,
                ventes_fiables_proches=5, prix_m2_median=150.0)
    base.update(kw)
    return EntreeParcelle(**base)


# --- poids versionnés ---------------------------------------------------------------------

def test_poids_par_defaut_valides(poids):
    assert poids.version == "defaut-v1"
    assert sum(poids.ponderations.values()) == 100
    assert poids.penalite_inconnu > 0


def test_poids_qui_ne_font_pas_100_refuses():
    donnees = json.loads(FICHIER_DEFAUT.read_text(encoding="utf-8"))
    donnees["ponderations"]["forme"] = 11
    with pytest.raises(PoidsInvalides):
        depuis_dict(donnees)


def test_poids_avec_composante_manquante_refuses():
    donnees = json.loads(FICHIER_DEFAUT.read_text(encoding="utf-8"))
    del donnees["ponderations"]["marche"]
    with pytest.raises(PoidsInvalides):
        depuis_dict(donnees)


# --- bornes 500 / 5 000 m² incluses --------------------------------------------------------

@pytest.mark.parametrize("valeur,attendu", [(500, True), (5000, True), (499.99, False), (5000.01, False),
                                            (2500, True), (None, False)])
def test_bornes_incluses(valeur, attendu):
    assert dans_bornes(valeur, 500, 5000) is attendu


def test_score_surface_bornes(poids):
    p = poids.parametres
    assert score_surface(500, p) == 1.0
    assert score_surface(5000, p) == 1.0
    assert score_surface(499, p) == pytest.approx(0.998)
    assert 0.99 < score_surface(5001, p) < 1.0
    assert score_surface(0, p) == 0.0
    assert score_surface(20000, p) == 0.0
    assert score_surface(30000, p) == 0.0


# --- zones mixtes ----------------------------------------------------------------------------

def test_zones_mixtes_seules_u_et_au_comptent(poids):
    e = entree(surface_geom_m2=6000.0, zones=[
        Intersection("U", "UB", 1000.0, 16.67, "recouvrement"),
        Intersection("AU", "1AU", 4000.0, 66.67, "recouvrement"),
        Intersection("N", "N", 1000.0, 16.66, "recouvrement"),
        Intersection("A", "A", 0.8, 0.01, "contact"),
    ])
    c = surface_utile(e, poids.parametres)
    assert c.etat == PRESENT
    assert c.valeur == 5000.0
    assert c.score == 1.0
    assert "UB (U) 16.7 %" in c.explication and "N (N) 16.7 %" in c.explication


def test_contact_seul_ne_donne_pas_de_surface(poids):
    e = entree(zones=[Intersection("N", "N", 600.0, 99.3, "recouvrement"),
                      Intersection("AU", "1AU", 0.8, 0.13, "contact")])
    c = surface_utile(e, poids.parametres)
    assert c.etat == ABSENT and c.score == 0.0 and c.valeur == 0.0


# --- inconnus : pénalité visible, jamais « pas de contrainte » ------------------------------

@pytest.mark.parametrize("critere,champ", [("surface_utile", "zonage_connu"), ("absence_bati", "bati_connu"),
                                           ("risques", "risque_connu"), ("marche", "marche_connu")])
def test_critere_inconnu_penalise_et_visible(poids, critere, champ):
    connu = noter(entree(), poids, {})
    inconnu = noter(entree(**{champ: False}), poids, {})
    assert inconnu.composantes[critere]["etat"] == INCONNU
    assert inconnu.composantes[critere]["score"] == 0.0
    ligne = next(l for l in inconnu.detail if l["critere"] == critere)
    assert ligne["points"] == -float(poids.penalite_inconnu)
    assert ligne["libelle"].startswith("INCONNU")
    # Pire qu'un critère connu au plus mauvais score : la donnée absente coûte plus que le pire connu.
    pire_connu = dict(connu.composantes)
    pire_connu[critere] = {**pire_connu[critere], "etat": PRESENT, "score": 0.0}
    assert inconnu.note < calculer_note(pire_connu, poids)


def test_risque_inconnu_n_est_jamais_absence_de_risque(poids):
    hors_zone = noter(entree(risques=[]), poids, {})
    sans_donnee = noter(entree(risque_connu=False, risques=[]), poids, {})
    assert hors_zone.composantes["risques"] == {"etat": ABSENT, "score": 1.0, "valeur": None, "unite": "niveau"}
    assert sans_donnee.composantes["risques"]["etat"] == INCONNU
    assert sans_donnee.note < hors_zone.note


def test_parcelle_hors_zonage_charge_est_inconnue(poids):
    r = noter(entree(zones=[]), poids, {})
    assert r.composantes["surface_utile"]["etat"] == INCONNU


# --- risques : contact et recouvrement -------------------------------------------------------

def test_risque_contact_ne_penalise_pas(poids):
    r = noter(entree(risques=[Intersection("frequent", "TRI crue fréquente", 0.5, 0.05, "contact")]), poids, {})
    assert r.composantes["risques"]["etat"] == ABSENT and r.composantes["risques"]["score"] == 1.0
    assert "simple contact" in next(l for l in r.detail if l["critere"] == "risques")["libelle"]


def test_risque_niveau_le_plus_contraignant(poids):
    r = noter(entree(risques=[Intersection("extreme", "crue extrême", 900.0, 90.0, "recouvrement"),
                              Intersection("moyen", "crue moyenne", 100.0, 10.0, "recouvrement")]), poids, {})
    assert r.composantes["risques"]["score"] == 0.2


# --- bâti ------------------------------------------------------------------------------------

def test_bati_partiel_et_contact(poids):
    r = noter(entree(bati=[Intersection("cadastre", "bâti dur", 125.0, 12.5, "recouvrement"),
                           Intersection("bdtopo", "Indifférenciée", 125.0, 12.5, "recouvrement"),
                           Intersection("cadastre", "bâti léger", 0.5, 0.05, "contact")],
                     bati_emprise_m2=125.0), poids, {})
    c = r.composantes["absence_bati"]
    assert c["etat"] == PRESENT and c["valeur"] == 12.5 and c["score"] == 0.5


# --- note -------------------------------------------------------------------------------------

def test_note_bornee_et_detail_complet(poids):
    parfaite = noter(entree(), poids, {})
    assert parfaite.note == Decimal("100.0")
    tout_inconnu = noter(entree(zonage_connu=False, bati_connu=False, risque_connu=False, marche_connu=False,
                                compacite=None), poids, {})
    assert tout_inconnu.note == Decimal("0.0")
    criteres = [l["critere"] for l in parfaite.detail]
    assert criteres[:5] == ["surface_utile", "absence_bati", "risques", "forme", "marche"]
    assert "info:surfaces" in criteres
    for l in parfaite.detail:
        assert {"libelle", "source", "date", "points"} <= set(l)


def test_detail_porte_source_et_date(poids):
    from scoring import RefSource

    refs = {"forme": [RefSource("Cadastre Etalab", "2026-09-01", 7)]}
    r = noter(entree(), poids, refs)
    forme = next(l for l in r.detail if l["critere"] == "forme")
    assert forme["source"] == "Cadastre Etalab" and forme["date"] == "2026-09-01" and forme["versions"] == [7]


def test_somme_des_points_egale_la_note(poids):
    r = noter(entree(compacite=0.5, ventes_fiables_proches=2, bati_emprise_m2=50.0,
                     bati=[Intersection("cadastre", "bâti dur", 50.0, 5.0, "recouvrement")]), poids, {})
    total = sum(Decimal(str(l["points"])) for l in r.detail if l["points"] is not None)
    assert abs(total - r.note) <= Decimal("0.1")


def test_arrondi_demi_vers_le_haut(poids):
    comp = {k: {"etat": PRESENT, "score": 0.0} for k in poids.ponderations}
    comp["forme"]["score"] = 0.025  # 10 x 0.025 = 0.25 -> 0.3 (demi vers le haut, comme round() de PostgreSQL)
    assert calculer_note(comp, poids) == Decimal("0.3")
    comp["forme"]["score"] = 0.0125  # 0.125 -> 0.1
    assert calculer_note(comp, poids) == Decimal("0.1")


def test_deux_sources_deux_dates(poids):
    from scoring import RefSource

    refs = {"absence_bati": [RefSource("Cadastre", "2026-09-01", 1), RefSource("BD TOPO", "2026-11-30", 2)]}
    ligne = next(l for l in noter(entree(), poids, refs).detail if l["critere"] == "absence_bati")
    assert ligne["source"] == "Cadastre + BD TOPO" and ligne["date"] == "2026-09-01 ; 2026-11-30"
    assert ligne["versions"] == [1, 2]
