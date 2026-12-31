"""Project, site, evidence, observation, assumption, climate, and scenario entities.

A field that is ``None`` was not supplied. It must be reported as unknown and
never replaced with a default.
"""

import math
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any
from zoneinfo import available_timezones

from wanger_greensite.domain.errors import InvalidValueError, UnitError
from wanger_greensite.domain.geometry import (
    BoundaryGeometry,
    BoundaryVerification,
    CoordinateReference,
    GeographicPoint,
)
from wanger_greensite.domain.quality import Classification, Confidence, Impact, ReviewStatus
from wanger_greensite.domain.quantities import (
    Dimension,
    Quantity,
    Uncertainty,
    UncertaintyInterval,
    UncertaintyNotStated,
    Unit,
    Unknown,
    dimension_of,
    require_convertible,
    uncertainty_bounds,
)
from wanger_greensite.domain.validation import require_aware, require_text, require_version


class RecordStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"


class ProjectType(StrEnum):
    NEW_CONSTRUCTION = "new_construction"
    EXTENSION = "extension"
    RENOVATION = "renovation"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class Project:
    id: str
    name: str
    created_at: datetime
    updated_at: datetime
    description: str | None = None
    project_type: ProjectType | None = None
    intended_use: str | None = None
    country: str | None = None
    region: str | None = None
    language: str = "en"
    status: RecordStatus = RecordStatus.DRAFT
    # Increases with every change. Callers state the version they have read.
    version: int = 1
    # Set when the records came from an export file.
    imported_at: datetime | None = None

    def __post_init__(self) -> None:
        require_text(self.name, "Project name", max_length=200)
        require_version(self.version)
        if self.country is not None and not re.fullmatch(r"[A-Z]{2}", self.country):
            raise InvalidValueError("Country must be a two-letter ISO 3166-1 code.")
        if not re.fullmatch(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})*", self.language):
            raise InvalidValueError("Language must be a BCP 47 tag, for example en or fa.")


@dataclass(frozen=True, slots=True)
class Site:
    id: str
    project_id: str
    name: str
    created_at: datetime
    updated_at: datetime
    location_description: str | None = None
    # WGS 84. Kept separate from the boundary so that the two can be compared.
    location: GeographicPoint | None = None
    time_zone: str | None = None
    status: RecordStatus = RecordStatus.DRAFT
    location_classification: Classification = Classification.UNKNOWN
    location_evidence_ids: tuple[str, ...] = ()
    location_synthetic: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        require_text(self.name, "Site name", max_length=200)
        require_version(self.version)
        if self.time_zone is not None and self.time_zone not in available_timezones():
            raise InvalidValueError(
                "The time zone is not a known IANA name.", hint="For example Europe/Berlin."
            )
        if self.location is None and (
            self.location_evidence_ids
            or self.location_synthetic
            or self.location_classification is not Classification.UNKNOWN
        ):
            raise InvalidValueError("A classification or evidence needs a location.")


@dataclass(frozen=True, slots=True)
class SiteBoundary:
    """One immutable boundary revision, stored exactly as supplied."""

    id: str
    site_id: str
    revision: int
    geometry: BoundaryGeometry
    crs: CoordinateReference | None
    classification: Classification
    evidence_ids: tuple[str, ...]
    verification: BoundaryVerification
    created_at: datetime
    # Of each horizontal coordinate, with independent errors between vertices.
    position_uncertainty: Uncertainty = UncertaintyNotStated()
    # Invented for a test or demonstration. The classification still says as what.
    synthetic: bool = False

    def __post_init__(self) -> None:
        if isinstance(self.position_uncertainty, UncertaintyInterval):
            raise InvalidValueError(
                "An interval cannot describe the uncertainty of all coordinates.",
                hint="State a standard or expanded uncertainty in metres.",
            )
        require_convertible(Quantity(0, Unit.METRE), self.position_uncertainty)


class EvidenceType(StrEnum):
    DATASET = "dataset"
    DOCUMENT = "document"
    SURVEY = "survey"
    USER_STATEMENT = "user_statement"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class LicenseTerms:
    terms: str
    attribution: str | None = None


@dataclass(frozen=True, slots=True)
class TransformationStep:
    description: str
    performed_at: datetime | None = None
    software: str | None = None

    def __post_init__(self) -> None:
        require_text(self.description, "Transformation description")
        require_aware(self.performed_at, "Transformation time")


