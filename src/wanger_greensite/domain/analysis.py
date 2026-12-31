"""Vendor-neutral contracts for analysis methods, runs, and results."""

from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from wanger_greensite.domain.errors import InvalidValueError
from wanger_greensite.domain.geometry import GeographicPoint, SoftwareVersion
from wanger_greensite.domain.quality import Classification, QualityFlag
from wanger_greensite.domain.quantities import (
    Dimension,
    Quantity,
    ResultUncertainty,
    UncertaintyNotStated,
    Unit,
    Unknown,
)
from wanger_greensite.domain.validation import require_aware


class InputName(StrEnum):
    VERIFIED_BOUNDARY = "verified_boundary"
    LOCATION = "location"
    TIME_ZONE = "time_zone"
    INSTANT = "instant"
    DATE = "date"
    CLIMATE_SERIES = "climate_series"
    SCENARIO = "scenario"
    BUILDING_LENGTH = "building_length"
    BUILDING_WIDTH = "building_width"
    FLOOR_COUNT = "floor_count"
    FLOOR_TO_FLOOR_HEIGHT = "floor_to_floor_height"
    MAIN_FACADE_AZIMUTH = "main_facade_azimuth"
    WINDOW_HEIGHT = "window_height"
    OVERHANG_DEPTH = "overhang_depth"
    HEATING_BASE = "heating_base"
    COOLING_BASE = "cooling_base"
    SETBACK = "setback"


class ValidationStatus(StrEnum):
    """What supports the method. None of these is a professional certification."""

    REFERENCE_TESTED = "reference_tested"
    DEFINITION = "arithmetic_definition"
    # It runs and has tests, but nothing independent supports its results yet.
    EXPERIMENTAL = "experimental"


class UncertaintySource(StrEnum):
    """Where the uncertainty of a result can come from. These are never merged."""

    INPUT = "input"
    MEASUREMENT = "measurement"
    MODEL = "model"
    NUMERICAL = "numerical"
    SCENARIO = "scenario"


class UncertaintyTreatment(StrEnum):
    """What a method does about one source of uncertainty."""

    # Stated input values are carried through to the result.
    PROPAGATED = "propagated"
    # A largest expected error is known and stated.
    BOUNDED = "bounded"
    # It exists and is not known. No number is invented for it.
    NOT_QUANTIFIED = "not_quantified"
    NEGLIGIBLE = "negligible"
    NOT_APPLICABLE = "not_applicable"


@dataclass(frozen=True, slots=True)
class UncertaintyStatement:
    source: UncertaintySource
    treatment: UncertaintyTreatment
    explanation: str


@dataclass(frozen=True, slots=True)
class OutputDefinition:
    indicator: str
    unit: Unit | None
    description: str


@dataclass(frozen=True, slots=True)
class AnalysisMethod:
    id: str
    version: str
    name: str
    category: str
    description: str
    required_inputs: tuple[InputName, ...]
    outputs: tuple[OutputDefinition, ...]
    limitations: tuple[str, ...]
    applicability: str
    validation_status: ValidationStatus
    validation_note: str
    # Why input uncertainty is or is not carried through.
    uncertainty_note: str
    preconditions: tuple[str, ...] = ()
    error_conditions: tuple[str, ...] = ()
    optional_inputs: tuple[InputName, ...] = ()
    supported_geometry: str = "Not used."
    supported_crs: str = "Not used."
    units: str = "Any supported unit of the right kind. Values are converted before use."
    # One statement for each source of uncertainty.
    uncertainty_budget: tuple[UncertaintyStatement, ...] = ()
    # Left out of a normal run, for example a comparison with an external engine.
    on_request: bool = False

    @property
    def needs_scenario(self) -> bool:
        return InputName.SCENARIO in self.required_inputs


@dataclass(frozen=True, slots=True)
class AnalysisParameters:
    """Explicit run parameters. Nothing is defaulted on the user's behalf."""

    instant: datetime | None = None
    day: date | None = None
    heating_base: Quantity | None = None
    cooling_base: Quantity | None = None

    def __post_init__(self) -> None:
        require_aware(self.instant, "Analysis instant")
        for base in (self.heating_base, self.cooling_base):
            if base is not None and base.dimension is not Dimension.TEMPERATURE:
                raise InvalidValueError("A degree-day base must be a temperature.")


class InputKind(StrEnum):
    SITE = "site"
    BOUNDARY = "boundary"
    CLIMATE_SERIES = "climate_series"
    SCENARIO = "scenario"
    PARAMETER = "parameter"


@dataclass(frozen=True, slots=True)
class InputReference:
    kind: InputKind
    reference: str
    description: str
    classification: Classification
    evidence_ids: tuple[str, ...] = ()
    synthetic: bool = False


