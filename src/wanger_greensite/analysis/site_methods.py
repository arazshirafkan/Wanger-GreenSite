"""Methods that need only the site: geometry, solar geometry, and climate summaries."""

import math
from datetime import datetime
from zoneinfo import ZoneInfo

from wanger_greensite.analysis.contracts import AnalysisInputs, IndicatorOutput, budget
from wanger_greensite.analysis.solar import MAX_ANGLE_ERROR_DEG, sun_day, sun_position
from wanger_greensite.analysis.uncertainty import boundary_uncertainty
from wanger_greensite.domain.analysis import (
    AnalysisMethod,
    IndicatorValue,
    InputKind,
    InputName,
    OutputDefinition,
    UncertaintyTreatment,
    ValidationStatus,
)
from wanger_greensite.domain.climate_files import implausible_count
from wanger_greensite.domain.entities import ClimateSeries, ClimateVariable, SampleStatistic
from wanger_greensite.domain.geometry import GeographicPoint
from wanger_greensite.domain.quality import FlagCode, QualityFlag
from wanger_greensite.domain.quantities import (
    ExpandedUncertainty,
    MethodErrorBound,
    Quantity,
    ResultUncertainty,
    StandardUncertainty,
    Uncertainty,
    Unit,
    Unknown,
    UnknownReason,
    uncertainty_bounds,
)

FACINGS = ("north", "east", "south", "west")
MINUTES_PER_DAY = 1440
T = UncertaintyTreatment
_ROUNDING = (T.NEGLIGIBLE, "Rounding of double precision only.")
_NO_SCENARIO = (T.NOT_APPLICABLE, "No scenario takes part.")
_DEFINED = (T.NOT_APPLICABLE, "The result is a definition, not a model.")
_NOT_LEGAL = (T.NOT_QUANTIFIED, "Whether the boundary is the legal one is not assessed.")
_NOT_LOCATED = (T.NOT_QUANTIFIED, "The location has no stated uncertainty.")


class SiteGeometryEngine:
    method = AnalysisMethod(
        id="site-geometry",
        version="1.1",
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
            "Accuracy is limited by the supplied coordinates. A common error of all vertices, "
            "such as a wrong scale, is not covered by the stated uncertainty.",
            "The result is not a cadastral or legal area.",
        ),
        applicability="Any verified two-dimensional boundary that does not cross 180 degrees.",
        validation_status=ValidationStatus.REFERENCE_TESTED,
        validation_note="Checked against closed-form, grid-square, and GeographicLib references.",
        uncertainty_note="A stated position uncertainty is carried through to area and perimeter, "
        "with independent errors between vertices. It is not carried through to the other results.",
        uncertainty_budget=budget(
            input=_NOT_LEGAL,
            measurement=(T.PROPAGATED, "The stated position uncertainty of the vertices."),
            model=(T.NOT_QUANTIFIED, "The ground is treated as level."),
            numerical=_ROUNDING,
            scenario=_NO_SCENARIO,
        ),
        supported_geometry="Valid Polygon or MultiPolygon, with holes, of up to 10,000 vertices.",
        supported_crs="Geographic or projected EPSG or OGC CRSs on an Earth datum. Not west-axis "
        "CRSs.",
        units="Coordinates in the units of their CRS.",
        preconditions=(
            "The boundary passed the validity checks and its CRS is known.",
            "The boundary does not cross the 180 degree meridian.",
        ),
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
        assert inputs.boundary is not None
        area, perimeter = boundary_uncertainty(inputs.boundary)
        known = {"site_area": area, "site_perimeter": perimeter}
        return tuple(
            IndicatorOutput(k, v, (InputKind.BOUNDARY,), uncertainty=known.get(k))
            for k, v in values.items()
        )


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
        uncertainty_note="A position uncertainty of the boundary is not carried through to "
        "bearings.",
        uncertainty_budget=budget(
            input=_NOT_LEGAL,
            measurement=(T.NOT_QUANTIFIED, "The boundary position is not carried through."),
            model=_DEFINED,
            numerical=_ROUNDING,
            scenario=_NO_SCENARIO,
        ),
        supported_geometry="Valid Polygon or MultiPolygon, with holes, of up to 10,000 vertices.",
        supported_crs="Geographic or projected EPSG or OGC CRSs on an Earth datum. Not west-axis "
        "CRSs.",
        units="Coordinates in the units of their CRS.",
        preconditions=(
            "The boundary passed the validity checks and its CRS is known.",
            "The boundary does not cross the 180 degree meridian.",
        ),
        error_conditions=("The long axis is unknown when the two sides are nearly equal.",),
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
    "Compared with the NREL solar position algorithm in pvlib and with Astropy; "
    "see docs/SCIENTIFIC_VALIDATION.md."
)


