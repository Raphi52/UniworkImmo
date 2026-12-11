"""Jeu de recette du territoire : construit depuis le référentiel, jamais codé en dur."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import httpx
import pytest

from ingestion import territoire as t

EPCIS = [
    {"nom": "Métropole Test Val", "code": "200000001", "population": 1000},
    {"nom": "CC Vallée de l'Essai", "code": "200000002", "population": 500},
    {"nom": "CC Ailleurs", "code": "200000003", "population": 10},
]
MEMBRES = {
    "200000001": [{"nom": "Ville-Centre", "code": "99001", "population": 800},
                  {"nom": "Saint-Voisin", "code": "99002", "population": 200}],
    "200000002": [{"nom": "Bourg", "code": "99010", "population": 300},
                  {"nom": "Hameau-lès-Bois", "code": "99011", "population": 150},
                  {"nom": "Écart", "code": "99012", "population": 50}],
}
DEFINITION = {
    "nom": "test", "libelle": "territoire de test", "departement": "99",
    "intercommunalites": [{"nom": "Métropole Test Val", "communes_annoncees": 2},
                          {"nom": "Vallée de l’Essai", "communes_annoncees": 2}],  # apostrophe typographique
    "total_annonce": 4,
    "paliers": [{"code": "P0", "libelle": "centre", "communes": ["Ville-Centre"]},
                {"code": "P1", "libelle": "centre et voisine", "communes": ["Ville-Centre", "Saint Voisin"]},
                {"code": "P2", "libelle": "métropole", "intercommunalites": ["Métropole Test Val"]},
                {"code": "P3", "libelle": "tout", "intercommunalites": "toutes"}],
}


def client_api() -> httpx.Client:
    def repondre(requete: httpx.Request) -> httpx.Response:
        chemin = requete.url.path
        if chemin == "/epcis":
            assert requete.url.params["codeDepartement"] == "99"
            return httpx.Response(200, json=EPCIS)
        m = re.fullmatch(r"/epcis/(\d+)/communes", chemin)
        if m:
            return httpx.Response(200, json=MEMBRES[m.group(1)])
        return httpx.Response(404)

    return httpx.Client(transport=httpx.MockTransport(repondre))


def test_construire_resout_noms_codes_texte_et_ecarts():
    quand = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
    r = t.construire(DEFINITION, client_api(), quand)
    assert r["version"] == "2026-12-11"
    assert [c["code_insee"] for c in r["communes"]] == ["99001", "99002", "99010", "99011", "99012"]
    assert all(isinstance(c["code_insee"], str) for c in r["communes"])
    per = r["perimetre"]
    assert [i["code_siren"] for i in per["intercommunalites"]] == ["200000001", "200000002"]
    # 3 communes constatées pour 2 annoncées : l'écart est documenté, pas corrigé en silence.
    assert per["ecarts"] == ["CC Vallée de l'Essai : 3 communes constatées pour 2 annoncées",
                             "total : 5 communes constatées pour 4 annoncées"]
    paliers = {p["code"]: p["communes"] for p in r["paliers"]}
    assert paliers == {"P0": ["99001"], "P1": ["99001", "99002"], "P2": ["99001", "99002"],
                       "P3": ["99001", "99002", "99010", "99011", "99012"]}
    assert len(r["source"]["requetes"]) == 3


def test_intercommunalite_introuvable_ou_commune_hors_territoire():
    mauvaise = {**DEFINITION, "intercommunalites": [{"nom": "Inconnue"}]}
    with pytest.raises(t.TerritoireInvalide, match="0 correspondance"):
        t.construire(mauvaise, client_api())
    hors = {**DEFINITION, "paliers": [{"code": "P1", "libelle": "x", "communes": ["Paris"]}]}
    with pytest.raises(t.TerritoireInvalide, match="hors du territoire"):
        t.construire(hors, client_api())


def test_charger_refuse_un_fichier_retouche(tmp_path):
    r = t.construire(DEFINITION, client_api())
    t.ecrire(r, tmp_path / "test.json")
    terr = t.charger("test", tmp_path)
    assert terr.palier("P1") == ["99001", "99002"]
    assert terr.par_population(["99002", "99010", "99001"]) == ["99001", "99010", "99002"]
    with pytest.raises(t.TerritoireInvalide):
        terr.palier("P9")
    r["communes"].append({"code_insee": "99999", "nom": "Ajout manuel"})
    t.ecrire(r, tmp_path / "test.json")
    with pytest.raises(t.TerritoireInvalide, match="empreinte"):
        t.charger("test", tmp_path)


def test_jeu_de_recette_versionne_du_scot():
    """Le fichier livré : 54 communes du dossier (22 + 10 + 22), paliers emboîtés, codes texte."""
    terr = t.charger(t.TERRITOIRE_DEFAUT)
    recette = json.loads(terr.chemin.read_text(encoding="utf-8"))
    assert len(terr.codes) == 54 == recette["perimetre"]["total_constate"]
    assert [i["communes_constatees"] for i in recette["perimetre"]["intercommunalites"]] == [22, 10, 22]
    assert recette["perimetre"]["ecarts"] == []
    assert all(isinstance(c, str) and re.fullmatch(r"37\d{3}", c) for c in terr.codes)
    p0, p1, p2, p3 = (set(terr.palier(p)) for p in ("P0", "P1", "P2", "P3"))
    assert p0 == {"37261"} and len(p1) == 6 and len(p2) == 22 and len(p3) == 54
    assert p0 < p1 < p2 < p3
    # Aucun code dans la définition écrite à la main : tout vient du référentiel.
    definition = t.chemin_definition(t.TERRITOIRE_DEFAUT).read_text(encoding="utf-8")
    assert not re.search(r"\b\d{5}\b", definition)
