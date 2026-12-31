"""Request schemas. Unknown fields are rejected so that typing errors surface."""

import base64
import hashlib
from datetime import date, datetime, timezone
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    TypeAdapter,
    model_validator,
)

from wanger_greensite import __version__
from wanger_greensite.adapters.climate_files import (
    EPW_VARIABLES,
    decode_text,
    read_csv_samples,
    read_epw,
)
from wanger_greensite.adapters.geojson import parse_geojson
from wanger_greensite.application.climate_import import ReadFile
from wanger_greensite.domain.climate_files import FileFormat, FindingCode, ImportFinding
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
from wanger_greensite.domain.errors import CrsError, InvalidValueError
from wanger_greensite.domain.geometry import (
    BoundaryGeometry,
    CoordinateReference,
    GeographicPoint,
)
from wanger_greensite.domain.quality import Classification, Confidence, Impact, ReviewStatus
from wanger_greensite.domain.quantities import (
    Quantity,
    Uncertainty,
    UncertaintyNotStated,
    Unit,
    Unknown,
)
from wanger_greensite.reporting.model import ProjectExport
from wanger_greensite.shared.text import require_storable_text
from wanger_greensite.shared.upgrade import upgrade_export


class RequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="before")
    @classmethod
    def _require_storable_text(cls, body: Any) -> Any:
        return require_storable_text(body)

    def fields(self) -> dict[str, Any]:
        """Return all fields, keeping nested domain values as objects."""
        return {name: getattr(self, name) for name in type(self).model_fields}

    def supplied(self) -> dict[str, Any]:
        """Return only the fields present in the request, for partial updates."""
        sent = self.model_fields_set - {"expected_version"}
        return {name: getattr(self, name) for name in sent}


SYNTHETIC_HELP = (
    "Invented for a test or an example. A record with a synthetic source is always marked."
)

# The last validator runs first. Exports of the former schema are rewritten.
type ExportDocument = Annotated[
    ProjectExport, BeforeValidator(upgrade_export), BeforeValidator(require_storable_text)
]
_EXPORT: TypeAdapter[ProjectExport] = TypeAdapter(ExportDocument)


def read_export(document: Any) -> ProjectExport:
    return _EXPORT.validate_python(document)


class VersionedUpdate(RequestModel):
    expected_version: int = Field(
        ge=1,
        description="The version you have read. If another update has since changed one of the "
        "same fields, nothing is written and the response is 409.",
    )


class ProjectCreate(RequestModel):
    name: str
    description: str | None = Field(None, max_length=4000)
    project_type: ProjectType | None = None
    intended_use: str | None = Field(None, max_length=200)
    country: str | None = None
    region: str | None = Field(None, max_length=200)
    language: str = "en"
    status: RecordStatus = RecordStatus.DRAFT


class ProjectUpdate(ProjectCreate, VersionedUpdate):
    name: str = ""


class SiteCreate(RequestModel):
    name: str
    location_description: str | None = Field(None, max_length=4000)
    location: GeographicPoint | None = None
    time_zone: str | None = Field(None, description="An IANA name, for example Europe/Berlin.")
    status: RecordStatus = RecordStatus.DRAFT
    location_classification: Classification = Classification.UNKNOWN
    location_evidence_ids: tuple[str, ...] = Field((), max_length=100)
    location_synthetic: bool = Field(False, description=SYNTHETIC_HELP)


class SiteUpdate(SiteCreate, VersionedUpdate):
    name: str = ""


class BoundaryInput(RequestModel):
    geojson: dict[str, Any]
    crs: str | None = Field(
        None, description="For example EPSG:4326. If omitted, the CRS is stored as unknown."
    )


class BoundaryCreate(BoundaryInput):
    classification: Classification = Classification.UNKNOWN
    evidence_ids: tuple[str, ...] = Field((), max_length=100)
    position_uncertainty: Uncertainty = Field(
        UncertaintyNotStated(),
        description="Of each horizontal coordinate, with independent errors between vertices.",
    )
    synthetic: bool = Field(False, description=SYNTHETIC_HELP)


