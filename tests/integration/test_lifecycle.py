"""Current, stale, superseded, and unfinished analysis results."""

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any

import pytest

from tests.conftest import NOW, UTM32, rectangle
from wanger_greensite.adapters.geospatial import PyprojGeospatialProcessor
from wanger_greensite.analysis.contracts import AnalysisInputs, IndicatorOutput
from wanger_greensite.analysis.site_methods import SiteGeometryEngine
from wanger_greensite.bootstrap import Services, build_services, installed_engines
from wanger_greensite.domain.analysis import AnalysisParameters, Currency, ExecutionState, RunStatus
from wanger_greensite.domain.comparison import Comparability, Criterion
from wanger_greensite.domain.entities import (
    ClimateVariable,
    Evidence,
    EvidenceType,
    SampleStatistic,
    ScenarioParameter,
    Site,
)
from wanger_greensite.domain.entities import ScenarioParameterName as P
from wanger_greensite.domain.errors import InvalidValueError
from wanger_greensite.domain.geometry import GeographicPoint
from wanger_greensite.domain.quality import Classification
from wanger_greensite.domain.quantities import Quantity, Unit
from wanger_greensite.infrastructure.database import SqlUnitOfWork
from wanger_greensite.infrastructure.settings import Settings

DAY = AnalysisParameters(day=date(2026, 6, 21), instant=datetime(2026, 6, 21, 12, tzinfo=UTC))


def boundary(services: Services, site: Site, width: float = 80, *evidence: str) -> None:
    shape = rectangle(500_000, 5_600_000, width, 50)
    services.sites.set_boundary(site.id, shape, UTM32, Classification.ESTIMATED, evidence)


def scenario(services: Services, site: Site, name: str, length: float = 20) -> str:
    values = {
        P.BUILDING_LENGTH: Quantity(length, Unit.METRE),
        P.BUILDING_WIDTH: Quantity(10, Unit.METRE),
        P.FLOOR_COUNT: Quantity(2, Unit.COUNT),
        P.FLOOR_TO_FLOOR_HEIGHT: Quantity(3, Unit.METRE),
    }
    parameters = tuple(ScenarioParameter(k, v, "synthetic") for k, v in values.items())
    return services.sites.create_scenario(site.id, {"name": name, "parameters": parameters}).id


def climate(services: Services, site: Site, evidence: Evidence) -> None:
    services.sites.register_climate_series(
        site.id,
        {
            "name": "Synthetic",
            "variable": ClimateVariable.AIR_TEMPERATURE,
            "statistic": SampleStatistic.MEAN,
            "unit": Unit.CELSIUS,
            "start": NOW,
            "interval_minutes": 1440,
            "values": (1.0, 2.0),
            "classification": Classification.ESTIMATED,
            "synthetic": True,
            "evidence_ids": (evidence.id,),
            "measurement_location": "Synthetic",
        },
    )


def states(services: Services, site: Site) -> dict[str, ExecutionState]:
    return {h.method_id: h for h in services.analysis.history(site.id)}


def test_only_results_that_used_a_changed_input_become_stale(
    services: Services, site: Site, evidence: Evidence
) -> None:
    boundary(services, site)
    climate(services, site, evidence)
    services.analysis.run(site.id, parameters=DAY)
    assert {h.currency for h in states(services, site).values()} == {Currency.CURRENT}

    services.sites.update(site.id, {"time_zone": "Europe/Berlin"}, 1)
    now = states(services, site)
    assert {k for k, h in now.items() if h.currency is Currency.STALE} == {"solar-day"}
    assert now["solar-day"].reasons == ("The site time zone has changed.",)

    # The boundary supplies the position, so the stated location was not used.
    services.sites.update(site.id, {"location": GeographicPoint(51, 9)}, 2)
    assert states(services, site)["solar-position"].currency is Currency.CURRENT

    climate(services, site, evidence)
    assert states(services, site)["climate-summary"].currency is Currency.STALE
    assert states(services, site)["site-geometry"].currency is Currency.CURRENT

    boundary(services, site, 90)
    assert states(services, site)["site-geometry"].currency is Currency.STALE


