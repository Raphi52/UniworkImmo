"""clé de tri des notes lisible sans la table : surface utile en colonne et index couvrant (lot 9).

Toute recherche, carte ou export sur les 54 communes lit, pour chaque parcelle retenue (307 530 sans filtre),
la note et la surface en zone U ou AU qui servent au tri (note décroissante, puis surface utile). Elles étaient
lues dans la table ``parcelle_note`` (886 Mo, ``detail`` compris), ligne par ligne, et la surface dans le JSON
des composantes : profil du lot 9, 1,25 million de pages lues, 0,7 à 1,2 s par requête. Avec
``surface_utile_m2`` (colonne générée depuis ``composantes`` : jamais en désaccord, rien à écrire de plus à
l'ingestion) et l'index couvrant ``ix_parcelle_note_tri``, PostgreSQL lit la clé de tri dans l'index seul
(17 000 pages, 0,3 à 0,4 s).

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-12 11:00:00
"""
from typing import Sequence, Union

from alembic import op

revision: str = '0005'
down_revision: Union[str, None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE parcelle_note ADD COLUMN surface_utile_m2 double precision
        GENERATED ALWAYS AS (((composantes -> 'surface_utile') ->> 'valeur')::double precision) STORED
    """)
    op.execute("CREATE INDEX ix_parcelle_note_tri ON parcelle_note (parcelle_id, poids_version) "
               "INCLUDE (note, surface_utile_m2)")


def downgrade() -> None:
    op.drop_index('ix_parcelle_note_tri', table_name='parcelle_note')
    op.drop_column('parcelle_note', 'surface_utile_m2')
