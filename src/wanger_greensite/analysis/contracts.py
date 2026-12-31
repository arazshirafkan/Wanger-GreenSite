"""Contract between the analysis workflow and an analysis engine."""

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from wanger_greensite.domain.analysis import (
    AnalysisMethod,
    AnalysisParameters,
    IndicatorValue,
    InputKind,
    UncertaintySource,
    UncertaintyStatement,
    UncertaintyTreatment,
)
from wanger_greensite.domain.entities import (
    ClimateSeries,
    InvalidRecord,
    Scenario,
    Site,
    SiteBoundary,
)
from wanger_greensite.domain.geometry import (
    BoundaryGeometry,
    BoundaryMeasures,
    CoordinateReference,
    GeographicPoint,
    SoftwareVersion,
)
from wanger_greensite.domain.quality import QualityFlag
from wanger_greensite.domain.quantities import ResultUncertainty


@dataclass(frozen=True, slots=True)
class AnalysisInputs:
    site: Site
    boundary: SiteBoundary | None
    scenario: Scenario | None
    climate_series: tuple[ClimateSeries, ...]
    parameters: AnalysisParameters
    # Stored records that could not be used. They never reach a calculation.
    invalid: tuple[InvalidRecord, ...] = ()

    @property
    def measures(self) -> BoundaryMeasures | None:
        return self.boundary.verification.measures if self.boundary else None

    @property
    def location(self) -> GeographicPoint | None:
        """The boundary centroid, or the stated site location without a boundary.

        The centroid is on the boundary's own datum. The difference from WGS 84
        is far below the resolution of the solar equations.
        """
        return self.measures.centroid if self.measures else self.site.location

    @property
    def location_source(self) -> InputKind:
        return InputKind.BOUNDARY if self.measures else InputKind.SITE


@dataclass(frozen=True, slots=True)
class IndicatorOutput:
    indicator: str
    value: IndicatorValue
    # What the value was computed from; the workflow adds evidence and hashes.
    uses: tuple[InputKind, ...]
    flags: tuple[QualityFlag, ...] = ()
    subject: str | None = None
    # None: the method does not carry uncertainty through to this value.
    uncertainty: ResultUncertainty | None = None
    # Every climate series used, if it is not the one named by ``subject``.
    series_ids: tuple[str, ...] = ()


class AnalysisEngine(Protocol):
    """A deterministic method. External engines implement the same contract."""

    @property
    def method(self) -> AnalysisMethod: ...

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        """Compute outputs. Called only when all required inputs are present."""
        ...


@runtime_checkable
class ExternalEngine(AnalysisEngine, Protocol):
    """An engine that is not part of GreenSite.

    Its method has a version that includes the version of the engine, its own indicator
    names, and ``on_request``. Its results stand beside those of GreenSite and never replace
    them. ``docs/ENGINE_ADAPTERS.md`` has the whole contract.
    """

    @property
    def software(self) -> SoftwareVersion | None:
        """The engine and its version, or None if it is not installed."""
        ...

    @property
    def unavailable(self) -> str | None:
        """Why the engine cannot run, or None if it can."""
        ...


type Treatment = tuple[UncertaintyTreatment, str]


def budget(
    *,
    input: Treatment,
    measurement: Treatment,
    model: Treatment,
    numerical: Treatment,
    scenario: Treatment,
) -> tuple[UncertaintyStatement, ...]:
    """State what a method does about each source of uncertainty."""
    S = UncertaintySource
    return tuple(
        UncertaintyStatement(source, *treatment)
        for source, treatment in (
            (S.INPUT, input),
            (S.MEASUREMENT, measurement),
            (S.MODEL, model),
            (S.NUMERICAL, numerical),
            (S.SCENARIO, scenario),
        )
    )


@dataclass(frozen=True, slots=True)
class Block:
    """A rectangle in metres.

    The side with ``length`` faces ``azimuth``, in degrees clockwise from true north.
    """

    length: float
    width: float
    azimuth: float


@dataclass(frozen=True, slots=True)
class InsideSetback:
    area_m2: float
    # Area of the possible positions of the block centre, or None without a block.
    positions_m2: float | None


class PlotGeometry(Protocol):
    """Geometry of a plot that a method needs from outside this layer."""

    def inside_setback(
        self,
        geometry: BoundaryGeometry,
        crs: CoordinateReference,
        setback_m: float,
        block: Block | None = None,
    ) -> InsideSetback:
        """Measure what is at least ``setback_m`` away from the boundary, inside it."""
        ...
