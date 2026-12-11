"""Export CSV / XLSX : même total, mêmes lignes, mêmes colonnes et même version que la recherche ;
formules neutralisées ; sélection ; limite de taille."""

from __future__ import annotations

import csv
import io

import pytest
from openpyxl import load_workbook
from sqlalchemy import text

from app.exports import COLONNES_EXPORT, neutraliser
from tests.api.conftest import chercher, ids

pytestmark = pytest.mark.db

FILTRES = {"zonage": {"familles": ["U", "AU"]}, "mode": "exploration", "surface": {"min_m2": 400}}


def lire_csv(r) -> list[dict]:
    assert r.content.startswith(b"\xef\xbb\xbf")  # BOM UTF-8
    return list(csv.DictReader(io.StringIO(r.content.decode("utf-8-sig"))))


def exporter(c, **corps):
    r = c.post("/exports", json=corps)
    assert r.status_code == 200, r.text
    return r


def test_export_csv_coherent_avec_la_recherche(connecte):
    recherche = chercher(connecte, **FILTRES, taille=200)
    r = exporter(connecte, filtres=FILTRES, format="csv")
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    lignes = lire_csv(r)
    assert int(r.headers["x-uniwork-total"]) == recherche["total"] == len(lignes)
    assert [l["id"] for l in lignes] == ids(recherche)  # mêmes lignes, même ordre
    assert list(lignes[0]) == recherche["colonnes"] + ["version_donnees"] == COLONNES_EXPORT
    assert {l["version_donnees"] for l in lignes} == {recherche["version"]["donnees"]}
    assert r.headers["x-uniwork-version-donnees"] == recherche["version"]["donnees"]
    for l, attendu in zip(lignes, recherche["resultats"]):
        assert float(l["note"]) == attendu["note"]


def test_export_xlsx_et_selection(connecte):
    recherche = chercher(connecte, **FILTRES, taille=200)
    r = exporter(connecte, filtres=FILTRES, format="xlsx")
    classeur = load_workbook(io.BytesIO(r.content), read_only=True)
    lignes = list(classeur["parcelles"].iter_rows(values_only=True))
    assert list(lignes[0]) == COLONNES_EXPORT and len(lignes) - 1 == recherche["total"]
    assert [l[0] for l in lignes[1:]] == ids(recherche)
    infos = dict(classeur["informations"].iter_rows(values_only=True))
    assert infos["version_donnees"] == recherche["version"]["donnees"] and infos["lignes"] == recherche["total"]
    choix = ids(recherche)[:2]
    sel = lire_csv(exporter(connecte, filtres=FILTRES, selection=choix))
    assert [l["id"] for l in sel] == choix
    # Une ligne sélectionnée mais exclue par les filtres ne sort pas : mêmes filtres que la recherche.
    hors = lire_csv(exporter(connecte, filtres={**FILTRES, "surface": {"min_m2": 5500}}, selection=choix))
    assert {l["id"] for l in hors} <= set(choix) and len(hors) < 2


def test_neutralisation_des_formules():
    for dangereux in ("=1+1", "+33 1", "-2+3", "@SOMME(A1)", "\t=1", "\r=1"):
        assert neutraliser(dangereux) == "'" + dangereux
    assert neutraliser("UA (U) 100.0 %") == "UA (U) 100.0 %"
    assert neutraliser(-12.5) == -12.5 and neutraliser(None) is None


def test_formule_venue_des_donnees_neutralisee_dans_les_fichiers(connecte, territoire):
    piege = '=HYPERLINK("http://exemple.invalid","clic")'
    with territoire.begin() as conn:
        conn.execute(text("UPDATE commune SET nom = :n WHERE code_insee = '99001'"), {"n": piege})
    try:
        lignes = lire_csv(exporter(connecte, filtres={"communes": ["99001"]}))
        assert lignes and all(l["commune"] == "'" + piege for l in lignes)
        r = exporter(connecte, filtres={"communes": ["99001"]}, format="xlsx")
        feuille = load_workbook(io.BytesIO(r.content))["parcelles"]
        cellule = feuille.cell(row=2, column=COLONNES_EXPORT.index("commune") + 1)
        assert cellule.data_type == "s" and cellule.value == "'" + piege
    finally:
        with territoire.begin() as conn:
            conn.execute(text("UPDATE commune SET nom = 'Synthèse' WHERE code_insee = '99001'"))


def test_limite_de_taille_de_l_export(connecte, monkeypatch):
    from app import reglages as module

    petit = module.Reglages(cookie_secure=False, session_heures=12, export_max_lignes=3,
                            requete_max_octets=256 * 1024, cors_origines=())
    monkeypatch.setattr("app.routes.parcelles.reglages", lambda: petit)
    r = connecte.post("/exports", json={"filtres": {}})
    assert r.status_code == 413 and "limité à 3" in r.json()["detail"]
    assert exporter(connecte, filtres={"communes": ["99002"]}).status_code == 200
