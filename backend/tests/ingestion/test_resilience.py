"""Résilience et rafraîchissement : la dernière version publiée reste intacte.

Cas simulés, base PostGIS de test :
- source coupée : réseau injoignable pour TOUS les vrais connecteurs pendant un ``refresh`` ;
- import invalide : fichier cadastral tronqué (garde-fou de volume) et format changé (page HTML
  servie à la place du GeoJSON) ;
- rafraîchissement : rien de neuf -> rien n'est republié ; une seule couche neuve -> elle seule ;
- un seul import à la fois (verrou), communes en parallèle, et la ligne de commande de bout en bout.
"""

from __future__ import annotations

import gzip
from datetime import datetime, timezone

import httpx
import pytest
from sqlalchemy import text

from ingestion import pipeline
from ingestion.__main__ import main
from ingestion.brut import Entrepot, FichierBrut
from ingestion.pipeline import Journal, VerrouOccupe, importer_communes, ouvrir_job, verrou_import
from ingestion.sources import Lot, cadastre
from tests.synthetique import DATE, sources_99001, sources_99002_lacunaires

pytestmark = pytest.mark.db

TABLES = ["commune", "parcelle", "batiment", "zone_urba", "zone_risque", "mutation", "mutation_parcelle",
          "parcelle_zone", "parcelle_batiment", "parcelle_contrainte", "parcelle_note"]


def photo(engine) -> dict:
    """Ce que sert la base : volumes, notes, géométries et versions publiées."""
    with engine.connect() as c:
        return {
            "volumes": {t: c.execute(text(f"SELECT count(*) FROM {t}")).scalar() for t in TABLES},
            "notes": dict(c.execute(text("SELECT parcelle_id, note FROM parcelle_note")).all()),
            "geometries": c.execute(text("SELECT md5(string_agg(id || ST_AsEWKT(geom), ',' ORDER BY id)) "
                                         "FROM parcelle")).scalar(),
            "versions": dict(c.execute(text("SELECT couche, id FROM source_version WHERE etat = 'publiee'")).all()),
        }


def couverture(engine, insee="99001") -> dict[str, str]:
    with engine.connect() as c:
        return dict(c.execute(text("SELECT couche, statut FROM couverture WHERE perimetre = :p"), {"p": insee}).all())


def importer(engine, tmp_path, sources=None, incremental=False, communes=("99001",), entrepot=None, paralleles=1):
    job = ouvrir_job(engine, "pytest", list(communes))
    entrepot = entrepot or Entrepot(tmp_path, attente=lambda _: None)
    from scoring import charger_poids

    return importer_communes(engine, job, list(communes), entrepot, charger_poids(), Journal(lambda _: None),
                             paralleles, sources, incremental)


class AvecEmpreinte:
    """Source factice dont chaque lot porte un fichier brut d'empreinte choisie (comme un vrai brut)."""

    def __init__(self, source, empreintes: dict[str, str] | None = None, millesime: str | None = None):
        self.source, self.empreintes, self.millesime = source, empreintes or {}, millesime
        self.COUCHES, self.__name__ = source.COUCHES, source.__name__
        self.extractions = 0
        if millesime is not None:
            self.jeton = lambda ctx: {c: self.millesime for c in self.COUCHES}

    def extraire(self, ctx):
        self.extractions += 1
        lots = self.source.extraire(ctx)
        for l in lots:
            if isinstance(l, Lot):
                sha = self.empreintes.get(l.couche, f"{l.couche:0<64}"[:64])
                l.brut = [FichierBrut(ctx.entrepot.racine / f"{l.couche}.json", "synthetique://", sha, 1,
                                      datetime(2026, 12, 1, tzinfo=timezone.utc))]
        return lots


