"""Use cases that assemble a site report or a full project export."""

from dataclasses import dataclass
from importlib.metadata import version

from wanger_greensite.application.comparison import build_comparison
from wanger_greensite.application.context import Context
from wanger_greensite.application.decision_support import assess_data, build_findings
from wanger_greensite.application.snapshot import SiteSnapshot, load_snapshot
from wanger_greensite.domain.analysis import AnalysisMethod
from wanger_greensite.domain.entities import ClimateSeries
from wanger_greensite.domain.geometry import SoftwareVersion
from wanger_greensite.domain.quality import Classification
from wanger_greensite.ports.geospatial import GeospatialProcessor
from wanger_greensite.reporting.model import (
    REPORT_SCHEMA_VERSION,
    ClimateSeriesSummary,
    ProjectExport,
    SiteExport,
    SiteReport,
    UnsupportedAnalysis,
)

GENERAL_LIMITATIONS = (
    "This report supports early screening. It is not a survey, engineering design, legal "
    "opinion, or approval.",
    "Confidence levels are qualitative judgements, not probabilities.",
    "Input uncertainty is recorded but not propagated into calculated results.",
    "Sources are recorded as supplied. GreenSite has not checked their content or licenses.",
)


@dataclass(frozen=True, slots=True)
class ReportService:
    context: Context
    geospatial: GeospatialProcessor
    methods: tuple[AnalysisMethod, ...]
    unsupported: dict[str, str]

    def site_report(self, site_id: str) -> SiteReport:
        with self.context.unit_of_work() as uow:
            s = load_snapshot(uow, site_id)
        analysed = [scenario for scenario in s.scenarios if scenario.id in s.runs]
        return SiteReport(
            schema_version=REPORT_SCHEMA_VERSION,
            generated_at=self.context.clock(),
            software=self._software(),
            language="en",
            contains_synthetic_data=_contains_synthetic(s),
            project=s.project,
            site=s.site,
            boundary=s.boundary,
            evidence=s.evidence,
            observations=s.observations,
            assumptions=s.assumptions,
            climate_series=tuple(map(_summarize, s.climate_series)),
            scenarios=s.scenarios,
            data_assessment=assess_data(s, self.methods),
            methods=self.methods,
            runs=tuple(s.runs.values()),
            comparison=build_comparison(
                site_id, analysed, s.runs, (), s.boundary.id if s.boundary else None
            )
            if len(analysed) > 1
            else None,
            decision_support=build_findings(s, self.methods),
            decisions=s.decisions,
            unsupported_analyses=tuple(
                UnsupportedAnalysis(k, v) for k, v in self.unsupported.items()
            ),
            limitations=GENERAL_LIMITATIONS,
        )

    def project_export(self, project_id: str) -> ProjectExport:
        with self.context.unit_of_work() as uow:
            return ProjectExport(
                schema_version=REPORT_SCHEMA_VERSION,
                exported_at=self.context.clock(),
                software=self._software(),
                project=uow.projects.get(project_id),
                evidence=tuple(uow.evidence.list(project_id)),
                decisions=tuple(uow.decisions.list(project_id)),
                sites=tuple(
                    SiteExport(
                        site=site,
                        boundaries=tuple(uow.boundaries.list(site.id)),
                        observations=tuple(uow.observations.list(site.id)),
                        assumptions=tuple(uow.assumptions.list(site.id)),
                        climate_series=tuple(uow.climate_series.list(site.id)),
                        scenarios=tuple(uow.scenarios.list(site.id)),
                        analysis_runs=tuple(uow.runs.list(site.id)),
                    )
                    for site in uow.sites.list(project_id)
                ),
            )

    def _software(self) -> tuple[SoftwareVersion, ...]:
        return (
            SoftwareVersion("wanger-greensite", version("wanger-greensite")),
            *self.geospatial.software(),
        )


def _contains_synthetic(s: SiteSnapshot) -> bool:
    classifications = {o.classification for o in s.observations}
    classifications |= {c.classification for c in s.climate_series}
    if s.boundary:
        classifications.add(s.boundary.classification)
    return Classification.SYNTHETIC in classifications or any(e.synthetic for e in s.evidence)


def _summarize(series: ClimateSeries) -> ClimateSeriesSummary:
    return ClimateSeriesSummary(
        id=series.id,
        name=series.name,
        variable=series.variable,
        statistic=series.statistic,
        unit=series.unit,
        start=series.start,
        end=series.end,
        interval_minutes=series.interval_minutes,
        sample_count=len(series.values),
        completeness=series.completeness,
        measurement_location=series.measurement_location,
        classification=series.classification,
        evidence_ids=series.evidence_ids,
    )
