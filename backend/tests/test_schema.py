"""Schéma : la migration Alembic produit exactement les modèles, avec les index attendus."""

from __future__ import annotations

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text

from db.models import Base

pytestmark = pytest.mark.db

TABLES_DOSSIER = {
    "commune", "parcelle", "document_urbanisme", "zone_urba", "prescription", "servitude", "zone_risque",
    "batiment", "parcelle_zone", "parcelle_contrainte", "parcelle_batiment", "mutation", "mutation_parcelle",
    "source_version", "import_job", "parcelle_note",
}


def test_les_16_tables_existent(moteur):
    with moteur.connect() as conn:
        tables = set(conn.execute(text(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public' "
            "AND table_type = 'BASE TABLE'")).scalars())
    assert TABLES_DOSSIER <= tables
    assert set(Base.metadata.tables) == TABLES_DOSSIER


def test_migration_conforme_aux_modeles(moteur):
    import importlib

    env = importlib.import_module("geoalchemy2.alembic_helpers")
    with moteur.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={
            "include_object": lambda o, n, t, r, c: (
                not (t == "table" and n in {"spatial_ref_sys", "alembic_version"})
                and env.include_object(o, n, t, r, c)),
        })
        assert compare_metadata(ctx, Base.metadata) == []


def test_index_gist_sur_chaque_geometrie_et_btree(moteur):
    with moteur.connect() as conn:
        geometries = set(conn.execute(text(
            "SELECT f_table_name FROM geometry_columns WHERE f_table_schema = 'public'")).scalars())
        gist = set(conn.execute(text(
            "SELECT t.relname FROM pg_index i JOIN pg_class c ON c.oid = i.indexrelid "
            "JOIN pg_class t ON t.oid = i.indrelid JOIN pg_am a ON a.oid = c.relam "
            "JOIN pg_namespace n ON n.oid = t.relnamespace WHERE n.nspname = 'public' AND a.amname = 'gist'"
        )).scalars())
        btree_parcelle = set(conn.execute(text(
            "SELECT indexname FROM pg_indexes WHERE tablename = 'parcelle' AND indexdef LIKE '%btree%'")).scalars())
    assert geometries == gist
    assert {"ix_parcelle_commune", "ix_parcelle_contenance", "parcelle_pkey"} <= btree_parcelle


def test_fonction_de_recalcul_et_vue_couverture(moteur):
    with moteur.connect() as conn:
        note = conn.execute(text(
            "SELECT uniwork_note('{\"a\": {\"etat\": \"present\", \"score\": 0.5}, "
            "\"b\": {\"etat\": \"inconnu\", \"score\": 0}}'::jsonb, "
            "'{\"ponderations\": {\"a\": 60, \"b\": 40}, \"penalite_inconnu\": 8}'::jsonb)")).scalar_one()
        assert float(note) == 22.0  # 60 x 0,5 - 8
        conn.execute(text("SELECT * FROM couverture LIMIT 1"))