type IndicatorValue = Quantity | Unknown | datetime


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    id: str
    indicator: str
    value: IndicatorValue
    method_id: str
    method_version: str
    classification: Classification
    inputs: tuple[InputReference, ...]
    # Hash of every input that is not part of the scenario. Results are only
    # comparable between scenarios when this is equal.
    context_fingerprint: str
    flags: tuple[QualityFlag, ...] = ()
    uncertainty: ResultUncertainty = UncertaintyNotStated()
    # Distinguishes several results for one indicator, e.g. one per series.
    subject: str | None = None
    # At least one input was invented for a test or demonstration.
    synthetic: bool = False

    @property
    def evidence_ids(self) -> tuple[str, ...]:
        return tuple(dict.fromkeys(e for i in self.inputs for e in i.evidence_ids))


class RunStatus(StrEnum):
    """Progress and outcome. Whether results are still valid is ``Currency``.

    Runs execute immediately, so there is no queued state. A run that stays
    ``running`` was interrupted.
    """

    RUNNING = "running"
    SUCCEEDED = "succeeded"
    PARTIAL = "partial"
    BLOCKED = "blocked"
    FAILED = "failed"


class BlockerCode(StrEnum):
    MISSING_INPUT = "missing_input"
    INVALID_INPUT = "invalid_input"
    UNSUPPORTED_ANALYSIS = "unsupported_analysis"
    NOT_APPLICABLE = "not_applicable"
    EXECUTION_ERROR = "execution_error"
    ENGINE_UNAVAILABLE = "engine_unavailable"


@dataclass(frozen=True, slots=True)
class Blocker:
    code: BlockerCode
    explanation: str
    missing_input: InputName | None = None


@dataclass(frozen=True, slots=True)
class MethodExecution:
    method_id: str
    method_version: str | None
    status: RunStatus
    blockers: tuple[Blocker, ...] = ()
    results: tuple[AnalysisResult, ...] = ()
    limitations: tuple[str, ...] = ()
    id: str = ""
    # Every input used, with the state it had.
    inputs: tuple[InputReference, ...] = ()
    # Hash of the method version and all inputs, for telling executions apart.
    input_fingerprint: str = ""
    # The external engine that computed the results, or None for GreenSite itself.
    engine: SoftwareVersion | None = None
    duration_ms: int | None = None

    @property
    def parameter_key(self) -> tuple[str, ...]:
        """The question asked, for example an instant. The site's time zone is not part of it."""
        return tuple(
            sorted(
                i.description
                for i in self.inputs
                if i.kind is InputKind.PARAMETER and i.reference != "time_zone"
            )
        )


class Currency(StrEnum):
    """Whether results may still be used."""

    CURRENT = "current"
    # An input or the method has changed since.
    STALE = "stale"
    # A newer execution answers the same question.
    SUPERSEDED = "superseded"
    NO_RESULTS = "no_results"


@dataclass(frozen=True, slots=True)
class SunPathPoint:
    time: datetime
    altitude: float  # degrees above the horizon, without refraction
    azimuth: float  # degrees clockwise from true north


@dataclass(frozen=True, slots=True)
class SunPathDay:
    day: date
    # Only while the centre of the sun is above the horizon.
    points: tuple[SunPathPoint, ...]


@dataclass(frozen=True, slots=True)
class SunPaths:
    """Geometry for a diagram. It says nothing about cloud, terrain, or shading."""

    site_id: str
    location: GeographicPoint
    location_source: InputKind
    classification: Classification
    time_zone: str
    max_angle_error: Quantity
    days: tuple[SunPathDay, ...]
    synthetic: bool = False


@dataclass(frozen=True, slots=True)
class ExecutionState:
    """One execution in the history of a site, judged against the present inputs."""

    run_id: str
    execution_id: str
    executed_at: datetime
    scenario_id: str | None
    method_id: str
    method_version: str | None
    parameters: tuple[str, ...]
    status: RunStatus
    currency: Currency
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class AnalysisRun:
    id: str
    site_id: str
    scenario_id: str | None
    parameters: AnalysisParameters
    executions: tuple[MethodExecution, ...]
    status: RunStatus
    software: tuple[SoftwareVersion, ...]
    executed_at: datetime
    completed_at: datetime | None = None

    @property
    def results(self) -> tuple[AnalysisResult, ...]:
        return tuple(r for e in self.executions for r in e.results)

    @property
    def contains_synthetic_data(self) -> bool:
        return any(i.synthetic for e in self.executions for i in e.inputs) or any(
            r.synthetic for r in self.results
        )


def combine_status(statuses: list[RunStatus]) -> RunStatus:
    """Summarize executions without hiding any that did not succeed."""
    if not statuses:
        raise InvalidValueError("At least one analysis method is required.")
    unique = set(statuses)
    if len(unique) == 1:
        return unique.pop()
    if unique <= {RunStatus.BLOCKED, RunStatus.FAILED}:
        return RunStatus.FAILED
    return RunStatus.PARTIAL
