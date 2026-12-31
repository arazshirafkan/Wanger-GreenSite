import math

import pytest

from wanger_greensite.domain.errors import InvalidValueError, UnitError
from wanger_greensite.domain.quality import Classification as C
from wanger_greensite.domain.quality import classify_derived
from wanger_greensite.domain.quantities import (
    ExpandedUncertainty,
    Quantity,
    StandardUncertainty,
    UncertaintyInterval,
    UncertaintyNotStated,
    Unit,
    uncertainty_bounds,
)


@pytest.mark.parametrize(
    ("value", "unit", "target", "expected"),
    [
        (1, Unit.FOOT, Unit.METRE, 0.3048),
        (1, Unit.HECTARE, Unit.SQUARE_METRE, 10_000),
        (100, Unit.CELSIUS, Unit.FAHRENHEIT, 212),
        (-40, Unit.FAHRENHEIT, Unit.CELSIUS, -40),
        (0, Unit.KELVIN, Unit.CELSIUS, -273.15),
        (36, Unit.KILOMETRE_PER_HOUR, Unit.METRE_PER_SECOND, 10),
        (45, Unit.PERCENT, Unit.RATIO, 0.45),
        (1.5, Unit.HOUR, Unit.MINUTE, 90),
    ],
)
def test_conversion(value: float, unit: Unit, target: Unit, expected: float) -> None:
    original = Quantity(value, unit)
    converted = original.to(target)
    assert converted.magnitude == pytest.approx(expected)
    assert converted.unit is target
    assert original == Quantity(value, unit)


def test_every_unit_survives_a_round_trip_to_itself_and_its_peers() -> None:
    for source in Unit:
        for target in Unit:
            quantity = Quantity(12.5, source)
            if Quantity(1, target).dimension is quantity.dimension:
                assert quantity.to(target).to(source).magnitude == pytest.approx(12.5)


def test_incompatible_dimensions_are_rejected() -> None:
    with pytest.raises(UnitError):
        Quantity(1, Unit.METRE).to(Unit.SQUARE_METRE)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf, True])
def test_non_numeric_magnitudes_are_rejected(value: float) -> None:
    with pytest.raises(InvalidValueError):
        Quantity(value, Unit.METRE)


def test_unstated_uncertainty_is_not_zero() -> None:
    assert uncertainty_bounds(Quantity(5, Unit.METRE), UncertaintyNotStated()) is None


def test_uncertainty_bounds_use_the_unit_of_the_value() -> None:
    value = Quantity(5, Unit.METRE)
    half = Quantity(10, Unit.CENTIMETRE)
    assert uncertainty_bounds(value, StandardUncertainty(half)) == pytest.approx((4.9, 5.1))
    assert uncertainty_bounds(value, ExpandedUncertainty(half, 2)) == pytest.approx((4.9, 5.1))
    interval = UncertaintyInterval(Quantity(4, Unit.METRE), Quantity(600, Unit.CENTIMETRE), "range")
    assert uncertainty_bounds(value, interval) == pytest.approx((4, 6))


def test_temperature_uncertainty_is_a_difference() -> None:
    one = StandardUncertainty(Quantity(1, Unit.KELVIN))
    assert uncertainty_bounds(Quantity(20, Unit.CELSIUS), one) == pytest.approx((19, 21))
    assert uncertainty_bounds(Quantity(68, Unit.FAHRENHEIT), one) == pytest.approx((66.2, 69.8))
    with pytest.raises(UnitError):
        StandardUncertainty(Quantity(1, Unit.CELSIUS))


def test_invalid_uncertainty_is_rejected() -> None:
    with pytest.raises(InvalidValueError):
        StandardUncertainty(Quantity(-1, Unit.METRE))
    with pytest.raises(InvalidValueError):
        ExpandedUncertainty(Quantity(1, Unit.METRE), 0)
    with pytest.raises(InvalidValueError):
        UncertaintyInterval(Quantity(2, Unit.METRE), Quantity(1, Unit.METRE), "reversed")


@pytest.mark.parametrize(
    ("inputs", "expected"),
    [
        ([C.MEASURED], C.MODELLED),
        ([C.MEASURED, C.MODELLED], C.MODELLED),
        ([C.MEASURED, C.ASSUMED], C.ESTIMATED),
        ([C.UNKNOWN], C.ESTIMATED),
        ([], C.ESTIMATED),
        ([C.ASSUMED, C.SYNTHETIC, C.MEASURED], C.SYNTHETIC),
    ],
)
def test_derived_classification(inputs: list[C], expected: C) -> None:
    assert classify_derived(inputs) is expected
