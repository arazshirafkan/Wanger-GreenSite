"""Application workflows on a real (in-memory) database."""

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any

import pytest

from tests.conftest import NOW, UTM32, rectangle
from wanger_greensite.analysis.contracts import AnalysisInputs, IndicatorOutput
from wanger_greensite.analysis.registry import UNSUPPORTED_ANALYSES, default_engines
from wanger_greensite.analysis.site_methods import SolarPositionEngine
from wanger_greensite.bootstrap import Services, build_services
from wanger_greensite.domain.analysis import (
    AnalysisMethod,
    AnalysisParameters,
    AnalysisResult,
    AnalysisRun,
    BlockerCode,
    InputName,
    RunStatus,
)
from wanger_greensite.domain.comparison import Comparability, Criterion, FindingCategory
from wanger_greensite.domain.entities import (
    ClimateVariable,
    Evidence,
    EvidenceType,
    ObservedProperty,
    Project,
    SampleStatistic,
    Scenario,
    ScenarioParameter,
    ScenarioParameterName,
    Site,
)
from wanger_greensite.domain.errors import ConflictError, InvalidValueError, NotFoundError
from wanger_greensite.domain.quality import (
    Classification,
    Confidence,
    FlagCode,
    Impact,
    ReviewStatus,
)
from wanger_greensite.domain.quantities import (
    ExpandedUncertainty,
    Quantity,
    Unit,
    Unknown,
    UnknownReason,
)
from wanger_greensite.infrastructure.settings import Settings
from wanger_greensite.interfaces.demo import create_demo

NOON = AnalysisParameters(instant=datetime(2026, 6, 21, 11, tzinfo=UTC), day=date(2026, 6, 21))
P = ScenarioParameterName


def add_boundary(services: Services, site: Site, width: float = 80, **changes: Any) -> Any:
    options: dict[str, Any] = {
        "geometry": rectangle(500000, 5700000, width, 50),
        "crs": UTM32,
        "classification": Classification.UNKNOWN,
        "evidence_ids": (),
    }
    return services.sites.set_boundary(site.id, **{**options, **changes})


def add_scenario(
    services: Services, site: Site, name: str, *, floors: float = 4, skip: tuple[P, ...] = ()
) -> Scenario:
    values = {
        P.BUILDING_LENGTH: Quantity(20, Unit.METRE),
        P.BUILDING_WIDTH: Quantity(10, Unit.METRE),
        P.FLOOR_COUNT: Quantity(floors, Unit.COUNT),
        P.FLOOR_TO_FLOOR_HEIGHT: Quantity(3, Unit.METRE),
    }
    parameters = tuple(
        ScenarioParameter(k, v, "Synthetic") for k, v in values.items() if k not in skip
    )
    return services.sites.create_scenario(site.id, {"name": name, "parameters": parameters})


def by_indicator(run: AnalysisRun) -> dict[str, AnalysisResult]:
    return {r.indicator: r for r in run.results}


def statuses(run: AnalysisRun) -> dict[str, RunStatus]:
    return {e.method_id: e.status for e in run.executions}


def number(result: AnalysisResult) -> float:
    assert isinstance(result.value, Quantity)
    return result.value.magnitude


# Analysis


def test_missing_inputs_block_with_reasons(services: Services, site: Site) -> None:
    run = services.analysis.run(site.id)
    assert run.status is RunStatus.BLOCKED
    assert run.results == ()
    missing = {b.missing_input for e in run.executions for b in e.blockers}
    assert {InputName.VERIFIED_BOUNDARY, InputName.INSTANT, InputName.CLIMATE_SERIES} <= missing
    assert all(b.explanation for e in run.executions for b in e.blockers)


def test_unknown_crs_blocks_measurement(services: Services, site: Site) -> None:
    add_boundary(services, site, crs=None)
    run = services.analysis.run(site.id, method_ids=["site-geometry"])
    assert run.status is RunStatus.BLOCKED
    assert "CRS is unknown" in run.executions[0].blockers[0].explanation


@pytest.mark.parametrize("method", sorted(UNSUPPORTED_ANALYSES))
def test_unsupported_analysis_is_blocked(services: Services, site: Site, method: str) -> None:
    run = services.analysis.run(site.id, method_ids=[method])
    assert run.status is RunStatus.BLOCKED
    assert run.executions[0].blockers[0].code is BlockerCode.UNSUPPORTED_ANALYSIS


