"""Methods that evaluate a design scenario from its explicit assumptions."""

import math

from wanger_greensite.analysis.contracts import AnalysisInputs, IndicatorOutput
from wanger_greensite.analysis.solar import sun_position
from wanger_greensite.domain.analysis import (
    AnalysisMethod,
    IndicatorValue,
    InputKind,
    InputName,
    OutputDefinition,
    ValidationStatus,
)
from wanger_greensite.domain.entities import ScenarioParameterName as Name
from wanger_greensite.domain.quality import FlagCode, QualityFlag
from wanger_greensite.domain.quantities import Quantity, Unit, Unknown, UnknownReason


def _parameter(inputs: AnalysisInputs, name: Name, unit: Unit) -> float:
    assert inputs.scenario is not None
    quantity = inputs.scenario.parameter(name)
    assert quantity is not None
    return quantity.to(unit).magnitude


class ScenarioMassingEngine:
    method = AnalysisMethod(
        id="scenario-massing",
        version="1.0",
        name="Rectangular massing",
        category="massing",
        description=(
            "Arithmetic for a rectangular block with identical floors and a flat roof: "
            "footprint L*W, height n*h, volume, exposed wall and roof area, and their ratio."
        ),
        required_inputs=(
            InputName.SCENARIO,
            InputName.BUILDING_LENGTH,
            InputName.BUILDING_WIDTH,
            InputName.FLOOR_COUNT,
            InputName.FLOOR_TO_FLOOR_HEIGHT,
        ),
        outputs=(
            OutputDefinition("footprint_area", Unit.SQUARE_METRE, "Ground area covered"),
            OutputDefinition("gross_floor_area", Unit.SQUARE_METRE, "Footprint times floors"),
            OutputDefinition("building_height", Unit.METRE, "Floors times floor height"),
            OutputDefinition("enclosed_volume", Unit.CUBIC_METRE, "Outer volume"),
            OutputDefinition("exposed_surface_area", Unit.SQUARE_METRE, "Walls and roof, no floor"),
            OutputDefinition("surface_to_volume", Unit.PER_METRE, "Exposed surface per volume"),
        ),
        limitations=(
            "Every building is treated as one rectangular block.",
            "Outer dimensions; gross floor area here is not a statutory definition.",
            "Not an energy or structural assessment.",
        ),
        applicability="Early massing alternatives only.",
        validation_status=ValidationStatus.DEFINITION,
        validation_note="Arithmetic checked against a hand-calculated example.",
    )

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        length = _parameter(inputs, Name.BUILDING_LENGTH, Unit.METRE)
        width = _parameter(inputs, Name.BUILDING_WIDTH, Unit.METRE)
        floors = _parameter(inputs, Name.FLOOR_COUNT, Unit.COUNT)
        height = floors * _parameter(inputs, Name.FLOOR_TO_FLOOR_HEIGHT, Unit.METRE)
        footprint = length * width
        volume = footprint * height
        surface = 2 * (length + width) * height + footprint
        values = {
            "footprint_area": Quantity(footprint, Unit.SQUARE_METRE),
            "gross_floor_area": Quantity(footprint * floors, Unit.SQUARE_METRE),
            "building_height": Quantity(height, Unit.METRE),
            "enclosed_volume": Quantity(volume, Unit.CUBIC_METRE),
            "exposed_surface_area": Quantity(surface, Unit.SQUARE_METRE),
            "surface_to_volume": Quantity(surface / volume, Unit.PER_METRE),
        }
        return tuple(IndicatorOutput(k, v, (InputKind.SCENARIO,)) for k, v in values.items())


