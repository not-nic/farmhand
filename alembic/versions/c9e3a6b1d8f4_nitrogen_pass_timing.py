"""nitrogen pass timing

Revision ID: c9e3a6b1d8f4
Revises: b7d4f2a9c6e1
Create Date: 2026-12-30 12:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c9e3a6b1d8f4"
down_revision: Union[str, None] = "b7d4f2a9c6e1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    """
    op.add_column(
        "nitrogen_passes",
        sa.Column(
            "timing",
            sa.Enum("SOWING", "GROWTH", name="nitrogentiming", native_enum=False),
            nullable=False,
            server_default="SOWING",
        ),
    )
    op.add_column(
        "nitrogen_passes",
        sa.Column("allocated", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    """
    """
    op.drop_column("nitrogen_passes", "allocated")
    op.drop_column("nitrogen_passes", "timing")