def test_a_new_boundary_or_source_makes_results_from_the_location_stale(
    services: Services, site: Site
) -> None:
    services.sites.update(site.id, {"location": GeographicPoint(51, 9)}, 1)
    services.analysis.run(site.id, method_ids=["solar-position"], parameters=DAY)
    label = {"location_classification": Classification.ESTIMATED}
    services.sites.update(site.id, label, 2)
    assert "source" in states(services, site)["solar-position"].reasons[0]
    boundary(services, site)
    assert "replaces" in states(services, site)["solar-position"].reasons[0]


def test_replaced_evidence_makes_results_stale(
    services: Services, site: Site, evidence: Evidence
) -> None:
    boundary(services, site, 80, evidence.id)
    services.analysis.run(site.id, method_ids=["site-geometry"])
    services.projects.register_evidence(
        site.project_id,
        {
            "source_name": "Synthetic correction",
            "evidence_type": EvidenceType.DATASET,
            "synthetic": True,
            "supersedes_id": evidence.id,
        },
    )
    state = states(services, site)["site-geometry"]
    assert state.currency is Currency.STALE and "newer evidence" in state.reasons[0]


def test_a_newer_answer_supersedes_only_the_same_question(services: Services, site: Site) -> None:
    boundary(services, site)
    later = replace(DAY, instant=datetime(2026, 6, 21, 15, tzinfo=UTC))
    runs = [
        services.analysis.run(site.id, method_ids=["solar-position"], parameters=p)
        for p in (DAY, later, DAY)
    ]
    history = services.analysis.history(site.id)
    assert [h.currency for h in history] == [
        Currency.SUPERSEDED,
        Currency.CURRENT,
        Currency.CURRENT,
    ]
    first, other, again = (run.executions[0] for run in runs)
    assert first.input_fingerprint == again.input_fingerprint != other.input_fingerprint
    assert len({first.id, other.id, again.id}) == 3
    assert services.analysis.get(runs[0].id) == runs[0]  # the history keeps old results
    shown = {run.id for run in services.reports.site_report(site.id).runs}
    assert shown == {runs[1].id, runs[2].id}


def test_an_interrupted_or_failed_run_supersedes_nothing(services: Services, site: Site) -> None:
    boundary(services, site)
    good = services.analysis.run(site.id, method_ids=["site-geometry"])
    with SqlUnitOfWork(services.engine, write=True) as uow:
        cut = replace(good, id="cut", executions=(), status=RunStatus.RUNNING, completed_at=None)
        uow.runs.add(cut)
        uow.commit()
    history = services.analysis.history(site.id)
    assert history[0].currency is Currency.CURRENT
    assert (history[1].status, history[1].currency) == (RunStatus.RUNNING, Currency.NO_RESULTS)
    report = services.reports.site_report(site.id)
    assert any("did not finish" in w for w in report.warnings)


def test_a_new_method_version_makes_results_stale(url: str) -> None:
    class Newer(SiteGeometryEngine):
        method = replace(SiteGeometryEngine.method, version="99")

        def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
            return super().execute(inputs)

    old = build_services(Settings(database_url=url))
    project = old.projects.create({"name": "Synthetic"})
    site = old.sites.register(project.id, {"name": "Synthetic"})
    boundary(old, site)
    old.analysis.run(site.id, method_ids=["site-geometry"])
    old.engine.dispose()
    new = build_services(
        Settings(database_url=url),
        engines=(Newer(), *installed_engines(PyprojGeospatialProcessor())[1:]),
    )
    assert "different version" in new.analysis.history(site.id)[0].reasons[0]
    new.engine.dispose()


