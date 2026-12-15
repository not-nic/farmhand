"""farmland marking

Adds 'farmlands.type' and 'season_farmlands.fallow'.

Revision ID: 79f946ad2c0f
Revises: 58db35e928c1
Create Date: 2026-12-13 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '79f946ad2c0f'
down_revision: Union[str, None] = '58db35e928c1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    """
    op.add_column(
        "farmlands",
        sa.Column(
            "type",
            sa.Enum(
                "FIELD", "YARD", "MEADOW", "FOREST", "OTHER", name="farmlandtype", native_enum=False
            ),
            nullable=False,
            server_default="FIELD",
        ),
    )
    op.drop_column("farmlands", "area_types")
    op.add_column(
        "season_farmlands",
        sa.Column("fallow", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    """
    """
    op.add_column("farmlands", sa.Column("area_types", sa.JSON(), nullable=True))
    op.drop_column("farmlands", "type")
    op.drop_column("season_farmlands", "fallow")
