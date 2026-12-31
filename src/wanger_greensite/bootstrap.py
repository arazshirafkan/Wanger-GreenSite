"""Composition root: connects use cases to concrete adapters."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import partial
from uuid import uuid4

import sqlalchemy as sa

from wanger_greensite.adapters.geospatial import PyprojGeospatialProcessor
from wanger_greensite.analysis.contracts import AnalysisEngine
from wanger_greensite.analysis.registry import UNSUPPORTED_ANALYSES, default_engines
from wanger_greensite.application.analysis import AnalysisService
from wanger_greensite.application.climate_import import ClimateImportService
from wanger_greensite.application.comparison import ComparisonService
from wanger_greensite.application.context import Context
from wanger_greensite.application.decision_support import DecisionSupportService
from wanger_greensite.application.records import ProjectService, SiteService
from wanger_greensite.application.reports import ReportService
from wanger_greensite.application.transfer import TransferService
from wanger_greensite.infrastructure.database import SqlUnitOfWork, create_engine, migrate
from wanger_greensite.infrastructure.settings import Settings


@dataclass(frozen=True, slots=True)
class Services:
    engine: sa.Engine
    projects: ProjectService
    sites: SiteService
    climate_files: ClimateImportService
    analysis: AnalysisService
    comparison: ComparisonService
    decisions: DecisionSupportService
    reports: ReportService
    transfer: TransferService


def build_services(
    settings: Settings,
    *,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    new_id: Callable[[], str] = lambda: uuid4().hex,
    engines: tuple[AnalysisEngine, ...] | None = None,
) -> Services:
    database = create_engine(settings.database_url)
    migrate(database)
    context = Context(partial(SqlUnitOfWork, database), clock, new_id)
    geospatial = PyprojGeospatialProcessor()
    analysis = AnalysisService(
        context, geospatial, engines or default_engines(), UNSUPPORTED_ANALYSES
    )
    methods = analysis.methods()
    return Services(
        engine=database,
        projects=ProjectService(context),
        sites=SiteService(context, geospatial),
        climate_files=ClimateImportService(context),
        analysis=analysis,
        comparison=ComparisonService(context, methods),
        decisions=DecisionSupportService(context, methods),
        reports=ReportService(context, geospatial, methods, UNSUPPORTED_ANALYSES),
        transfer=TransferService(context, geospatial),
    )
