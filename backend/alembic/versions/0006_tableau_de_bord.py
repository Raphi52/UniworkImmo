"""tableau de bord des usages et comptes clients (schéma app, cahier des charges v1.0, sections 03 à 07).

- ``app.client`` : organisations clientes ; les comptes utilisateur antérieurs sont rattachés à
  « Sans organisation » (créée seulement s'il en existe).
- ``app.compte`` : rattachement, adresse électronique, statut ``en_attente`` / ``actif`` / ``suspendu``
  (distinct du blocage temporaire après échecs), date d'activation, drapeau de test, premier et dernier
  usage gardés par la purge ; ``hash_mdp`` devient facultatif (compte en attente) ; ``actif`` devient une
  colonne générée depuis le statut, si bien que la connexion et la session existantes refusent un compte
  en attente ou suspendu sans changer de code. Les comptes de recette (``recette``, ``recette-*``) sont
  marqués de test.
- ``app.compte_statut`` : historique des statuts, tenu par déclencheur (dénominateurs reconstruits à
  toute date) ; un second déclencheur pose ``active_le`` au premier passage à ``actif``.
- ``app.invitation``, ``app.usage_event``, ``app.usage_collecte`` (plages de collecte ; la plage
  « application » s'ouvre à cette migration), ``app.usage_perte`` et ``app.admin_audit``.

Retour arrière complet : ``actif`` redevient une colonne ordinaire qui garde sa valeur (un compte en
attente ou suspendu reste inactif ; un compte en attente reçoit une empreinte inutilisable), puis tout
ce qui a été ajouté est retiré. Comptes, sessions, suivis et recherches restent intacts.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-12 13:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0006'
down_revision: Union[str, None] = '0005'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'client',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('libelle', sa.Text(), nullable=False),
        sa.Column('statut', sa.Text(), server_default='actif', nullable=False),
        sa.Column('cree_le', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('char_length(libelle) BETWEEN 1 AND 120', name='ck_client_libelle'),
        sa.CheckConstraint("statut IN ('actif','suspendu')", name='ck_client_statut'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('libelle', name='uq_client_libelle'),
        schema='app',
    )

    # --- compte : statut (repris de « actif »), puis « actif » déduit du statut ----------------------
    op.alter_column('compte', 'hash_mdp', nullable=True, schema='app')
    op.add_column('compte', sa.Column('client_id', sa.BigInteger(), nullable=True), schema='app')
    op.add_column('compte', sa.Column('email', sa.Text(), nullable=True), schema='app')
    op.add_column('compte', sa.Column('statut', sa.Text(), server_default='actif', nullable=False), schema='app')
    op.add_column('compte', sa.Column('active_le', sa.DateTime(timezone=True), nullable=True), schema='app')
    op.add_column('compte', sa.Column('test', sa.Boolean(), server_default='false', nullable=False), schema='app')
    op.add_column('compte', sa.Column('premiere_action_le', sa.DateTime(timezone=True), nullable=True),
                  schema='app')
    op.add_column('compte', sa.Column('derniere_action_le', sa.DateTime(timezone=True), nullable=True),
                  schema='app')
    op.execute("UPDATE app.compte SET statut = CASE WHEN actif THEN 'actif' ELSE 'suspendu' END, "
               "active_le = cree_le")
    op.execute("UPDATE app.compte SET test = true WHERE identifiant = 'recette' OR identifiant LIKE 'recette-%'")
    op.drop_column('compte', 'actif', schema='app')
    op.add_column('compte', sa.Column('actif', sa.Boolean(), sa.Computed("statut = 'actif'", persisted=True),
                                      nullable=False), schema='app')
    op.create_foreign_key('compte_client_id_fkey', 'compte', 'client', ['client_id'], ['id'],
                          source_schema='app', referent_schema='app')
    op.create_check_constraint('ck_compte_statut', 'compte', "statut IN ('en_attente','actif','suspendu')",
                               schema='app')
    op.create_check_constraint('ck_compte_mdp', 'compte', "statut <> 'actif' OR hash_mdp IS NOT NULL",
                               schema='app')
    op.create_check_constraint('ck_compte_admin_sans_client', 'compte', "role = 'utilisateur' OR client_id IS NULL",
                               schema='app')
    op.create_check_constraint(
        'ck_compte_email', 'compte',
        "email IS NULL OR (char_length(email) <= 254 AND email = lower(email) "
        "AND email ~ '^[^@[:space:]]+@[^@[:space:]]+[.][^@[:space:]]+$')", schema='app')
    op.create_unique_constraint('uq_compte_email', 'compte', ['email'], schema='app')
    op.create_index('ix_compte_client', 'compte', ['client_id'], unique=False, schema='app')

    op.execute("INSERT INTO app.client (libelle) SELECT 'Sans organisation' "
               "WHERE EXISTS (SELECT 1 FROM app.compte WHERE role = 'utilisateur')")
    op.execute("UPDATE app.compte SET client_id = (SELECT id FROM app.client WHERE libelle = 'Sans organisation') "
               "WHERE role = 'utilisateur'")

    # --- historique des statuts ----------------------------------------------------------------------
    op.create_table(
        'compte_statut',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('compte_id', sa.BigInteger(), nullable=False),
        sa.Column('statut', sa.Text(), nullable=False),
        sa.Column('depuis', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("statut IN ('en_attente','actif','suspendu')", name='ck_compte_statut_statut'),
        sa.ForeignKeyConstraint(['compte_id'], ['app.compte.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        schema='app',
    )
    op.create_index('ix_compte_statut_compte', 'compte_statut', ['compte_id', 'depuis'], unique=False, schema='app')
    op.execute("INSERT INTO app.compte_statut (compte_id, statut, depuis) SELECT id, statut, cree_le FROM app.compte")
    op.execute("""
        CREATE FUNCTION app.compte_activation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF NEW.statut = 'actif' AND NEW.active_le IS NULL THEN
                NEW.active_le := now();
            END IF;
            RETURN NEW;
        END $$""")
    op.execute("CREATE TRIGGER tr_compte_activation BEFORE INSERT OR UPDATE OF statut ON app.compte "
               "FOR EACH ROW EXECUTE FUNCTION app.compte_activation()")
    op.execute("""
        CREATE FUNCTION app.compte_statut_historiser() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF TG_OP = 'INSERT' OR NEW.statut IS DISTINCT FROM OLD.statut THEN
                INSERT INTO app.compte_statut (compte_id, statut, depuis) VALUES (NEW.id, NEW.statut, now());
            END IF;
            RETURN NULL;
        END $$""")
    op.execute("CREATE TRIGGER tr_compte_statut AFTER INSERT OR UPDATE OF statut ON app.compte "
               "FOR EACH ROW EXECUTE FUNCTION app.compte_statut_historiser()")

    op.create_table(
        'invitation',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('compte_id', sa.BigInteger(), nullable=False),
        sa.Column('jeton_sha256', sa.Text(), nullable=False),
        sa.Column('cree_le', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('cree_par', sa.BigInteger(), nullable=True),
        sa.Column('expire_le', sa.DateTime(timezone=True), nullable=False),
        sa.Column('consommee_le', sa.DateTime(timezone=True), nullable=True),
        sa.Column('revoquee_le', sa.DateTime(timezone=True), nullable=True),
        sa.Column('envoi', sa.Text(), server_default='a_envoyer', nullable=False),
        sa.Column('envoi_le', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("envoi IN ('a_envoyer','envoye','echec')", name='ck_invitation_envoi'),
        sa.ForeignKeyConstraint(['compte_id'], ['app.compte.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['cree_par'], ['app.compte.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('jeton_sha256', name='uq_invitation_jeton'),
        schema='app',
    )
    op.create_index('ix_invitation_compte', 'invitation', ['compte_id'], unique=False, schema='app')
    op.create_index('uq_invitation_ouverte', 'invitation', ['compte_id'], unique=True, schema='app',
                    postgresql_where=sa.text('consommee_le IS NULL AND revoquee_le IS NULL'))

    op.create_table(
        'usage_event',
        sa.Column('action_id', sa.UUID(), nullable=False),
        sa.Column('horodatage', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('compte_id', sa.BigInteger(), nullable=False),
        sa.Column('client_id', sa.BigInteger(), nullable=True),
        sa.Column('type', sa.Text(), nullable=False),
        sa.Column('attributs', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"),
                  nullable=False),
        sa.CheckConstraint("type IN ('login_ok','search_run','map_select','fiche_open','saved_create','saved_open',"
                           "'follow_change','pdf_created','list_export')", name='ck_usage_event_type'),
        sa.CheckConstraint("jsonb_typeof(attributs) = 'object' "
                           "AND attributs - 'resultat_vide' - 'origine' = '{}'::jsonb "
                           "AND coalesce(jsonb_typeof(attributs -> 'resultat_vide'), 'boolean') = 'boolean' "
                           "AND coalesce(jsonb_typeof(attributs -> 'origine'), 'string') = 'string' "
                           "AND coalesce(char_length(attributs ->> 'origine'), 0) <= 20",
                           name='ck_usage_event_attributs'),
        sa.ForeignKeyConstraint(['client_id'], ['app.client.id']),
        sa.ForeignKeyConstraint(['compte_id'], ['app.compte.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('action_id'),
        schema='app',
    )
    op.create_index('ix_usage_event_client_horodatage', 'usage_event', ['client_id', 'horodatage'], unique=False,
                    schema='app')
    op.create_index('ix_usage_event_compte_horodatage', 'usage_event', ['compte_id', 'horodatage'], unique=False,
                    schema='app', postgresql_include=['type', 'client_id', 'attributs'])
    op.create_index('ix_usage_event_horodatage', 'usage_event', ['horodatage'], unique=False, schema='app')
    op.create_index('ix_usage_event_type_horodatage', 'usage_event', ['type', 'horodatage'], unique=False,
                    schema='app')

    op.create_table(
        'usage_collecte',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('debut', sa.DateTime(timezone=True), nullable=False),
        sa.Column('fin', sa.DateTime(timezone=True), nullable=True),
        sa.Column('origine', sa.Text(), server_default='application', nullable=False),
        sa.CheckConstraint("origine IN ('application','demo')", name='ck_usage_collecte_origine'),
        sa.CheckConstraint('fin IS NULL OR fin > debut', name='ck_usage_collecte_bornes'),
        sa.PrimaryKeyConstraint('id'),
        schema='app',
    )
    op.execute("INSERT INTO app.usage_collecte (debut, origine) VALUES (now(), 'application')")

    op.create_table(
        'usage_perte',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('horodatage', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('nombre', sa.Integer(), server_default='1', nullable=False),
        sa.Column('motif', sa.Text(), nullable=False),
        sa.CheckConstraint('nombre > 0', name='ck_usage_perte_nombre'),
        sa.CheckConstraint('char_length(motif) BETWEEN 1 AND 80', name='ck_usage_perte_motif'),
        sa.PrimaryKeyConstraint('id'),
        schema='app',
    )
    op.create_index('ix_usage_perte_horodatage', 'usage_perte', ['horodatage'], unique=False, schema='app')

    op.create_table(
        'admin_audit',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('horodatage', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('admin_id', sa.BigInteger(), nullable=True),
        sa.Column('action', sa.Text(), nullable=False),
        sa.Column('cible', sa.Text(), nullable=True),
        sa.Column('resultat', sa.Text(), nullable=False),
        sa.Column('correlation', sa.Text(), nullable=True),
        sa.Column('detail', sa.Text(), nullable=True),
        sa.CheckConstraint('char_length(action) BETWEEN 1 AND 64', name='ck_admin_audit_action'),
        sa.CheckConstraint("resultat IN ('succes','echec','refus')", name='ck_admin_audit_resultat'),
        sa.CheckConstraint('cible IS NULL OR char_length(cible) <= 128', name='ck_admin_audit_cible'),
        sa.CheckConstraint('correlation IS NULL OR char_length(correlation) <= 64', name='ck_admin_audit_correlation'),
        sa.CheckConstraint('detail IS NULL OR char_length(detail) <= 500', name='ck_admin_audit_detail'),
        sa.ForeignKeyConstraint(['admin_id'], ['app.compte.id']),
        sa.PrimaryKeyConstraint('id'),
        schema='app',
    )
    op.create_index('ix_admin_audit_horodatage', 'admin_audit', ['horodatage'], unique=False, schema='app')


def downgrade() -> None:
    op.drop_index('ix_admin_audit_horodatage', table_name='admin_audit', schema='app')
    op.drop_table('admin_audit', schema='app')
    op.drop_index('ix_usage_perte_horodatage', table_name='usage_perte', schema='app')
    op.drop_table('usage_perte', schema='app')
    op.drop_table('usage_collecte', schema='app')
    op.drop_index('ix_usage_event_type_horodatage', table_name='usage_event', schema='app')
    op.drop_index('ix_usage_event_horodatage', table_name='usage_event', schema='app')
    op.drop_index('ix_usage_event_compte_horodatage', table_name='usage_event', schema='app')
    op.drop_index('ix_usage_event_client_horodatage', table_name='usage_event', schema='app')
    op.drop_table('usage_event', schema='app')
    op.drop_index('uq_invitation_ouverte', table_name='invitation', schema='app')
    op.drop_index('ix_invitation_compte', table_name='invitation', schema='app')
    op.drop_table('invitation', schema='app')
    op.execute("DROP TRIGGER tr_compte_statut ON app.compte")
    op.execute("DROP FUNCTION app.compte_statut_historiser()")
    op.execute("DROP TRIGGER tr_compte_activation ON app.compte")
    op.execute("DROP FUNCTION app.compte_activation()")
    op.drop_index('ix_compte_statut_compte', table_name='compte_statut', schema='app')
    op.drop_table('compte_statut', schema='app')

    # « actif » redevient une colonne ordinaire et garde sa valeur (statut = 'actif').
    op.execute("ALTER TABLE app.compte ALTER COLUMN actif DROP EXPRESSION")
    op.alter_column('compte', 'actif', server_default=sa.text('true'), schema='app')
    # Un compte encore en attente n'a pas de mot de passe : empreinte inutilisable (il reste inactif).
    op.execute("UPDATE app.compte SET hash_mdp = '!' WHERE hash_mdp IS NULL")
    op.alter_column('compte', 'hash_mdp', nullable=False, schema='app')
    op.drop_index('ix_compte_client', table_name='compte', schema='app')
    op.drop_constraint('uq_compte_email', 'compte', type_='unique', schema='app')
    op.drop_constraint('ck_compte_email', 'compte', type_='check', schema='app')
    op.drop_constraint('ck_compte_admin_sans_client', 'compte', type_='check', schema='app')
    op.drop_constraint('ck_compte_mdp', 'compte', type_='check', schema='app')
    op.drop_constraint('ck_compte_statut', 'compte', type_='check', schema='app')
    op.drop_constraint('compte_client_id_fkey', 'compte', type_='foreignkey', schema='app')
    for colonne in ('derniere_action_le', 'premiere_action_le', 'test', 'active_le', 'statut', 'email', 'client_id'):
        op.drop_column('compte', colonne, schema='app')
    op.drop_table('client', schema='app')
