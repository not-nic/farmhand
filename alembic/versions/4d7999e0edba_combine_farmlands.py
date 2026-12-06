"""combine farmlands

Revision ID: 4d7999e0edba
Revises: d8a9adf76606
Create Date: 2026-12-06 13:17:42.471059

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '4d7999e0edba'
down_revision: Union[str, None] = 'd8a9adf76606'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    Upgrade schema: add 'combined_into_id' to 'farmlands', a nullable
    self-referential FK marking a farmland as a member of a combined field.
    """
    op.add_column("farmlands", sa.Column("combined_into_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        "fk_farmlands_combined_into_id_farmlands",
        "farmlands",
        "farmlands",
        ["combined_into_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    """
    Downgrade schema: drop 'combined_into_id' from 'farmlands'.
    """
    op.drop_constraint(
        "fk_farmlands_combined_into_id_farmlands", "farmlands", type_="foreignkey"
    )
    op.drop_column("farmlands", "combined_into_id")
