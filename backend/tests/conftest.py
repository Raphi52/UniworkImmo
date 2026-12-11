"""Fixtures communes.

Les tests marqués ``db`` utilisent la base PostgreSQL/PostGIS de test (UNIWORK_TEST_DATABASE_URL,
base ``uniwork_test`` créée par ``scripts\\env.ps1 init``). Ils ÉCHOUENT (et ne sont pas sautés)
si elle est injoignable : un test sauté en silence passerait pour vert.
"""

from __future__ import annotations

import pytest
from sqlalchemy import text

from db.config import configurer_gdal

configurer_gdal()

TABLES = [
    "parcelle_note", "parcelle_zone", "parcelle_batiment", "parcelle_contrainte", "mutation_parcelle", "mutation",
    "zone_urba", "prescription", "servitude", "zone_risque", "batiment", "document_urbanisme", "parcelle",
    "commune", "source_version", "import_job",
]


@pytest.fixture(scope="session")
def url_test() -> str:
    from db.config import database_url

    try:
        return database_url(test=True)
    except RuntimeError as exc:
        pytest.fail(f"{exc}")


@pytest.fixture(scope="session")
def moteur(url_test):
    from db import creer_moteur, migrer

    engine = creer_moteur(url_test)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT postgis_version()"))
    except Exception as exc:  # serveur arrêté, PostGIS absent
        pytest.fail(f"base de test injoignable ({exc.__class__.__name__}) : lancer '.\\scripts\\env.ps1 start'")
    # Une seule session pytest à la fois sur la base de test : plusieurs lots lancent leurs tests en
    # parallèle et chacun reconstruit le schéma (downgrade puis upgrade) et vide les tables. Le verrou
    # consultatif est tenu par une connexion dédiée jusqu'à la fin de la session ; un second pytest attend.
    verrou = engine.connect()
    verrou.execute(text("SET lock_timeout = '20min'"))
    verrou.execute(text("SELECT pg_advisory_lock(hashtext('uniwork_test:pytest'))"))
    verrou.commit()
    # Schéma reconstruit depuis les migrations : la migration elle-même est sous test.
    from alembic import command
    from alembic.config import Config

    from db import DOSSIER_BACKEND

    cfg = Config(str(DOSSIER_BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(DOSSIER_BACKEND / "alembic"))
    cfg.attributes["url"] = url_test
    command.downgrade(cfg, "base")
    migrer(url_test)
    yield engine
    verrou.close()  # la fermeture de la connexion libère le verrou
    engine.dispose()


@pytest.fixture
def base(moteur):
    """Base vide avant chaque test (tables métier et staging)."""
    with moteur.begin() as conn:
        conn.execute(text(f"TRUNCATE {', '.join(TABLES)} RESTART IDENTITY CASCADE"))
        conn.execute(text("DROP SCHEMA IF EXISTS staging CASCADE"))
        conn.execute(text("CREATE SCHEMA staging"))
    return moteur


@pytest.fixture
def poids():
    from scoring import charger_poids

    return charger_poids()
