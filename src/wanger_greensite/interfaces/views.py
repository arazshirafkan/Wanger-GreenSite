"""Public response contracts for stored records.

They are separate from the stored classes, so a change of storage does not
change the API by accident. Small value objects such as quantities are shared.
Reports, exports, comparisons, and decision support already have contracts of
their own.
"""

from collections.abc import Callable
from datetime import date, datetime
from typing import Any, Self

from pydantic import BaseModel, ConfigDict

from wanger_greensite.application.context import Page
from wanger_greensite.domain.analysis import (
    Blocker,
    InputName,
    InputReference,
    OutputDefinition,
    RunStatus,
    UncertaintyStatement,
    ValidationStatus,
)
from wanger_greensite.domain.climate_files import FileFormat, ImportedSeries, ImportFinding
from wanger_greensite.domain.entities import (
    ClimateVariable,
    EvidenceType,
    FileMetadata,
    LicenseTerms,
    ObservedProperty,
    ProjectType,
    RecordStatus,
    SampleStatistic,
    ScenarioParameter,
    TransformationStep,
)
from wanger_greensite.domain.geometry import (
    BoundaryGeometry,
    BoundaryVerification,
    CoordinateReference,
    GeographicPoint,
    SoftwareVersion,
)
from wanger_greensite.domain.quality import (
    Classification,
    Confidence,
    Impact,
    QualityFlag,
    ReviewStatus,
)
from wanger_greensite.domain.quantities import (
    Quantity,
    ResultUncertainty,
    Uncertainty,
    Unit,
    Unknown,
)


class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    @classmethod
    def of(cls, record: object) -> Self:
        return cls.model_validate(record)


class InvalidRecordView(View):
    record_type: str
    id: str
    reason: str


class PageView[T](BaseModel):
    items: list[T]
    # Records at this place in the list that are stored but not usable.
    invalid_records: list[InvalidRecordView]
    total: int
    limit: int
    offset: int


