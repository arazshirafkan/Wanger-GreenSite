"""The report data contract. Renderers must not add or drop information silently."""

from dataclasses import dataclass
from datetime import datetime

from wanger_greensite.domain.analysis import AnalysisMethod, AnalysisRun
from wanger_greensite.domain.comparison import (
    DataAssessment,
    DecisionSupport,
    ScenarioComparison,
)
from wanger_greensite.domain.entities import (
    Assumption,
    ClimateSeries,
    ClimateVariable,
    DecisionRecord,
    Evidence,
    Observation,
    Project,
    SampleStatistic,
    Scenario,
    Site,
    SiteBoundary,
)
from wanger_greensite.domain.geometry import SoftwareVersion
from wanger_greensite.domain.quality import Classification
from wanger_greensite.domain.quantities import Unit

REPORT_SCHEMA_VERSION = "1.0"


@dataclass(frozen=True, slots=True)
class ClimateSeriesSummary:
    """A series without its samples, which the project export contains."""

    id: str
    name: str
    variable: ClimateVariable
    statistic: SampleStatistic
    unit: Unit
    start: datetime
    end: datetime
    interval_minutes: int
    sample_count: int
    completeness: float
    measurement_location: str
    classification: Classification
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class UnsupportedAnalysis:
    id: str
    reason: str


@dataclass(frozen=True, slots=True)
class SiteReport:
    schema_version: str
    generated_at: datetime
    software: tuple[SoftwareVersion, ...]
    language: str
    contains_synthetic_data: bool
    project: Project
    site: Site
    boundary: SiteBoundary | None
    evidence: tuple[Evidence, ...]
    observations: tuple[Observation, ...]
    assumptions: tuple[Assumption, ...]
    climate_series: tuple[ClimateSeriesSummary, ...]
    scenarios: tuple[Scenario, ...]
    data_assessment: DataAssessment
    methods: tuple[AnalysisMethod, ...]
    runs: tuple[AnalysisRun, ...]
    comparison: ScenarioComparison | None
    decision_support: DecisionSupport
    decisions: tuple[DecisionRecord, ...]
    unsupported_analyses: tuple[UnsupportedAnalysis, ...]
    limitations: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SiteExport:
    site: Site
    boundaries: tuple[SiteBoundary, ...]
    observations: tuple[Observation, ...]
    assumptions: tuple[Assumption, ...]
    climate_series: tuple[ClimateSeries, ...]
    scenarios: tuple[Scenario, ...]
    analysis_runs: tuple[AnalysisRun, ...]


@dataclass(frozen=True, slots=True)
class ProjectExport:
    """Every stored record of a project, in Wanger-owned formats."""

    schema_version: str
    exported_at: datetime
    software: tuple[SoftwareVersion, ...]
    project: Project
    evidence: tuple[Evidence, ...]
    decisions: tuple[DecisionRecord, ...]
    sites: tuple[SiteExport, ...]
