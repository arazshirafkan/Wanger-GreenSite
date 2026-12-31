"""Methods that need only the site: geometry, solar geometry, and climate summaries."""

import math
from zoneinfo import ZoneInfo

from wanger_greensite.analysis.contracts import AnalysisInputs, IndicatorOutput
from wanger_greensite.analysis.solar import sun_day, sun_position
from wanger_greensite.domain.analysis import (
    AnalysisMethod,
    IndicatorValue,
    InputKind,
    InputName,
    OutputDefinition,
    ValidationStatus,
)
from wanger_greensite.domain.entities import ClimateSeries, ClimateVariable, SampleStatistic
from wanger_greensite.domain.quality import FlagCode, QualityFlag
from wanger_greensite.domain.quantities import Quantity, Unit, Unknown, UnknownReason

FACINGS = ("north", "east", "south", "west")
MINUTES_PER_DAY = 1440


class SiteGeometryEngine:
    method = AnalysisMethod(
        id="site-geometry",
        version="1.0",
        name="Site geometry",
        category="geometry",
        description=(
            "Geodesic area and perimeter on the ellipsoid of the boundary's datum, extent, "
            "centroid, and Polsby-Popper compactness 4*pi*A/P^2."
        ),
        required_inputs=(InputName.VERIFIED_BOUNDARY,),
        outputs=(
            OutputDefinition("site_area", Unit.SQUARE_METRE, "Area, excluding holes"),
            OutputDefinition("site_perimeter", Unit.METRE, "Length of all rings, holes included"),
            OutputDefinition("extent_west", Unit.DEGREE, "Lowest longitude"),
            OutputDefinition("extent_south", Unit.DEGREE, "Lowest latitude"),
            OutputDefinition("extent_east", Unit.DEGREE, "Highest longitude"),
            OutputDefinition("extent_north", Unit.DEGREE, "Highest latitude"),
            OutputDefinition("centroid_longitude", Unit.DEGREE, "Centroid longitude"),
            OutputDefinition("centroid_latitude", Unit.DEGREE, "Centroid latitude"),
            OutputDefinition("compactness", Unit.RATIO, "1 for a circle, towards 0 when elongated"),
        ),
        limitations=(
            "Horizontal area only; terrain slope is ignored.",
            "Accuracy is limited by the supplied coordinates, whose uncertainty is not propagated.",
            "The result is not a cadastral or legal area.",
        ),
        applicability="Any verified two-dimensional boundary that does not cross 180 degrees.",
        validation_status=ValidationStatus.REFERENCE_TESTED,
        validation_note="Checked against closed-form ellipsoid and grid-square references.",
    )

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        m = inputs.measures
        assert m is not None
        compactness = 4 * math.pi * m.area.magnitude / m.perimeter.magnitude**2
        values: dict[str, Quantity] = {
            "site_area": m.area,
            "site_perimeter": m.perimeter,
            "extent_west": Quantity(m.west, Unit.DEGREE),
            "extent_south": Quantity(m.south, Unit.DEGREE),
            "extent_east": Quantity(m.east, Unit.DEGREE),
            "extent_north": Quantity(m.north, Unit.DEGREE),
            "centroid_longitude": Quantity(m.centroid.longitude, Unit.DEGREE),
            "centroid_latitude": Quantity(m.centroid.latitude, Unit.DEGREE),
            "compactness": Quantity(compactness, Unit.RATIO),
        }
        return tuple(IndicatorOutput(k, v, (InputKind.BOUNDARY,)) for k, v in values.items())


class BoundaryOrientationEngine:
    method = AnalysisMethod(
        id="boundary-orientation",
        version="1.0",
        name="Boundary orientation",
        category="geometry",
        description=(
            "Bearing of the long axis of the minimum rotated rectangle, and the length of "
            "exterior boundary facing each 90-degree compass sector."
        ),
        required_inputs=(InputName.VERIFIED_BOUNDARY,),
        outputs=(
            OutputDefinition("long_axis_bearing", Unit.DEGREE, "0 to below 180, from true north"),
            *(
                OutputDefinition(f"boundary_facing_{f}", Unit.METRE, f"Boundary facing {f}")
                for f in FACINGS
            ),
        ),
        limitations=(
            "Describes the boundary, not a building or its exposure.",
            "Surrounding buildings, vegetation, and terrain are not considered.",
        ),
        applicability="Bearings are relative to true north at the site centre.",
        validation_status=ValidationStatus.REFERENCE_TESTED,
        validation_note="Checked against rectangles constructed at known geodesic bearings.",
    )

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        assert inputs.boundary is not None and inputs.measures is not None
        m = inputs.measures
        flags = tuple(
            f
            for f in inputs.boundary.verification.flags
            if f.code is FlagCode.AMBIGUOUS_ORIENTATION
        )
        bearing: IndicatorValue = Quantity(m.long_axis_bearing, Unit.DEGREE)
        if flags:
            bearing = Unknown(UnknownReason.NOT_APPLICABLE, flags[0].explanation)
        uses = (InputKind.BOUNDARY,)
        return (
            IndicatorOutput("long_axis_bearing", bearing, uses, flags),
            *(
                IndicatorOutput(f"boundary_facing_{f}", Quantity(length, Unit.METRE), uses)
                for f, length in zip(FACINGS, m.facing_lengths, strict=True)
            ),
        )