@dataclass(frozen=True, slots=True)
class FileMetadata:
    """Describes a source file. GreenSite does not store or fetch the file."""

    name: str
    media_type: str | None = None
    size_bytes: int | None = None
    sha256: str | None = None

    def __post_init__(self) -> None:
        require_text(self.name, "File name", max_length=255)
        if self.size_bytes is not None and self.size_bytes < 0:
            raise InvalidValueError("File size cannot be negative.")
        if self.sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", self.sha256):
            raise InvalidValueError("SHA-256 must be 64 lowercase hexadecimal characters.")


@dataclass(frozen=True, slots=True)
class Evidence:
    id: str
    project_id: str
    source_name: str
    evidence_type: EvidenceType
    synthetic: bool
    created_at: datetime
    provider: str | None = None
    reference: str | None = None
    retrieved_at: datetime | None = None
    published_at: datetime | None = None
    observed_from: datetime | None = None
    observed_to: datetime | None = None
    spatial_coverage: str | None = None
    resolution: str | None = None
    crs: str | None = None
    original_units: str | None = None
    license: LicenseTerms | None = None
    quality_notes: str | None = None
    confidence: Confidence = Confidence.NOT_STATED
    transformations: tuple[TransformationStep, ...] = ()
    file: FileMetadata | None = None
    supersedes_id: str | None = None
    # Edition or release of the dataset, as its provider names it.
    dataset_version: str | None = None

    def __post_init__(self) -> None:
        require_text(self.source_name, "Evidence source name", max_length=300)
        for name in ("retrieved_at", "published_at", "observed_from", "observed_to"):
            require_aware(getattr(self, name), name)
        if self.observed_from and self.observed_to and self.observed_from > self.observed_to:
            raise InvalidValueError("The observation period ends before it starts.")


class ObservedProperty(StrEnum):
    ELEVATION = "elevation"
    GROUND_SLOPE = "ground_slope"
    GROUNDWATER_DEPTH = "groundwater_depth"
    EXISTING_BUILDING_HEIGHT = "existing_building_height"
    AIR_TEMPERATURE = "air_temperature"
    RELATIVE_HUMIDITY = "relative_humidity"
    WIND_SPEED = "wind_speed"
    WIND_DIRECTION = "wind_direction"
    # Qualitative information, carried in ``statement`` only.
    DESCRIPTIVE = "descriptive"


PROPERTY_DIMENSIONS: dict[ObservedProperty, Dimension] = {
    ObservedProperty.ELEVATION: Dimension.LENGTH,
    ObservedProperty.GROUND_SLOPE: Dimension.ANGLE,
    ObservedProperty.GROUNDWATER_DEPTH: Dimension.LENGTH,
    ObservedProperty.EXISTING_BUILDING_HEIGHT: Dimension.LENGTH,
    ObservedProperty.AIR_TEMPERATURE: Dimension.TEMPERATURE,
    ObservedProperty.RELATIVE_HUMIDITY: Dimension.RATIO,
    ObservedProperty.WIND_SPEED: Dimension.SPEED,
    ObservedProperty.WIND_DIRECTION: Dimension.ANGLE,
}

# Lowest and highest possible value, in the unit named. Groundwater can stand above ground.
_POSSIBLE: dict[ObservedProperty, tuple[Unit, float, float, str]] = {
    ObservedProperty.RELATIVE_HUMIDITY: (Unit.PERCENT, 0, 100, "0 and 100 %"),
    ObservedProperty.WIND_DIRECTION: (Unit.DEGREE, 0, 360, "0 and 360 degrees"),
    ObservedProperty.GROUND_SLOPE: (Unit.DEGREE, 0, 90, "0 and 90 degrees"),
}
_NEVER_NEGATIVE = (ObservedProperty.WIND_SPEED, ObservedProperty.EXISTING_BUILDING_HEIGHT)

# Expected to hold one value for the whole site, so differing values conflict.
SITE_WIDE_PROPERTIES = frozenset({ObservedProperty.ELEVATION, ObservedProperty.GROUND_SLOPE})


