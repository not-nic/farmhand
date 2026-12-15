"""
Collection of Enums used within the Farmhand service.
"""

from enum import Enum, StrEnum


class AuthTypes(StrEnum):
    """
    Constants for authentication types, i.e. default (username/password)
    and oauth e.g. GitHub.
    """

    DEFAULT = "default"
    GITHUB = "github"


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


class WeedStates(StrEnum):
    """
    Weed states used in both fields, as each weed type
    has a different impact on yield.
    """

    NO_WEEDS = "none"
    SMALL_WEEDS = "small"
    MEDIUM_WEEDS = "medium"
    LARGE_WEEDS = "large"
    SPRAYED_WEEDS = "sprayed"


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

    SANDY_LOAM = "sandy_loam"
    LOAMY_SAND = "loamy_sand"
    SILTY_CLAY = "silty_clay"
    LOAM = "loam"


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


class FSData(Enum):
    """
    An assortment of static values taken from farming simulator to make
    calculations i.e. seed price, fertiliser price etc.
    All values should be * 1000 to get their value per 1000l.
    """

    # Base Costs
    BASE_SEED_PRICE = 1.26
    BASE_SOLID_FERTILIZER_PRICE = 1.92
    BASE_LIQUID_FERTILIZER_PRICE = 1.60

    # Farming Simulator Percentage increases to yield
    LIMED = 15
    PLOWED = 15
    WEEDS = 20
    MULCHED = 2.5
    ROLLED = 2.5

    # pH levels for each soil type
    LOAM_PH_LEVELS = [(6.750, 15), (6.500, 10), (6.250, 5)]
    SANDY_LOAM_PH_LEVELS = [(6.500, 15), (6.250, 10), (6.000, 5)]
    SILTY_CLAY_PH_LEVELS = [(7.000, 15), (6.750, 10), (6.500, 5)]
    LOAMY_SAND_PH_LEVELS = [(6.000, 15), (5.750, 10), (5.500, 5)]

    # Fertiliser, Lime and Herbicide rates in litres per second
    SOLID_FERTILIZER_RATE = 0.0060
    LIQUID_FERTILIZER_RATE = 0.0081
    MANURE_RATE = 0.4000
    LIQUID_MANURE_RATE = 0.4000
    DIGESTATE_RATE = 0.4000
    LIME_RATE = 0.0900
    HERBICIDE_RATE = 0.0081

    # Precision Farming Solid Fertilizer Density
    SOLID_FERTILIZER_DENSITY = 0.8


class FertilizerTypes(StrEnum):
    """
    Types of Fertiliser in Farming Simulator
    """

    SOLID = "solid"
    LIQUID = "liquid"
    MANURE = "manure"
    SLURRY = "slurry"
    DIGESTATE = "digestate"


class DefaultCoverCrops(StrEnum):
    """
    Fruit types marked as cover crops when a farm's crops are copied from its map.
    """

    OILSEED_RADISH = "OILSEEDRADISH"


class FertilizerEffect(Enum):
    """
    Fertiliser states for a base game field which map to percentage
    of yield improvement:
        NOT_FERTILIZED - 0% yield improvement
        HALF_FERTILIZED - 22.5% yield improvement
        FULLY_FERTILIZED - 45% yield improvement
    """

    NOT_FERTILIZED = 0
    HALF_FERTILIZED = 22.5
    FULLY_FERTILIZED = 45
