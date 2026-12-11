"""Tables applicatives (schéma ``app``) : comptes, sessions, suivi des parcelles, recherches enregistrées.

Elles vivent dans un schéma à part pour rester hors du modèle de données foncières
(``db.models``, schéma ``public``, comparé colonne par colonne à la migration 0001 par
``tests/test_schema.py``). Les migrations ``0002_comptes`` (comptes, sessions) et
``0003_suivi_recherches`` (suivi, recherches enregistrées) créent exactement ces tables ;
``tests/api/test_schema_app.py`` vérifie l'accord.

Le suivi et l'instantané d'une recherche désignent une parcelle par son identifiant cadastral,
SANS clé étrangère vers ``public.parcelle`` : une publication remplace les parcelles d'une
commune, et une cascade effacerait le travail de l'utilisateur à chaque import.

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
from sqlalchemy.dialects.postgresql import JSONB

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

# --- lot 5 : suivi par parcelle et recherches enregistrées (migration 0003) ----------------------

STATUTS_SUIVI = ("a_voir", "visitee", "ecartee")

suivi = Table(
    "suivi", meta,
    Column("compte_id", BigInteger, ForeignKey("app.compte.id", ondelete="CASCADE"), primary_key=True),
    Column("parcelle_id", Text, primary_key=True),  # identifiant cadastral (14 caractères), sans clé étrangère
    Column("statut", Text, nullable=False, server_default="a_voir"),
    Column("note_libre", Text, nullable=False, server_default=""),
    Column("cree_le", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("modifie_le", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("statut IN ('a_voir','visitee','ecartee')", name="ck_suivi_statut"),
    CheckConstraint("char_length(note_libre) <= 4000", name="ck_suivi_note_libre"),
    Index("ix_suivi_parcelle", "parcelle_id"),
)

recherche_enregistree = Table(
    "recherche_enregistree", meta,
    Column("id", BigInteger, primary_key=True),
    Column("compte_id", BigInteger, ForeignKey("app.compte.id", ondelete="CASCADE"), nullable=False),
    Column("nom", Text, nullable=False),
    Column("filtres", JSONB, nullable=False),  # corps de POST /parcelles/search (poids compris), sans page
    Column("cree_le", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("modifie_le", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("derniere_visite", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("char_length(nom) BETWEEN 1 AND 80", name="ck_recherche_nom"),
    UniqueConstraint("compte_id", "nom", name="uq_recherche_compte_nom"),
)

recherche_vue = Table(
    # Instantané du résultat à la dernière visite : « nouveau » = retenu maintenant, absent d'ici.
    "recherche_vue", meta,
    Column("recherche_id", BigInteger, ForeignKey("app.recherche_enregistree.id", ondelete="CASCADE"),
           primary_key=True),
    Column("parcelle_id", Text, primary_key=True),
)