@dataclass(frozen=True, slots=True)
class Observation:
    id: str
    site_id: str
    observed_property: ObservedProperty
    value: Quantity | Unknown | None
    classification: Classification
    evidence_ids: tuple[str, ...]
    created_at: datetime
    statement: str | None = None
    method: str | None = None
    observed_at: datetime | None = None
    uncertainty: Uncertainty = UncertaintyNotStated()
    quality_notes: str | None = None
    # Invented for a test or demonstration. The classification still says as what.
    synthetic: bool = False

    def __post_init__(self) -> None:
        require_aware(self.observed_at, "Observation time")
        if self.classification is Classification.ASSUMED:
            raise InvalidValueError(
                "An assumed value is not an observation.", hint="Register it as an assumption."
            )
        if self.classification in (Classification.MEASURED, Classification.OBSERVED) and not (
            self.evidence_ids and self.method and self.observed_at
        ):
            raise InvalidValueError(
                "A measured or observed value needs evidence, a method, and an observation time.",
                hint="Use the classification 'estimated' or 'unknown' if these are missing.",
            )
        if self.observed_property is ObservedProperty.DESCRIPTIVE:
            if self.value is not None or not self.statement:
                raise InvalidValueError("A descriptive observation needs a statement and no value.")
        elif self.value is None:
            raise InvalidValueError("Supply a quantity, or an explicit unknown with its reason.")
        if isinstance(self.value, Quantity):
            self._check_quantity(self.value)

    def _check_quantity(self, value: Quantity) -> None:
        expected = PROPERTY_DIMENSIONS[self.observed_property]
        if value.dimension is not expected:
            raise UnitError(f"{self.observed_property} needs a unit of {expected}.")
        if self.observed_property in _POSSIBLE:
            unit, low, high, limits = _POSSIBLE[self.observed_property]
            if not low <= value.to(unit).magnitude <= high:
                raise InvalidValueError(f"{self.observed_property} must be between {limits}.")
        if expected is Dimension.TEMPERATURE and value.to(Unit.KELVIN).magnitude < 0:
            raise InvalidValueError("The temperature is below absolute zero.")
        if self.observed_property in _NEVER_NEGATIVE and value.magnitude < 0:
            raise InvalidValueError(f"{self.observed_property} cannot be negative.")
        if isinstance(self.uncertainty, UncertaintyInterval):
            self.uncertainty.lower.to(value.unit)
        # Later reads convert these values, so every conversion must succeed.
        require_convertible(value, self.uncertainty)


@dataclass(frozen=True, slots=True)
class Assumption:
    id: str
    site_id: str
    description: str
    reason: str
    origin: str
    created_at: datetime
    value: Quantity | None = None
    confidence: Confidence = Confidence.NOT_STATED
    impact: Impact = Impact.NOT_ASSESSED
    review_status: ReviewStatus = ReviewStatus.UNREVIEWED
    review_note: str | None = None
    reviewed_at: datetime | None = None
    evidence_ids: tuple[str, ...] = ()
    synthetic: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        require_text(self.description, "Assumption description")
        require_version(self.version)
        require_text(self.reason, "Assumption reason")
        require_text(self.origin, "Assumption origin", max_length=200)


class ClimateVariable(StrEnum):
    AIR_TEMPERATURE = "air_temperature"
    RELATIVE_HUMIDITY = "relative_humidity"
    WIND_SPEED = "wind_speed"
    SOLAR_IRRADIANCE = "solar_irradiance"
    PRECIPITATION = "precipitation"
    WIND_DIRECTION = "wind_direction"
    DEW_POINT_TEMPERATURE = "dew_point_temperature"
    # ``solar_irradiance`` is global irradiance on a horizontal surface.
    DIRECT_NORMAL_IRRADIANCE = "direct_normal_irradiance"
    DIFFUSE_HORIZONTAL_IRRADIANCE = "diffuse_horizontal_irradiance"


CLIMATE_DIMENSIONS: dict[ClimateVariable, Dimension] = {
    ClimateVariable.AIR_TEMPERATURE: Dimension.TEMPERATURE,
    ClimateVariable.RELATIVE_HUMIDITY: Dimension.RATIO,
    ClimateVariable.WIND_SPEED: Dimension.SPEED,
    ClimateVariable.SOLAR_IRRADIANCE: Dimension.IRRADIANCE,
    ClimateVariable.PRECIPITATION: Dimension.LENGTH,
    ClimateVariable.WIND_DIRECTION: Dimension.ANGLE,
    ClimateVariable.DEW_POINT_TEMPERATURE: Dimension.TEMPERATURE,
    ClimateVariable.DIRECT_NORMAL_IRRADIANCE: Dimension.IRRADIANCE,
    ClimateVariable.DIFFUSE_HORIZONTAL_IRRADIANCE: Dimension.IRRADIANCE,
}


class SampleStatistic(StrEnum):
    INSTANTANEOUS = "instantaneous"
    MEAN = "mean"
    TOTAL = "total"


MAX_SAMPLES = 20_000
# Far above every physical value. It keeps sums of samples within the range of numbers.
MAX_SAMPLE_MAGNITUDE = 1e9


