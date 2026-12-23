"""
Python module containing a Flag Calculator to create a farmland's season flags.
"""

from dataclasses import dataclass
from enum import StrEnum

from src.api.constants import FieldEventKind
from src.api.services.calculations.game_values import NITROGEN_SOURCE_VALUES, SOURCE_LABELS
from src.api.services.calculations.lime import LimePlanResult, LimeStatus
from src.api.services.calculations.nitrogen import NitrogenPlanResult

__all__ = [
    "FieldEventKind",
    "Flag",
    "FlagCalculator",
    "FlagKind",
    "FlagState",
]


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


@dataclass(frozen=True)
class Flag:
    """
    One computed flag for a farmland's season.
    """

    kind: FlagKind
    state: FlagState
    reason: str


# Events that mark each flag done, with the reason shown once done.
FIELD_EVENT_STATUS_MAP: dict[FlagKind, tuple[set[FieldEventKind], str]] = {
    FlagKind.LIME: ({FieldEventKind.LIMED}, "Limed"),
    FlagKind.PLOW: ({FieldEventKind.PLOWED}, "Plowed"),
    FlagKind.COVER_CROP: ({FieldEventKind.COVER_CROP_SOWN}, "Cover crop sown"),
    FlagKind.SOW: ({FieldEventKind.SOWN}, "Sown"),
    FlagKind.ROLL: ({FieldEventKind.ROLLED}, "Rolled"),
    FlagKind.SPRAY: ({FieldEventKind.SPRAYED}, "Sprayed"),
    FlagKind.WEED: ({FieldEventKind.WEEDED, FieldEventKind.SPRAYED}, "Weeded"),
}


class FlagCalculator:
    """
    Class used to create user-managed flags on a farmland like; 'Needs Lime' 'Needs Sowing' on
    a farmland for a season.
    """

    def build_flags(
        self,
        previous_crop_root_crop: bool,
        needs_rolling: bool,
        has_crop: bool,
        recorded_events: set[FieldEventKind],
        crop_name: str | None = None,
        lime_result: LimePlanResult | None = None,
        nitrogen: NitrogenPlanResult | None = None,
        organic: bool = False,
        has_cover_crop: bool = False,
    ) -> list[Flag]:
        """
        Create flags for a farmland's season if a crop or cover crop is present.

        :param previous_crop_root_crop: (bool) if last season's crop was a root crop.
        :param needs_rolling: (bool) if the farmland needs rolling.
        :param has_crop: (bool) if the farmland has a crop.
        :param recorded_events: (set[FieldEventKind]) events created on the farmland.
        :param crop_name: (str | None) the name of the present crop.
        :param lime_result: (LimePlanResult | None) the fields lime status.
        :param nitrogen: (NitrogenPlanResult | None) the fields nitrogen status.
        :param organic: (bool) if the field is organic.
        :param has_cover_crop: (bool) if the farmland has a cover crop.
        :return: (list[Flag]) of flags to be created on the farmland.
        """
        flags = []
        if has_cover_crop:
            flags.append(
                self._event_flag(
                    FlagKind.COVER_CROP,
                    recorded_events,
                    required=True,
                    required_reason="Cover crop selected, not yet sown",
                )
            )

        if not has_crop:
            return flags

        if lime_result is not None:
            harvests = lime_result.harvests_since_limed
            lime_reason = (
                f"{harvests} harvests since last limed"
                if harvests is not None
                else "No lime record"
            )
            flags.append(
                self._event_flag(
                    FlagKind.LIME,
                    recorded_events,
                    required=lime_result.status == LimeStatus.DUE,
                    required_reason=lime_reason,
                    not_required_reason="Lime not due",
                )
            )

        flags.extend(
            [
                self._event_flag(
                    FlagKind.PLOW,
                    recorded_events,
                    required=previous_crop_root_crop,
                    required_reason="Previous season's crop is a root crop",
                    not_required_reason="Previous season's crop isn't a root crop",
                ),
                self._event_flag(
                    FlagKind.SOW,
                    recorded_events,
                    required=True,
                    required_reason="Crop selected, not yet sown",
                ),
                self._event_flag(
                    FlagKind.ROLL,
                    recorded_events,
                    required=needs_rolling,
                    required_reason=f"{crop_name or 'Crop'} needs rolling after sowing",
                    not_required_reason="No rolling needed",
                ),
            ]
        )

        weed_kind = FlagKind.WEED if organic else FlagKind.SPRAY
        flags.append(
            self._event_flag(
                weed_kind,
                recorded_events,
                required=FieldEventKind.PLOWED not in recorded_events,
                required_reason=(
                    "Weed before weeds take hold" if organic else "Spray before weeds take hold"
                ),
                not_required_reason="Plowed this season, so no weeds",
            )
        )

        if nitrogen is not None:
            flags.append(self._fertiliser_flag(FlagKind.ORGANIC_FERTILISER, nitrogen, organic=True))
            flags.append(
                self._fertiliser_flag(FlagKind.MINERAL_FERTILISER, nitrogen, organic=False)
            )

        return flags

    @staticmethod
    def _event_flag(
        kind: FlagKind,
        recorded_events: set[FieldEventKind],
        required: bool,
        required_reason: str,
        not_required_reason: str = "",
    ) -> Flag:
        """
        Build a flag for a season.

        :param kind: (FlagKind) the kind of flag to be created.
        :param recorded_events: (set[FieldEventKind]) events created on the farmland.
        :param required: (bool) whether the flag is required when not done.
        :param required_reason: (str) the reason shown when required.
        :param not_required_reason: (str) the reason shown when not required.
        :return: (Flag) the computed flag.
        """
        done_events, done_reason = FIELD_EVENT_STATUS_MAP[kind]
        if done_events & recorded_events:
            return Flag(kind, FlagState.DONE, done_reason)

        if required:
            return Flag(kind, FlagState.REQUIRED, required_reason)

        return Flag(kind, FlagState.NOT_REQUIRED, not_required_reason)

    @staticmethod
    def _fertiliser_flag(kind: FlagKind, nitrogen: NitrogenPlanResult, *, organic: bool) -> Flag:
        layers = [
            layer
            for layer in nitrogen.layers
            if NITROGEN_SOURCE_VALUES[layer.source].organic == organic
            and round(layer.kg_per_ha) > 0
        ]
        if not layers:
            if nitrogen.target_kg <= 0:
                reason = "No nitrogen needed"
            else:
                reason = "No organic layer planned" if organic else "No fertiliser layer planned"
            return Flag(kind, FlagState.NOT_REQUIRED, reason)

        if all(layer.applied for layer in layers):
            return Flag(kind, FlagState.DONE, "Applied")

        names = list(dict.fromkeys(SOURCE_LABELS[layer.source] for layer in layers))
        reason = f"{' + '.join(names)} planned".capitalize()
        return Flag(kind, FlagState.REQUIRED, reason)
