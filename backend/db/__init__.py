"""Accès base : configuration, modèles SQLAlchemy, migrations."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, create_engine

from db.config import database_url

DOSSIER_BACKEND = Path(__file__).resolve().parents[1]


def creer_moteur(url: str | None = None, test: bool = False) -> Engine:
    return create_engine(url or database_url(test=test), pool_pre_ping=True, future=True)


def migrer(url: str | None = None, test: bool = False, cible: str = "head") -> None:
    """Applique les migrations Alembic (idempotent)."""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(DOSSIER_BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(DOSSIER_BACKEND / "alembic"))
    cfg.attributes["url"] = url or database_url(test=test)
    command.upgrade(cfg, cible)
