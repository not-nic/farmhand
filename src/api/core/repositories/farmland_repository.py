"""
Farmland Repository containing farmland database interactions.
see: base_repository.py to see the base repository to inherit from.
"""

from uuid import UUID

from sqlalchemy import and_, select
from sqlalchemy.orm import Session, selectinload

from src.api.constants import FarmTypes
from src.api.core.db.models.farmlands import BaseGameFarmlandState, Farmland, PrecisionFarmlandState
from src.api.core.repositories import Repository


class FarmlandRepository(Repository[Farmland]):
    """
    Farmland Repository for interacting with the DB and making queries.
    """

    def __init__(self, db: Session):
        super().__init__(db, Farmland)

    def get_farmland_by_number(self, number: int, farm_id: UUID) -> Farmland | None:
        """
        Get a farmland from a farm by its farmland number.
        :param number: The number of the farmland.
        :param farm_id: The id of the farm.
        :return: (Farmland) the requested farmland if it exists, else None.
        """
        stmt = (
            select(Farmland)
            .where(and_(Farmland.number == number, Farmland.farm_id == farm_id))
            .options(selectinload(Farmland.members), selectinload(Farmland.combined_into))
        )
        return self.db.execute(stmt).scalars().first()

    def get_all_for_farm(self, farm_id: UUID, owned: bool | None = None) -> list[Farmland]:
        """
        Get all farmlands for a farm, optionally filtered by ownership. Eager
        loads 'members' and 'combined_into' to avoid N+1 queries when listing.
        :param farm_id: The id of the farm.
        :param owned: Filter to only owned (True) or unowned (False) farmlands.
        :return: A list of matching farmlands, ordered by number.
        """
        stmt = (
            select(Farmland)
            .where(Farmland.farm_id == farm_id)
            .options(selectinload(Farmland.members), selectinload(Farmland.combined_into))
            .order_by(Farmland.number)
        )

        if owned is not None:
            stmt = stmt.where(Farmland.owned == owned)

        return list(self.db.execute(stmt).scalars().all())

    def update_obj(self, farmland: Farmland, **kwargs) -> Farmland:
        """
        Update the details of a farmland and any associated state relationship
        such as base_game_state or precision_state.
        :param farmland: The farmland instance to update.
        :param kwargs: Parameters to update, e.g. {name: "Top Fields"}.
        :return: The updated farmland object.
        """
        base_state_values = ["fertilized", "limed"]
        precision_state_values = ["nitrogen_level", "ph_level"]

        for key, value in kwargs.items():
            if hasattr(farmland, key):
                setattr(farmland, key, value)

        if farmland.base_game_state:
            base_state_kwargs = {key: kwargs[key] for key in base_state_values if key in kwargs}
            if base_state_kwargs:
                Repository(self.db, BaseGameFarmlandState).update(
                    farmland.base_game_state, **base_state_kwargs
                )

        if farmland.precision_state:
            precision_state_kwargs = {
                key: kwargs[key] for key in precision_state_values if key in kwargs
            }
            if precision_state_kwargs:
                Repository(self.db, PrecisionFarmlandState).update(
                    farmland.precision_state, **precision_state_kwargs
                )

        self.db.commit()
        return farmland

    def bulk_create_snapshot(
        self, farm_id: UUID, farm_type: FarmTypes, farmlands: list[dict]
    ) -> list[Farmland]:
        """
        Bulk create farmlands (and their matching work-state subrows) for a farm,
        as part of the farm creation snapshot import. All inserts happen in a
        single transaction.
        :param farm_id: The id of the farm the farmlands belong to.
        :param farm_type: The type of farm, used to decide which state subrow to create.
        :param farmlands: A list of farmland attribute dicts (number, size_ha, price_per_ha etc).
        :return: The newly created farmland objects.
        """
        created: list[Farmland] = []

        for data in farmlands:
            farmland = Farmland(farm_id=farm_id, **data)
            self.db.add(farmland)
            created.append(farmland)

        # flush (without committing) so each farmland gets its generated id,
        # which the state subrows need as their own primary key / FK.
        self.db.flush()

        for farmland in created:
            if farm_type == FarmTypes.BASE:
                self.db.add(BaseGameFarmlandState(id=farmland.id))
            elif farm_type == FarmTypes.PRECISION_FARMING:
                self.db.add(PrecisionFarmlandState(id=farmland.id))

        self.db.commit()

        for farmland in created:
            self.db.refresh(farmland)

        return created
