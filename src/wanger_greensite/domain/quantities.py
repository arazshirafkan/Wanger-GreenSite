"""Unit-aware quantities, explicit unknowns, and uncertainty."""

import math
from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from wanger_greensite.domain.errors import InvalidValueError, UnitError


class Dimension(StrEnum):
    LENGTH = "length"
    AREA = "area"
    VOLUME = "volume"
    INVERSE_LENGTH = "inverse_length"
    ANGLE = "angle"
    TEMPERATURE = "temperature"
    SPEED = "speed"
    DURATION = "duration"
    RATIO = "ratio"
    COUNT = "count"
    IRRADIANCE = "irradiance"
    DEGREE_DAYS = "degree_days"


class Unit(StrEnum):
    """The closed set of supported units. Values are the stored symbols."""

    METRE = "m"
    MILLIMETRE = "mm"
    CENTIMETRE = "cm"
    KILOMETRE = "km"
    FOOT = "ft"
    SQUARE_METRE = "m2"
    HECTARE = "ha"
    SQUARE_FOOT = "ft2"
    CUBIC_METRE = "m3"
    PER_METRE = "1/m"
    DEGREE = "deg"
    CELSIUS = "degC"
    KELVIN = "K"
    FAHRENHEIT = "degF"
    METRE_PER_SECOND = "m/s"
    KILOMETRE_PER_HOUR = "km/h"
    SECOND = "s"
    MINUTE = "min"
    HOUR = "h"
    RATIO = "1"
    PERCENT = "%"
    COUNT = "count"
    WATT_PER_SQUARE_METRE = "W/m2"
    KELVIN_DAY = "K.d"


@dataclass(frozen=True, slots=True)
class _UnitDefinition:
    """value_in_base = magnitude * scale + offset"""

    dimension: Dimension
    scale: float = 1.0
    offset: float = 0.0


# Exact by definition: international foot = 0.3048 m; 0 degC = 273.15 K.
_UNITS: dict[Unit, _UnitDefinition] = {
    Unit.METRE: _UnitDefinition(Dimension.LENGTH),
    Unit.MILLIMETRE: _UnitDefinition(Dimension.LENGTH, 0.001),
    Unit.CENTIMETRE: _UnitDefinition(Dimension.LENGTH, 0.01),
    Unit.KILOMETRE: _UnitDefinition(Dimension.LENGTH, 1000.0),
    Unit.FOOT: _UnitDefinition(Dimension.LENGTH, 0.3048),
    Unit.SQUARE_METRE: _UnitDefinition(Dimension.AREA),
    Unit.HECTARE: _UnitDefinition(Dimension.AREA, 10_000.0),
    Unit.SQUARE_FOOT: _UnitDefinition(Dimension.AREA, 0.3048**2),
    Unit.CUBIC_METRE: _UnitDefinition(Dimension.VOLUME),
    Unit.PER_METRE: _UnitDefinition(Dimension.INVERSE_LENGTH),
    Unit.DEGREE: _UnitDefinition(Dimension.ANGLE),
    Unit.KELVIN: _UnitDefinition(Dimension.TEMPERATURE),
    Unit.CELSIUS: _UnitDefinition(Dimension.TEMPERATURE, 1.0, 273.15),
    Unit.FAHRENHEIT: _UnitDefinition(Dimension.TEMPERATURE, 5 / 9, 459.67 * 5 / 9),
    Unit.METRE_PER_SECOND: _UnitDefinition(Dimension.SPEED),
    Unit.KILOMETRE_PER_HOUR: _UnitDefinition(Dimension.SPEED, 1 / 3.6),
    Unit.SECOND: _UnitDefinition(Dimension.DURATION, 1 / 60),
    Unit.MINUTE: _UnitDefinition(Dimension.DURATION),
    Unit.HOUR: _UnitDefinition(Dimension.DURATION, 60.0),
    Unit.RATIO: _UnitDefinition(Dimension.RATIO),
    Unit.PERCENT: _UnitDefinition(Dimension.RATIO, 0.01),
    Unit.COUNT: _UnitDefinition(Dimension.COUNT),
    Unit.WATT_PER_SQUARE_METRE: _UnitDefinition(Dimension.IRRADIANCE),
    Unit.KELVIN_DAY: _UnitDefinition(Dimension.DEGREE_DAYS),
}


def dimension_of(unit: Unit) -> Dimension:
    return _UNITS[unit].dimension


@dataclass(frozen=True, slots=True)
class Quantity:
    magnitude: float
    unit: Unit

    def __post_init__(self) -> None:
        if isinstance(self.magnitude, bool) or not math.isfinite(self.magnitude):
            raise InvalidValueError("A quantity needs a finite numeric magnitude.")

    @property
    def dimension(self) -> Dimension:
        return dimension_of(self.unit)

    def to(self, unit: Unit) -> "Quantity":
        """Return a converted copy. The original quantity is never changed."""
        if unit is self.unit:
            return self
        source, target = _UNITS[self.unit], _UNITS[unit]
        if source.dimension is not target.dimension:
            raise UnitError(
                f"Cannot convert {self.unit} ({source.dimension}) to {unit} ({target.dimension})."
            )
        base = self.magnitude * source.scale + source.offset
        return Quantity((base - target.offset) / target.scale, unit)


