"""Environnement Alembic : URL lue dans db.config, métadonnées dans db.models."""

from __future__ import annotations

from alembic import context
from geoalchemy2 import alembic_helpers
from sqlalchemy import create_engine, pool

from db.config import database_url
from db.models import Base

config = context.config
target_metadata = Base.metadata

if config.config_file_name and "url" not in config.attributes:
    # Appel en ligne de commande : journal "Running upgrade ..." visible.
    from logging.config import fileConfig

    fileConfig(config.config_file_name)

# Objets gérés par PostGIS lui-même : jamais dans nos migrations.
TABLES_EXTERNES = {"spatial_ref_sys", "geometry_columns", "geography_columns"}


def inclure_objet(objet, nom, type_, reflechi, compare_a):
    if type_ == "table" and nom in TABLES_EXTERNES:
        return False
    if getattr(objet, "schema", None) == "staging":
        return False
    return alembic_helpers.include_object(objet, nom, type_, reflechi, compare_a)


def url_cible() -> str:
    # Un appelant (tests, ingestion) peut imposer l'URL via config.attributes["url"].
    return config.attributes.get("url") or database_url()


def run_migrations_offline() -> None:
    context.configure(
        url=url_cible(),
        target_metadata=target_metadata,
        literal_binds=True,
        include_object=inclure_objet,
        render_item=alembic_helpers.render_item,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connexion = config.attributes.get("connection")
    if connexion is not None:
        _executer(connexion)
        return
    moteur = create_engine(url_cible(), poolclass=pool.NullPool)
    with moteur.connect() as connexion:
        _executer(connexion)


def _executer(connexion) -> None:
    context.configure(
        connection=connexion,
        target_metadata=target_metadata,
        include_object=inclure_objet,
        render_item=alembic_helpers.render_item,
        process_revision_directives=alembic_helpers.writer,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
