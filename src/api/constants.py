"""
Collection of Enums used within the Farmhand service.
"""

from enum import StrEnum


class IdentityProvider(StrEnum):
    """
    Identity providers a user can sign in with.
    """

    GITHUB = "github"
    DISCORD = "discord"


class GithubAppErrors(StrEnum):
    """
    GitHub token errors meaning Farmhand's own OAuth app is set up wrong.
    """

    INCORRECT_CLIENT_CREDENTIALS = "incorrect_client_credentials"
    INVALID_CLIENT = "invalid_client"
    UNAUTHORIZED_CLIENT = "unauthorized_client"
    UNSUPPORTED_GRANT_TYPE = "unsupported_grant_type"
    APPLICATION_SUSPENDED = "application_suspended"


class DiscordTokenErrors(StrEnum):
    """
    Discord token errors meaning the authorization code was refused.
    """

    INVALID_GRANT = "invalid_grant"


class FarmTypes(StrEnum):
    """
    Types of farms a user can create, either a 'base' (game) farm
    or 'precision farming' (pf) farm for different fields.
    """

    BASE = "base"
    PRECISION_FARMING = "pf"


class CropOrigin(StrEnum):
    """
    Enum for the origin of a farm crop. (map for default, and custom for
    one added by the player).
    """

    MAP = "map"
    CUSTOM = "custom"


class SeasonStatus(StrEnum):
    """
    Status of a farm's Season: a farm has at most one 'planned' season
    (used for 'next year' planning) and exactly one 'active' season at a time.
    """

    PLANNED = "planned"
    ACTIVE = "active"
    COMPLETED = "completed"


class TaskBoardKind(StrEnum):
    """
    Kind of a TaskBoard: 'general' for free-form tasks, 'fieldwork' for
    tracking a farmland's work progress through its columns.
    """

    GENERAL = "general"
    FIELDWORK = "fieldwork"


class FertilizerStates(StrEnum):
    """
    Fertiliser states for a base game field which map to percentage
    of yield improvement:
        0% - 0% yield improvement
        50% - 22.5% yield improvement
        100% - 45% yield improvement
    """

    ZER0_PERCENT = "none"
    FIFTY_PERCENT = "half"
    ONE_HUNDRED_PERCENT = "full"


class FarmlandType(StrEnum):
    """
    How a farmland is used. Only fields are included in the season plan.
    """

    FIELD = "field"
    YARD = "yard"
    MEADOW = "meadow"
    FOREST = "forest"
    OTHER = "other"


class SoilTypes(StrEnum):
    """
    Types of soil found on a farmland, keyed the same way as the data-api's
    `soil_types` distribution (e.g. a farmland's dominant soil type).
    """

    LOAMY_SAND = "loamy_sand"
    SANDY_LOAM = "sandy_loam"
    LOAM = "loam"
    SILTY_CLAY = "silty_clay"


class Difficulty(StrEnum):
    """
    Enum for Farming Simulator difficulty levels.
    """

    EASY = "easy"
    MEDIUM = "medium"
    HARD = "hard"

    @property
    def multiplier(self) -> float:
        """
        get the difficulty bonus multiplier.
        """
        return {
            Difficulty.EASY: 3.0,
            Difficulty.MEDIUM: 1.5,
            Difficulty.HARD: 1.0,
        }[self]


class FertilizerTypes(StrEnum):
    """
    Types of Fertiliser in Farming Simulator
    """

    SOLID = "solid"
    LIQUID = "liquid"
    MANURE = "manure"
    SLURRY = "slurry"
    DIGESTATE = "digestate"


class NitrogenSource(StrEnum):
    """
    Sources of nitrogen in Farming Simulator: organic (slurry, manure, digestate) or mineral fertiliser.
    """

    SLURRY = "slurry"
    MANURE = "manure"
    DIGESTATE = "digestate"
    LIQUID_FERTILIZER = "liquid_fertilizer"
    SOLID_FERTILIZER = "solid_fertilizer"

    @property
    def is_organic(self) -> bool:
        """
        :return: (bool) if the source is slurry, manure or digestate rather than a mineral fertiliser.
        """
        return self in (NitrogenSource.SLURRY, NitrogenSource.MANURE, NitrogenSource.DIGESTATE)


class NitrogenTiming(StrEnum):
    """
    When a nitrogen pass is spread: at sowing, or while the crop is growing.
    """

    SOWING = "sowing"
    GROWTH = "growth"


class FieldEventKind(StrEnum):
    """
    Kinds of field event recorded against a farmland's season.
    """

    PLOWED = "plowed"
    COVER_CROP_SOWN = "cover_crop_sown"
    SOWN = "sown"
    ROLLED = "rolled"
    LIMED = "limed"
    SPRAYED = "sprayed"
    WEEDED = "weeded"
    NITROGEN_APPLIED = "nitrogen_applied"


class FlagKind(StrEnum):
    """
    The kind of flag a season's farmland can show.
    """

    LIME = "lime"
    PLOW = "plow"
    COVER_CROP = "cover_crop"
    SOW = "sow"
    ROLL = "roll"
    SPRAY = "spray"
    WEED = "weed"
    ORGANIC_FERTILISER = "organic_fertiliser"
    MINERAL_FERTILISER = "mineral_fertiliser"


class FlagState(StrEnum):
    """
    A flag's state: whether the work is needed or has been done.
    """

    NOT_REQUIRED = "not_required"
    REQUIRED = "required"
    DONE = "done"


class CropStatus(StrEnum):
    """
    Status of a farmland's crop this season: growing, ready to harvest, or harvested.
    """

    GROWING = "growing"
    READY = "ready"
    HARVESTED = "harvested"


class DefaultCoverCrops(StrEnum):
    """
    Fruit types marked as cover crops when a farm's crops are copied from its map.
    """

    OILSEED_RADISH = "OILSEEDRADISH"
