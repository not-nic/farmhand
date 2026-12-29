"""nitrogen passes

Revision ID: b7d4f2a9c6e1
Revises: a3c8e1f5b7d2
Create Date: 2026-12-29 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b7d4f2a9c6e1"
down_revision: Union[str, None] = "a3c8e1f5b7d2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    """
    op.rename_table("nitrogen_layers", "nitrogen_passes")
    op.execute(
        "UPDATE nitrogen_passes SET kg_per_ha = NULL WHERE pass_number = "
        "(SELECT MAX(latest.pass_number) FROM nitrogen_passes AS latest "
        "WHERE latest.season_farmland_id = nitrogen_passes.season_farmland_id)"
    )
    op.drop_column("nitrogen_passes", "role")


def downgrade() -> None:
    """
    """
    op.add_column(
        "nitrogen_passes",
        sa.Column(
            "role",
            sa.Enum("ORGANIC", "TOP_UP", name="layerrole", native_enum=False),
            nullable=True,
        ),
    )
    op.execute(
        "UPDATE nitrogen_passes SET role = CASE WHEN source IN ('SLURRY', 'MANURE', 'DIGESTATE') "
        "THEN 'ORGANIC' ELSE 'TOP_UP' END"
    )
    op.alter_column(
        "nitrogen_passes",
        "role",
        existing_type=sa.Enum("ORGANIC", "TOP_UP", name="layerrole", native_enum=False),
        nullable=False,
    )
    op.rename_table("nitrogen_passes", "nitrogen_layers")
