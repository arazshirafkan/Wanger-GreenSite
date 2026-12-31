"""Climate methods against small series whose answers can be counted by hand."""

import math
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st

from wanger_greensite.analysis.climate_methods import (
    ClimateQualityEngine,
    MonthlyClimateEngine,
    WindSummaryEngine,
    complete_months,
)
from wanger_greensite.analysis.contracts import AnalysisInputs, IndicatorOutput
from wanger_greensite.domain.analysis import AnalysisParameters
from wanger_greensite.domain.entities import (
    Classification,
    ClimateSeries,
    ClimateVariable,
    SampleStatistic,
    Site,
)
from wanger_greensite.domain.quality import FlagCode
from wanger_greensite.domain.quantities import Quantity, Unit, Unknown

NOW = datetime(2026, 1, 1, tzinfo=UTC)
JANUARY = datetime(2025, 1, 1, tzinfo=UTC)


def series(values: Any, **changes: Any) -> ClimateSeries:
    fields: dict[str, Any] = {
        "id": "a",
        "site_id": "s",
        "created_at": NOW,
        "name": "Synthetic",
        "variable": ClimateVariable.AIR_TEMPERATURE,
        "statistic": SampleStatistic.MEAN,
        "unit": Unit.CELSIUS,
        "start": JANUARY,
        "interval_minutes": 60,
        "values": tuple(values),
        "classification": Classification.ESTIMATED,
        "synthetic": True,
        "evidence_ids": ("e",),
        "measurement_location": "Synthetic",
    }
    return ClimateSeries(**{**fields, **changes})


def run(engine: Any, *climate: ClimateSeries) -> dict[str, IndicatorOutput]:
    site = Site("s", "p", "Synthetic", NOW, NOW)
    inputs = AnalysisInputs(site, None, None, climate, AnalysisParameters())
    return {f"{o.indicator}:{o.subject}": o for o in engine.execute(inputs)}


def number(output: IndicatorOutput) -> float:
    assert isinstance(output.value, Quantity)
    return output.value.magnitude


def test_quality_counts() -> None:
    first = series([1, None, None, 2, 2, 2, 90, 3], interval_minutes=30)
    second = series([1, 2], id="b", interval_minutes=30, start=JANUARY + timedelta(hours=1))
    results = run(ClimateQualityEngine(), first, second)
    assert number(results["longest_gap:a"]) == 1.0
    assert number(results["longest_constant_stretch:a"]) == 1.5
    assert number(results["implausible_samples:a"]) == 1
    assert number(results["overlapping_series:a"]) == 1
    assert results["overlapping_series:a"].flags[0].code is FlagCode.OVERLAPPING_SERIES


@pytest.mark.parametrize(
    "changes",
    [
        {"start": JANUARY + timedelta(hours=2)},
        {"variable": ClimateVariable.DEW_POINT_TEMPERATURE},
        {"interval_minutes": 30},
    ],
)
def test_series_that_do_not_overlap(changes: dict[str, Any]) -> None:
    results = run(ClimateQualityEngine(), series([1, 2]), series([1, 2], id="b", **changes))
    assert number(results["overlapping_series:a"]) == 0


def test_months_of_one_year() -> None:
    """Each sample is the number of its month, so each mean is that number."""
    times = [JANUARY + timedelta(hours=h) for h in range(8760)]
    results = run(MonthlyClimateEngine(), series(t.month for t in times))
    assert number(results["complete_months:a"]) == 12
    assert number(results["month_february:a"]) == 2
    assert number(results["month_december:a"]) == 12


def test_leap_day_belongs_to_february() -> None:
    start = datetime(2024, 2, 1, tzinfo=UTC)
    day = {"interval_minutes": 1440, "start": start}
    assert number(run(MonthlyClimateEngine(), series([1] * 28, **day))["complete_months:a"]) == 0
    assert number(run(MonthlyClimateEngine(), series([1] * 29, **day))["complete_months:a"]) == 1


def test_one_missing_sample_removes_the_month() -> None:
    values: list[float | None] = [1.0] * (31 + 28)
    values[5] = None
    results = run(MonthlyClimateEngine(), series(values, interval_minutes=1440))
    assert number(results["complete_months:a"]) == 1
    assert "month_january:a" not in results and "month_february:a" in results


def test_same_month_of_two_years_and_rain_totals() -> None:
    """31 days with 2 mm and 31 days with 4 mm give a mean January total of 93 mm."""
    values = [2.0] * 31 + [0.0] * 334 + [4.0] * 31
    rain = series(
        values,
        interval_minutes=1440,
        variable=ClimateVariable.PRECIPITATION,
        statistic=SampleStatistic.TOTAL,
        unit=Unit.MILLIMETRE,
    )
    results = run(MonthlyClimateEngine(), rain)
    assert number(results["complete_months:a"]) == 13
    assert number(results["month_january:a"]) == pytest.approx(93)