def page_of[V: View](view: type[V], page: Page[Any]) -> PageView[V]:
    convert: Callable[[object], V] = view.of
    return PageView(
        items=[convert(item) for item in page.items],
        invalid_records=[InvalidRecordView.of(r) for r in page.invalid_records],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


class ProjectView(View):
    id: str
    version: int
    name: str
    description: str | None
    project_type: ProjectType | None
    intended_use: str | None
    country: str | None
    region: str | None
    language: str
    status: RecordStatus
    created_at: datetime
    updated_at: datetime
    imported_at: datetime | None


class SiteView(View):
    id: str
    version: int
    project_id: str
    name: str
    location_description: str | None
    location: GeographicPoint | None
    location_classification: Classification
    location_evidence_ids: tuple[str, ...]
    location_synthetic: bool
    time_zone: str | None
    status: RecordStatus
    created_at: datetime
    updated_at: datetime


class BoundaryView(View):
    id: str
    site_id: str
    revision: int
    geometry: BoundaryGeometry
    crs: CoordinateReference | None
    classification: Classification
    evidence_ids: tuple[str, ...]
    verification: BoundaryVerification
    created_at: datetime
    position_uncertainty: Uncertainty
    synthetic: bool


class EvidenceView(View):
    id: str
    project_id: str
    source_name: str
    evidence_type: EvidenceType
    synthetic: bool
    provider: str | None
    reference: str | None
    retrieved_at: datetime | None
    published_at: datetime | None
    observed_from: datetime | None
    observed_to: datetime | None
    spatial_coverage: str | None
    resolution: str | None
    crs: str | None
    original_units: str | None
    license: LicenseTerms | None
    quality_notes: str | None
    confidence: Confidence
    transformations: tuple[TransformationStep, ...]
    file: FileMetadata | None
    supersedes_id: str | None
    dataset_version: str | None
    created_at: datetime


class ObservationView(View):
    id: str
    site_id: str
    observed_property: ObservedProperty
    value: Quantity | Unknown | None
    classification: Classification
    evidence_ids: tuple[str, ...]
    statement: str | None
    method: str | None
    observed_at: datetime | None
    uncertainty: Uncertainty
    quality_notes: str | None
    synthetic: bool
    created_at: datetime


class AssumptionView(View):
    id: str
    version: int
    site_id: str
    description: str
    reason: str
    origin: str
    value: Quantity | None
    confidence: Confidence
    impact: Impact
    evidence_ids: tuple[str, ...]
    synthetic: bool
    review_status: ReviewStatus
    review_note: str | None
    reviewed_at: datetime | None
    created_at: datetime


class ClimateSeriesView(View):
    id: str
    site_id: str
    name: str
    variable: ClimateVariable
    statistic: SampleStatistic
    unit: Unit
    start: datetime
    end: datetime
    interval_minutes: int
    values: tuple[float | None, ...]
    completeness: float
    classification: Classification
    evidence_ids: tuple[str, ...]
    measurement_location: str
    measurement_point: GeographicPoint | None
    measurement_height: Quantity | None
    aggregation_method: str | None
    uncertainty: Uncertainty
    quality_notes: str | None
    transformations: tuple[TransformationStep, ...]
    synthetic: bool
    created_at: datetime


class ClimateImportView(View):
    """The record of an import. The file itself has its own address."""

    id: str
    site_id: str
    file_name: str | None
    format: FileFormat
    encoding: str
    sha256: str
    size_bytes: int
    software: str
    options: tuple[str, ...]
    rows_read: int
    series: tuple[ImportedSeries, ...]
    findings: tuple[ImportFinding, ...]
    created_at: datetime


class ImportOutcomeView(View):
    record: ClimateImportView
    series: tuple[ClimateSeriesView, ...]


class ScenarioView(View):
    id: str
    site_id: str
    name: str
    description: str | None
    building_use: str | None
    synthetic: bool
    parameters: tuple[ScenarioParameter, ...]
    created_at: datetime


class DecisionView(View):
    id: str
    project_id: str
    decision: str
    rationale: str
    decided_by_role: str
    scenario_id: str | None
    analysis_run_ids: tuple[str, ...]
    evidence_ids: tuple[str, ...]
    created_at: datetime


class MethodView(View):
    id: str
    version: str
    name: str
    category: str
    description: str
    required_inputs: tuple[InputName, ...]
    optional_inputs: tuple[InputName, ...]
    outputs: tuple[OutputDefinition, ...]
    units: str
    supported_geometry: str
    supported_crs: str
    preconditions: tuple[str, ...]
    error_conditions: tuple[str, ...]
    limitations: tuple[str, ...]
    applicability: str
    validation_status: ValidationStatus
    validation_note: str
    uncertainty_note: str
    uncertainty_budget: tuple[UncertaintyStatement, ...]
    on_request: bool


class ParametersView(View):
    instant: datetime | None
    day: date | None
    heating_base: Quantity | None
    cooling_base: Quantity | None


class ResultView(View):
    id: str
    indicator: str
    subject: str | None
    value: Quantity | Unknown | datetime
    uncertainty: ResultUncertainty
    classification: Classification
    synthetic: bool
    flags: tuple[QualityFlag, ...]
    method_id: str
    method_version: str
    inputs: tuple[InputReference, ...]
    evidence_ids: tuple[str, ...]


class ExecutionView(View):
    id: str
    method_id: str
    method_version: str | None
    status: RunStatus
    blockers: tuple[Blocker, ...]
    results: tuple[ResultView, ...]
    inputs: tuple[InputReference, ...]
    input_fingerprint: str
    limitations: tuple[str, ...]
    engine: SoftwareVersion | None
    duration_ms: int | None


class RunView(View):
    id: str
    site_id: str
    scenario_id: str | None
    status: RunStatus
    contains_synthetic_data: bool
    parameters: ParametersView
    executions: tuple[ExecutionView, ...]
    software: tuple[SoftwareVersion, ...]
    executed_at: datetime
    completed_at: datetime | None
