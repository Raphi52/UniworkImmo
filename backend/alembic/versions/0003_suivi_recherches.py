"""suivi des parcelles et recherches enregistrées (schéma app, lot 5).

Suivi par parcelle et par utilisateur (statut à voir / visitée / écartée, note libre) ;
recherches enregistrées (nom, filtres et poids) et instantané du résultat à la dernière visite,
d'où le compte des parcelles « nouvelles depuis ta dernière visite ». Modèle : backend/app/tables.py.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-11 22:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = '0003'
down_revision: Union[str, None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'suivi',
        sa.Column('compte_id', sa.BigInteger(), nullable=False),
        sa.Column('parcelle_id', sa.Text(), nullable=False),
        sa.Column('statut', sa.Text(), server_default='a_voir', nullable=False),
        sa.Column('note_libre', sa.Text(), server_default='', nullable=False),
        sa.Column('cree_le', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('modifie_le', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("statut IN ('a_voir','visitee','ecartee')", name='ck_suivi_statut'),
        sa.CheckConstraint('char_length(note_libre) <= 4000', name='ck_suivi_note_libre'),
        sa.ForeignKeyConstraint(['compte_id'], ['app.compte.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('compte_id', 'parcelle_id'),
        schema='app',
    )
    op.create_index('ix_suivi_parcelle', 'suivi', ['parcelle_id'], unique=False, schema='app')
    op.create_table(
        'recherche_enregistree',
        sa.Column('id', sa.BigInteger(), nullable=False),
        sa.Column('compte_id', sa.BigInteger(), nullable=False),
        sa.Column('nom', sa.Text(), nullable=False),
        sa.Column('filtres', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column('cree_le', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('modifie_le', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('derniere_visite', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('char_length(nom) BETWEEN 1 AND 80', name='ck_recherche_nom'),
        sa.ForeignKeyConstraint(['compte_id'], ['app.compte.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('compte_id', 'nom', name='uq_recherche_compte_nom'),
        schema='app',
    )
    op.create_table(
        'recherche_vue',
        sa.Column('recherche_id', sa.BigInteger(), nullable=False),
        sa.Column('parcelle_id', sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(['recherche_id'], ['app.recherche_enregistree.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('recherche_id', 'parcelle_id'),
        schema='app',
    )


def downgrade() -> None:
    op.drop_table('recherche_vue', schema='app')
    op.drop_table('recherche_enregistree', schema='app')
    op.drop_index('ix_suivi_parcelle', table_name='suivi', schema='app')
    op.drop_table('suivi', schema='app')