_SOLAR_UNCERTAINTY = (
    "Results state the largest expected deviation of the method. The uncertainty of the location "
    "is not stated, so it is not propagated."
)
_SOLAR_BUDGET = budget(
    input=_NOT_LOCATED,
    measurement=(T.NOT_APPLICABLE, "No measurement takes part."),
    model=(T.BOUNDED, "The largest difference to reference implementations, rounded up."),
    numerical=_ROUNDING,
    scenario=_NO_SCENARIO,
)
_ANGLE_ERROR = "Rounded up from the largest difference to reference implementations"


def _angle_bound(degrees: float) -> MethodErrorBound:
    return MethodErrorBound(Quantity(degrees, Unit.DEGREE), _ANGLE_ERROR)


class SolarPositionEngine:
    method = AnalysisMethod(
        id="solar-position",
        version="1.1",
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
        uncertainty_note=_SOLAR_UNCERTAINTY,
        uncertainty_budget=_SOLAR_BUDGET,
        supported_geometry="A point: the boundary centroid, or else the stated site location.",
        supported_crs="Any CRS supported for boundaries; WGS 84 for a stated location.",
        preconditions=("The instant has a UTC offset.",),
        error_conditions=(
            "Fails outside the supported years.",
            "Azimuth is unknown at the zenith, the nadir, and the poles.",
        ),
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
            IndicatorOutput(
                "solar_altitude",
                Quantity(sun.altitude, Unit.DEGREE),
                uses,
                uncertainty=_angle_bound(MAX_ANGLE_ERROR_DEG),
            ),
            IndicatorOutput(
                "solar_azimuth",
                azimuth,
                uses,
                # The same error on the sky spans more degrees of azimuth near the zenith.
                uncertainty=_angle_bound(MAX_ANGLE_ERROR_DEG / math.cos(math.radians(sun.altitude)))
                if abs(sun.altitude) < 85
                else None,
            ),
        )


# Civil time differs from solar time by more than this almost nowhere.
MAX_ZONE_DIFFERENCE_H = 4.5


class SolarDayEngine:
    method = AnalysisMethod(
        id="solar-day",
        version="2.0",
        name="Sunrise, sunset, and solar noon",
        category="solar-geometry",
        description=(
            "Times when the sun's centre is 90.833 degrees from the zenith, which allows for "
            "standard refraction and the solar radius. Each time is found by bisection between "
            "the highest and lowest sun of the day."
        ),
        required_inputs=(InputName.LOCATION, InputName.TIME_ZONE, InputName.DATE),
        outputs=(
            OutputDefinition("sunrise", None, "Local time"),
            OutputDefinition("solar_noon", None, "Local time"),
            OutputDefinition("sunset", None, "Local time"),
            OutputDefinition("day_length", Unit.HOUR, "Elapsed time from sunrise to sunset"),
            OutputDefinition("solar_noon_altitude", Unit.DEGREE, "No refraction"),
        ),
        limitations=(
            *_SOLAR_LIMITS,
            "Real refraction varies, so observed times can differ by minutes, most at high "
            "latitudes.",
            "When the sun only grazes the horizon, a small angle error moves an event by minutes "
            "or removes it. Such results are flagged.",
        ),
        applicability="Years 1901 to 2099 and latitudes up to 89.5 degrees. The solar day is the "
        "one whose noon is on the stated local date.",
        validation_status=ValidationStatus.REFERENCE_TESTED,
        validation_note=_SOLAR_NOTE,
        uncertainty_note=_SOLAR_UNCERTAINTY,
        uncertainty_budget=_SOLAR_BUDGET,
        supported_geometry="A point: the boundary centroid, or else the stated site location.",
        supported_crs="Any CRS supported for boundaries; WGS 84 for a stated location.",
        preconditions=("The time zone is an IANA name, so its clock changes are known.",),
        error_conditions=(
            "Fails outside the supported years and latitudes.",
            "Fails for a date that the time zone skipped.",
            "Sunrise or sunset is unknown when the sun stays above or below the horizon.",
        ),
    )

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        location, day, zone = inputs.location, inputs.parameters.day, inputs.site.time_zone
        assert location is not None and day is not None and zone is not None
        sun = sun_day(location.latitude, location.longitude, day, ZoneInfo(zone))
        uses = (inputs.location_source, InputKind.PARAMETER)
        shared = _zone_flags(sun.noon, location.longitude)
        flags = shared
        margins = (sun.highest, sun.lowest_before, sun.lowest_after)
        if min(map(abs, margins)) < MAX_ANGLE_ERROR_DEG:
            flags += (
                QualityFlag(
                    FlagCode.GRAZING_SUN,
                    "The sun only grazes the horizon. Whether it rises or sets is within the "
                    "error of the method.",
                ),
            )
        outputs = []
        for name, event, lowest in (
            ("sunrise", sun.sunrise, sun.lowest_before),
            ("sunset", sun.sunset, sun.lowest_after),
        ):
            value: IndicatorValue = event.time if event else _absent(name, sun.highest, lowest)
            error = _time_bound(event.error_seconds) if event else None
            outputs.append(IndicatorOutput(name, value, uses, flags, uncertainty=error))
        length: IndicatorValue = Unknown(
            UnknownReason.NOT_APPLICABLE, "The sun does not both rise and set on this solar day."
        )
        error = None
        if sun.sunrise and sun.sunset:
            # Subtracting local times would ignore a clock change between them.
            seconds = sun.sunset.time.timestamp() - sun.sunrise.time.timestamp()
            length = Quantity(seconds / 3600, Unit.HOUR)
            if sun.sunrise.error_seconds is not None and sun.sunset.error_seconds is not None:
                error = _time_bound(sun.sunrise.error_seconds + sun.sunset.error_seconds)
        return (
            *outputs,
            IndicatorOutput("solar_noon", sun.noon, uses, shared, uncertainty=_time_bound(0.0)),
            IndicatorOutput("day_length", length, uses, flags, uncertainty=error),
            IndicatorOutput(
                "solar_noon_altitude",
                Quantity(sun.noon_altitude, Unit.DEGREE),
                uses,
                shared,
                uncertainty=_angle_bound(MAX_ANGLE_ERROR_DEG),
            ),
        )


