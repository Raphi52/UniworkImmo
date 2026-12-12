"""Tables applicatives (schéma ``app``) : comptes, sessions, suivi des parcelles, recherches enregistrées.

Elles vivent dans un schéma à part pour rester hors du modèle de données foncières
(``db.models``, schéma ``public``, comparé colonne par colonne à la migration 0001 par
``tests/test_schema.py``). Les migrations ``0002_comptes`` (comptes, sessions) et
``0003_suivi_recherches`` (suivi, recherches enregistrées) créent exactement ces tables ;
``tests/api/test_schema_app.py`` vérifie l'accord.

Le suivi et l'instantané d'une recherche désignent une parcelle par son identifiant cadastral,
SANS clé étrangère vers ``public.parcelle`` : une publication remplace les parcelles d'une
commune, et une cascade effacerait le travail de l'utilisateur à chaque import.

Tableau de bord des usages (migration ``0006_tableau_de_bord``) : organisations clientes, statut et
historique des comptes, invitations, événements d'usage, couverture de la collecte et journal des
administrateurs. Un compte n'a qu'une adresse électronique en plus de son identifiant : ni adresse IP,
ni navigateur, ni contenu client dans les statistiques.
"""

from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID

SCHEMA = "app"
meta = MetaData(schema=SCHEMA)

# --- tableau de bord : organisations et comptes (migration 0006) ------------------------------------

SANS_ORGANISATION = "Sans organisation"  # libellé des comptes utilisateur antérieurs aux organisations

