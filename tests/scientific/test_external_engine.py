"""The contract for external engines, and the one adapter that exists."""

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest

from tests.conftest import NOW
from wanger_greensite.adapters.geospatial import PyprojGeospatialProcessor
from wanger_greensite.adapters.pvlib_engine import PvlibSolarCheckEngine, angle_between
from wanger_greensite.analysis.contracts import AnalysisInputs, IndicatorOutput
from wanger_greensite.analysis.registry import default_engines
from wanger_greensite.analysis.solar import MAX_ANGLE_ERROR_DEG, sun_position
from wanger_greensite.bootstrap import Services, build_services
from wanger_greensite.domain.analysis import (
    AnalysisParameters,
    BlockerCode,
    InputKind,
    MethodExecution,
    OutputDefinition,
    RunStatus,
)
from wanger_greensite.domain.entities import Classification, Site
from wanger_greensite.domain.geometry import GeographicPoint, SoftwareVersion
from wanger_greensite.domain.quantities import Quantity, Unit
from wanger_greensite.infrastructure.settings import Settings

OWN = default_engines(PyprojGeospatialProcessor())
NOON = AnalysisParameters(instant=datetime(2026, 6, 21, 12, tzinfo=UTC))


class Fake:
    """An engine whose answer a test decides."""

    software: SoftwareVersion | None = SoftwareVersion("fake", "7")
    unavailable: str | None = None

    def __init__(self, value: Any = None, indicator: str = "fake_altitude", **changes: Any) -> None:
        method = PvlibSolarCheckEngine(sun_position).method
        outputs = (OutputDefinition("fake_altitude", Unit.DEGREE, "Synthetic"),)
        self.method = replace(method, id="fake", version="1 (fake 7)", outputs=outputs)
        self.method = replace(self.method, **changes)
        self.value, self.indicator = value, indicator

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        if isinstance(self.value, Exception):
            raise self.value
        return (IndicatorOutput(self.indicator, self.value, (InputKind.SITE,)),)


def run(engine: Fake, **options: Any) -> tuple[Services, Any]:
    services = build_services(
        Settings(database_url="sqlite://"), clock=lambda: NOW, engines=(*OWN, engine)
    )
    project = services.projects.create({"name": "Synthetic"})
    site = services.sites.register(
        project.id,
        {
            "name": "Synthetic",
            "time_zone": "UTC",
            "location": GeographicPoint(52, 9),
            "location_classification": Classification.ASSUMED,
        },
    )
    return services, services.analysis.run(site.id, parameters=NOON, **options)


def only(engine: Fake) -> MethodExecution:
    _, done = run(engine, method_ids=["fake"])
    execution: MethodExecution = done.executions[0]
    return execution


def test_a_good_answer_names_its_engine() -> None:
    execution = only(Fake(Quantity(1, Unit.DEGREE)))
    assert execution.status is RunStatus.SUCCEEDED
    assert execution.engine == SoftwareVersion("fake", "7")
    assert execution.duration_ms is not None


def test_external_engines_run_only_on_request() -> None:
    _, done = run(Fake(Quantity(1, Unit.DEGREE)))
    assert "fake" not in {e.method_id for e in done.executions}


@pytest.mark.parametrize(
    "engine",
    [
        Fake(Quantity(1, Unit.METRE)),
        Fake(Quantity(1, Unit.DEGREE), indicator="solar_altitude"),
        Fake(RuntimeError("secret path /home/person")),
    ],
)
def test_a_faulty_engine_fails_without_details_or_results(engine: Fake) -> None:
    execution = only(engine)
    assert execution.status is RunStatus.FAILED and not execution.results
    assert "secret" not in execution.blockers[0].explanation


def test_an_absent_engine_is_blocked() -> None:
    engine = Fake(Quantity(1, Unit.DEGREE))
    engine.software, engine.unavailable = None, "Not installed."
    execution = only(engine)
    assert execution.status is RunStatus.BLOCKED
    assert execution.blockers[0].code is BlockerCode.ENGINE_UNAVAILABLE


@pytest.mark.parametrize(
    "changes",
    [
        {"id": "solar-position"},
        {"outputs": (OutputDefinition("solar_altitude", Unit.DEGREE, "Taken"),)},
        {"on_request": False},
    ],
)
def test_an_engine_cannot_replace_results_of_greensite(changes: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        run(Fake(**changes))


def test_another_engine_version_makes_results_stale(tmp_path: Any) -> None:
    url = f"sqlite:///{tmp_path}/a.db"
    old = build_services(Settings(database_url=url), engines=(Fake(Quantity(1, Unit.DEGREE)),))
    project = old.projects.create({"name": "Synthetic"})
    site = old.sites.register(
        project.id,
        {
            "name": "Synthetic",
            "location": GeographicPoint(52, 9),
            "location_classification": Classification.ASSUMED,
        },
    )
    old.analysis.run(site.id, parameters=NOON, method_ids=["fake"])
    old.engine.dispose()
    newer = Fake(Quantity(1, Unit.DEGREE), version="1 (fake 8)")
    new = build_services(Settings(database_url=url), engines=(newer,))
    assert new.analysis.history(site.id)[0].currency == "stale"
    new.engine.dispose()


def test_angle_between_directions() -> None:
    assert angle_between((0, 0), (0, 90)) == pytest.approx(90)
    assert angle_between((90, 0), (90, 180)) == pytest.approx(0, abs=1e-9)
    assert angle_between((0, 359.999), (0, 0.001)) == pytest.approx(0.002)
    assert angle_between((10, 20), (10, 20)) == 0


def test_without_pvlib_the_method_says_so(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("wanger_greensite.adapters.pvlib_engine._installed", lambda: None)
    engine = PvlibSolarCheckEngine(sun_position)
    assert engine.software is None and engine.unavailable is not None
    assert "not installed" in engine.method.version


@pytest.mark.parametrize(
    ("latitude", "longitude"), [(52, 9), (-33, 151), (35, 51), (0, 0), (70, 20), (-54, -68)]
)
@pytest.mark.parametrize("month", [3, 6, 12])
def test_pvlib_agrees_within_the_stated_error(latitude: int, longitude: int, month: int) -> None:
    pytest.importorskip("pvlib", reason="optional: install the extra 'engines'")
    site = Site(
        "s",
        "p",
        "Synthetic",
        NOW,
        NOW,
        location=GeographicPoint(latitude, longitude),
        location_classification=Classification.ASSUMED,
    )
    parameters = AnalysisParameters(instant=datetime(2026, month, 21, 10, tzinfo=UTC))
    inputs = AnalysisInputs(site, None, None, (), parameters)
    outputs = PvlibSolarCheckEngine(sun_position).execute(inputs)
    difference = outputs[2].value
    assert isinstance(difference, Quantity)
    assert 0 < difference.magnitude <= MAX_ANGLE_ERROR_DEG * 2**0.5