def test_end_stamped_samples_belong_to_the_hour_before() -> None:
    """Weather files give 01:00 to 24:00. The last sample of January is on 1 February, 00:00."""
    values = [5.0] * (31 * 24)
    stamped = {"statistic": SampleStatistic.INSTANTANEOUS, "start": JANUARY + timedelta(hours=1)}
    assert list(complete_months(series(values, **stamped))) == [(2025, 1)]
    # Means have a start and an end, so nothing is moved.
    assert not complete_months(series(values, start=JANUARY + timedelta(hours=1)))


def test_months_use_the_offset_of_the_series() -> None:
    zone = timezone(timedelta(hours=3, minutes=30))
    local = series([1.0] * 31, interval_minutes=1440, start=JANUARY.replace(tzinfo=zone))
    assert list(complete_months(local)) == [(2025, 1)]


def test_months_do_not_apply_to_directions_or_odd_intervals() -> None:
    wind = series([350, 10], variable=ClimateVariable.WIND_DIRECTION, unit=Unit.DEGREE)
    for unusable in (wind, series([1.0], interval_minutes=7)):
        (only,) = run(MonthlyClimateEngine(), unusable).values()
        assert isinstance(only.value, Unknown)


def wind_pair(speeds: Any, directions: Any, **changes: Any) -> tuple[ClimateSeries, ClimateSeries]:
    speed = {"variable": ClimateVariable.WIND_SPEED, "unit": Unit.METRE_PER_SECOND}
    direction = {"variable": ClimateVariable.WIND_DIRECTION, "unit": Unit.DEGREE, "id": "d"}
    return series(speeds, **speed), series(directions, **{**direction, **changes})


def test_wind_sectors_by_hand() -> None:
    """Sector limits are at 22.5 degrees and every 45 degrees from there."""
    speeds = [1, 1, 1, 1, 0.2, 0.3, 2, None]
    directions = [0, 22.4, 22.5, 337.5, 90, 270, None, 90]
    results = run(WindSummaryEngine(), *wind_pair(speeds, directions))
    assert number(results["wind_samples:a"]) == 6
    assert number(results["wind_from_n:a"]) == pytest.approx(300 / 6)
    assert number(results["wind_from_ne:a"]) == pytest.approx(100 / 6)
    assert number(results["wind_from_e:a"]) == 0
    assert number(results["wind_from_w:a"]) == pytest.approx(100 / 6)
    assert number(results["calm_share:a"]) == pytest.approx(100 / 6)
    assert number(results["mean_wind_speed:a"]) == pytest.approx(4.5 / 6)
    assert results["wind_samples:a"].flags[0].code is FlagCode.INCOMPLETE
    assert results["wind_samples:a"].series_ids == ("a", "d")


@given(
    st.lists(st.tuples(st.floats(0, 75), st.floats(0, 360)), min_size=1, max_size=200),
    st.integers(0, 7),
)
def test_wind_shares_add_up_and_turn_with_the_wind(
    samples: list[tuple[float, float]], turns: int
) -> None:
    speeds, directions = zip(*samples, strict=True)
    # Whole degrees, so that turning by 45 degrees does not round across a sector limit.
    whole = [float(int(d)) for d in directions]
    names = ("n", "ne", "e", "se", "s", "sw", "w", "nw")

    def shares(angles: list[float]) -> list[float]:
        results = run(WindSummaryEngine(), *wind_pair(speeds, angles))
        calm = number(results["calm_share:a"])
        sectors = [number(results[f"wind_from_{n}:a"]) for n in names]
        assert math.isclose(calm + sum(sectors), 100)
        return sectors

    before = shares(whole)
    after = shares([(d + 45 * turns) % 360 for d in whole])
    assert after == before[-turns:] + before[:-turns] if turns else after == before


@pytest.mark.parametrize(
    "changes",
    [
        {"start": JANUARY + timedelta(hours=1)},
        {"interval_minutes": 30},
        {"measurement_location": "Elsewhere"},
        {"statistic": SampleStatistic.INSTANTANEOUS},
    ],
)
def test_series_that_do_not_belong_together_are_not_paired(changes: dict[str, Any]) -> None:
    (only,) = run(WindSummaryEngine(), *wind_pair([1, 2], [0, 90], **changes)).values()
    assert isinstance(only.value, Unknown)
