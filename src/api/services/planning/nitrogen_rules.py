"""
Python module containing the rules a nitrogen plan update must follow.
"""

from uuid import UUID

from src.api.core.db.models import NitrogenPass
from src.api.core.schema.seasons.planning import NitrogenPassUpdate


class NitrogenPlanLockedError(Exception):
    """
    Raised when a nitrogen plan update would change a pass that's already spread.
    """


def check_spread_passes_unchanged(
    stored: list[NitrogenPass], spread_ids: set[UUID], requested: list[NitrogenPassUpdate]
) -> None:
    """
    Check every spread pass stays in place with the same source and timing and no new rate.

    :param stored: (list[NitrogenPass]) the saved passes.
    :param spread_ids: (set[UUID]) the ids of the passes already spread.
    :param requested: (list[NitrogenPassUpdate]) the requested passes.
    :raises: NitrogenPlanLockedError if a spread pass is removed, moved or changed.
    """
    for nitrogen_pass in stored:
        if nitrogen_pass.id not in spread_ids:
            continue

        index = nitrogen_pass.pass_number - 1
        if not 0 <= index < len(requested):
            raise NitrogenPlanLockedError(
                f"Nitrogen pass '{nitrogen_pass.id}' is spread and can't be removed or moved."
            )
        if requested[index].source != nitrogen_pass.source:
            raise NitrogenPlanLockedError(
                f"Nitrogen pass '{nitrogen_pass.id}' is spread and can't be changed."
            )
        if requested[index].timing != nitrogen_pass.timing:
            raise NitrogenPlanLockedError(
                f"Nitrogen pass '{nitrogen_pass.id}' is spread; its timing can't be changed."
            )
        if requested[index].kg_per_ha is not None:
            raise NitrogenPlanLockedError(
                f"Nitrogen pass '{nitrogen_pass.id}' is spread; its amount can't be edited."
            )


def check_passes_allowed(
    organic: bool, requested: list[NitrogenPassUpdate], spread_numbers: set[int]
) -> None:
    """
    Check the requested passes can be planned on the farmland.

    :param organic: (bool) if the farmland is organic.
    :param requested: (list[NitrogenPassUpdate]) the requested passes, in order.
    :param spread_numbers: (set[int]) the positions of the passes already spread.
    :raises: ValueError if there are no passes, or a pass has a source or missing rate that isn't allowed.
    """
    if not requested:
        raise ValueError("A nitrogen plan needs at least one pass.")

    if organic and any(
        not item.source.is_organic and number not in spread_numbers
        for number, item in enumerate(requested, start=1)
    ):
        raise ValueError("An organic farmland can't use a mineral fertiliser.")

    for number, item in enumerate(requested[:-1], start=1):
        if item.kg_per_ha is None and not item.source.is_organic and number not in spread_numbers:
            raise ValueError("Only the last pass can finish the rest, so this one needs a rate.")