class ScenarioSiteUseEngine:
    method = AnalysisMethod(
        id="scenario-site-use",
        version="1.0",
        name="Site coverage and floor area ratio",
        category="massing",
        description="Footprint, and gross floor area, each divided by the site area.",
        required_inputs=(
            InputName.VERIFIED_BOUNDARY,
            InputName.SCENARIO,
            InputName.BUILDING_LENGTH,
            InputName.BUILDING_WIDTH,
            InputName.FLOOR_COUNT,
        ),
        outputs=(
            OutputDefinition("site_coverage", Unit.RATIO, "Footprint per site area"),
            OutputDefinition("floor_area_ratio", Unit.RATIO, "Gross floor area per site area"),
        ),
        limitations=(
            "Not a zoning or code-compliance check; legal definitions differ by jurisdiction.",
            "A coverage below 1 does not show that the block fits inside the boundary.",
        ),
        applicability="Early massing alternatives only.",
        validation_status=ValidationStatus.DEFINITION,
        validation_note="Arithmetic checked against a hand-calculated example.",
    )

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        assert inputs.measures is not None
        site_area = inputs.measures.area.magnitude
        footprint = _parameter(inputs, Name.BUILDING_LENGTH, Unit.METRE) * _parameter(
            inputs, Name.BUILDING_WIDTH, Unit.METRE
        )
        floors = _parameter(inputs, Name.FLOOR_COUNT, Unit.COUNT)
        flags = (
            (QualityFlag(FlagCode.EXCEEDS_SITE, "The footprint is larger than the site."),)
            if footprint > site_area
            else ()
        )
        uses = (InputKind.BOUNDARY, InputKind.SCENARIO)
        return (
            IndicatorOutput(
                "site_coverage", Quantity(footprint / site_area, Unit.RATIO), uses, flags
            ),
            IndicatorOutput(
                "floor_area_ratio",
                Quantity(footprint * floors / site_area, Unit.RATIO),
                uses,
                flags,
            ),
        )


class FacadeSunEngine:
    method = AnalysisMethod(
        id="facade-sun-geometry",
        version="1.0",
        name="Direct sun on the main facade",
        category="solar-geometry",
        description=(
            "Incidence angle on the vertical main facade, cos(i) = cos(alt)*cos(az - facade), and "
            "the window height shaded by an overhang, d*tan(alt)/cos(az - facade)."
        ),
        required_inputs=(
            InputName.LOCATION,
            InputName.INSTANT,
            InputName.SCENARIO,
            InputName.MAIN_FACADE_AZIMUTH,
            InputName.WINDOW_HEIGHT,
            InputName.OVERHANG_DEPTH,
        ),
        outputs=(
            OutputDefinition("facade_incidence_angle", Unit.DEGREE, "0 is perpendicular"),
            OutputDefinition("window_shaded_fraction", Unit.RATIO, "Share of window height"),
        ),
        limitations=(
            "Describes one instant only; it is not an annual or energy assessment.",
            "The overhang is at the window head and wider than the window.",
            "Shading by surroundings is ignored, so real direct sun may be less.",
        ),
        applicability="Vertical facades with a horizontal overhang.",
        validation_status=ValidationStatus.REFERENCE_TESTED,
        validation_note="Projection checked against an independent three-dimensional ray test.",
    )

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        location, instant = inputs.location, inputs.parameters.instant
        assert location is not None and instant is not None
        facade = _parameter(inputs, Name.MAIN_FACADE_AZIMUTH, Unit.DEGREE)
        window = _parameter(inputs, Name.WINDOW_HEIGHT, Unit.METRE)
        overhang = _parameter(inputs, Name.OVERHANG_DEPTH, Unit.METRE)
        sun = sun_position(location.latitude, location.longitude, instant)
        incidence = facade_incidence(sun.altitude, sun.azimuth, facade)
        first: IndicatorValue
        second: IndicatorValue
        if incidence is None or sun.azimuth is None:
            first = second = Unknown(
                UnknownReason.NOT_APPLICABLE, "No direct sun reaches the facade at this instant."
            )
        else:
            first = Quantity(incidence, Unit.DEGREE)
            second = Quantity(
                shaded_fraction(sun.altitude, sun.azimuth, facade, overhang, window), Unit.RATIO
            )
        uses = (inputs.location_source, InputKind.SCENARIO, InputKind.PARAMETER)
        return (
            IndicatorOutput("facade_incidence_angle", first, uses),
            IndicatorOutput("window_shaded_fraction", second, uses),
        )


def facade_incidence(altitude: float, azimuth: float | None, facade: float) -> float | None:
    """Return the incidence angle in degrees, or None without direct sun."""
    if altitude <= 0 or azimuth is None:
        return None
    cosine = math.cos(math.radians(altitude)) * math.cos(math.radians(azimuth - facade))
    return math.degrees(math.acos(cosine)) if cosine > 1e-9 else None


def shaded_fraction(
    altitude: float, azimuth: float, facade: float, overhang: float, window: float
) -> float:
    drop = overhang * math.tan(math.radians(altitude)) / math.cos(math.radians(azimuth - facade))
    return min(1.0, drop / window)