def coupe(requete: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("réseau coupé (simulé)", request=requete)


@pytest.fixture
def publiee(base, tmp_path):
    bilans = importer(base, tmp_path, [AvecEmpreinte(s) for s in sources_99001()])
    assert bilans["99001"]["etat"] == "reussi", bilans
    return base


# --- source coupée ------------------------------------------------------------------------------

def test_source_coupee_le_refresh_garde_la_derniere_version(publiee, tmp_path):
    avant = photo(publiee)
    reseau_coupe = Entrepot(tmp_path / "coupe", client=httpx.Client(transport=httpx.MockTransport(coupe)),
                            attente=lambda _: None)
    bilan = importer(publiee, tmp_path, sources=None, incremental=True, entrepot=reseau_coupe)["99001"]
    assert bilan["etat"] == "partiel"
    assert "publication" not in bilan  # rien de neuf : aucune transaction de publication
    assert {c["etat"] for c in bilan["couches"].values()} == {"indisponible"}
    assert photo(publiee) == avant
    statuts = couverture(publiee)
    for couche in ("commune", "parcelle", "batiment_cadastre", "batiment_bdtopo", "zone_urba", "mutation"):
        assert statuts[couche] == "version_precedente", (couche, statuts)
    assert "INCONNU" not in {statuts[c] for c in avant["versions"]}


# --- import invalide ------------------------------------------------------------------------------

def test_fichier_tronque_refuse_par_le_garde_fou_de_volume(publiee, tmp_path):
    avant = photo(publiee)
    sources = sources_99001()
    cadastre_reel = sources[1]

    class Tronque:
        COUCHES, __name__ = cadastre_reel.COUCHES, cadastre_reel.__name__

        def extraire(self, ctx):
            lots = cadastre_reel.extraire(ctx)
            for l in lots:
                if l.couche == "parcelle":
                    l.donnees = l.donnees.iloc[:2]  # 2 parcelles sur 10 : réponse partielle
            return lots

    sources[1] = Tronque()
    bilan = importer(publiee, tmp_path, sources)["99001"]
    assert bilan["couches"]["parcelle"]["etat"] == "echec"
    assert bilan["etat"] == "partiel"
    apres = photo(publiee)
    assert apres["volumes"] == avant["volumes"] and apres["notes"] == avant["notes"]
    assert apres["geometries"] == avant["geometries"]
    assert apres["versions"]["parcelle"] == avant["versions"]["parcelle"]
    assert couverture(publiee)["parcelle"] == "version_precedente"
    with publiee.connect() as c:
        raison = c.execute(text("SELECT erreurs::text FROM source_version WHERE couche = 'parcelle' "
                                "ORDER BY id DESC LIMIT 1")).scalar()
    assert "chute de volume suspecte : 2 lignes retenues contre 8 publiées" in raison


def test_format_change_page_html_au_lieu_du_geojson(publiee, tmp_path):
    avant = photo(publiee)

    def maintenance(requete: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=gzip.compress(b"<html><body>Maintenance</body></html>"))

    sources = sources_99001()
    sources[1] = cadastre  # vrai connecteur cadastre, qui reçoit une page HTML
    entrepot = Entrepot(tmp_path / "html", client=httpx.Client(transport=httpx.MockTransport(maintenance)),
                        attente=lambda _: None)
    bilan = importer(publiee, tmp_path, sources, entrepot=entrepot)["99001"]
    for couche in ("parcelle", "batiment_cadastre"):
        assert bilan["couches"][couche]["etat"] == "indisponible"
        assert "format inattendu" in bilan["couches"][couche]["raison"]
    apres = photo(publiee)
    assert apres["volumes"] == avant["volumes"] and apres["notes"] == avant["notes"]
    assert apres["geometries"] == avant["geometries"]
    assert couverture(publiee)["parcelle"] == "version_precedente"
    # le fichier reçu est gardé tel quel : la panne se rejoue et s'examine
    assert list((tmp_path / "html" / "brut" / "cadastre_etalab").rglob("cadastre-99001-parcelles.json.gz"))


# --- rafraîchissement incrémental ------------------------------------------------------------------

def test_refresh_sans_nouveaute_ne_republie_rien(publiee, tmp_path):
    avant = photo(publiee)
    with publiee.connect() as c:
        nb_versions = c.execute(text("SELECT count(*) FROM source_version")).scalar()
    bilan = importer(publiee, tmp_path, [AvecEmpreinte(s) for s in sources_99001()], incremental=True)["99001"]
    assert bilan["etat"] == "inchangee"
    assert {c["etat"] for c in bilan["couches"].values()} == {"inchangee"}
    assert photo(publiee) == avant
    with publiee.connect() as c:
        assert c.execute(text("SELECT count(*) FROM source_version")).scalar() == nb_versions


def test_refresh_ne_republie_que_la_couche_neuve(publiee, tmp_path):
    avant = photo(publiee)
    sources = [AvecEmpreinte(s) for s in sources_99001()]
    bdtopo = sources_99001()[2]
    bdtopo.couches["batiment_bdtopo"] = bdtopo.couches["batiment_bdtopo"].assign(id_source="BATIMENT02")
    sources[2] = AvecEmpreinte(bdtopo, {"batiment_bdtopo": "b" * 64})  # nouveau fichier BD TOPO
    bilan = importer(publiee, tmp_path, sources, incremental=True)["99001"]
    assert bilan["couches"]["batiment_bdtopo"]["etat"] == "validee"
    assert {c for c, v in bilan["couches"].items() if v["etat"] == "inchangee"} == \
        set(bilan["couches"]) - {"batiment_bdtopo"}
    assert bilan["etat"] == "reussi" and "publication" in bilan
    apres = photo(publiee)
    changees = {c for c in avant["versions"] if apres["versions"][c] != avant["versions"][c]}
    assert changees == {"batiment_bdtopo"}
    with publiee.connect() as c:
        assert c.execute(text("SELECT id_source FROM batiment WHERE origine = 'bdtopo'")).scalar() == "BATIMENT02"


def test_millesime_annonce_identique_evite_le_telechargement(publiee, tmp_path):
    sources = [AvecEmpreinte(s) for s in sources_99001()]
    sources[1] = AvecEmpreinte(sources_99001()[1], millesime=DATE)  # cadastre : millésime déjà publié
    bilan = importer(publiee, tmp_path, sources, incremental=True)["99001"]
    assert sources[1].extractions == 0
    assert bilan["couches"]["parcelle"] == {"etat": "inchangee", "version": bilan["couches"]["parcelle"]["version"],
                                            "millesime": DATE, "controle": "millesime annonce par la source"}
    sources[1] = AvecEmpreinte(sources_99001()[1], millesime="2027-01-01")  # nouveau millésime annoncé
    importer(publiee, tmp_path, sources, incremental=True)
    assert sources[1].extractions == 1


# --- un import à la fois, communes en parallèle --------------------------------------------------

def test_un_seul_import_a_la_fois(base):
    with verrou_import(base):
        with pytest.raises(VerrouOccupe):
            with verrou_import(base):
                pass
    with verrou_import(base):  # libéré à la sortie
        pass


class Aiguillage:
    """Une « source » qui sert à chaque commune ses propres données factices."""

    def __init__(self, par_commune: dict):
        premiere = next(iter(par_commune.values()))
        self.par_commune, self.COUCHES, self.__name__ = par_commune, premiere.COUCHES, premiere.__name__

    def extraire(self, ctx):
        return self.par_commune[ctx.insee].extraire(ctx)


def sources_deux_communes():
    return [Aiguillage({"99001": a, "99002": b}) for a, b in zip(sources_99001(), sources_99002_lacunaires())]


def test_communes_en_parallele(base, tmp_path):
    bilans = importer(base, tmp_path, sources_deux_communes(), communes=("99001", "99002"), paralleles=2)
    assert {k: b["etat"] for k, b in bilans.items()} == {"99001": "reussi", "99002": "partiel"}
    v = photo(base)["volumes"]
    assert v["parcelle"] == 9 and v["parcelle_note"] == 9


def test_ligne_de_commande_run_refresh_et_verrou(base, url_test, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("UNIWORK_DATABASE_URL", url_test)
    monkeypatch.setenv("UNIWORK_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(pipeline, "SOURCES", [AvecEmpreinte(s) for s in sources_99001()])
    assert main(["run", "--communes", "99001", "--paralleles", "1"]) == 0
    assert main(["refresh", "--communes", "99001"]) == 0
    sortie = capsys.readouterr().out
    assert "rafraîchissement incrémental" in sortie and "99001 : inchangee" in sortie
    with verrou_import(base):
        assert main(["refresh", "--communes", "99001"]) == 3
    with base.connect() as c:
        modes = c.execute(text("SELECT compteurs->>'mode', etat, (compteurs->>'taille_base_octets')::bigint > 0 "
                               "FROM import_job ORDER BY id")).all()
    assert modes == [("run", "reussi", True), ("refresh", "reussi", True)]
