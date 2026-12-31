"""Contract between the analysis workflow and an analysis engine."""

from dataclasses import dataclass
from typing import Protocol

from wanger_greensite.domain.analysis import (
    AnalysisMethod,
    AnalysisParameters,
    IndicatorValue,
    InputKind,
)
from wanger_greensite.domain.entities import (
    ClimateSeries,
    InvalidRecord,
    Scenario,
    Site,
    SiteBoundary,
)
from wanger_greensite.domain.geometry import BoundaryMeasures, GeographicPoint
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


class AnalysisEngine(Protocol):
    """A deterministic method. External engines implement the same contract."""

    @property
    def method(self) -> AnalysisMethod: ...

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        """Compute outputs. Called only when all required inputs are present."""
        ...
