"""farmland soil zones

Adds 'farmlands.soil_zones'.

Revision ID: c3b7e1d52a90
Revises: a5aa81dcccf4
Create Date: 2026-12-20 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'c3b7e1d52a90'
down_revision: Union[str, None] = 'a5aa81dcccf4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    """
    op.add_column("farmlands", sa.Column("soil_zones", sa.JSON(none_as_null=True), nullable=True))


def downgrade() -> None:
    """
    """
    op.drop_column("farmlands", "soil_zones")
