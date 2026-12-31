"""Versioned HTTP API for local use. It has no authentication."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

from fastapi import APIRouter, FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from wanger_greensite import __version__
from wanger_greensite.adapters.geojson import parse_geojson, to_geojson
from wanger_greensite.bootstrap import Services, build_services
from wanger_greensite.domain.analysis import AnalysisMethod, AnalysisParameters, AnalysisRun
from wanger_greensite.domain.comparison import (
    Criterion,
    DataAssessment,
    DecisionSupport,
    ScenarioComparison,
)
from wanger_greensite.domain.entities import (
    Assumption,
    ClimateSeries,
    DecisionRecord,
    Evidence,
    Observation,
    Project,
    Scenario,
    Site,
    SiteBoundary,
)
from wanger_greensite.domain.errors import ConflictError, CrsError, DomainError, NotFoundError
from wanger_greensite.domain.geometry import (
    BoundaryGeometry,
    BoundaryVerification,
    CoordinateReference,
)
from wanger_greensite.infrastructure.settings import Settings, load_settings
from wanger_greensite.interfaces import schemas
from wanger_greensite.reporting.markdown import render_markdown
from wanger_greensite.reporting.model import ProjectExport, SiteReport
from wanger_greensite.shared.serialization import to_jsonable

logger = logging.getLogger(__name__)

LOCAL_HOSTS = ["127.0.0.1", "localhost"]

Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]


class BodyLimitMiddleware:
    """Stops reading a request body once it exceeds the limit."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        declared = dict(scope["headers"]).get(b"content-length", b"0")
        received = 0

        async def limited() -> Message:
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > self.max_bytes:
                raise HTTPException(413)
            return message

        if declared.isdigit() and int(declared) > self.max_bytes:
            await _error(413, "request_too_large", "The request body is too large.")(
                scope, receive, send
            )
            return
        await self.app(scope, limited, send)


def _error(
    status: int,
    code: str,
    message: str,
    hint: str | None = None,
    fields: list[dict[str, str]] | None = None,
) -> JSONResponse:
    detail = schemas.ErrorDetail(code=code, message=message, hint=hint, fields=fields or [])
    return JSONResponse(schemas.ErrorResponse(error=detail).model_dump(), status)


def _read_boundary(
    body: schemas.BoundaryInput,
) -> tuple[BoundaryGeometry, CoordinateReference | None]:
    geometry, declared = parse_geojson(body.geojson)
    stated = CoordinateReference.parse(body.crs) if body.crs is not None else None
    if stated and declared and stated != declared:
        raise CrsError(
            f"The request states {stated}, but the GeoJSON declares {declared}.",
            code="crs_conflict",
        )
    return geometry, stated or declared


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    settings = settings or load_settings()
    services = services or build_services(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        services.engine.dispose()

    app = FastAPI(
        title="Wanger GreenSite",
        version=__version__,
        description="Evidence-driven site feasibility. Decision support, not certification.",
        lifespan=lifespan,
    )
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["GET", "POST", "PATCH"],
            allow_headers=["Content-Type"],
        )
    _add_error_handlers(app)
    app.include_router(_routes(services), prefix="/api/v1")
    return app


def _add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    def domain_error(_: Request, error: DomainError) -> Response:
        status = {NotFoundError: 404, ConflictError: 409}.get(type(error), 422)
        return _error(status, error.code, error.message, error.hint)

    @app.exception_handler(RequestValidationError)
    def request_error(_: Request, error: RequestValidationError) -> Response:
        # The rejected input is left out: it may be private or very large.
        fields = [
            {"field": ".".join(str(part) for part in e["loc"]), "message": e["msg"]}
            for e in error.errors()[:20]
        ]
        return _error(422, "invalid_request", "The request is not valid.", fields=fields)

    @app.exception_handler(HTTPException)
    def http_error(_: Request, error: HTTPException) -> Response:
        if error.status_code == 413:
            return _error(413, "request_too_large", "The request body is too large.")
        return _error(error.status_code, "http_error", str(error.detail))

    @app.exception_handler(Exception)
    def unexpected_error(_: Request, error: Exception) -> Response:
        logger.error("Unhandled error", exc_info=error)
        return _error(500, "internal_error", "An unexpected error occurred.")


