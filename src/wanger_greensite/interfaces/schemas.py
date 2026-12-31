"""Request schemas. Unknown fields are rejected so that typing errors surface."""

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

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
from wanger_greensite.domain.geometry import GeographicPoint
from wanger_greensite.domain.quality import Classification, Confidence, Impact, ReviewStatus
from wanger_greensite.domain.quantities import (
    Quantity,
    Uncertainty,
    UncertaintyNotStated,
    Unit,
    Unknown,
)


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _require_encodable_text(cls, body: Any) -> Any:
        """Reject lone surrogates, which JSON can carry but UTF-8 cannot."""
        pending = [body]
        while pending:
            item = pending.pop()
            if isinstance(item, str):
                try:
                    item.encode()
                except UnicodeEncodeError as error:
                    raise ValueError("Text contains invalid Unicode.") from error
            elif isinstance(item, dict):
                pending.extend(item.keys())
                pending.extend(item.values())
            elif isinstance(item, list):
                pending.extend(item)
        return body

    def fields(self) -> dict[str, Any]:
        """Return all fields, keeping nested domain values as objects."""
        return {name: getattr(self, name) for name in type(self).model_fields}

    def supplied(self) -> dict[str, Any]:
        """Return only the fields present in the request, for partial updates."""
        return {name: getattr(self, name) for name in self.model_fields_set}


class ProjectCreate(RequestModel):
    name: str
    description: str | None = Field(None, max_length=4000)
    project_type: ProjectType | None = None
    intended_use: str | None = Field(None, max_length=200)
    country: str | None = None
    region: str | None = Field(None, max_length=200)
    language: str = "en"
    status: RecordStatus = RecordStatus.DRAFT


class ProjectUpdate(ProjectCreate):
    name: str = ""


class SiteCreate(RequestModel):
    name: str
    location_description: str | None = Field(None, max_length=4000)
    location: GeographicPoint | None = None
    time_zone: str | None = None
    status: RecordStatus = RecordStatus.DRAFT


class SiteUpdate(SiteCreate):
    name: str = ""


class BoundaryInput(RequestModel):
    geojson: dict[str, Any]
    crs: str | None = Field(
        None, description="For example EPSG:4326. If omitted, the CRS is stored as unknown."
    )


class BoundaryCreate(BoundaryInput):
    classification: Classification = Classification.UNKNOWN
    evidence_ids: tuple[str, ...] = Field((), max_length=100)


class EvidenceCreate(RequestModel):
    source_name: str
    evidence_type: EvidenceType
    synthetic: bool
    provider: str | None = Field(None, max_length=300)
    reference: str | None = Field(None, max_length=2000)
    retrieved_at: datetime | None = None
    published_at: datetime | None = None
    observed_from: datetime | None = None
    observed_to: datetime | None = None
    spatial_coverage: str | None = Field(None, max_length=1000)
    resolution: str | None = Field(None, max_length=200)
    crs: str | None = Field(None, max_length=200)
    original_units: str | None = Field(None, max_length=200)
    license: LicenseTerms | None = None
    quality_notes: str | None = Field(None, max_length=4000)
    confidence: Confidence = Confidence.NOT_STATED
    transformations: tuple[TransformationStep, ...] = Field((), max_length=100)
    file: FileMetadata | None = None
    supersedes_id: str | None = None


class ObservationCreate(RequestModel):
    observed_property: ObservedProperty
    value: Quantity | Unknown | None = None
    classification: Classification
    evidence_ids: tuple[str, ...] = Field((), max_length=100)
    statement: str | None = Field(None, max_length=4000)
    method: str | None = Field(None, max_length=1000)
    observed_at: datetime | None = None
    uncertainty: Uncertainty = UncertaintyNotStated()
    quality_notes: str | None = Field(None, max_length=4000)


class AssumptionCreate(RequestModel):
    description: str
    reason: str
    origin: str = Field(description="A role such as 'project architect', not a personal name.")
    value: Quantity | None = None
    confidence: Confidence = Confidence.NOT_STATED
    impact: Impact = Impact.NOT_ASSESSED


class AssumptionReview(RequestModel):
    status: ReviewStatus
    note: str | None = Field(None, max_length=4000)


class ClimateSeriesCreate(RequestModel):
    name: str
    variable: ClimateVariable
    statistic: SampleStatistic
    unit: Unit
    start: datetime
    interval_minutes: int
    values: tuple[float | None, ...]
    classification: Classification
    evidence_ids: tuple[str, ...] = Field(max_length=100)
    measurement_location: str


class ScenarioCreate(RequestModel):
    name: str
    parameters: tuple[ScenarioParameter, ...]
    description: str | None = Field(None, max_length=4000)
    building_use: str | None = Field(None, max_length=200)


class AnalysisRequest(RequestModel):
    method_ids: list[str] | None = Field(None, min_length=1, max_length=50)
    scenario_id: str | None = None
    instant: datetime | None = None
    day: date | None = None
    heating_base: Quantity | None = None
    cooling_base: Quantity | None = None


class CriterionInput(RequestModel):
    indicator: str
    weight: float
    worst: Quantity
    best: Quantity
    rationale: str = Field(max_length=1000)


class ComparisonRequest(RequestModel):
    scenario_ids: list[str] = Field(min_length=2, max_length=20)
    criteria: list[CriterionInput] = Field([], max_length=20)


class DecisionCreate(RequestModel):
    decision: str
    rationale: str
    decided_by_role: str = Field(description="A role, not a personal name.")
    scenario_id: str | None = None
    analysis_run_ids: tuple[str, ...] = Field((), max_length=100)
    evidence_ids: tuple[str, ...] = Field((), max_length=100)


class ErrorDetail(BaseModel):
    code: str
    message: str
    hint: str | None = None
    fields: list[dict[str, str]] = []


class ErrorResponse(BaseModel):
    error: ErrorDetail


class Health(BaseModel):
    status: str
    version: str
