"""cover crops

Revision ID: 58db35e928c1
Revises: 67f005833182
Create Date: 2026-12-12 23:40:49.268098

"""
from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '58db35e928c1'
down_revision: Union[str, None] = '67f005833182'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Fruit types marked as cover crops, kept in sync with constants.DefaultCoverCrops.
DEFAULT_COVER_CROPS = ("OILSEEDRADISH",)


def upgrade() -> None:
    """
    Upgrade schema: add 'crops.cover_crop', flagging the default cover crops.
    Replace 'season_farmlands.cover_crop' (free text) with 'cover_crop_id', a FK
    to 'crops', backfilled by matching the card's farm and old text against a
    cover crop's fruit type or name.
    """
    op.add_column(
        "crops",
        sa.Column("cover_crop", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute(
        sa.text("UPDATE crops SET cover_crop = true WHERE upper(fruit_type) IN :fruit_types").bindparams(
            sa.bindparam("fruit_types", value=DEFAULT_COVER_CROPS, expanding=True)
        )
    )

    op.add_column("season_farmlands", sa.Column("cover_crop_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_season_farmlands_cover_crop_id_crops",
        "season_farmlands",
        "crops",
        ["cover_crop_id"],
        ["id"],
    )

    op.execute(
        """
        UPDATE season_farmlands
        SET cover_crop_id = crops.id
        FROM crops
        JOIN seasons ON seasons.farm_id = crops.farm_id
        WHERE seasons.id = season_farmlands.season_id
        AND crops.cover_crop = true
        AND (
            upper(crops.fruit_type) = upper(season_farmlands.cover_crop)
            OR lower(crops.name) = lower(season_farmlands.cover_crop)
        )
        """
    )

    op.drop_column("season_farmlands", "cover_crop")


def downgrade() -> None:
    """
    Downgrade schema: restore 'season_farmlands.cover_crop' as free text,
    backfilled from the crop's fruit type, then drop 'cover_crop_id' and
    'crops.cover_crop'.
    """
    op.add_column("season_farmlands", sa.Column("cover_crop", sa.String(length=100), nullable=True))
    op.execute(
        """
        UPDATE season_farmlands
        SET cover_crop = crops.fruit_type
        FROM crops
        WHERE crops.id = season_farmlands.cover_crop_id
        """
    )

    op.drop_constraint(
        "fk_season_farmlands_cover_crop_id_crops", "season_farmlands", type_="foreignkey"
    )
    op.drop_column("season_farmlands", "cover_crop_id")

    op.drop_column("crops", "cover_crop")
