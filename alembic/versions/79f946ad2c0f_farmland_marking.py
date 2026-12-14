"""farmland marking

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
    Upgrade schema: add 'farmlands.type', marking every existing row as a
    field, then drop 'farmlands.area_types'. Prod data is disposable, so
    type isn't backfilled from the old area types.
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


def downgrade() -> None:
    """
    Downgrade schema: restore 'farmlands.area_types' as a nullable JSON
    column, then drop 'farmlands.type'.
    """
    op.add_column("farmlands", sa.Column("area_types", sa.JSON(), nullable=True))
    op.drop_column("farmlands", "type")
