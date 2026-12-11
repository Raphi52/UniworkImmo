"""Connecteurs réels (BD TOPO, Géorisques) sur réponses enregistrées, sans réseau.

Les réponses imitent ce que les services ont rendu le 11/12/2026 : altitudes (Z), dates
manquantes, scénario TRI servi en plusieurs polygones portant le même identifiant.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import shapely

from ingestion.sources import ContexteCommune, bdtopo, georisques
from tests.synthetique import X0, Y0, rect


class BrutFactice:
    def __init__(self, nom: str, contenu: dict):
        self.contenu = contenu
        self.chemin = Path(nom)
        self.url = "enregistre://" + nom
        self.sha256 = "0" * 64
        self.octets = 1
        self.telecharge_le = datetime(2026, 12, 11, tzinfo=timezone.utc)
        self.meta = {}
        self.depuis_cache = True

    def lire_json(self):
        return self.contenu


class EntrepotFactice:
    """Sert des réponses enregistrées par nom de fichier ; tout appel réseau échoue."""

    def __init__(self, reponses: dict[str, dict]):
        self.reponses = reponses
        self.racine = Path(".")
        self.memo = {}

    def cache_ou_none(self, source, nom):
        return BrutFactice(nom, self.reponses[nom]) if nom in self.reponses else None

    def requete(self, *args, **kwargs):
        raise AssertionError("aucun appel réseau attendu dans ce test")


def ctx(reponses) -> ContexteCommune:
    c = ContexteCommune("99001", EntrepotFactice(reponses))
    c.geom_l93 = rect(0, 0, 1000, 1000)
    c.geom_wgs84 = c.geom_l93  # non utilisé par ces connecteurs
    return c


def feature(geom, **props):
    return {"type": "Feature", "geometry": shapely.geometry.mapping(geom), "properties": props}


def test_bdtopo_dates_manquantes_et_altitudes():
    z = shapely.force_3d(rect(10, 10, 20, 20), 50.0)
    fc = {"type": "FeatureCollection", "features": [
        feature(z, cleabs="B1", nature="Indifférenciée", construction_legere=False, etat_de_l_objet="En service",
                date_modification="2024-05-01T10:00:00Z"),
        feature(rect(30, 30, 40, 40), cleabs="B2", nature="Industriel", construction_legere=False,
                etat_de_l_objet="En service", date_modification=None),
        feature(rect(50, 50, 60, 60), cleabs="B3", nature="Indifférenciée", construction_legere=False,
                etat_de_l_objet="En projet", date_modification=None),
    ]}
    (lot,) = bdtopo.extraire(ctx({"bdtopo-batiment-99001.json.gz": fc}))
    assert lot.couche == "batiment_bdtopo", lot
    assert list(lot.donnees["id_source"]) == ["B1", "B2"]
    assert lot.compteurs["en_projet_ecartes"] == 1
    assert lot.millesime == "2024-05-01"
    assert pd.isna(lot.donnees["date_source"].iloc[1])  # NaN pandas, écrit NULL par le transit


def test_tri_scenario_en_plusieurs_polygones_fusionne():
    morceaux = [feature(rect(0, 0, 100, 100), id="394841", id_tri="FRG_TRI_TEST", cours_deau="la Loire",
                        datentree="2013-10-21"),
                feature(rect(100, 0, 200, 100), id="394841", id_tri="FRG_TRI_TEST", cours_deau="la Loire",
                        datentree="2013-10-21")]
    vide = {"type": "FeatureCollection", "features": []}
    reponses = {
        "limitetri_fxx-99001.json.gz": {"type": "FeatureCollection", "features": [
            feature(rect(-500, -500, 1500, 1500), id_tri="FRG_TRI_TEST")]},
        "limitetri-99001.json.gz": {"type": "FeatureCollection", "features": [
            feature(rect(-500, -500, 1500, 1500), id_tri="FRG_TRI_TEST")]},
        "alea_synt_01_01for_fxx-99001.json.gz": {"type": "FeatureCollection", "features": morceaux},
        "alea_synt_01_02moy_fxx-99001.json.gz": vide,
        "alea_synt_01_04fai_fxx-99001.json.gz": vide,
    }
    lot = georisques._tri(ctx(reponses))
    assert len(lot.donnees) == 1  # un scénario = un objet, pas 2 « doublons »
    assert lot.donnees.geometry.iloc[0].area == 20000
    assert lot.compteurs["tri_couvrant"] == ["FRG_TRI_TEST"]
    assert lot.donnees["niveau"].iloc[0] == "frequent"


def test_ppri_date_d_approbation_iso():
    reponses = {"pprn-perimetre-inond-99001.json.gz": {"type": "FeatureCollection", "features": [
        feature(rect(0, 0, 500, 500), id_sup="P1_1", id_gaspar="37DDT20120007", lib_ppr="PPRI test",
                libelle_sous_etat="Approuvé", dat_approbation="18/07/2016")]}}
    lot = georisques._ppri(ctx(reponses))
    assert lot.millesime == "2016-07-18"
    assert lot.compteurs["ppri"] == ["37DDT20120007 PPRI test (Approuvé)"]
    assert lot.donnees.geometry.iloc[0].bounds[:2] == (X0, Y0)  # Lambert-93 conservé, pas de reprojection