_SOLAR_LIMITS = (
    "Geometry only: no irradiance, cloud, energy yield, or shading by surroundings.",
    "Assumes a level horizon at the site.",
)
_SOLAR_NOTE = (
    "Compared with the NREL solar position algorithm in pvlib; see docs/ANALYSIS_METHODS.md."
)


class SolarPositionEngine:
    method = AnalysisMethod(
        id="solar-position",
        version="1.0",
        name="Solar position",
        category="solar-geometry",
        description="Sun altitude and azimuth at one instant, from the Meeus/NOAA equations.",
        required_inputs=(InputName.LOCATION, InputName.INSTANT),
        outputs=(
            OutputDefinition("solar_altitude", Unit.DEGREE, "Above the horizon, no refraction"),
            OutputDefinition("solar_azimuth", Unit.DEGREE, "Clockwise from true north"),
        ),
        limitations=_SOLAR_LIMITS,
        applicability="Years 1901 to 2099.",
        validation_status=ValidationStatus.REFERENCE_TESTED,
        validation_note=_SOLAR_NOTE,
    )

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        location, instant = inputs.location, inputs.parameters.instant
        assert location is not None and instant is not None
        sun = sun_position(location.latitude, location.longitude, instant)
        azimuth: IndicatorValue = (
            Unknown(UnknownReason.NOT_APPLICABLE, "Azimuth is undefined at the zenith or a pole.")
            if sun.azimuth is None
            else Quantity(sun.azimuth, Unit.DEGREE)
        )
        uses = (inputs.location_source, InputKind.PARAMETER)
        return (
            IndicatorOutput("solar_altitude", Quantity(sun.altitude, Unit.DEGREE), uses),
            IndicatorOutput("solar_azimuth", azimuth, uses),
        )


class SolarDayEngine:
    method = AnalysisMethod(
        id="solar-day",
        version="1.1",
        name="Sunrise, sunset, and solar noon",
        category="solar-geometry",
        description=(
            "Times when the sun's centre is 90.833 degrees from the zenith, which allows for "
            "standard refraction and the solar radius."
        ),
        required_inputs=(InputName.LOCATION, InputName.TIME_ZONE, InputName.DATE),
        outputs=(
            OutputDefinition("sunrise", None, "Local time"),
            OutputDefinition("solar_noon", None, "Local time"),
            OutputDefinition("sunset", None, "Local time"),
            OutputDefinition("day_length", Unit.HOUR, "Sunset minus sunrise"),
            OutputDefinition("solar_noon_altitude", Unit.DEGREE, "No refraction"),
        ),
        limitations=(
            *_SOLAR_LIMITS,
            "Real refraction varies, so observed times can differ by minutes, most at high "
            "latitudes.",
            "Beyond the polar circles, times can be over a minute off, and an event next to a "
            "period of polar day or night can be missed.",
        ),
        applicability="Years 1901 to 2099. The solar day is the one whose noon is on the date.",
        validation_status=ValidationStatus.REFERENCE_TESTED,
        validation_note=_SOLAR_NOTE,
    )

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        location, day, zone = inputs.location, inputs.parameters.day, inputs.site.time_zone
        assert location is not None and day is not None and zone is not None
        sun = sun_day(location.latitude, location.longitude, day, ZoneInfo(zone))
        absent = Unknown(
            UnknownReason.NOT_APPLICABLE,
            "No sunrise and sunset pair was found. The sun probably stays above or below the "
            "horizon; compare the noon altitude.",
        )
        length: IndicatorValue = absent
        if sun.sunrise and sun.sunset:
            # Subtracting local times would ignore a clock change between them.
            seconds = sun.sunset.timestamp() - sun.sunrise.timestamp()
            length = Quantity(seconds / 3600, Unit.HOUR)
        values: dict[str, IndicatorValue] = {
            "sunrise": sun.sunrise or absent,
            "solar_noon": sun.noon,
            "sunset": sun.sunset or absent,
            "day_length": length,
            "solar_noon_altitude": Quantity(sun.noon_altitude, Unit.DEGREE),
        }
        uses = (inputs.location_source, InputKind.PARAMETER)
        return tuple(IndicatorOutput(k, v, uses) for k, v in values.items())