def read_boundary(
    body: BoundaryInput,
) -> tuple[BoundaryGeometry, CoordinateReference | None]:
    geometry, declared = parse_geojson(body.geojson)
    stated = CoordinateReference.parse(body.crs) if body.crs is not None else None
    if stated and declared and stated != declared:
        raise CrsError(
            f"The request states {stated}, but the GeoJSON declares {declared}.",
            code="crs_conflict",
        )
    return geometry, stated or declared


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
    dataset_version: str | None = Field(
        None, max_length=200, description="Edition or release, as the provider names it."
    )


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
    synthetic: bool = Field(False, description=SYNTHETIC_HELP)


class AssumptionCreate(RequestModel):
    description: str
    reason: str
    origin: str = Field(description="A role such as 'project architect', not a personal name.")
    value: Quantity | None = None
    confidence: Confidence = Confidence.NOT_STATED
    impact: Impact = Impact.NOT_ASSESSED
    evidence_ids: tuple[str, ...] = Field((), max_length=100)
    synthetic: bool = False


class AssumptionReview(VersionedUpdate):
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
    measurement_point: GeographicPoint | None = Field(None, description="WGS 84.")
    measurement_height: Quantity | None = Field(None, description="Above ground.")
    aggregation_method: str | None = Field(None, max_length=1000)
    uncertainty: Uncertainty = Field(
        UncertaintyNotStated(), description="Of each sample. State temperatures in K."
    )
    quality_notes: str | None = Field(None, max_length=4000)
    transformations: tuple[TransformationStep, ...] = Field((), max_length=100)
    synthetic: bool = Field(False, description=SYNTHETIC_HELP)


SOFTWARE = f"wanger-greensite {__version__}"


def _encoding_finding(encoding: str) -> tuple[ImportFinding, ...]:
    if encoding == "UTF-8":
        return ()
    text = f"The file is not UTF-8. It was read as {encoding}, which affects names of places only."
    return (ImportFinding(FindingCode.LEGACY_ENCODING, text),)


class ClimateFile(RequestModel):
    """A climate file and how its content is known. The original is stored with the project."""

    content: str | None = Field(None, description="The text of the file.")
    content_base64: str | None = Field(
        None, description="The exact bytes of the file. Use this or the text, not both."
    )
    file_name: str | None = Field(None, max_length=255, pattern=r"^[^/\\\x00-\x1f]+$")
    allow_repeated: bool = Field(
        False, description="Store series again that the site already has with the same samples."
    )
    classification: Classification
    evidence_ids: tuple[str, ...] = Field(min_length=1, max_length=100)
    quality_notes: str | None = Field(None, max_length=4000)
    synthetic: bool = Field(False, description=SYNTHETIC_HELP)

    def data(self) -> bytes:
        if (self.content is None) == (self.content_base64 is None):
            raise InvalidValueError("State the file either as text or as Base64.")
        if self.content is not None:
            return self.content.encode()
        assert self.content_base64 is not None
        try:
            return base64.b64decode(self.content_base64, validate=True)
        except ValueError as error:
            raise InvalidValueError("The file is not valid Base64.") from error

    def step(self, text: str, data: bytes) -> TransformationStep:
        digest = hashlib.sha256(data).hexdigest()
        return TransformationStep(f"{text}. SHA-256 of the file: {digest}", software=SOFTWARE)

    def options(self, *names: str) -> tuple[str, ...]:
        """Describe the choices that a repeated import needs."""
        return tuple(f"{n}={getattr(self, n)}" for n in names if getattr(self, n) is not None)