client = Table(
    # Organisation cliente : plusieurs utilisateurs par organisation, aucun transfert entre organisations.
    "client", meta,
    Column("id", BigInteger, primary_key=True),
    Column("libelle", Text, nullable=False),
    Column("statut", Text, nullable=False, server_default="actif"),
    Column("cree_le", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("char_length(libelle) BETWEEN 1 AND 120", name="ck_client_libelle"),
    CheckConstraint("statut IN ('actif','suspendu')", name="ck_client_statut"),
    UniqueConstraint("libelle", name="uq_client_libelle"),
)

compte = Table(
    "compte", meta,
    Column("id", BigInteger, primary_key=True),
    Column("identifiant", Text, nullable=False),
    # argon2id (chaîne PHC : paramètres + sel + empreinte) ; vide tant que l'invitation n'est pas acceptée.
    Column("hash_mdp", Text),
    Column("role", Text, nullable=False, server_default="utilisateur"),
    # Déduit du statut (colonne générée, jamais écrite) : la connexion et la session le lisent, si bien
    # qu'un compte en attente ou suspendu n'ouvre ni ne garde aucune session.
    Column("actif", Boolean, Computed("statut = 'actif'", persisted=True), nullable=False),
    Column("echecs", Integer, nullable=False, server_default="0"),  # échecs consécutifs de connexion
    Column("bloque_jusqua", DateTime(timezone=True)),  # blocage temporaire après échecs, distinct du statut
    Column("cree_le", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("derniere_connexion", DateTime(timezone=True)),
    Column("client_id", BigInteger, ForeignKey("app.client.id")),
    Column("email", Text),
    Column("statut", Text, nullable=False, server_default="actif"),
    Column("active_le", DateTime(timezone=True)),  # première activation (posée par la base au passage à « actif »)
    Column("test", Boolean, nullable=False, server_default="false"),  # compte de recette : hors statistiques
    # Premier et dernier usage connus au-delà de la conservation des événements : la purge les renseigne
    # avant d'effacer, les indicateurs les combinent aux événements restants.
    Column("premiere_action_le", DateTime(timezone=True)),
    Column("derniere_action_le", DateTime(timezone=True)),
    CheckConstraint("role IN ('admin','utilisateur')", name="ck_compte_role"),
    CheckConstraint("identifiant ~ '^[a-z0-9._-]{3,64}$'", name="ck_compte_identifiant"),
    CheckConstraint("statut IN ('en_attente','actif','suspendu')", name="ck_compte_statut"),
    CheckConstraint("statut <> 'actif' OR hash_mdp IS NOT NULL", name="ck_compte_mdp"),
    CheckConstraint("role = 'utilisateur' OR client_id IS NULL", name="ck_compte_admin_sans_client"),
    CheckConstraint("email IS NULL OR (char_length(email) <= 254 AND email = lower(email) "
                    "AND email ~ '^[^@[:space:]]+@[^@[:space:]]+[.][^@[:space:]]+$')", name="ck_compte_email"),
    UniqueConstraint("identifiant", name="uq_compte_identifiant"),
    UniqueConstraint("email", name="uq_compte_email"),
    Index("ix_compte_client", "client_id"),
)

compte_statut = Table(
    # Historique des statuts, tenu par un déclencheur de la base sur app.compte : un dénominateur (comptes
    # activés et non suspendus) se reconstruit à n'importe quelle date passée.
    "compte_statut", meta,
    Column("id", BigInteger, primary_key=True),
    Column("compte_id", BigInteger, ForeignKey("app.compte.id", ondelete="CASCADE"), nullable=False),
    Column("statut", Text, nullable=False),
    Column("depuis", DateTime(timezone=True), nullable=False, server_default=func.now()),
    CheckConstraint("statut IN ('en_attente','actif','suspendu')", name="ck_compte_statut_statut"),
    Index("ix_compte_statut_compte", "compte_id", "depuis"),
)

invitation = Table(
    # Lien d'activation à usage unique : seule l'empreinte SHA-256 du jeton est stockée.
    "invitation", meta,
    Column("id", BigInteger, primary_key=True),
    Column("compte_id", BigInteger, ForeignKey("app.compte.id", ondelete="CASCADE"), nullable=False),
    Column("jeton_sha256", Text, nullable=False),
    Column("cree_le", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("cree_par", BigInteger, ForeignKey("app.compte.id", ondelete="SET NULL")),
    Column("expire_le", DateTime(timezone=True), nullable=False),
    Column("consommee_le", DateTime(timezone=True)),
    Column("revoquee_le", DateTime(timezone=True)),
    Column("envoi", Text, nullable=False, server_default="a_envoyer"),  # état de l'envoi du courriel
    Column("envoi_le", DateTime(timezone=True)),
    CheckConstraint("envoi IN ('a_envoyer','envoye','echec')", name="ck_invitation_envoi"),
    UniqueConstraint("jeton_sha256", name="uq_invitation_jeton"),
    Index("ix_invitation_compte", "compte_id"),
    # Un seul lien valable par compte : un nouvel envoi révoque le précédent avant d'en créer un autre.
    Index("uq_invitation_ouverte", "compte_id", unique=True,
          postgresql_where=text("consommee_le IS NULL AND revoquee_le IS NULL")),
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


# --- tableau de bord : événements d'usage, couverture de la collecte, journal (migration 0006) -------

# Événements normalisés (cahier des charges, section 04). login_ok compte un accès, pas une action métier.
TYPES_EVENEMENT = ("login_ok", "search_run", "map_select", "fiche_open", "saved_create", "saved_open",
                   "follow_change", "pdf_created", "list_export")

usage_event = Table(
    "usage_event", meta,
    Column("action_id", UUID(as_uuid=True), primary_key=True),  # rejouer la même action n'ajoute rien
    Column("horodatage", DateTime(timezone=True), nullable=False, server_default=func.now()),  # UTC
    Column("compte_id", BigInteger, ForeignKey("app.compte.id", ondelete="CASCADE"), nullable=False),
    Column("client_id", BigInteger, ForeignKey("app.client.id")),  # organisation au moment de l'action
    Column("type", Text, nullable=False),
    Column("attributs", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    CheckConstraint("type IN ('login_ok','search_run','map_select','fiche_open','saved_create','saved_open',"
                    "'follow_change','pdf_created','list_export')", name="ck_usage_event_type"),
    # Minimisation : deux attributs seulement, ni texte libre, ni identifiant de parcelle, ni filtre.
    CheckConstraint("jsonb_typeof(attributs) = 'object' "
                    "AND attributs - 'resultat_vide' - 'origine' = '{}'::jsonb "
                    "AND coalesce(jsonb_typeof(attributs -> 'resultat_vide'), 'boolean') = 'boolean' "
                    "AND coalesce(jsonb_typeof(attributs -> 'origine'), 'string') = 'string' "
                    "AND coalesce(char_length(attributs ->> 'origine'), 0) <= 20", name="ck_usage_event_attributs"),
    Index("ix_usage_event_client_horodatage", "client_id", "horodatage"),
    # Couvrant : jours actifs et sessions se lisent dans l'index seul, dans l'ordre compte puis instant.
    Index("ix_usage_event_compte_horodatage", "compte_id", "horodatage",
          postgresql_include=["type", "client_id", "attributs"]),
    Index("ix_usage_event_horodatage", "horodatage"),
    Index("ix_usage_event_type_horodatage", "type", "horodatage"),  # dernière utilisation de chaque fonction
)

usage_collecte = Table(
    # Plages pendant lesquelles la collecte fonctionnait : hors d'elles, une absence d'événement n'est pas
    # une absence d'usage. La migration ouvre la plage « application » ; la démonstration ajoute la sienne.
    "usage_collecte", meta,
    Column("id", BigInteger, primary_key=True),
    Column("debut", DateTime(timezone=True), nullable=False),
    Column("fin", DateTime(timezone=True)),  # vide : collecte en cours
    Column("origine", Text, nullable=False, server_default="application"),
    CheckConstraint("origine IN ('application','demo')", name="ck_usage_collecte_origine"),
    CheckConstraint("fin IS NULL OR fin > debut", name="ck_usage_collecte_bornes"),
)

usage_perte = Table(
    # Événements perdus (erreur de collecte) : la plage qui les contient est signalée incomplète.
    "usage_perte", meta,
    Column("id", BigInteger, primary_key=True),
    Column("horodatage", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("nombre", Integer, nullable=False, server_default="1"),
    Column("motif", Text, nullable=False),  # catégorie de l'erreur, jamais le contenu de l'action
    CheckConstraint("nombre > 0", name="ck_usage_perte_nombre"),
    CheckConstraint("char_length(motif) BETWEEN 1 AND 80", name="ck_usage_perte_motif"),
    Index("ix_usage_perte_horodatage", "horodatage"),
)

admin_audit = Table(
    # Journal des opérations des administrateurs : l'API (rôle uniwork_api) y ajoute et lit, sans jamais
    # modifier ni effacer (infra/worker/preparer_base.py).
    "admin_audit", meta,
    Column("id", BigInteger, primary_key=True),
    Column("horodatage", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("admin_id", BigInteger, ForeignKey("app.compte.id")),
    Column("action", Text, nullable=False),
    Column("cible", Text),
    Column("resultat", Text, nullable=False),
    Column("correlation", Text),
    Column("detail", Text),
    CheckConstraint("char_length(action) BETWEEN 1 AND 64", name="ck_admin_audit_action"),
    CheckConstraint("resultat IN ('succes','echec','refus')", name="ck_admin_audit_resultat"),
    CheckConstraint("cible IS NULL OR char_length(cible) <= 128", name="ck_admin_audit_cible"),
    CheckConstraint("correlation IS NULL OR char_length(correlation) <= 64", name="ck_admin_audit_correlation"),
    CheckConstraint("detail IS NULL OR char_length(detail) <= 500", name="ck_admin_audit_detail"),
    Index("ix_admin_audit_horodatage", "horodatage"),
)
