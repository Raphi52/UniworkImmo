"""point WGS84 de chaque parcelle, calculé une fois (lot 9).

``parcelle.lon`` / ``parcelle.lat`` : ``ST_PointOnSurface(geom)`` (point garanti DANS la parcelle) passé en
WGS84 et arrondi au micro-degré (≈ 0,1 m, la précision que sert l'API) : PostgreSQL peut ainsi écrire le JSON
des points sans que Python touche chaque ligne, avec les mêmes nombres que la recherche. Avant, chaque recherche, chaque fiche et ``POST /parcelles/points`` le recalculaient pour chaque
parcelle rendue (50 000 sur les 54 communes sans filtre). La migration le remplit pour l'existant ;
l'ingestion le calcule à chaque publication (``ingestion.publication.EXTRAS``).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-12 10:00:00
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = '0004'
down_revision: Union[str, None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('parcelle', sa.Column('lon', sa.Double(), nullable=True))
    op.add_column('parcelle', sa.Column('lat', sa.Double(), nullable=True))
    op.execute("""
        UPDATE parcelle p SET lon = round(ST_X(pt.c)::numeric, 6)::float8, lat = round(ST_Y(pt.c)::numeric, 6)::float8
        FROM (SELECT id, ST_Transform(ST_PointOnSurface(geom), 4326) AS c FROM parcelle) pt
        WHERE pt.id = p.id
    """)


def downgrade() -> None:
    op.drop_column('parcelle', 'lat')
    op.drop_column('parcelle', 'lon')
