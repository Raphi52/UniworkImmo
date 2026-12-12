"""Lot 8, lisibilité : nombres à la française dans la note, la fiche, les exports et le PDF ; libellé long des
zones du PLU dans la recherche et la fiche ; fiche PDF colorée selon l'échelle de la carte."""

from __future__ import annotations

import csv
import io
import re

import pytest

from tests.api.test_proches_pdf import lire_pdf

pytestmark = pytest.mark.db

P = "99001000AA000"
NOMBRE_A_L_ANGLAISE = re.compile(r"\d\.\d")  # « 100.0 », « 16.7 » : jamais dans un texte lu par l'utilisateur


def test_detail_et_verdict_en_francais(connecte):
    f = connecte.get(f"/parcelles/{P}5").json()
    for texte in f["verdict"] + [d["libelle"] for d in f["note"]["detail"]]:
        assert not NOMBRE_A_L_ANGLAISE.search(texte), texte
    surface = next(d["libelle"] for d in f["note"]["detail"] if d["critere"] == "surface_utile")
    # 1AU 66,7 %, UB 16,7 % (parts réelles au dixième), aucun « ,0 » inutile.
    assert "1AU (AU) 66,7 %" in surface and "UB (U) 16,7 %" in surface and ",0 " not in surface
    assert "fourchette de 500 à 5 000 m² (bornes incluses)" in surface
    pleine = connecte.get(f"/parcelles/{P}3").json()  # parcelle entièrement en zone UB
    libelle = next(d["libelle"] for d in pleine["note"]["detail"] if d["critere"] == "surface_utile")
    assert "(100 % de la parcelle)" in libelle and "UB (U) 100 %" in libelle


def test_recherche_porte_le_libelle_long_des_zones(connecte):
    r = connecte.post("/parcelles/search", json={"communes": ["99001"], "references": [f"{P}5"]})
    assert r.status_code == 200, r.text
    zones = {z["libelle"]: z["libelong"] for z in r.json()["resultats"][0]["zones"]}
    assert zones == {"1AU": "à urbaniser", "UB": "zone urbaine", "N": "naturelle"}
    fiche = connecte.get(f"/parcelles/{P}5").json()
    assert {z["libelle"]: z["libelong"] for z in fiche["zones"] if z["etat"] == "recouvrement"} == zones


def test_export_csv_en_francais(connecte):
    r = connecte.post("/exports", json={"filtres": {"communes": ["99001"]}, "selection": [f"{P}5"], "format": "csv"})
    assert r.status_code == 200, r.text
    ligne = next(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert ligne["zones"] == "1AU (AU) 66,7 %; N (N) 16,7 %; UB (U) 16,7 %"  # part décroissante, puis code


def test_pdf_echelle_relative_au_resultat(connecte):
    c = connecte
    _, absolu = lire_pdf(c.get(f"/parcelles/{P}5/pdf").content)
    assert "Note, échelle absolue 0-100 :" in absolu and "80 – 100" in absolu
    assert "1AU « à urbaniser »" in absolu  # verdict : code du PLU et libellé long
    assert not NOMBRE_A_L_ANGLAISE.search(absolu.split("Sources et dates")[0])
    r = c.get(f"/parcelles/{P}5/pdf", params={"echelle": "40.2-55;55.1-61.3;61.4-70;70.1-99.9;100-100"})
    assert r.status_code == 200, r.text
    _, relatif = lire_pdf(r.content)
    assert "Note, échelle relative au résultat :" in relatif
    for bornes in ("100", "70,1 – 99,9", "61,4 – 70", "55,1 – 61,3", "40,2 – 55"):
        assert bornes in relatif, bornes


@pytest.mark.parametrize("echelle", ["50-60", "60-50;70-80", "a-b;1-2", "1-2;2-3", "1-2;3-200", "1-2;3-4;5-6;7-8;9-10;11-12"])
def test_pdf_echelle_invalide_refusee(connecte, echelle):
    r = connecte.get(f"/parcelles/{P}5/pdf", params={"echelle": echelle})
    assert r.status_code == 422, (echelle, r.text)


def test_avertissements_inconnus_regroupes_par_critere_en_francais():
    """Recette du lot 7 : sur les 54 communes, un avertissement PAR COMMUNE (dix lignes, clés techniques comme
    « risque_inondation ») remplissait l'en-tête de la liste et cachait les résultats sur téléphone."""
    from app.routes.parcelles import avertissements_inconnus

    def resume(insee, nom, *inconnus):
        criteres = {k: "connu" for k in ("surface", "zonage", "bati", "risque_inondation", "servitudes",
                                          "prescriptions", "ventes")}
        criteres.update({k: "INCONNU" for k in inconnus})
        return {"code_insee": insee, "nom": nom, "criteres": criteres}

    resumes = ([resume(f"370{i:02d}", f"Commune {i}", "risque_inondation") for i in range(1, 9)]
               + [resume("37056", "La Chapelle-aux-Naux", "zonage", "prescriptions"),
                  resume("37200", "Rivarennes", "zonage", "prescriptions"), resume("37261", "Tours")])
    a = avertissements_inconnus(resumes)
    assert a == [
        "Données INCONNUES (risque inondation) — 8 communes : Commune 1 (37001), Commune 2 (37002), "
        "Commune 3 (37003), Commune 4 (37004), Commune 5 (37005), Commune 6 (37006) et 2 autres (voir Couverture)",
        "Données INCONNUES (zonage, prescriptions) — 2 communes : La Chapelle-aux-Naux (37056), Rivarennes (37200)",
    ]
    assert avertissements_inconnus([resume("37261", "Tours")]) == []


def test_recherche_avertit_en_francais_sans_cle_technique(connecte):
    r = connecte.post("/parcelles/search", json={}).json()
    inconnus = [a for a in r["avertissements"] if "INCONNUES" in a]
    # Deux ensembles différents de critères inconnus (99001 et 99002) : deux lignes, chacune en français.
    assert inconnus == [
        "Données INCONNUES (servitudes, prescriptions) — 1 commune : Synthèse (99001)",
        "Données INCONNUES (bâti, risque inondation, servitudes, prescriptions, ventes DVF) — 1 commune : Lacunes (99002)",
    ]
    assert not any("_" in a for a in inconnus)  # ni « risque_inondation » ni autre clé technique


def test_verdict_niveau_d_inondation_en_clair(connecte):
    """Recette du lot 7 (capture finale 04) : le verdict écrivait « en zone inondable (perimetre) », le code
    technique du niveau, au lieu de son libellé."""
    contraintes = connecte.get(f"/parcelles/{P}3").json()["verdict"][1]  # 20 % en crue moyenne (TRI)
    assert "en zone inondable (crue moyenne)" in contraintes, contraintes
    for code in ("perimetre", "frequent", "extreme", "(moyen)"):
        assert code not in contraintes


def test_ligne_gardee_malgre_inconnu_libelle_en_clair(connecte):
    """Recette du lot 7 (capture finale 05) : « gardée malgré une donnée INCONNUE : zone_risque inondation »."""
    r = connecte.post("/parcelles/search", json={"communes": ["99002"], "mode": "exploration", "contraintes": [
        {"type": "zone_risque", "categorie": "inondation", "presence": "exclure"}]}).json()
    avert = {a for l in r["resultats"] for a in l["avertissements"] if a.startswith("gardée malgré")}
    assert avert == {"gardée malgré une donnée INCONNUE : risque inondation"}
