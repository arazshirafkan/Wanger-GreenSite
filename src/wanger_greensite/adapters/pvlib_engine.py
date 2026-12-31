"""Optional comparison with pvlib, an external engine under the BSD 3-Clause licence.

pvlib is not installed with GreenSite. Without it, the method is blocked and says so.
Its results have their own names and never replace the results of GreenSite.
"""

import math
from collections.abc import Callable
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
from typing import Protocol

from wanger_greensite.analysis.contracts import AnalysisInputs, IndicatorOutput, budget
from wanger_greensite.domain.analysis import (
    AnalysisMethod,
    IndicatorValue,
    InputKind,
    InputName,
    OutputDefinition,
    UncertaintyTreatment,
    ValidationStatus,
)
from wanger_greensite.domain.errors import InvalidValueError
from wanger_greensite.domain.geometry import SoftwareVersion
from wanger_greensite.domain.quantities import Quantity, Unit, Unknown, UnknownReason

T = UncertaintyTreatment


class SunPosition(Protocol):
    @property
    def altitude(self) -> float: ...

    @property
    def azimuth(self) -> float | None: ...


ADAPTER_VERSION = "1.0"


def _installed() -> str | None:
    try:
        return version("pvlib")
    except PackageNotFoundError:
        return None


class PvlibSolarCheckEngine:
    """Implements ``ExternalEngine``."""

    def __init__(self, own_position: Callable[[float, float, datetime], SunPosition]) -> None:
        self._own_position = own_position
        found = _installed()
        self.software = SoftwareVersion("pvlib", found) if found else None
        self.unavailable = (
            None if found else "The package pvlib is not installed. See docs/INSTALLATION.md."
        )
        # Another version of the engine is another method version, so old results become stale.
        engine = f"pvlib {found}" if found else "pvlib not installed"
        self.method = AnalysisMethod(
            id="pvlib-solar-check",
            version=f"{ADAPTER_VERSION} ({engine})",
            name="Solar position by pvlib",
            category="cross-check",
            description=(
                "Position of the sun by the NREL algorithm in the external engine pvlib, and how "
                "far the position of GreenSite is from it."
            ),
            required_inputs=(InputName.LOCATION, InputName.INSTANT),
            outputs=(
                OutputDefinition("pvlib_solar_altitude", Unit.DEGREE, "Without refraction"),
                OutputDefinition("pvlib_solar_azimuth", Unit.DEGREE, "Clockwise from true north"),
                OutputDefinition("solar_angle_difference", Unit.DEGREE, "Between both directions"),
            ),
            limitations=(
                "Agreement between two programs does not prove that either is right on site.",
                "The results of GreenSite stay the ones used in reports and comparisons.",
            ),
            applicability="A comparison on request. It is not part of a normal run.",
            validation_status=ValidationStatus.EXPERIMENTAL,
            validation_note="Only the adapter is tested here. pvlib has its own validation.",
            uncertainty_note="Not propagated: the location has no stated uncertainty.",
            uncertainty_budget=budget(
                input=(T.NOT_QUANTIFIED, "The location has no stated uncertainty."),
                measurement=(T.NOT_APPLICABLE, "No measurement takes part."),
                model=(T.NOT_QUANTIFIED, "The accuracy of pvlib is stated by its authors."),
                numerical=(T.NEGLIGIBLE, "Rounding of double precision only."),
                scenario=(T.NOT_APPLICABLE, "No scenario takes part."),
            ),
            supported_geometry="A point: the boundary centroid, or else the stated site location.",
            supported_crs="Any CRS supported for boundaries; WGS 84 for a stated location.",
            preconditions=("The instant has a UTC offset.",),
            error_conditions=("Blocked if pvlib is not installed.",),
            on_request=True,
        )

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        # Imported here, so that GreenSite starts without the optional package.
        import pandas
        from pvlib import solarposition

        location, instant = inputs.location, inputs.parameters.instant
        assert location is not None and instant is not None
        own = self._own_position(location.latitude, location.longitude, instant)
        table = solarposition.get_solarposition(
            pandas.DatetimeIndex([pandas.Timestamp(instant)]),
            location.latitude,
            location.longitude,
            altitude=0,
            method="nrel_numpy",
        )
        altitude = float(table["elevation"].iloc[0])
        azimuth = float(table["azimuth"].iloc[0])
        if not (-90 <= altitude <= 90 and 0 <= azimuth <= 360):
            raise InvalidValueError("The external engine returned an impossible direction.")
        uses = (inputs.location_source, InputKind.PARAMETER)
        difference: IndicatorValue
        if own.azimuth is None:
            text = "Azimuth is undefined at the zenith or a pole."
            difference = Unknown(UnknownReason.NOT_APPLICABLE, text)
        else:
            between = angle_between((own.altitude, own.azimuth), (altitude, azimuth))
            difference = Quantity(between, Unit.DEGREE)
        return (
            IndicatorOutput("pvlib_solar_altitude", Quantity(altitude, Unit.DEGREE), uses),
            IndicatorOutput("pvlib_solar_azimuth", Quantity(azimuth, Unit.DEGREE), uses),
            IndicatorOutput("solar_angle_difference", difference, uses),
        )


def angle_between(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Return the angle in degrees between two directions given by altitude and azimuth."""
    x, y = (_vector(*direction) for direction in (a, b))
    cross = math.hypot(
        x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]
    )
    # Unlike the arc cosine, this stays exact for small angles.
    return math.degrees(math.atan2(cross, sum(p * q for p, q in zip(x, y, strict=True))))


def _vector(altitude: float, azimuth: float) -> tuple[float, float, float]:
    up, turn = math.radians(altitude), math.radians(azimuth)
    return math.cos(up) * math.sin(turn), math.cos(up) * math.cos(turn), math.sin(up)
