"""The report data contract. Renderers must not add or drop information silently."""

from dataclasses import dataclass
from datetime import datetime

from wanger_greensite.domain.analysis import AnalysisMethod, AnalysisRun, ExecutionState
from wanger_greensite.domain.climate_files import ClimateImport, SourceFile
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
    InvalidRecord,
    Observation,
    Project,
    RecordChange,
    SampleStatistic,
    Scenario,
    Site,
    SiteBoundary,
    TransformationStep,
)
from wanger_greensite.domain.geometry import GeographicPoint, SoftwareVersion
from wanger_greensite.domain.quality import Classification
from wanger_greensite.domain.quantities import Quantity, Uncertainty, Unit

REPORT_SCHEMA_VERSION = "3.0"
EXPORT_SCHEMA_VERSION = "3.0"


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
    measurement_point: GeographicPoint | None
    measurement_height: Quantity | None
    aggregation_method: str | None
    uncertainty: Uncertainty
    quality_notes: str | None
    transformations: tuple[TransformationStep, ...]
    synthetic: bool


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
    # False when a stored record was left out; the warnings say which.
    complete: bool
    warnings: tuple[str, ...]
    invalid_records: tuple[InvalidRecord, ...]
    project: Project
    site: Site
    boundary: SiteBoundary | None
    evidence: tuple[Evidence, ...]
    observations: tuple[Observation, ...]
    assumptions: tuple[Assumption, ...]
    climate_series: tuple[ClimateSeriesSummary, ...]
    climate_imports: tuple[ClimateImport, ...]
    scenarios: tuple[Scenario, ...]
    data_assessment: DataAssessment
    methods: tuple[AnalysisMethod, ...]
    # Every execution, oldest first, with its present validity.
    analysis_history: tuple[ExecutionState, ...]
    # Runs with results that nothing has superseded, and the newest run per subject.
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
    climate_imports: tuple[ClimateImport, ...]
    scenarios: tuple[Scenario, ...]
    analysis_runs: tuple[AnalysisRun, ...]


@dataclass(frozen=True, slots=True)
class ProjectExport:
    """Every stored record of a project, in Wanger-owned formats."""

    schema_version: str
    exported_at: datetime
    software: tuple[SoftwareVersion, ...]
    contains_synthetic_data: bool
    project: Project
    evidence: tuple[Evidence, ...]
    decisions: tuple[DecisionRecord, ...]
    sites: tuple[SiteExport, ...]
    source_files: tuple[SourceFile, ...]
    # Earlier values of edited records.
    changes: tuple[RecordChange, ...]
    # Records that break a rule of their type, with their stored content.
    invalid_records: tuple[InvalidRecord, ...]