def _absent(event: str, highest: float, lowest: float) -> Unknown:
    if highest <= 0:
        reason = "The sun stays below the horizon"
    else:
        assert lowest > 0
        reason = "The sun stays above the horizon"
    half = "before" if event == "sunrise" else "after"
    return Unknown(UnknownReason.NOT_APPLICABLE, f"No {event}. {reason} {half} solar noon.")


def _time_bound(seconds: float | None) -> MethodErrorBound | None:
    if seconds is None:
        return None
    # The transit itself can be off by the same angle: 0.02 degrees are 4.8 s.
    total = seconds + MAX_ANGLE_ERROR_DEG * 240
    return MethodErrorBound(
        Quantity(math.ceil(total), Unit.SECOND),
        f"Time shift for an angle error of {MAX_ANGLE_ERROR_DEG} degrees; refraction can vary more",
    )


def _zone_flags(noon: datetime, longitude: float) -> tuple[QualityFlag, ...]:
    offset = noon.utcoffset()
    assert offset is not None
    difference = (offset.total_seconds() / 3600 - longitude / 15 + 12) % 24 - 12
    if abs(difference) <= MAX_ZONE_DIFFERENCE_H:
        return ()
    return (
        QualityFlag(
            FlagCode.TIME_ZONE_MISMATCH,
            f"The time zone differs from solar time at the site by {abs(difference):.1f} hours. "
            "Check the time zone and the location.",
        ),
    )


_SUMMARY_UNITS = {
    ClimateVariable.AIR_TEMPERATURE: Unit.CELSIUS,
    ClimateVariable.RELATIVE_HUMIDITY: Unit.PERCENT,
    ClimateVariable.WIND_SPEED: Unit.METRE_PER_SECOND,
    ClimateVariable.SOLAR_IRRADIANCE: Unit.WATT_PER_SQUARE_METRE,
    ClimateVariable.PRECIPITATION: Unit.MILLIMETRE,
    ClimateVariable.WIND_DIRECTION: Unit.DEGREE,
    ClimateVariable.DEW_POINT_TEMPERATURE: Unit.CELSIUS,
    ClimateVariable.DIRECT_NORMAL_IRRADIANCE: Unit.WATT_PER_SQUARE_METRE,
    ClimateVariable.DIFFUSE_HORIZONTAL_IRRADIANCE: Unit.WATT_PER_SQUARE_METRE,
}