_SUMMARY_UNITS = {
    ClimateVariable.AIR_TEMPERATURE: Unit.CELSIUS,
    ClimateVariable.RELATIVE_HUMIDITY: Unit.PERCENT,
    ClimateVariable.WIND_SPEED: Unit.METRE_PER_SECOND,
    ClimateVariable.SOLAR_IRRADIANCE: Unit.WATT_PER_SQUARE_METRE,
    ClimateVariable.PRECIPITATION: Unit.MILLIMETRE,
}


class ClimateSummaryEngine:
    method = AnalysisMethod(
        id="climate-summary",
        version="1.0",
        name="Climate series summary",
        category="climate",
        description=(
            "Completeness, mean, minimum, and maximum of each supplied series; precipitation "
            "totals; heating and cooling degree days from daily mean temperature, as the sum of "
            "max(0, base - T) and max(0, T - base)."
        ),
        required_inputs=(InputName.CLIMATE_SERIES,),
        outputs=(
            OutputDefinition("series_completeness", Unit.PERCENT, "Samples present"),
            OutputDefinition("series_mean", None, "Mean of present samples"),
            OutputDefinition("series_minimum", None, "Minimum of present samples"),
            OutputDefinition("series_maximum", None, "Maximum of present samples"),
            OutputDefinition("series_total", Unit.MILLIMETRE, "Precipitation total"),
            OutputDefinition("heating_degree_days", Unit.KELVIN_DAY, "Needs a stated base"),
            OutputDefinition("cooling_degree_days", Unit.KELVIN_DAY, "Needs a stated base"),
        ),
        limitations=(
            "Describes only the supplied period; it is not a climate normal or a forecast.",
            "The measurement location may not represent the site.",
            "Missing samples are never filled. Totals and degree days need a complete series.",
        ),
        applicability="Regularly sampled series with stated source and location.",
        validation_status=ValidationStatus.DEFINITION,
        validation_note="Arithmetic checked against hand-calculated synthetic examples.",
    )

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        return tuple(o for series in inputs.climate_series for o in _summarize(series, inputs))


def _summarize(series: ClimateSeries, inputs: AnalysisInputs) -> list[IndicatorOutput]:
    unit = _SUMMARY_UNITS[series.variable]
    present = [Quantity(v, series.unit).to(unit).magnitude for v in series.present_values]
    complete = len(present) == len(series.values)
    gap = Unknown(
        UnknownReason.INCOMPLETE_INPUT,
        f"{len(series.values) - len(present)} of {len(series.values)} samples are missing.",
    )
    flags = () if complete else (QualityFlag(FlagCode.INCOMPLETE, gap.explanation),)

    values: dict[str, IndicatorValue] = {
        "series_completeness": Quantity(100 * series.completeness, Unit.PERCENT)
    }
    if series.statistic is SampleStatistic.TOTAL:
        values["series_total"] = Quantity(sum(present), unit) if complete else gap
    elif present:
        values["series_mean"] = Quantity(sum(present) / len(present), unit)
        values["series_minimum"] = Quantity(min(present), unit)
        values["series_maximum"] = Quantity(max(present), unit)
    else:
        values["series_mean"] = values["series_minimum"] = values["series_maximum"] = gap

    if series.variable is ClimateVariable.AIR_TEMPERATURE:
        for name, base, sign in (
            ("heating_degree_days", inputs.parameters.heating_base, 1),
            ("cooling_degree_days", inputs.parameters.cooling_base, -1),
        ):
            if base is not None:
                values[name] = _degree_days(series, present, base, sign) if complete else gap
    uses = (InputKind.CLIMATE_SERIES, InputKind.PARAMETER)
    return [IndicatorOutput(k, v, uses, flags, subject=series.id) for k, v in values.items()]


def _degree_days(
    series: ClimateSeries, celsius: list[float], base: Quantity, sign: int
) -> IndicatorValue:
    if series.statistic is not SampleStatistic.MEAN or series.interval_minutes != MINUTES_PER_DAY:
        return Unknown(
            UnknownReason.NOT_APPLICABLE, "Degree days need a series of daily mean temperatures."
        )
    threshold = base.to(Unit.CELSIUS).magnitude
    return Quantity(sum(max(0.0, sign * (threshold - t)) for t in celsius), Unit.KELVIN_DAY)