def test_unknown_method_and_empty_request_are_errors(services: Services, site: Site) -> None:
    for methods in (["magic"], []):
        with pytest.raises(InvalidValueError):
            services.analysis.run(site.id, method_ids=methods)


def test_partial_run_keeps_available_results(services: Services, site: Site) -> None:
    add_boundary(services, site)
    run = services.analysis.run(site.id, parameters=NOON)
    assert run.status is RunStatus.PARTIAL
    assert statuses(run) == {
        "site-geometry": RunStatus.SUCCEEDED,
        "boundary-orientation": RunStatus.SUCCEEDED,
        "solar-position": RunStatus.SUCCEEDED,
        "solar-day": RunStatus.SUCCEEDED,
        "climate-summary": RunStatus.BLOCKED,
    }


def test_result_traces_to_inputs_and_flags(
    services: Services, site: Site, evidence: Evidence
) -> None:
    boundary = add_boundary(
        services,
        site,
        classification=Classification.SYNTHETIC,
        evidence_ids=(evidence.id,),
    )
    result = by_indicator(services.analysis.run(site.id, parameters=NOON))["solar_altitude"]
    assert result.inputs[0].reference == boundary.id
    assert result.evidence_ids == (evidence.id,)
    assert any("2026-06-21T11:00:00+00:00" in i.description for i in result.inputs)
    assert result.classification is Classification.SYNTHETIC
    assert FlagCode.SYNTHETIC_INPUT in {f.code for f in result.flags}


def test_unsourced_boundary_gives_flagged_estimates(services: Services, site: Site) -> None:
    add_boundary(services, site)
    result = by_indicator(services.analysis.run(site.id))["site_area"]
    assert result.classification is Classification.ESTIMATED
    assert {FlagCode.UNSOURCED_INPUT, FlagCode.UNCLASSIFIED_INPUT} <= {f.code for f in result.flags}


def test_runs_are_deterministic(services: Services, site: Site) -> None:
    add_boundary(services, site)
    first, second = (services.analysis.run(site.id, parameters=NOON) for _ in range(2))
    assert [replace(r, id="") for r in first.results] == [replace(r, id="") for r in second.results]


def test_one_failing_engine_does_not_hide_the_others() -> None:
    class Broken:
        method: AnalysisMethod = replace(SolarPositionEngine.method, id="broken")

        def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
            raise RuntimeError("secret detail")

    services = build_services(
        Settings(database_url="sqlite://"), engines=(Broken(), *default_engines())
    )
    project = services.projects.create({"name": "Synthetic"})
    site = services.sites.register(project.id, {"name": "Synthetic"})
    add_boundary(services, site)
    run = services.analysis.run(site.id, parameters=NOON)
    assert statuses(run)["broken"] is RunStatus.FAILED
    assert statuses(run)["site-geometry"] is RunStatus.SUCCEEDED
    assert run.status is RunStatus.PARTIAL
    assert "secret" not in run.executions[0].blockers[0].explanation


def test_out_of_range_year_fails_with_the_reason(services: Services, site: Site) -> None:
    add_boundary(services, site)
    parameters = AnalysisParameters(instant=datetime(2200, 1, 1, tzinfo=UTC))
    run = services.analysis.run(site.id, method_ids=["solar-position"], parameters=parameters)
    assert run.status is RunStatus.FAILED
    assert "1901" in run.executions[0].blockers[0].explanation


# Climate


def climate(services: Services, site: Site, evidence: Evidence, **changes: Any) -> None:
    fields: dict[str, Any] = {
        "name": "Synthetic series",
        "variable": ClimateVariable.AIR_TEMPERATURE,
        "statistic": SampleStatistic.MEAN,
        "unit": Unit.CELSIUS,
        "start": NOW,
        "interval_minutes": 1440,
        "values": (10.0, 20.0, 15.0),
        "classification": Classification.SYNTHETIC,
        "evidence_ids": (evidence.id,),
        "measurement_location": "Synthetic",
    }
    services.sites.register_climate_series(site.id, {**fields, **changes})