def _routes(s: Services) -> APIRouter:
    errors: dict[int | str, dict[str, Any]] = {
        code: {"model": schemas.ErrorResponse} for code in (404, 409, 413, 422)
    }
    r = APIRouter(responses=errors)

    @r.get("/health", tags=["system"])
    def health() -> schemas.Health:
        return schemas.Health(status="ok", version=__version__)

    @r.post("/projects", status_code=201, tags=["projects"])
    def create_project(body: schemas.ProjectCreate) -> Project:
        return s.projects.create(body.fields())

    @r.get("/projects", tags=["projects"])
    def list_projects(limit: Limit = 50, offset: Offset = 0) -> list[Project]:
        return s.projects.list_projects(limit=limit, offset=offset)

    @r.get("/projects/{project_id}", tags=["projects"])
    def get_project(project_id: str) -> Project:
        return s.projects.get(project_id)

    @r.patch("/projects/{project_id}", tags=["projects"])
    def update_project(project_id: str, body: schemas.ProjectUpdate) -> Project:
        return s.projects.update(project_id, body.supplied())

    @r.get("/projects/{project_id}/export", tags=["reports"])
    def export_project(project_id: str) -> ProjectExport:
        return s.reports.project_export(project_id)

    @r.post("/projects/{project_id}/evidence", status_code=201, tags=["evidence"])
    def register_evidence(project_id: str, body: schemas.EvidenceCreate) -> Evidence:
        return s.projects.register_evidence(project_id, body.fields())

    @r.get("/projects/{project_id}/evidence", tags=["evidence"])
    def list_evidence(project_id: str, limit: Limit = 50, offset: Offset = 0) -> list[Evidence]:
        return s.projects.list_evidence(project_id, limit=limit, offset=offset)

    @r.post("/projects/{project_id}/decisions", status_code=201, tags=["decisions"])
    def record_decision(project_id: str, body: schemas.DecisionCreate) -> DecisionRecord:
        return s.projects.record_decision(project_id, body.fields())

    @r.get("/projects/{project_id}/decisions", tags=["decisions"])
    def list_decisions(
        project_id: str, limit: Limit = 50, offset: Offset = 0
    ) -> list[DecisionRecord]:
        return s.projects.list_decisions(project_id, limit=limit, offset=offset)

    @r.post("/projects/{project_id}/sites", status_code=201, tags=["sites"])
    def register_site(project_id: str, body: schemas.SiteCreate) -> Site:
        return s.sites.register(project_id, body.fields())

    @r.get("/projects/{project_id}/sites", tags=["sites"])
    def list_sites(project_id: str, limit: Limit = 50, offset: Offset = 0) -> list[Site]:
        return s.sites.list_sites(project_id, limit=limit, offset=offset)

    @r.get("/sites/{site_id}", tags=["sites"])
    def get_site(site_id: str) -> Site:
        return s.sites.get(site_id)

    @r.patch("/sites/{site_id}", tags=["sites"])
    def update_site(site_id: str, body: schemas.SiteUpdate) -> Site:
        return s.sites.update(site_id, body.supplied())

    @r.post("/boundaries/validate", tags=["boundaries"])
    def validate_boundary(body: schemas.BoundaryInput) -> BoundaryVerification:
        return s.sites.validate_boundary(*_read_boundary(body))

    @r.post("/sites/{site_id}/boundaries", status_code=201, tags=["boundaries"])
    def set_boundary(site_id: str, body: schemas.BoundaryCreate) -> SiteBoundary:
        geometry, crs = _read_boundary(body)
        return s.sites.set_boundary(site_id, geometry, crs, body.classification, body.evidence_ids)

    @r.get("/sites/{site_id}/boundaries", tags=["boundaries"])
    def list_boundaries(site_id: str, limit: Limit = 50, offset: Offset = 0) -> list[SiteBoundary]:
        return s.sites.list_boundaries(site_id, limit=limit, offset=offset)

    @r.get("/sites/{site_id}/boundary.geojson", tags=["boundaries"])
    def export_boundary(site_id: str) -> dict[str, Any]:
        """Return the current boundary in WGS 84, as RFC 7946 requires."""
        boundary, geometry = s.sites.boundary_in_wgs84(site_id)
        return to_geojson(
            geometry,
            {
                "boundary_id": boundary.id,
                "revision": boundary.revision,
                "source_crs": str(boundary.crs),
                "classification": boundary.classification.value,
            },
        )

    @r.post("/sites/{site_id}/observations", status_code=201, tags=["evidence"])
    def register_observation(site_id: str, body: schemas.ObservationCreate) -> Observation:
        return s.sites.register_observation(site_id, body.fields())

    @r.get("/sites/{site_id}/observations", tags=["evidence"])
    def list_observations(site_id: str, limit: Limit = 50, offset: Offset = 0) -> list[Observation]:
        return s.sites.list_observations(site_id, limit=limit, offset=offset)

    @r.post("/sites/{site_id}/assumptions", status_code=201, tags=["evidence"])
    def register_assumption(site_id: str, body: schemas.AssumptionCreate) -> Assumption:
        return s.sites.register_assumption(site_id, body.fields())

    @r.get("/sites/{site_id}/assumptions", tags=["evidence"])
    def list_assumptions(site_id: str, limit: Limit = 50, offset: Offset = 0) -> list[Assumption]:
        return s.sites.list_assumptions(site_id, limit=limit, offset=offset)

    @r.post("/assumptions/{assumption_id}/review", tags=["evidence"])
    def review_assumption(assumption_id: str, body: schemas.AssumptionReview) -> Assumption:
        return s.sites.review_assumption(assumption_id, body.status, body.note)

    @r.post("/sites/{site_id}/climate-series", status_code=201, tags=["evidence"])
    def register_climate(site_id: str, body: schemas.ClimateSeriesCreate) -> ClimateSeries:
        return s.sites.register_climate_series(site_id, body.fields())

    @r.get("/sites/{site_id}/climate-series", tags=["evidence"])
    def list_climate(site_id: str, limit: Limit = 10, offset: Offset = 0) -> list[ClimateSeries]:
        return s.sites.list_climate_series(site_id, limit=limit, offset=offset)

    @r.get("/analysis-methods", tags=["analysis"])
    def list_methods() -> tuple[AnalysisMethod, ...]:
        return s.analysis.methods()

    @r.post("/sites/{site_id}/analyses", status_code=201, tags=["analysis"])
    def run_analysis(site_id: str, body: schemas.AnalysisRequest) -> AnalysisRun:
        return s.analysis.run(
            site_id,
            method_ids=body.method_ids,
            scenario_id=body.scenario_id,
            parameters=AnalysisParameters(
                body.instant, body.day, body.heating_base, body.cooling_base
            ),
        )

    @r.get("/sites/{site_id}/analyses", tags=["analysis"])
    def list_analyses(site_id: str, limit: Limit = 20, offset: Offset = 0) -> list[AnalysisRun]:
        return s.analysis.list_runs(site_id, limit=limit, offset=offset)

    @r.get("/analyses/{run_id}", tags=["analysis"])
    def get_analysis(run_id: str) -> AnalysisRun:
        return s.analysis.get(run_id)

    @r.get("/sites/{site_id}/data-assessment", tags=["decisions"])
    def assess_data(site_id: str) -> DataAssessment:
        return s.decisions.assess(site_id)

    @r.get("/sites/{site_id}/decision-support", tags=["decisions"])
    def decision_support(site_id: str) -> DecisionSupport:
        return s.decisions.advise(site_id)

    @r.post("/sites/{site_id}/scenarios", status_code=201, tags=["scenarios"])
    def create_scenario(site_id: str, body: schemas.ScenarioCreate) -> Scenario:
        return s.sites.create_scenario(site_id, body.fields())

    @r.get("/sites/{site_id}/scenarios", tags=["scenarios"])
    def list_scenarios(site_id: str, limit: Limit = 50, offset: Offset = 0) -> list[Scenario]:
        return s.sites.list_scenarios(site_id, limit=limit, offset=offset)

    @r.get("/scenarios/{scenario_id}", tags=["scenarios"])
    def get_scenario(scenario_id: str) -> Scenario:
        return s.sites.get_scenario(scenario_id)

    @r.post("/sites/{site_id}/scenario-comparisons", tags=["scenarios"])
    def compare(site_id: str, body: schemas.ComparisonRequest) -> ScenarioComparison:
        criteria = [Criterion(**c.fields()) for c in body.criteria]
        return s.comparison.compare(site_id, body.scenario_ids, criteria)

    @r.get("/sites/{site_id}/report", tags=["reports"], response_model=SiteReport)
    def report(site_id: str, format: Literal["json", "markdown"] = "json") -> Response:
        document = s.reports.site_report(site_id)
        if format == "markdown":
            return PlainTextResponse(render_markdown(document), media_type="text/markdown")
        return JSONResponse(to_jsonable(document))

    return r
