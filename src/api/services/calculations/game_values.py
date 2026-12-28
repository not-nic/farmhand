"""
Python module containing static Farming Simulator game values.
"""

from dataclasses import dataclass
from enum import StrEnum

from src.api.constants import FertilizerStates, FertilizerTypes, SoilTypes
from src.api.core.schema.precision_farming.precision_farming import SoilTypeValues


class LayerRole(StrEnum):
    """
    The role a nitrogen layer plays: organic or top-up.
    """

    ORGANIC = "organic"
    TOP_UP = "top_up"


class NitrogenSource(StrEnum):
    """
    Sources of nitrogen in Farming Simulator (Organic vs Artificial).
    """

    SLURRY = "slurry"
    MANURE = "manure"
    DIGESTATE = "digestate"
    LIQUID_FERTILIZER = "liquid_fertilizer"
    SOLID_FERTILIZER = "solid_fertilizer"


@dataclass(frozen=True)
class NitrogenSourceValues:
    """
    Game values for one nitrogen source.
    """

    kg_n_per_kg: float
    kg_per_liter: float
    organic: bool
    price_per_liter: float

    @property
    def kg_n_per_liter(self) -> float:
        """
        :return: (float) kg of nitrogen per litre of the source, from its nitrogen per kg and weight per litre.
        """
        return self.kg_n_per_kg * self.kg_per_liter


# Base game seed price, per litre.
BASE_SEED_PRICE = 1.26

# Base game lime price, per litre.
LIME_PRICE_PER_LITER = 0.225

# Base game fertiliser prices, per litre.
FERTILIZER_PRICE_PER_LITER: dict[FertilizerTypes, float] = {
    FertilizerTypes.SOLID: 1.92,
    FertilizerTypes.LIQUID: 1.60,
}

# Fertiliser application rates, in litres per second.
FERTILIZER_RATE_PER_SECOND: dict[FertilizerTypes, float] = {
    FertilizerTypes.SOLID: 0.0060,
    FertilizerTypes.LIQUID: 0.0081,
    FertilizerTypes.MANURE: 0.4,
    FertilizerTypes.SLURRY: 0.4,
    FertilizerTypes.DIGESTATE: 0.4,
}

# Base game percentage increases to yield.
LIMED_BONUS_PERCENT = 15
PLOWED_BONUS_PERCENT = 15
WEEDS_BONUS_PERCENT = 20
MULCHED_BONUS_PERCENT = 2.5
ROLLED_BONUS_PERCENT = 2.5

# pH level thresholds (level, bonus percent) for each soil type.
PH_BONUS_THRESHOLDS: dict[SoilTypes, tuple[tuple[float, int], ...]] = {
    SoilTypes.LOAM: ((6.750, 15), (6.500, 10), (6.250, 5)),
    SoilTypes.SANDY_LOAM: ((6.500, 15), (6.250, 10), (6.000, 5)),
    SoilTypes.SILTY_CLAY: ((7.000, 15), (6.750, 10), (6.500, 5)),
    SoilTypes.LOAMY_SAND: ((6.000, 15), (5.750, 10), (5.500, 5)),
}

# The pH bonus percent at each soil type's ideal pH.
FULL_PH_BONUS_PERCENT = SoilTypeValues(
    **{soil.value: thresholds[0][1] for soil, thresholds in PH_BONUS_THRESHOLDS.items()}
)

# Fertiliser state percentage increases to yield.
FERTILIZER_EFFECT_PERCENT: dict[FertilizerStates, float] = {
    FertilizerStates.ZER0_PERCENT: 0,
    FertilizerStates.FIFTY_PERCENT: 22.5,
    FertilizerStates.ONE_HUNDRED_PERCENT: 45,
}


NITROGEN_SOURCE_VALUES: dict[NitrogenSource, NitrogenSourceValues] = {
    NitrogenSource.SLURRY: NitrogenSourceValues(
        kg_n_per_kg=0.004, kg_per_liter=0.90, organic=True, price_per_liter=0.0
    ),
    NitrogenSource.DIGESTATE: NitrogenSourceValues(
        kg_n_per_kg=0.0055, kg_per_liter=0.90, organic=True, price_per_liter=0.0
    ),
    NitrogenSource.MANURE: NitrogenSourceValues(
        kg_n_per_kg=0.007, kg_per_liter=0.70, organic=True, price_per_liter=0.0
    ),
    NitrogenSource.LIQUID_FERTILIZER: NitrogenSourceValues(
        kg_n_per_kg=0.39,
        kg_per_liter=1.00,
        organic=False,
        price_per_liter=FERTILIZER_PRICE_PER_LITER[FertilizerTypes.LIQUID],
    ),
    NitrogenSource.SOLID_FERTILIZER: NitrogenSourceValues(
        kg_n_per_kg=0.27,
        kg_per_liter=0.80,
        organic=False,
        price_per_liter=FERTILIZER_PRICE_PER_LITER[FertilizerTypes.SOLID],
    ),
}


# Lower-case display labels for each nitrogen source, used to build the
# organic/mineral fertiliser flags' reasons, e.g. "Slurry + manure planned".
SOURCE_LABELS: dict[NitrogenSource, str] = {
    NitrogenSource.SLURRY: "slurry",
    NitrogenSource.MANURE: "manure",
    NitrogenSource.DIGESTATE: "digestate",
    NitrogenSource.LIQUID_FERTILIZER: "liquid fertiliser",
    NitrogenSource.SOLID_FERTILIZER: "solid fertiliser",
}

ORGANIC_DEFAULT_RATE = SoilTypeValues(loamy_sand=40, sandy_loam=60, loam=80, silty_clay=60)
IDEAL_PH = SoilTypeValues(loamy_sand=6.0, sandy_loam=6.5, loam=6.75, silty_clay=7.0)
PH_DROP_PER_HARVEST = SoilTypeValues(loamy_sand=0.125, sandy_loam=0.125, loam=0.25, silty_clay=0.25)

MIN_PH = 4.5
MAX_PH = 8.0
LIME_PH_STEP = 0.125
LIME_LITERS_PER_HA_PER_STEP = 730.0
LIME_DUE_INTERVAL_HARVESTS = 3
LIME_HEAVY_DUE_INTERVAL_HARVESTS = 2

CHOPPED_STRAW_CREDIT_KG_HA = 25.0
COVER_CROP_CREDIT_KG_HA = 25.0