@dataclass(frozen=True, slots=True)
class ClimateSeries:
    """A regular series. ``None`` marks a missing sample at its position."""

    id: str
    site_id: str
    name: str
    variable: ClimateVariable
    statistic: SampleStatistic
    unit: Unit
    start: datetime
    interval_minutes: int
    values: tuple[float | None, ...]
    classification: Classification
    evidence_ids: tuple[str, ...]
    measurement_location: str
    created_at: datetime
    measurement_point: GeographicPoint | None = None
    measurement_height: Quantity | None = None
    aggregation_method: str | None = None
    uncertainty: Uncertainty = UncertaintyNotStated()
    quality_notes: str | None = None
    transformations: tuple[TransformationStep, ...] = ()
    # Invented for a test or demonstration. The classification still says as what.
    synthetic: bool = False

    def __post_init__(self) -> None:
        require_text(self.name, "Series name", max_length=200)
        require_text(self.measurement_location, "Measurement location")
        require_aware(self.start, "Series start")
        if not self.evidence_ids:
            raise InvalidValueError("A climate series needs at least one evidence record.")
        if self.interval_minutes <= 0:
            raise InvalidValueError("The sampling interval must be positive.")
        if not 1 <= len(self.values) <= MAX_SAMPLES:
            raise InvalidValueError(f"A series needs between 1 and {MAX_SAMPLES} samples.")
        try:
            _ = self.end
        except OverflowError as error:
            raise InvalidValueError("The series ends after the last supported date.") from error
        expected = CLIMATE_DIMENSIONS[self.variable]
        if dimension_of(self.unit) is not expected:
            raise UnitError(f"{self.variable} needs a unit of {expected}.")
        if self.measurement_height and self.measurement_height.dimension is not Dimension.LENGTH:
            raise UnitError("The measurement height needs a unit of length.")
        is_total = self.statistic is SampleStatistic.TOTAL
        if is_total is not (self.variable is ClimateVariable.PRECIPITATION):
            raise InvalidValueError(
                "Precipitation samples must be totals; other variables cannot be totals."
            )
        for value in self.present_values:
            self._check_sample(value)
        if isinstance(self.uncertainty, UncertaintyInterval):
            raise InvalidValueError(
                "An interval cannot describe the uncertainty of a whole series.",
                hint="State a standard or expanded uncertainty for each sample.",
            )
        for value in self.present_values[:1]:
            require_convertible(Quantity(value, self.unit), self.uncertainty)

    def _check_sample(self, value: float) -> None:
        if not math.isfinite(value):
            raise InvalidValueError("A sample is not finite. Use null for a missing sample.")
        if abs(value) > MAX_SAMPLE_MAGNITUDE:
            raise InvalidValueError("A sample is too large to be a climate value.")
        if CLIMATE_DIMENSIONS[self.variable] is Dimension.TEMPERATURE:
            if Quantity(value, self.unit).to(Unit.KELVIN).magnitude < 0:
                raise InvalidValueError("A temperature sample is below absolute zero.")
        elif value < 0:
            raise InvalidValueError(
                f"A {self.variable} sample is negative.", hint="Use null for a missing sample."
            )
        if (
            self.variable is ClimateVariable.RELATIVE_HUMIDITY
            and Quantity(value, self.unit).to(Unit.RATIO).magnitude > 1
        ):
            raise InvalidValueError("A relative humidity sample exceeds 100 %.")
        if self.variable is ClimateVariable.WIND_DIRECTION and value > 360:
            raise InvalidValueError("A wind direction sample exceeds 360 degrees.")

    @property
    def present_values(self) -> tuple[float, ...]:
        return tuple(v for v in self.values if v is not None)

    @property
    def completeness(self) -> float:
        return len(self.present_values) / len(self.values)

    @property
    def end(self) -> datetime:
        return self.start + timedelta(minutes=self.interval_minutes * len(self.values))


class ScenarioParameterName(StrEnum):
    BUILDING_LENGTH = "building_length"
    BUILDING_WIDTH = "building_width"
    FLOOR_COUNT = "floor_count"
    FLOOR_TO_FLOOR_HEIGHT = "floor_to_floor_height"
    # Compass bearing of the outward normal of the main facade.
    MAIN_FACADE_AZIMUTH = "main_facade_azimuth"
    WINDOW_HEIGHT = "window_height"
    OVERHANG_DEPTH = "overhang_depth"
    SETBACK = "setback"


