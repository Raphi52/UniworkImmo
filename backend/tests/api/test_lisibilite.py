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