def test_stale_results_are_not_scored_or_used_for_findings(services: Services, site: Site) -> None:
    boundary(services, site, 3)
    ids = [scenario(services, site, name) for name in "AB"]
    for scenario_id in ids:
        services.analysis.run(site.id, scenario_id=scenario_id)
    assert any("cannot fit" in f.statement for f in services.decisions.advise(site.id).findings)
    boundary(services, site, 90)
    findings = services.decisions.advise(site.id).findings
    assert not any("cannot fit" in f.statement for f in findings)
    ratio = Quantity(1, Unit.RATIO), Quantity(0, Unit.RATIO)
    comparison = services.comparison.compare(
        site.id, ids, [Criterion("site_coverage", 1, *ratio, "Open space")]
    )
    row = next(r for r in comparison.rows if r.indicator == "site_coverage")
    assert row.comparability is Comparability.STALE
    assert all(c.difference_from_baseline is None for c in row.cells)
    assert [s.total for s in comparison.scores] == [None, None]


def test_weights_are_tested_for_sensitivity(services: Services, site: Site) -> None:
    ids = [scenario(services, site, "A", 20), scenario(services, site, "B", 40)]
    for scenario_id in ids:
        services.analysis.run(site.id, scenario_id=scenario_id)
    m2 = Unit.SQUARE_METRE

    def compare(weight: float) -> Any:
        return services.comparison.compare(
            site.id,
            ids,
            [
                # Floor areas are 400 and 800 m2, footprints 200 and 400 m2.
                Criterion("gross_floor_area", weight, Quantity(400, m2), Quantity(800, m2), "Area"),
                Criterion("footprint_area", 1, Quantity(400, m2), Quantity(200, m2), "Open"),
            ],
        )

    close = compare(1.2)
    assert [round(s.total, 6) for s in close.scores] == [round(1 / 2.2, 6), round(1.2 / 2.2, 6)]
    changes = {(w.indicator, w.factor): w.order_changes for w in close.weight_sensitivity}
    assert changes == {
        ("gross_floor_area", 0.5): True,
        ("gross_floor_area", 2.0): False,
        ("footprint_area", 0.5): False,
        ("footprint_area", 2.0): True,
    }
    assert not any(w.order_changes for w in compare(10).weight_sensitivity)


def test_a_limited_score_is_announced(services: Services, site: Site) -> None:
    ids = [scenario(services, site, name) for name in "AB"]
    for scenario_id in ids:
        services.analysis.run(site.id, scenario_id=scenario_id)
    span = Quantity(3, Unit.METRE), Quantity(4, Unit.METRE)  # the height is 6 m
    comparison = services.comparison.compare(
        site.id, ids, [Criterion("building_height", 1, *span, "x")]
    )
    assert comparison.scores[0].parts[0].limited
    assert any("outside its criterion range" in note for note in comparison.notes)


@pytest.mark.parametrize(
    ("local", "code"),
    [
        (datetime(2026, 3, 29, 2, 30), "nonexistent_local_time"),
        (datetime(2026, 10, 25, 2, 30), "ambiguous_local_time"),
    ],
)
def test_unclear_local_times_are_refused(
    services: Services, site: Site, local: datetime, code: str
) -> None:
    boundary(services, site)
    services.sites.update(site.id, {"time_zone": "Europe/Berlin"}, 1)
    with pytest.raises(InvalidValueError) as caught:
        services.analysis.run(site.id, local_instant=local)
    assert caught.value.code == code
    assert services.analysis.history(site.id) == ()


def test_local_time_uses_the_offset_of_its_date(services: Services, site: Site) -> None:
    boundary(services, site)
    services.sites.update(site.id, {"time_zone": "Europe/Berlin"}, 1)
    for month, hour in ((1, 11), (7, 10)):
        run = services.analysis.run(
            site.id,
            method_ids=["solar-position"],
            local_instant=datetime(2026, month, 1, 12),
        )
        instant = run.parameters.instant
        assert instant is not None
        assert instant.astimezone(UTC) == datetime(2026, month, 1, hour, tzinfo=UTC)