BASES = AnalysisParameters(
    heating_base=Quantity(18, Unit.CELSIUS), cooling_base=Quantity(64.4, Unit.FAHRENHEIT)
)


def test_climate_summary(services: Services, site: Site, evidence: Evidence) -> None:
    climate(services, site, evidence)
    results = by_indicator(
        services.analysis.run(site.id, method_ids=["climate-summary"], parameters=BASES)
    )
    assert number(results["series_mean"]) == pytest.approx(15)
    assert number(results["heating_degree_days"]) == pytest.approx(8 + 0 + 3)
    assert number(results["cooling_degree_days"]) == pytest.approx(2)  # 64.4 degF is 18 degC


def test_gaps_are_never_filled(services: Services, site: Site, evidence: Evidence) -> None:
    climate(services, site, evidence, values=(10.0, None, 15.0))
    run = services.analysis.run(site.id, method_ids=["climate-summary"], parameters=BASES)
    results = by_indicator(run)
    assert run.status is RunStatus.PARTIAL
    assert number(results["series_mean"]) == pytest.approx(12.5)
    degree_days = results["heating_degree_days"].value
    assert isinstance(degree_days, Unknown)
    assert degree_days.reason is UnknownReason.INCOMPLETE_INPUT


def test_series_without_any_sample(services: Services, site: Site, evidence: Evidence) -> None:
    climate(services, site, evidence, values=(None, None))
    results = by_indicator(services.analysis.run(site.id, method_ids=["climate-summary"]))
    assert isinstance(results["series_mean"].value, Unknown)
    assert number(results["series_completeness"]) == 0


def test_degree_days_need_daily_means(services: Services, site: Site, evidence: Evidence) -> None:
    climate(services, site, evidence, interval_minutes=60)
    results = by_indicator(
        services.analysis.run(site.id, method_ids=["climate-summary"], parameters=BASES)
    )
    assert isinstance(results["heating_degree_days"].value, Unknown)


def test_precipitation_total(services: Services, site: Site, evidence: Evidence) -> None:
    climate(
        services,
        site,
        evidence,
        variable=ClimateVariable.PRECIPITATION,
        statistic=SampleStatistic.TOTAL,
        unit=Unit.CENTIMETRE,
        values=(0.0, 1.2, 0.3),
    )
    results = by_indicator(services.analysis.run(site.id, method_ids=["climate-summary"]))
    assert number(results["series_total"]) == pytest.approx(15)  # mm


# Evidence


def test_synthetic_evidence_cannot_support_a_measured_value(
    services: Services, site: Site, evidence: Evidence
) -> None:
    with pytest.raises(InvalidValueError, match="synthetic"):
        add_boundary(
            services, site, classification=Classification.MEASURED, evidence_ids=(evidence.id,)
        )
    assert services.sites.list_boundaries(site.id, limit=10, offset=0).total == 0


def test_evidence_must_exist_in_the_same_project(
    services: Services, site: Site, evidence: Evidence
) -> None:
    with pytest.raises(NotFoundError):
        add_boundary(services, site, evidence_ids=("nope",))
    other = services.projects.create({"name": "Other"})
    other_site = services.sites.register(other.id, {"name": "Other"})
    with pytest.raises(ConflictError):
        add_boundary(services, other_site, evidence_ids=(evidence.id,))


def test_accepted_assumption_stays_an_assumption(services: Services, site: Site) -> None:
    fields = {"description": "Level site", "reason": "No survey", "origin": "architect"}
    assumption = services.sites.register_assumption(site.id, fields)
    reviewed = services.sites.review_assumption(assumption.id, ReviewStatus.ACCEPTED, "Agreed", 1)
    assert reviewed.review_status is ReviewStatus.ACCEPTED
    assert services.sites.list_observations(site.id, limit=10, offset=0).total == 0


# Scenarios


def test_massing_arithmetic(services: Services, site: Site) -> None:
    add_boundary(services, site)
    scenario = add_scenario(services, site, "A")
    results = by_indicator(services.analysis.run(site.id, scenario_id=scenario.id))
    expected = {
        "footprint_area": 200,
        "gross_floor_area": 800,
        "building_height": 12,
        "enclosed_volume": 2400,
        "exposed_surface_area": 2 * 30 * 12 + 200,
        "surface_to_volume": 920 / 2400,
    }
    for name, value in expected.items():
        assert number(results[name]) == pytest.approx(value), name
    assert number(results["site_coverage"]) == pytest.approx(200 / 4003, rel=1e-3)
    assert "site_area" not in results  # site methods run separately


