"""Value classification, quality flags, and qualitative confidence."""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum


class Classification(StrEnum):
    """How a value came to be known. See docs/DATA_POLICY.md.

    Whether the value was invented is a separate question. Records answer it with
    ``synthetic``, so that an invented measurement is still told from an invented estimate.
    """

    MEASURED = "measured"
    OBSERVED = "observed"
    MODELLED = "modelled"
    ESTIMATED = "estimated"
    ASSUMED = "assumed"
    UNKNOWN = "unknown"


class Confidence(StrEnum):
    """A qualitative judgement. It is not a probability."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NOT_STATED = "not_stated"


class Impact(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NOT_ASSESSED = "not_assessed"


class ReviewStatus(StrEnum):
    UNREVIEWED = "unreviewed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class FlagCode(StrEnum):
    SYNTHETIC_INPUT = "synthetic_input"
    UNCLASSIFIED_INPUT = "unclassified_input"
    UNSOURCED_INPUT = "unsourced_input"
    ASSUMED_INPUT = "assumed_input"
    INCOMPLETE = "incomplete"
    CRS_UNKNOWN = "crs_unknown"
    OUTSIDE_CRS_AREA_OF_USE = "outside_crs_area_of_use"
    VERY_SMALL_EXTENT = "very_small_extent"
    LARGE_EXTENT = "large_extent"
    LOCATION_MISMATCH = "location_mismatch"
    POSSIBLE_AXIS_SWAP = "possible_axis_swap"
    AMBIGUOUS_ORIENTATION = "ambiguous_orientation"
    EXCEEDS_SITE = "exceeds_site"
    TIME_ZONE_MISMATCH = "time_zone_mismatch"
    GRAZING_SUN = "grazing_sun"
    OFF_SITE_SOURCE = "off_site_source"
    IMPLAUSIBLE_VALUES = "implausible_values"
    OVERLAPPING_SERIES = "overlapping_series"
    BLOCK_DOES_NOT_FIT = "block_does_not_fit"


@dataclass(frozen=True, slots=True)
class QualityFlag:
    code: FlagCode
    explanation: str


def classify_derived(inputs: Iterable[Classification]) -> Classification:
    """Classify a calculated value from its inputs.

    A calculation never produces a measured or observed value. Any assumed,
    estimated, or unclassified input makes it an estimate.
    """
    present = set(inputs)
    weak = {Classification.ASSUMED, Classification.ESTIMATED, Classification.UNKNOWN}
    if present & weak or not present:
        return Classification.ESTIMATED
    return Classification.MODELLED