class UnknownReason(StrEnum):
    NOT_PROVIDED = "not_provided"
    NOT_AVAILABLE = "not_available"
    NOT_ESTABLISHED = "not_established"
    NOT_APPLICABLE = "not_applicable"
    INCOMPLETE_INPUT = "incomplete_input"


@dataclass(frozen=True, slots=True)
class Unknown:
    """An explicitly unknown value. It must never be converted to zero."""

    reason: UnknownReason
    explanation: str


@dataclass(frozen=True, slots=True)
class UncertaintyNotStated:
    """No uncertainty is available. This does not mean zero uncertainty."""

    kind: Literal["not_stated"] = "not_stated"


@dataclass(frozen=True, slots=True)
class StandardUncertainty:
    value: Quantity
    kind: Literal["standard"] = "standard"

    def __post_init__(self) -> None:
        _require_non_negative(self.value)


@dataclass(frozen=True, slots=True)
class ExpandedUncertainty:
    """Half-width of an interval, with its coverage factor (JCGM 100:2008)."""

    half_width: Quantity
    coverage_factor: float
    kind: Literal["expanded"] = "expanded"

    def __post_init__(self) -> None:
        _require_non_negative(self.half_width)
        if not (math.isfinite(self.coverage_factor) and self.coverage_factor > 0):
            raise InvalidValueError("The coverage factor must be positive.")


@dataclass(frozen=True, slots=True)
class UncertaintyInterval:
    lower: Quantity
    upper: Quantity
    meaning: str
    kind: Literal["interval"] = "interval"

    def __post_init__(self) -> None:
        if self.lower.magnitude > self.upper.to(self.lower.unit).magnitude:
            raise InvalidValueError("The lower limit exceeds the upper limit.")


type Uncertainty = (
    UncertaintyNotStated | StandardUncertainty | ExpandedUncertainty | UncertaintyInterval
)


@dataclass(frozen=True, slots=True)
class UncertaintyNotPropagated:
    """A calculated value whose input uncertainty was not carried through."""

    reason: str
    kind: Literal["not_propagated"] = "not_propagated"


@dataclass(frozen=True, slots=True)
class MethodErrorBound:
    """Largest expected deviation of the method itself. It ignores input uncertainty.

    It comes from comparison with a reference. It is not a confidence interval.
    """

    half_width: Quantity
    meaning: str
    kind: Literal["method_error_bound"] = "method_error_bound"


type ResultUncertainty = Uncertainty | UncertaintyNotPropagated | MethodErrorBound


def _require_non_negative(quantity: Quantity) -> None:
    if quantity.magnitude < 0:
        raise InvalidValueError("An uncertainty cannot be negative.")
    if quantity.dimension is Dimension.TEMPERATURE and quantity.unit is not Unit.KELVIN:
        raise UnitError("State a temperature uncertainty in K, because it is a difference.")


def uncertainty_bounds(value: Quantity, uncertainty: Uncertainty) -> tuple[float, float] | None:
    """Return stated bounds in the unit of ``value``, or None when none are stated.

    A standard uncertainty is used as one standard deviation without expansion.
    """
    if isinstance(uncertainty, UncertaintyNotStated):
        return None
    if isinstance(uncertainty, UncertaintyInterval):
        return (
            uncertainty.lower.to(value.unit).magnitude,
            uncertainty.upper.to(value.unit).magnitude,
        )
    half = (
        uncertainty.value
        if isinstance(uncertainty, StandardUncertainty)
        else uncertainty.half_width
    )
    if value.dimension is Dimension.TEMPERATURE:
        # A temperature difference has no offset; 1 K = 1.8 degF.
        width = half.magnitude * (1.8 if value.unit is Unit.FAHRENHEIT else 1.0)
    else:
        width = half.to(value.unit).magnitude
    return value.magnitude - width, value.magnitude + width


def require_convertible(value: Quantity, uncertainty: Uncertainty) -> None:
    """Reject an uncertainty of another dimension, and magnitudes that overflow."""
    if isinstance(uncertainty, StandardUncertainty | ExpandedUncertainty):
        width = (
            uncertainty.value
            if isinstance(uncertainty, StandardUncertainty)
            else uncertainty.half_width
        )
        if width.dimension is not value.dimension:
            raise UnitError(f"The uncertainty of a {value.dimension} needs a unit of that kind.")
    bounds = uncertainty_bounds(value, uncertainty) or ()
    for magnitude in (value.magnitude, *bounds):
        for unit in Unit:
            if dimension_of(unit) is value.dimension:
                Quantity(magnitude, value.unit).to(unit)