def test_comparison_of_compatible_and_missing_results(services: Services, site: Site) -> None:
    add_boundary(services, site)
    a = add_scenario(services, site, "A")
    b = add_scenario(services, site, "B", floors=6)
    c = add_scenario(services, site, "C", skip=(P.FLOOR_TO_FLOOR_HEIGHT,))
    for scenario in (a, b, c):
        services.analysis.run(site.id, scenario_id=scenario.id)

    rows = {r.indicator: r for r in services.comparison.compare(site.id, [a.id, b.id]).rows}
    height = rows["building_height"]
    assert height.comparability is Comparability.COMPARABLE
    assert height.cells[0].difference_from_baseline is None
    assert height.cells[1].difference_from_baseline == Quantity(6, Unit.METRE)

    rows = {r.indicator: r for r in services.comparison.compare(site.id, [a.id, c.id]).rows}
    assert rows["building_height"].comparability is Comparability.MISSING_VALUES
    assert rows["building_height"].cells[1].value is None
    assert rows["site_coverage"].comparability is Comparability.COMPARABLE


def test_results_from_different_boundaries_are_incompatible(services: Services, site: Site) -> None:
    add_boundary(services, site)
    a, b = add_scenario(services, site, "A"), add_scenario(services, site, "B")
    services.analysis.run(site.id, scenario_id=a.id)
    add_boundary(services, site, width=100)
    services.analysis.run(site.id, scenario_id=b.id)
    comparison = services.comparison.compare(site.id, [a.id, b.id])
    rows = {r.indicator: r for r in comparison.rows}
    assert rows["site_coverage"].comparability is Comparability.INCOMPATIBLE
    assert rows["site_coverage"].cells[1].difference_from_baseline is None
    assert rows["footprint_area"].comparability is Comparability.COMPARABLE
    assert any("The boundary has changed." in note for note in comparison.notes)
    # An incompatible value is not scored either.
    criterion = Criterion(
        "site_coverage", 1, Quantity(1, Unit.RATIO), Quantity(0, Unit.RATIO), "Open space"
    )
    scored = services.comparison.compare(site.id, [a.id, b.id], [criterion])
    assert [s.total for s in scored.scores] == [None, None]


def test_scores_are_explicit_and_never_partial(services: Services, site: Site) -> None:
    a, b = add_scenario(services, site, "A"), add_scenario(services, site, "B", floors=2)
    for scenario in (a, b):
        services.analysis.run(site.id, scenario_id=scenario.id)
    height = Criterion(
        "building_height", 3, Quantity(18, Unit.METRE), Quantity(600, Unit.CENTIMETRE), "Low rise"
    )
    area = Criterion(
        "gross_floor_area",
        1,
        Quantity(0, Unit.SQUARE_METRE),
        Quantity(800, Unit.SQUARE_METRE),
        "Program",
    )
    scores = services.comparison.compare(site.id, [a.id, b.id], [height, area]).scores
    assert [s.total for s in scores] == pytest.approx([0.75 * 0.5 + 0.25, 0.75 + 0.25 * 0.5])
    assert [p.normalized_weight for p in scores[0].parts] == [0.75, 0.25]

    unavailable = Criterion(
        "site_coverage", 1, Quantity(1, Unit.RATIO), Quantity(0, Unit.RATIO), "Open space"
    )
    scores = services.comparison.compare(site.id, [a.id, b.id], [height, unavailable]).scores
    assert [s.total for s in scores] == [None, None]
    assert scores[0].missing_criteria == ("site_coverage",)


def test_comparison_needs_two_scenarios_of_one_site(services: Services, site: Site) -> None:
    a = add_scenario(services, site, "A")
    for ids in ([a.id], [a.id, a.id]):
        with pytest.raises(InvalidValueError):
            services.comparison.compare(site.id, ids)
    other = services.sites.register(site.project_id, {"name": "Other"})
    b = add_scenario(services, other, "B")
    with pytest.raises(ConflictError):
        services.comparison.compare(site.id, [a.id, b.id])
    with pytest.raises(ConflictError):
        services.analysis.run(site.id, scenario_id=b.id)


