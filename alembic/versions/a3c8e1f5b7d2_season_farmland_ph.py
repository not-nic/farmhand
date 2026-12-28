"""season farmland ph

Adds 'ph' to 'season_farmlands' for the actual pH levels entered per soil type.

Revision ID: a3c8e1f5b7d2
Revises: f7a2c4d81b56
Create Date: 2026-12-28 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a3c8e1f5b7d2"
down_revision: Union[str, None] = "f7a2c4d81b56"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """ """
    op.add_column("season_farmlands", sa.Column("ph", sa.JSON(none_as_null=True), nullable=True))


def downgrade() -> None:
    """ """
    op.drop_column("season_farmlands", "ph")
