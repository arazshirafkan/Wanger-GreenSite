"""Use case that assembles a site report."""

from dataclasses import dataclass

from wanger_greensite.application.comparison import build_comparison
from wanger_greensite.application.context import Context, software_versions
from wanger_greensite.application.decision_support import assess_data, build_findings
from wanger_greensite.application.snapshot import SiteSnapshot, load_snapshot
from wanger_greensite.domain.analysis import (
    AnalysisMethod,
    AnalysisRun,
    Currency,
    MethodExecution,
    RunStatus,
)
from wanger_greensite.domain.entities import ClimateSeries
from wanger_greensite.ports.geospatial import GeospatialProcessor
from wanger_greensite.reporting.model import (
    REPORT_SCHEMA_VERSION,
    ClimateSeriesSummary,
    SiteReport,
    UnsupportedAnalysis,
)

GENERAL_LIMITATIONS = (
    "This report supports early screening. It is not a survey, engineering design, legal "
    "opinion, or approval.",
    "Confidence levels are qualitative judgements, not probabilities.",
    "Each result states its uncertainty, or why the input uncertainty was not carried through.",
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
            s = load_snapshot(uow, site_id, self.methods, self.context.geometry_software)
        shown = s.history.with_results(Currency.CURRENT, Currency.STALE)
        analysed = [x for x in s.scenarios if any(run.scenario_id == x.id for run, _, _ in shown)]
        return SiteReport(
            schema_version=REPORT_SCHEMA_VERSION,
            generated_at=self.context.clock(),
            software=software_versions(self.geospatial),
            language="en",
            contains_synthetic_data=s.contains_synthetic_data,
            complete=not s.invalid_records,
            warnings=_warnings(s),
            invalid_records=s.invalid_records,
            project=s.project,
            site=s.site,
            boundary=s.boundary,
            evidence=s.evidence,
            observations=s.observations,
            assumptions=s.assumptions,
            climate_series=tuple(map(_summarize, s.climate_series)),
            climate_imports=s.climate_imports,
            scenarios=s.scenarios,
            data_assessment=assess_data(s, self.methods),
            methods=self.methods,
            analysis_history=s.history.states,
            runs=_relevant_runs(s, {run.id for run, _, _ in shown}),
            comparison=build_comparison(s, analysed) if len(analysed) > 1 else None,
            decision_support=build_findings(s, self.methods),
            decisions=s.decisions,
            unsupported_analyses=tuple(
                UnsupportedAnalysis(k, v) for k, v in self.unsupported.items()
            ),
            limitations=GENERAL_LIMITATIONS,
        )


def _relevant_runs(s: SiteSnapshot, shown: set[str]) -> tuple[AnalysisRun, ...]:
    newest = {run.scenario_id: run.id for run in s.runs}
    return tuple(run for run in s.runs if run.id in shown or newest[run.scenario_id] == run.id)


def _warnings(s: SiteSnapshot) -> tuple[str, ...]:
    warnings = [
        f"{r.record_type} {r.id} is stored but invalid. The report leaves it out: {r.reason}"
        for r in s.invalid_records
    ]
    stale = s.history.with_results(Currency.STALE)
    if stale:
        methods = ", ".join(sorted({e.method_id for _, e, _ in stale}))
        warnings.append(f"Results of these methods are outdated: {methods}.")
    failed = [e.method_id for _, e, _ in s.history.latest_without_results() if _failed(e)]
    if failed:
        warnings.append(f"These methods failed and have no result: {', '.join(failed)}.")
    if any(state.status is RunStatus.RUNNING for state in s.history.states):
        warnings.append("At least one analysis run did not finish.")
    if s.project.imported_at:
        warnings.append(
            "The project was imported. Its stored analysis results were not calculated again."
        )
    return tuple(warnings)


def _failed(execution: MethodExecution) -> bool:
    return execution.status is RunStatus.FAILED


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
        measurement_point=series.measurement_point,
        measurement_height=series.measurement_height,
        aggregation_method=series.aggregation_method,
        uncertainty=series.uncertainty,
        quality_notes=series.quality_notes,
        transformations=series.transformations,
        synthetic=series.synthetic,
    )
