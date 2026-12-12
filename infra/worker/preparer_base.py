"""Prépare la base de la pile Docker : migrations Alembic, puis droits du rôle applicatif.

Lancé par le service ``migrations`` de infra/docker-compose.yml à chaque ``docker compose up``,
avec le rôle propriétaire ``uniwork`` (ni superutilisateur, ni CREATEDB, ni CREATEROLE). Idempotent.

Droits minimaux : l'API se connecte avec ``uniwork_api``, qui LIT les données publiées (schéma
public) et n'écrit que ses comptes et sessions (schéma app). Il ne crée rien, ne voit pas le schéma
staging de l'ingestion et ne peut pas créer de table temporaire. Les tables créées plus tard par
une migration (lot 5 : schéma app) héritent de ces droits par ALTER DEFAULT PRIVILEGES.

Le journal des administrateurs (app.admin_audit) fait exception : l'API y ajoute et le lit, sans
jamais le modifier ni l'effacer (la purge passe par le rôle propriétaire).
"""

from __future__ import annotations

from sqlalchemy import text

from db import creer_moteur, migrer

ROLE_API = "uniwork_api"

DROITS = [
    # Lecture des données publiées (tables, vues dont couverture) et de alembic_version (/health).
    f"GRANT USAGE ON SCHEMA public TO {ROLE_API}",
    f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {ROLE_API}",
    f"ALTER DEFAULT PRIVILEGES FOR ROLE uniwork IN SCHEMA public GRANT SELECT ON TABLES TO {ROLE_API}",
    # Comptes, sessions (et tables du lot 5) : lecture et écriture, jamais de DDL.
    f"GRANT USAGE ON SCHEMA app TO {ROLE_API}",
    f"GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA app TO {ROLE_API}",
    f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA app TO {ROLE_API}",
    f"ALTER DEFAULT PRIVILEGES FOR ROLE uniwork IN SCHEMA app GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO {ROLE_API}",
    f"ALTER DEFAULT PRIVILEGES FOR ROLE uniwork IN SCHEMA app GRANT USAGE, SELECT ON SEQUENCES TO {ROLE_API}",
    # Journal des administrateurs : ajout et lecture seulement (après le GRANT général, qui le rouvrirait).
    f"REVOKE UPDATE, DELETE, TRUNCATE ON app.admin_audit FROM {ROLE_API}",
]


def main() -> int:
    migrer()
    print("migrations : a jour", flush=True)
    moteur = creer_moteur()
    try:
        with moteur.begin() as conn:
            conn.execute(text("SET client_min_messages = error"))  # spatial_ref_sys appartient a postgres
            for instruction in DROITS:
                conn.execute(text(instruction))
            n = conn.execute(text(
                "SELECT count(*) FROM information_schema.role_table_grants WHERE grantee = :r"), {"r": ROLE_API}
            ).scalar_one()
    finally:
        moteur.dispose()
    print(f"droits de {ROLE_API} : {n} privileges de table accordes", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