class EpwImport(ClimateFile):
    variables: tuple[ClimateVariable, ...] = Field(EPW_VARIABLES, min_length=1, max_length=9)
    daily_means: bool = Field(
        True, description="Also store daily mean temperatures, which degree days need."
    )
    nominal_year: int | None = Field(
        None, ge=1901, le=2098, description="Labels the hours of a typical year."
    )

    def read(self) -> ReadFile:
        data = self.data()
        text, encoding = decode_text(data)
        file = read_epw(
            text,
            self.variables,
            daily_means=self.daily_means,
            nominal_year=self.nominal_year,
        )
        direct = (Classification.MEASURED, Classification.OBSERVED)
        if file.typical_year and self.classification in direct:
            raise InvalidValueError(
                "A typical year is composed from several years, so it is not a measurement "
                "of the stated period.",
                hint="Classify it as modelled or estimated.",
            )
        origin = self.step(f"Read from an EPW file. Source stated there: {file.source}", data)
        records = tuple(
            {
                "name": f"{series.name}, {file.place}"[:200],
                "variable": series.variable,
                "statistic": series.statistic,
                "unit": series.unit,
                "start": series.start,
                "interval_minutes": series.interval_minutes,
                "values": series.values,
                "classification": self.classification,
                "evidence_ids": self.evidence_ids,
                "measurement_location": file.place,
                "measurement_point": file.point,
                "aggregation_method": series.note,
                "quality_notes": self.quality_notes,
                "synthetic": self.synthetic,
                "transformations": (origin,),
            }
            for series in file.series
        )
        return ReadFile(
            data=data,
            format=FileFormat.EPW,
            encoding=encoding,
            software=SOFTWARE,
            rows_read=file.rows_read,
            series=records,
            columns=tuple(series.column for series in file.series),
            findings=(*file.findings, *_encoding_finding(encoding)),
            options=(
                f"variables={','.join(self.variables)}",
                *self.options("daily_means", "nominal_year"),
            ),
            file_name=self.file_name,
        )


class CsvImport(ClimateFile):
    time_column: str
    value_column: str
    utc_offset: str | None = Field(
        None, pattern=r"^[+-](0\d|1[0-4]):[0-5]\d$", description="If the times state none."
    )
    name: str
    variable: ClimateVariable
    statistic: SampleStatistic
    unit: Unit
    measurement_location: str
    measurement_point: GeographicPoint | None = Field(None, description="WGS 84.")
    measurement_height: Quantity | None = Field(None, description="Above ground.")
    aggregation_method: str | None = Field(None, max_length=1000)
    uncertainty: Uncertainty = UncertaintyNotStated()

    def read(self) -> ReadFile:
        data = self.data()
        content, encoding = decode_text(data)
        zone = None
        if self.utc_offset:
            offset = datetime.strptime(self.utc_offset, "%z").utcoffset()
            assert offset is not None
            zone = timezone(offset)
        samples = read_csv_samples(content, self.time_column, self.value_column, zone)
        text = f"Read column '{self.value_column}' of a CSV file"
        findings = _encoding_finding(encoding)
        if samples.added_gaps:
            text += f". {samples.added_gaps} absent times became missing samples"
            note = (
                f"{samples.added_gaps} times are absent in the file. They became missing samples."
            )
            findings += (ImportFinding(FindingCode.ABSENT_TIMES, note),)
        source = {*ClimateFile.model_fields, "time_column", "value_column", "utc_offset"}
        kept = {"classification", "evidence_ids", "quality_notes", "synthetic"}
        record = {
            **{k: v for k, v in self.fields().items() if k not in source - kept},
            "start": samples.start,
            "interval_minutes": samples.interval_minutes,
            "values": samples.values,
            "transformations": (self.step(text, data),),
        }
        return ReadFile(
            data=data,
            format=FileFormat.CSV,
            encoding=encoding,
            software=SOFTWARE,
            rows_read=samples.rows_read,
            series=(record,),
            columns=(self.value_column,),
            findings=findings,
            options=self.options("time_column", "value_column", "utc_offset"),
            file_name=self.file_name,
        )


class ScenarioCreate(RequestModel):
    name: str
    parameters: tuple[ScenarioParameter, ...]
    description: str | None = Field(None, max_length=4000)
    building_use: str | None = Field(None, max_length=200)
    synthetic: bool = False


class AnalysisRequest(RequestModel):
    method_ids: list[str] | None = Field(None, min_length=1, max_length=50)
    scenario_id: str | None = None
    instant: datetime | None = Field(None, description="With a UTC offset.")
    local_instant: datetime | None = Field(
        None,
        description="A clock time at the site, without an offset. A time that a clock change "
        "skipped or repeated is refused.",
    )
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


class Ready(BaseModel):
    ready: bool
