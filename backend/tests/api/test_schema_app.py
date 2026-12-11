"""La migration 0002 produit exactement les tables applicatives de ``app/tables.py`` (schéma app)."""

from __future__ import annotations

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from app.tables import SCHEMA, meta

pytestmark = pytest.mark.db


def test_migration_0002_conforme_aux_tables_app(moteur):
    with moteur.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={
            "include_schemas": True,
            "include_name": lambda nom, type_, parent: type_ != "schema" or nom == SCHEMA,
        })
        assert compare_metadata(ctx, meta) == []
