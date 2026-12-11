"""Commune au RNU : zonage absent PAR NATURE (décision du chef, lot 8).

Le Géoportail de l'urbanisme confirme qu'une commune au règlement national d'urbanisme n'a aucun
zonage : le critère reste INCONNU dans la note (jamais « hors zone U »), mais ce n'est pas une
panne. L'import n'est donc ni « partiel » ni la santé « dégradée » pour cette seule raison. Une
commune SANS document publié qui n'est PAS au RNU reste, elle, un import partiel.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from ingestion.brut import Entrepot
from ingestion.pipeline import Journal, etat_du_job, fermer_job, importer_commune, ouvrir_job
from ingestion.sources import ContexteCommune, Indisponible
from ingestion.sources.gpu import RAISON_RNU, RAISON_SANS_DOCUMENT
from tests.synthetique import sources_99001

pytestmark = pytest.mark.db


class GpuSansZonage:
    """Source GPU qui ne trouve aucun document pour la commune (RNU confirmé ou non)."""

    __name__ = "tests.gpu_sans_zonage"
    COUCHES = ("zone_urba", "prescription")

    def __init__(self, rnu: bool):
        self.rnu = rnu

    def extraire(self, ctx: ContexteCommune) -> list[Indisponible]:
        raison = RAISON_RNU if self.rnu else RAISON_SANS_DOCUMENT
        return [Indisponible(c, raison, "synthetique://municipality", par_nature=self.rnu) for c in self.COUCHES]


def importer_sans_zonage(engine, poids, tmp_path, rnu: bool) -> tuple[int, dict]:
    sources = [s for s in sources_99001() if s.__name__ != "tests.gpu"] + [GpuSansZonage(rnu)]
    job = ouvrir_job(engine, "pytest", ["99001"])
    bilan = importer_commune(engine, job, "99001", Entrepot(tmp_path), poids, Journal(lambda _: None), sources)
    fermer_job(engine, job, etat_du_job({"99001": bilan}), Journal(lambda _: None), [], {})
    return job, bilan


def sante(engine) -> dict:
    from app.main import creer_app

    with TestClient(creer_app(engine)) as c:
        r = c.get("/health")
    assert r.status_code == 200, r.text
    return r.json()


def test_commune_au_rnu_import_reussi_zonage_inconnu_sante_ok(base, poids, tmp_path):
    job, bilan = importer_sans_zonage(base, poids, tmp_path, rnu=True)
    assert bilan["etat"] == "reussi", bilan
    assert {bilan["couches"][c]["etat"] for c in GpuSansZonage.COUCHES} == {"absente_par_nature"}
    with base.connect() as conn:
        assert conn.execute(text("SELECT etat FROM import_job WHERE id = :j"), {"j": job}).scalar_one() == "reussi"
        # Toujours INCONNU pour la note et la couverture : une donnée absente n'est pas une absence de contrainte.
        statuts = dict(conn.execute(text(
            "SELECT couche, statut FROM couverture WHERE perimetre = '99001' AND couche IN ('zone_urba', 'prescription')"
        )).all())
        etats = {e for (e,) in conn.execute(text(
            "SELECT DISTINCT composantes->'surface_utile'->>'etat' FROM parcelle_note pn "
            "JOIN parcelle p ON p.id = pn.parcelle_id WHERE p.code_insee = '99001'"))}
    assert statuts == {"zone_urba": "INCONNU", "prescription": "INCONNU"}
    assert etats == {"inconnu"}
    corps = sante(base)
    assert corps["statut"] == "ok" and corps["problemes"] == [], corps


def test_commune_sans_document_hors_rnu_reste_partielle(base, poids, tmp_path):
    job, bilan = importer_sans_zonage(base, poids, tmp_path, rnu=False)
    assert bilan["etat"] == "partiel"
    assert {bilan["couches"][c]["etat"] for c in GpuSansZonage.COUCHES} == {"indisponible"}
    corps = sante(base)
    assert corps["statut"] == "degrade" and corps["problemes"] == [f"dernier import n° {job} : partiel"]
