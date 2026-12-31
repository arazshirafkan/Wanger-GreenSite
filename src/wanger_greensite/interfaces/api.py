"""Versioned HTTP API for local use. It has no authentication."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

from fastapi import APIRouter, FastAPI, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from wanger_greensite import __version__
from wanger_greensite.adapters.geojson import boundary_feature
from wanger_greensite.analysis.solar import FIRST_YEAR, LAST_YEAR
from wanger_greensite.bootstrap import Services, build_services
from wanger_greensite.domain.analysis import AnalysisParameters, ExecutionState, SunPaths
from wanger_greensite.domain.comparison import (
    Criterion,
    DataAssessment,
    DecisionSupport,
    ScenarioComparison,
)
from wanger_greensite.domain.errors import (
    ConflictError,
    DomainError,
    InvalidRecordError,
    NotFoundError,
)
from wanger_greensite.domain.geometry import (
    BoundaryVerification,
)
from wanger_greensite.infrastructure.database import is_ready
from wanger_greensite.infrastructure.settings import Settings, load_settings
from wanger_greensite.interfaces import schemas, views
from wanger_greensite.interfaces.demo import create_demo
from wanger_greensite.interfaces.web import add_web
from wanger_greensite.reporting.markdown import Language, render_markdown
from wanger_greensite.reporting.model import ProjectExport, SiteReport, UnsupportedAnalysis
from wanger_greensite.shared.serialization import to_jsonable

logger = logging.getLogger(__name__)

LOCAL_HOSTS = ["127.0.0.1", "localhost"]

Limit = Annotated[int, Query(ge=1, le=200)]
Id = Annotated[str, Path(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]


class OriginMiddleware:
    """Refuses changes that a page of another website asks for through this browser."""

    def __init__(self, app: ASGIApp, allowed: tuple[str, ...]) -> None:
        self.app = app
        self.allowed = allowed

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope["method"] not in ("GET", "HEAD", "OPTIONS"):
            headers = dict(scope["headers"])
            origin = headers.get(b"origin", b"").decode("latin-1")
            own = f"{scope['scheme']}://{headers.get(b'host', b'').decode('latin-1')}"
            if origin and origin != own and origin not in self.allowed:
                await _error(403, "foreign_origin", "Another website may not change records.")(
                    scope, receive, send
                )
                return
        await self.app(scope, receive, send)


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
        docs_url="/docs" if settings.api_docs else None,
        redoc_url=None,
    )
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_request_bytes)
    app.add_middleware(OriginMiddleware, allowed=settings.cors_origins)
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
    add_web(app)
    return app


def _add_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    def domain_error(_: Request, error: DomainError) -> Response:
        statuses = {NotFoundError: 404, ConflictError: 409, InvalidRecordError: 500}
        status = next((code for kind, code in statuses.items() if isinstance(error, kind)), 422)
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
        code: {"model": schemas.ErrorResponse, "description": text}
        # Stated here because the standard texts differ between Python versions.
        for code, text in (
            (404, "No such record"),
            (409, "The records conflict, or the database is busy"),
            (413, "The body is too large"),
            (422, "A value is not valid"),
        )
    }
    r = APIRouter(responses=errors)

    @r.get("/health", tags=["system"])
    def health() -> schemas.Health:
        """Tell that the process answers."""
        return schemas.Health(status="ok", version=__version__)

    @r.get(
        "/ready",
        tags=["system"],
        responses={503: {"model": schemas.Ready, "description": "Not ready"}},
    )
    def ready(response: Response) -> schemas.Ready:
        """Tell whether the database answers and has the newest schema."""
        state = is_ready(s.engine)
        response.status_code = 200 if state else 503
        return schemas.Ready(ready=state)

    @r.post("/projects", status_code=201, tags=["projects"])
    def create_project(body: schemas.ProjectCreate) -> views.ProjectView:
        return views.ProjectView.of(s.projects.create(body.fields()))

    @r.get("/projects", tags=["projects"])
    def list_projects(limit: Limit = 50, offset: Offset = 0) -> views.PageView[views.ProjectView]:
        return views.page_of(
            views.ProjectView, s.projects.list_projects(limit=limit, offset=offset)
        )

    @r.get("/projects/{project_id}", tags=["projects"])
    def get_project(project_id: Id) -> views.ProjectView:
        return views.ProjectView.of(s.projects.get(project_id))

    @r.patch("/projects/{project_id}", tags=["projects"])
    def update_project(project_id: Id, body: schemas.ProjectUpdate) -> views.ProjectView:
        return views.ProjectView.of(
            s.projects.update(project_id, body.supplied(), body.expected_version)
        )

    @r.delete("/projects/{project_id}", status_code=204, tags=["projects"])
    def delete_project(project_id: Id, confirm_name: str) -> None:
        """Permanently delete a project and all of its records.

        ``confirm_name`` must equal the project name. This cannot be undone.
        """
        s.projects.delete(project_id, confirm_name)

    @r.post("/projects/import", status_code=201, tags=["projects"])
    def import_project(body: schemas.ExportDocument) -> views.ProjectView:
        """Import a document from the project export. It keeps its identifiers."""
        return views.ProjectView.of(s.transfer.import_project(body))

    @r.post("/projects/demo", status_code=201, tags=["projects"])
    def create_demo_project() -> views.SiteView:
        """Add an example project. All of its data is SYNTHETIC. Returns its site."""
        return views.SiteView.of(s.sites.get(create_demo(s)))

    @r.get("/projects/{project_id}/export", tags=["reports"])
    def export_project(project_id: Id) -> ProjectExport:
        return s.transfer.export_project(project_id)

    @r.post("/projects/{project_id}/evidence", status_code=201, tags=["evidence"])
    def register_evidence(project_id: Id, body: schemas.EvidenceCreate) -> views.EvidenceView:
        return views.EvidenceView.of(s.projects.register_evidence(project_id, body.fields()))

    @r.get("/projects/{project_id}/evidence", tags=["evidence"])
    def list_evidence(
        project_id: Id, limit: Limit = 50, offset: Offset = 0
    ) -> views.PageView[views.EvidenceView]:
        return views.page_of(
            views.EvidenceView, s.projects.list_evidence(project_id, limit=limit, offset=offset)
        )

    @r.post("/projects/{project_id}/decisions", status_code=201, tags=["decisions"])
    def record_decision(project_id: Id, body: schemas.DecisionCreate) -> views.DecisionView:
        return views.DecisionView.of(s.projects.record_decision(project_id, body.fields()))

    @r.get("/projects/{project_id}/decisions", tags=["decisions"])
    def list_decisions(
        project_id: Id, limit: Limit = 50, offset: Offset = 0
    ) -> views.PageView[views.DecisionView]:
        return views.page_of(
            views.DecisionView, s.projects.list_decisions(project_id, limit=limit, offset=offset)
        )

    @r.post("/projects/{project_id}/sites", status_code=201, tags=["sites"])
    def register_site(project_id: Id, body: schemas.SiteCreate) -> views.SiteView:
        return views.SiteView.of(s.sites.register(project_id, body.fields()))

    @r.get("/projects/{project_id}/sites", tags=["sites"])
    def list_sites(
        project_id: Id, limit: Limit = 50, offset: Offset = 0
    ) -> views.PageView[views.SiteView]:
        return views.page_of(
            views.SiteView, s.sites.list_sites(project_id, limit=limit, offset=offset)
        )

    @r.get("/sites/{site_id}", tags=["sites"])
    def get_site(site_id: Id) -> views.SiteView:
        return views.SiteView.of(s.sites.get(site_id))

    @r.patch("/sites/{site_id}", tags=["sites"])
    def update_site(site_id: Id, body: schemas.SiteUpdate) -> views.SiteView:
        return views.SiteView.of(s.sites.update(site_id, body.supplied(), body.expected_version))

    @r.post("/boundaries/validate", tags=["boundaries"])
    def validate_boundary(body: schemas.BoundaryInput) -> BoundaryVerification:
        return s.sites.validate_boundary(*schemas.read_boundary(body))

    @r.post("/sites/{site_id}/boundaries", status_code=201, tags=["boundaries"])
    def set_boundary(site_id: Id, body: schemas.BoundaryCreate) -> views.BoundaryView:
        geometry, crs = schemas.read_boundary(body)
        return views.BoundaryView.of(
            s.sites.set_boundary(
                site_id,
                geometry,
                crs,
                body.classification,
                body.evidence_ids,
                body.position_uncertainty,
                body.synthetic,
            )
        )

    @r.get("/sites/{site_id}/boundaries", tags=["boundaries"])
    def list_boundaries(
        site_id: Id, limit: Limit = 50, offset: Offset = 0
    ) -> views.PageView[views.BoundaryView]:
        return views.page_of(
            views.BoundaryView, s.sites.list_boundaries(site_id, limit=limit, offset=offset)
        )

    @r.get("/sites/{site_id}/boundary.geojson", tags=["boundaries"])
    def export_boundary(
        site_id: Id,
        accept_accuracy_m: Annotated[float | None, Query(gt=0, le=100)] = None,
    ) -> dict[str, Any]:
        """Return the current boundary in WGS 84, as RFC 7946 requires.

        Some datums need grid files that are not installed. ``accept_accuracy_m``
        then allows another operation with a stated accuracy within this limit.
        """
        return boundary_feature(*s.sites.boundary_in_wgs84(site_id, accept_accuracy_m))

    @r.post("/sites/{site_id}/observations", status_code=201, tags=["evidence"])
    def register_observation(site_id: Id, body: schemas.ObservationCreate) -> views.ObservationView:
        return views.ObservationView.of(s.sites.register_observation(site_id, body.fields()))

    @r.get("/sites/{site_id}/observations", tags=["evidence"])
    def list_observations(
        site_id: Id, limit: Limit = 50, offset: Offset = 0
    ) -> views.PageView[views.ObservationView]:
        return views.page_of(
            views.ObservationView, s.sites.list_observations(site_id, limit=limit, offset=offset)
        )

    @r.post("/sites/{site_id}/assumptions", status_code=201, tags=["evidence"])
    def register_assumption(site_id: Id, body: schemas.AssumptionCreate) -> views.AssumptionView:
        return views.AssumptionView.of(s.sites.register_assumption(site_id, body.fields()))

    @r.get("/sites/{site_id}/assumptions", tags=["evidence"])
    def list_assumptions(
        site_id: Id, limit: Limit = 50, offset: Offset = 0
    ) -> views.PageView[views.AssumptionView]:
        return views.page_of(
            views.AssumptionView, s.sites.list_assumptions(site_id, limit=limit, offset=offset)
        )

    @r.post("/assumptions/{assumption_id}/review", tags=["evidence"])
    def review_assumption(
        assumption_id: Id, body: schemas.AssumptionReview
    ) -> views.AssumptionView:
        return views.AssumptionView.of(
            s.sites.review_assumption(assumption_id, body.status, body.note, body.expected_version)
        )

    @r.post("/sites/{site_id}/climate-series", status_code=201, tags=["evidence"])
    def register_climate(site_id: Id, body: schemas.ClimateSeriesCreate) -> views.ClimateSeriesView:
        return views.ClimateSeriesView.of(s.sites.register_climate_series(site_id, body.fields()))

    def store_file(
        site_id: str, body: schemas.EpwImport | schemas.CsvImport
    ) -> views.ImportOutcomeView:
        stored = s.climate_files.store(site_id, body.read(), allow_repeated=body.allow_repeated)
        return views.ImportOutcomeView.model_validate(stored)

    @r.post("/sites/{site_id}/climate-files/epw", status_code=201, tags=["evidence"])
    def import_epw(site_id: Id, body: schemas.EpwImport) -> views.ImportOutcomeView:
        """Store an EnergyPlus weather file, its series, and a record of the import, or nothing."""
        return store_file(site_id, body)

    @r.post("/sites/{site_id}/climate-files/csv", status_code=201, tags=["evidence"])
    def import_csv(site_id: Id, body: schemas.CsvImport) -> views.ImportOutcomeView:
        """Store a table and one of its columns. It needs a header line and ISO 8601 times."""
        return store_file(site_id, body)

    @r.get("/sites/{site_id}/climate-imports", tags=["evidence"])
    def list_climate_imports(
        site_id: Id, limit: Limit = 50, offset: Offset = 0
    ) -> views.PageView[views.ClimateImportView]:
        return views.page_of(
            views.ClimateImportView,
            s.climate_files.list_imports(site_id, limit=limit, offset=offset),
        )

    @r.get(
        "/climate-imports/{import_id}/file",
        tags=["evidence"],
        response_class=Response,
        responses={200: {"content": {"application/octet-stream": {}}}},
    )
    def climate_file(import_id: Id) -> Response:
        """Return the imported file, byte by byte, after checking its SHA-256."""
        record, data = s.climate_files.original(import_id)
        name = f"climate-{record.sha256[:12]}.{record.format}"
        return Response(
            data,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{name}"',
                "X-Content-Type-Options": "nosniff",
            },
        )

    @r.get("/sites/{site_id}/climate-series", tags=["evidence"])
    def list_climate(
        site_id: Id, limit: Limit = 10, offset: Offset = 0
    ) -> views.PageView[views.ClimateSeriesView]:
        return views.page_of(
            views.ClimateSeriesView,
            s.sites.list_climate_series(site_id, limit=limit, offset=offset),
        )

    @r.get("/analysis-methods", tags=["analysis"])
    def list_methods() -> list[views.MethodView]:
        return [views.MethodView.of(method) for method in s.analysis.methods()]

    @r.get("/unsupported-analyses", tags=["analysis"])
    def list_unsupported() -> list[UnsupportedAnalysis]:
        """Analyses that are not offered, each with the reason."""
        return [UnsupportedAnalysis(k, v) for k, v in s.analysis.unsupported.items()]

    @r.post("/sites/{site_id}/analyses", status_code=201, tags=["analysis"])
    def run_analysis(site_id: Id, body: schemas.AnalysisRequest) -> views.RunView:
        return views.RunView.of(
            s.analysis.run(
                site_id,
                method_ids=body.method_ids,
                scenario_id=body.scenario_id,
                parameters=AnalysisParameters(
                    body.instant, body.day, body.heating_base, body.cooling_base
                ),
                local_instant=body.local_instant,
            )
        )

    @r.get("/sites/{site_id}/analyses", tags=["analysis"])
    def list_analyses(
        site_id: Id, limit: Limit = 20, offset: Offset = 0
    ) -> views.PageView[views.RunView]:
        return views.page_of(
            views.RunView, s.analysis.list_runs(site_id, limit=limit, offset=offset)
        )

    @r.get("/sites/{site_id}/sun-paths", tags=["analysis"])
    def sun_paths(
        site_id: Id, year: Annotated[int, Query(ge=FIRST_YEAR, le=LAST_YEAR)]
    ) -> SunPaths:
        """Return the path of the sun on the 21st of March, June, and December."""
        return s.analysis.sun_paths(site_id, year)

    @r.get("/sites/{site_id}/analysis-history", tags=["analysis"])
    def analysis_history(site_id: Id) -> tuple[ExecutionState, ...]:
        """Return every execution, oldest first, and whether its results are still valid."""
        return s.analysis.history(site_id)

    @r.get("/analyses/{run_id}", tags=["analysis"])
    def get_analysis(run_id: Id) -> views.RunView:
        return views.RunView.of(s.analysis.get(run_id))

    @r.get("/sites/{site_id}/data-assessment", tags=["decisions"])
    def assess_data(site_id: Id) -> DataAssessment:
        return s.decisions.assess(site_id)

    @r.get("/sites/{site_id}/decision-support", tags=["decisions"])
    def decision_support(site_id: Id) -> DecisionSupport:
        return s.decisions.advise(site_id)

    @r.post("/sites/{site_id}/scenarios", status_code=201, tags=["scenarios"])
    def create_scenario(site_id: Id, body: schemas.ScenarioCreate) -> views.ScenarioView:
        return views.ScenarioView.of(s.sites.create_scenario(site_id, body.fields()))

    @r.get("/sites/{site_id}/scenarios", tags=["scenarios"])
    def list_scenarios(
        site_id: Id, limit: Limit = 50, offset: Offset = 0
    ) -> views.PageView[views.ScenarioView]:
        return views.page_of(
            views.ScenarioView, s.sites.list_scenarios(site_id, limit=limit, offset=offset)
        )

    @r.get("/scenarios/{scenario_id}", tags=["scenarios"])
    def get_scenario(scenario_id: Id) -> views.ScenarioView:
        return views.ScenarioView.of(s.sites.get_scenario(scenario_id))

    @r.post("/sites/{site_id}/scenario-comparisons", tags=["scenarios"])
    def compare(site_id: Id, body: schemas.ComparisonRequest) -> ScenarioComparison:
        criteria = [Criterion(**c.fields()) for c in body.criteria]
        return s.comparison.compare(site_id, body.scenario_ids, criteria)

    @r.get("/sites/{site_id}/report", tags=["reports"], response_model=SiteReport)
    def report(
        site_id: Id, format: Literal["json", "markdown"] = "json", language: Language = "en"
    ) -> Response:
        """The language applies to the Markdown report. The JSON report is in English."""
        document = s.reports.site_report(site_id)
        if format == "markdown":
            return PlainTextResponse(
                render_markdown(document, language), media_type="text/markdown"
            )
        return JSONResponse(to_jsonable(document))

    return r