class ClimateSummaryEngine:
    method = AnalysisMethod(
        id="climate-summary",
        version="2.1",
        name="Climate series summary",
        category="climate",
        description=(
            "Completeness, mean, minimum, and maximum of each supplied series; precipitation "
            "totals; heating and cooling degree days from daily mean temperature, as the sum of "
            "max(0, base - T) and max(0, T - base)."
        ),
        required_inputs=(InputName.CLIMATE_SERIES,),
        optional_inputs=(InputName.HEATING_BASE, InputName.COOLING_BASE),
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
            "A daily sample covers 24 hours from the stated start, not a local calendar day.",
        ),
        applicability="Regularly sampled series with stated source and location.",
        validation_status=ValidationStatus.DEFINITION,
        validation_note="Arithmetic checked against hand-calculated synthetic examples.",
        uncertainty_note="Only means and totals carry an upper limit from the stated sample "
        "uncertainty. The effect on extremes and degree days is not established.",
        uncertainty_budget=budget(
            input=(T.NOT_QUANTIFIED, "Whether the series represents the site is not assessed."),
            measurement=(T.PROPAGATED, "An upper limit for means and totals only."),
            model=_DEFINED,
            numerical=_ROUNDING,
            scenario=_NO_SCENARIO,
        ),
        preconditions=("Samples are evenly spaced, and missing ones are marked.",),
        error_conditions=("The run is partial when samples are missing.",),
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
    flags: tuple[QualityFlag, ...] = (
        () if complete else (QualityFlag(FlagCode.INCOMPLETE, gap.explanation),)
    )
    if count := implausible_count(series):
        text = f"{count} samples lie outside the fixed limits of the WMO guidelines."
        flags += (QualityFlag(FlagCode.IMPLAUSIBLE_VALUES, text),)
    flags += _distance_flags(series, inputs.location)

    values: dict[str, IndicatorValue] = {
        "series_completeness": Quantity(100 * series.completeness, Unit.PERCENT)
    }
    if series.statistic is SampleStatistic.TOTAL:
        values["series_total"] = Quantity(sum(present), unit) if complete else gap
    elif series.variable is ClimateVariable.WIND_DIRECTION:
        # The mean of 359 and 1 degrees is not 180. See the method wind-summary.
        circular = Unknown(
            UnknownReason.NOT_APPLICABLE, "Directions have no arithmetic mean or extremes."
        )
        values["series_mean"] = values["series_minimum"] = values["series_maximum"] = circular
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
    uncertainties = {
        "series_mean": _summed(series.uncertainty, series, 1, unit),
        "series_total": _summed(series.uncertainty, series, len(present), unit),
    }
    return [
        IndicatorOutput(
            k,
            v,
            uses,
            flags,
            subject=series.id,
            uncertainty=uncertainties.get(k) if present else None,
        )
        for k, v in values.items()
    ]


def _summed(
    uncertainty: Uncertainty, series: ClimateSeries, count: int, unit: Unit
) -> ResultUncertainty | None:
    """Return an upper limit for the uncertainty of a sum of ``count`` samples, or of a mean.

    It holds for any correlation between the samples, because standard
    deviations add at most linearly.
    """
    if not isinstance(uncertainty, StandardUncertainty | ExpandedUncertainty):
        return None
    sample = Quantity(series.present_values[0] if series.present_values else 0.0, series.unit)
    bounds = uncertainty_bounds(sample, uncertainty)
    assert bounds is not None
    low, high = (Quantity(b, series.unit).to(unit).magnitude for b in bounds)
    # A temperature uncertainty is a difference, so it is stated in K.
    half = Quantity(count * (high - low) / 2, Unit.KELVIN if unit is Unit.CELSIUS else unit)
    if isinstance(uncertainty, StandardUncertainty):
        return StandardUncertainty(half)
    return ExpandedUncertainty(half, uncertainty.coverage_factor)


OFF_SITE_DISTANCE_KM = 10


def _distance_flags(series: ClimateSeries, site: GeographicPoint | None) -> tuple[QualityFlag, ...]:
    if series.measurement_point is None or site is None:
        return ()
    distance = _great_circle_km(series.measurement_point, site)
    if distance <= OFF_SITE_DISTANCE_KM:
        return ()
    return (
        QualityFlag(
            FlagCode.OFF_SITE_SOURCE,
            f"The series was measured about {distance:.0f} km from the site.",
        ),
    )


def _great_circle_km(a: GeographicPoint, b: GeographicPoint) -> float:
    """Distance on a sphere, which is within 0.6 % of the ellipsoid."""
    phi_a, phi_b = math.radians(a.latitude), math.radians(b.latitude)
    half = (
        math.sin((phi_b - phi_a) / 2) ** 2
        + math.cos(phi_a)
        * math.cos(phi_b)
        * math.sin(math.radians(b.longitude - a.longitude) / 2) ** 2
    )
    return 2 * 6371.0 * math.asin(math.sqrt(min(1.0, half)))


def _degree_days(
    series: ClimateSeries, celsius: list[float], base: Quantity, sign: int
) -> IndicatorValue:
    if series.statistic is not SampleStatistic.MEAN or series.interval_minutes != MINUTES_PER_DAY:
        return Unknown(
            UnknownReason.NOT_APPLICABLE, "Degree days need a series of daily mean temperatures."
        )
    threshold = base.to(Unit.CELSIUS).magnitude
    return Quantity(sum(max(0.0, sign * (threshold - t)) for t in celsius), Unit.KELVIN_DAY)
