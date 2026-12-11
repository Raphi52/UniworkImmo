"""comptes locaux et sessions de l'API (schéma app, lot 2).

Tables applicatives dans un schéma séparé : le modèle foncier (schéma public, db.models)
reste comparé seul à ses migrations. Modèle : backend/app/tables.py.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-11 20:10:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0002'
down_revision: Union[str, None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE SCHEMA IF NOT EXISTS app")
    op.create_table(
        'compte',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('identifiant', sa.Text(), nullable=False),
        sa.Column('hash_mdp', sa.Text(), nullable=False),
        sa.Column('role', sa.Text(), server_default='utilisateur', nullable=False),
        sa.Column('actif', sa.Boolean(), server_default='true', nullable=False),
        sa.Column('echecs', sa.Integer(), server_default='0', nullable=False),
        sa.Column('bloque_jusqua', sa.DateTime(timezone=True), nullable=True),
        sa.Column('cree_le', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('derniere_connexion', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("role IN ('admin','utilisateur')", name='ck_compte_role'),
        sa.CheckConstraint("identifiant ~ '^[a-z0-9._-]{3,64}$'", name='ck_compte_identifiant'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('identifiant', name='uq_compte_identifiant'),
        schema='app',
    )
    op.create_table(
        'session',
        sa.Column('jeton_sha256', sa.Text(), nullable=False),
        sa.Column('compte_id', sa.BigInteger(), nullable=False),
        sa.Column('cree_le', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('expire_le', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['compte_id'], ['app.compte.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('jeton_sha256'),
        schema='app',
    )
    op.create_index('ix_session_compte', 'session', ['compte_id'], unique=False, schema='app')
    op.create_index('ix_session_expire', 'session', ['expire_le'], unique=False, schema='app')


def downgrade() -> None:
    op.drop_index('ix_session_expire', table_name='session', schema='app')
    op.drop_index('ix_session_compte', table_name='session', schema='app')
    op.drop_table('session', schema='app')
    op.drop_table('compte', schema='app')
    op.execute("DROP SCHEMA IF EXISTS app")
