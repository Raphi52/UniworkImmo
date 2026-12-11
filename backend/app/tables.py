"""Tables applicatives (schéma ``app``) : comptes locaux et sessions.

Elles vivent dans un schéma à part pour rester hors du modèle de données foncières
(``db.models``, schéma ``public``, comparé colonne par colonne à la migration 0001 par
``tests/test_schema.py``). La migration ``0002_comptes`` crée exactement ces tables ;
``tests/api/test_schema_app.py`` vérifie l'accord.

Aucune donnée personnelle au-delà de l'identifiant de connexion : ni adresse IP, ni navigateur.
"""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
    func,
)

SCHEMA = "app"
meta = MetaData(schema=SCHEMA)

compte = Table(
    "compte", meta,
    Column("id", BigInteger, primary_key=True),
    Column("identifiant", Text, nullable=False),
    Column("hash_mdp", Text, nullable=False),  # argon2id (chaîne PHC : paramètres + sel + empreinte)
    Column("role", Text, nullable=False, server_default="utilisateur"),
    Column("actif", Boolean, nullable=False, server_default="true"),
    Column("echecs", Integer, nullable=False, server_default="0"),  # échecs consécutifs de connexion
    Column("bloque_jusqua", DateTime(timezone=True)),
    Column("cree_le", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("derniere_connexion", DateTime(timezone=True)),
    CheckConstraint("role IN ('admin','utilisateur')", name="ck_compte_role"),
    CheckConstraint("identifiant ~ '^[a-z0-9._-]{3,64}$'", name="ck_compte_identifiant"),
    UniqueConstraint("identifiant", name="uq_compte_identifiant"),
)

session = Table(
    "session", meta,
    # Seule l'empreinte SHA-256 du jeton est stockée : une fuite de la table ne donne aucune session.
    Column("jeton_sha256", Text, primary_key=True),
    Column("compte_id", BigInteger, ForeignKey("app.compte.id", ondelete="CASCADE"), nullable=False),
    Column("cree_le", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("expire_le", DateTime(timezone=True), nullable=False),
    Index("ix_session_compte", "compte_id"),
    Index("ix_session_expire", "expire_le"),
)