SCENARIO_DIMENSIONS: dict[ScenarioParameterName, Dimension] = {
    ScenarioParameterName.BUILDING_LENGTH: Dimension.LENGTH,
    ScenarioParameterName.BUILDING_WIDTH: Dimension.LENGTH,
    ScenarioParameterName.FLOOR_COUNT: Dimension.COUNT,
    ScenarioParameterName.FLOOR_TO_FLOOR_HEIGHT: Dimension.LENGTH,
    ScenarioParameterName.MAIN_FACADE_AZIMUTH: Dimension.ANGLE,
    ScenarioParameterName.WINDOW_HEIGHT: Dimension.LENGTH,
    ScenarioParameterName.OVERHANG_DEPTH: Dimension.LENGTH,
    ScenarioParameterName.SETBACK: Dimension.LENGTH,
}


@dataclass(frozen=True, slots=True)
class ScenarioParameter:
    """An explicit design assumption. It is always classified as assumed."""

    name: ScenarioParameterName
    value: Quantity
    reason: str
    uncertainty: Uncertainty = UncertaintyNotStated()

    def __post_init__(self) -> None:
        require_text(self.reason, "Scenario parameter reason")
        expected = SCENARIO_DIMENSIONS[self.name]
        if self.value.dimension is not expected:
            raise UnitError(f"{self.name} needs a unit of {expected}.")
        magnitude = self.value.magnitude
        if self.name is ScenarioParameterName.MAIN_FACADE_AZIMUTH:
            if not 0 <= magnitude < 360:
                raise InvalidValueError("A facade azimuth must be from 0 to below 360 degrees.")
        elif self.name is ScenarioParameterName.OVERHANG_DEPTH:
            if magnitude < 0:
                raise InvalidValueError("An overhang depth cannot be negative.")
        elif magnitude <= 0:
            raise InvalidValueError(f"{self.name} must be greater than zero.")
        if self.name is ScenarioParameterName.FLOOR_COUNT and not magnitude.is_integer():
            raise InvalidValueError("The floor count must be a whole number.")
        if not isinstance(self.uncertainty, UncertaintyNotStated):
            self._check_uncertainty()

    def _check_uncertainty(self) -> None:
        if self.name is ScenarioParameterName.FLOOR_COUNT:
            raise InvalidValueError("A floor count is exact and has no uncertainty.")
        require_convertible(self.value, self.uncertainty)
        bounds = uncertainty_bounds(self.value, self.uncertainty)
        assert bounds is not None
        if isinstance(self.uncertainty, UncertaintyInterval) and not (
            bounds[0] <= self.value.magnitude <= bounds[1]
        ):
            raise InvalidValueError("The value is outside its uncertainty interval.")
        if self.name is not ScenarioParameterName.MAIN_FACADE_AZIMUTH and bounds[0] < 0:
            raise InvalidValueError("The uncertainty would allow a negative dimension.")


@dataclass(frozen=True, slots=True)
class Scenario:
    """A design alternative. It is immutable; create another to change it."""

    id: str
    site_id: str
    name: str
    created_at: datetime
    parameters: tuple[ScenarioParameter, ...]
    description: str | None = None
    building_use: str | None = None
    # Invented for a test or demonstration rather than considered for the project.
    synthetic: bool = False

    def __post_init__(self) -> None:
        require_text(self.name, "Scenario name", max_length=200)
        names = [p.name for p in self.parameters]
        if len(names) != len(set(names)):
            raise InvalidValueError("A scenario parameter is given more than once.")

    def parameter(self, name: ScenarioParameterName) -> Quantity | None:
        return next((p.value for p in self.parameters if p.name is name), None)


@dataclass(frozen=True, slots=True)
class RecordChange:
    """One accepted update of an editable record. ``version`` is the version it created."""

    id: str
    record_id: str
    version: int
    changed_at: datetime
    fields: tuple[str, ...]
    previous_values: dict[str, Any]


@dataclass(frozen=True, slots=True)
class InvalidRecord:
    """Identifies a stored record that cannot be used, and why."""

    record_type: str
    id: str
    reason: str
    # The stored document, kept only in the project export.
    document: Any = None


@dataclass(frozen=True, slots=True)
class DecisionRecord:
    """An append-only record of what was decided and why."""

    id: str
    project_id: str
    decision: str
    rationale: str
    decided_by_role: str
    created_at: datetime
    scenario_id: str | None = None
    analysis_run_ids: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        require_text(self.decision, "Decision")
        require_text(self.rationale, "Decision rationale")
        require_text(self.decided_by_role, "Decision role", max_length=200)
