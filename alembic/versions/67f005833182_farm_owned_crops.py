"""farm-owned crops

Revision ID: 67f005833182
Revises: 4d7999e0edba
Create Date: 2026-12-07 10:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '67f005833182'
down_revision: Union[str, None] = '4d7999e0edba'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """
    """
    op.execute("UPDATE season_farmlands SET crop_id = NULL")
    op.execute("DELETE FROM crops")

    op.drop_column("crops", "type")
    op.drop_column("crops", "price")
    op.drop_column("crops", "growth_stages")
    op.drop_column("crops", "growth_duration")
    op.drop_column("crops", "planted_in")
    op.drop_column("crops", "harvested_in")

    op.add_column("crops", sa.Column("farm_id", sa.UUID(), nullable=False))
    op.create_foreign_key(
        "fk_crops_farm_id_farms", "crops", "farms", ["farm_id"], ["id"], ondelete="CASCADE"
    )
    op.create_index("ix_crops_farm_id", "crops", ["farm_id"])

    op.add_column("crops", sa.Column("fruit_type", sa.String(length=100), nullable=False))
    op.add_column("crops", sa.Column("name", sa.String(length=255), nullable=False))
    op.add_column(
        "crops",
        sa.Column(
            "origin", sa.Enum("MAP", "CUSTOM", name="croporigin", native_enum=False), nullable=False
        ),
    )
    op.add_column("crops", sa.Column("color", sa.String(length=7), nullable=True))
    op.add_column("crops", sa.Column("price_per_liter", sa.Float(), nullable=True))
    op.add_column("crops", sa.Column("needs_rolling", sa.Boolean(), nullable=False))
    op.add_column("crops", sa.Column("hidden", sa.Boolean(), nullable=False))
    op.add_column("crops", sa.Column("seed_rates", sa.JSON(), nullable=True))
    op.add_column("crops", sa.Column("planted_in", sa.JSON(), nullable=False))
    op.add_column("crops", sa.Column("harvested_in", sa.JSON(), nullable=False))

    op.alter_column(
        "crops", "yield_per_ha", existing_type=sa.Integer(), type_=sa.Float(), nullable=False
    )
    op.alter_column(
        "crops",
        "seeds_per_ha",
        new_column_name="seed_liters_per_ha",
        existing_type=sa.Integer(),
        type_=sa.Float(),
        nullable=False,
    )
    op.alter_column(
        "crops", "nitrogen_per_kg_ha", existing_type=sa.Integer(), type_=sa.Float(), nullable=True
    )

    op.create_unique_constraint("uq_crops_farm_id_fruit_type", "crops", ["farm_id", "fruit_type"])


def downgrade() -> None:
    """
    """
    op.drop_constraint("uq_crops_farm_id_fruit_type", "crops", type_="unique")

    op.alter_column(
        "crops", "yield_per_ha", existing_type=sa.Float(), type_=sa.Integer(), nullable=False
    )
    op.alter_column(
        "crops",
        "seed_liters_per_ha",
        new_column_name="seeds_per_ha",
        existing_type=sa.Float(),
        type_=sa.Integer(),
        nullable=False,
    )
    op.alter_column(
        "crops", "nitrogen_per_kg_ha", existing_type=sa.Float(), type_=sa.Integer(), nullable=True
    )

    op.drop_column("crops", "harvested_in")
    op.drop_column("crops", "planted_in")
    op.drop_column("crops", "seed_rates")
    op.drop_column("crops", "hidden")
    op.drop_column("crops", "needs_rolling")
    op.drop_column("crops", "price_per_liter")
    op.drop_column("crops", "color")
    op.drop_column("crops", "origin")
    op.drop_column("crops", "name")
    op.drop_column("crops", "fruit_type")

    op.drop_index("ix_crops_farm_id", "crops")
    op.drop_constraint("fk_crops_farm_id_farms", "crops", type_="foreignkey")
    op.drop_column("crops", "farm_id")

    op.add_column(
        "crops", sa.Column("planted_in", sa.String(length=255), nullable=False, server_default="")
    )
    op.add_column(
        "crops", sa.Column("harvested_in", sa.String(length=255), nullable=False, server_default="")
    )
    op.add_column("crops", sa.Column("growth_duration", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("crops", sa.Column("growth_stages", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("crops", sa.Column("price", sa.Double(), nullable=False, server_default="0"))
    op.add_column("crops", sa.Column("type", sa.String(length=50), nullable=False, server_default=""))

    for column in ("planted_in", "harvested_in", "growth_duration", "growth_stages", "price", "type"):
        op.alter_column("crops", column, server_default=None)

    op.create_unique_constraint("crops_type_key", "crops", ["type"])