# Decision support


def categories(services: Services, site: Site) -> dict[FindingCategory, list[str]]:
    found: dict[FindingCategory, list[str]] = {}
    for finding in services.decisions.advise(site.id).findings:
        assert finding.basis, finding.statement
        found.setdefault(finding.category, []).append(finding.statement)
    return found


def elevation(services: Services, site: Site, value: float, half_width: float | None) -> None:
    fields: dict[str, Any] = {
        "observed_property": ObservedProperty.ELEVATION,
        "value": Quantity(value, Unit.METRE),
        "classification": Classification.ESTIMATED,
        "evidence_ids": (),
    }
    if half_width is not None:
        fields["uncertainty"] = ExpandedUncertainty(Quantity(half_width, Unit.METRE), 2)
    services.sites.register_observation(site.id, fields)


def test_conflicting_observations_are_reported(services: Services, site: Site) -> None:
    elevation(services, site, 100, 1)
    elevation(services, site, 101.5, 1)
    assert FindingCategory.CONFLICTING_EVIDENCE not in categories(services, site)
    elevation(services, site, 110, None)
    assert len(categories(services, site)[FindingCategory.CONFLICTING_EVIDENCE]) == 2


def test_empty_site_reports_gaps_and_no_opportunity(services: Services, site: Site) -> None:
    found = categories(services, site)
    assert any("No boundary" in s for s in found[FindingCategory.MISSING_INFORMATION])
    assert "No opportunity" in found[FindingCategory.OPPORTUNITY][0]
    assert len(found[FindingCategory.PROFESSIONAL_REVIEW]) == 4
    assessment = services.decisions.assess(site.id)
    assert (assessment.required_present, assessment.required_total) == (1, 2)


def test_critical_assumption_oversized_building_and_stale_run(
    services: Services, site: Site
) -> None:
    services.sites.register_assumption(
        site.id,
        {
            "description": "Soil is stable",
            "reason": "Unknown",
            "origin": "architect",
            "impact": Impact.HIGH,
            "confidence": Confidence.LOW,
        },
    )
    add_boundary(services, site, width=3)
    scenario = add_scenario(services, site, "A")
    services.analysis.run(site.id, scenario_id=scenario.id)
    found = categories(services, site)
    assert "Soil is stable" in found[FindingCategory.CRITICAL_ASSUMPTION][0]
    assert "cannot fit" in found[FindingCategory.CONSTRAINT][0]

    add_boundary(services, site)
    found = categories(services, site)
    assert FindingCategory.CONSTRAINT not in found
    assert any("The boundary has changed." in s for s in found[FindingCategory.NEXT_ANALYSIS])


def test_decision_history_checks_references(
    services: Services, project: Project, site: Site
) -> None:
    fields = {"decision": "Proceed", "rationale": "Enough evidence", "decided_by_role": "client"}
    run = services.analysis.run(site.id)
    services.projects.record_decision(project.id, {**fields, "analysis_run_ids": (run.id,)})
    other = services.projects.create({"name": "Other"})
    with pytest.raises(ConflictError):
        services.projects.record_decision(other.id, {**fields, "analysis_run_ids": (run.id,)})
    assert services.projects.list_decisions(project.id, limit=10, offset=0).total == 1


def test_superseded_evidence_is_kept(
    services: Services, project: Project, evidence: Evidence
) -> None:
    newer = services.projects.register_evidence(
        project.id,
        {
            "source_name": "Corrected",
            "evidence_type": EvidenceType.DATASET,
            "synthetic": True,
            "supersedes_id": evidence.id,
        },
    )
    stored = services.projects.list_evidence(project.id, limit=10, offset=0)
    assert stored.items == (evidence, newer)


def test_demo_covers_the_whole_workflow(services: Services) -> None:
    report = services.reports.site_report(create_demo(services))
    assert report.contains_synthetic_data
    assert report.comparison is not None
    assert not {s.status for s in report.runs} & {RunStatus.FAILED, RunStatus.BLOCKED}
