"""Methods that evaluate a design scenario from its explicit assumptions."""

import math
from collections.abc import Callable

from wanger_greensite.analysis.contracts import AnalysisInputs, IndicatorOutput, budget
from wanger_greensite.analysis.solar import sun_position
from wanger_greensite.analysis.uncertainty import Input, boundary_uncertainty, propagate
from wanger_greensite.domain.analysis import (
    AnalysisMethod,
    IndicatorValue,
    InputKind,
    InputName,
    OutputDefinition,
    UncertaintyTreatment,
    ValidationStatus,
)
from wanger_greensite.domain.entities import ScenarioParameterName as Name
from wanger_greensite.domain.quality import FlagCode, QualityFlag
from wanger_greensite.domain.quantities import (
    Quantity,
    StandardUncertainty,
    Unit,
    Unknown,
    UnknownReason,
)

T = UncertaintyTreatment
_ROUNDING = (T.NEGLIGIBLE, "Rounding of double precision only.")
_CHOICES = (T.NOT_QUANTIFIED, "Compare scenarios to see the effect of the choices.")


def _parameter(inputs: AnalysisInputs, name: Name, unit: Unit) -> float:
    assert inputs.scenario is not None
    quantity = inputs.scenario.parameter(name)
    assert quantity is not None
    return quantity.to(unit).magnitude


def _uncertain_inputs(inputs: AnalysisInputs, names: tuple[Name, ...]) -> list[Input]:
    """Return lengths in metres with their stated uncertainty."""
    assert inputs.scenario is not None
    return [
        (p.name.value, p.value.to(Unit.METRE), p.uncertainty)
        for name in names
        for p in inputs.scenario.parameters
        if p.name is name
    ]


class ScenarioMassingEngine:
    method = AnalysisMethod(
        id="scenario-massing",
        version="1.1",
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
        uncertainty_note="Stated parameter uncertainties are carried through. Without them the "
        "result says so.",
        uncertainty_budget=budget(
            input=(T.PROPAGATED, "The stated uncertainties of the scenario parameters."),
            measurement=(T.NOT_APPLICABLE, "No measurement takes part."),
            model=(T.NOT_QUANTIFIED, "Every building is treated as one rectangular block."),
            numerical=_ROUNDING,
            scenario=_CHOICES,
        ),
        preconditions=("Every parameter is greater than zero.",),
        error_conditions=("Fails if a result is too large for a number.",),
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
        plan = (Name.BUILDING_LENGTH, Name.BUILDING_WIDTH)
        block = (*plan, Name.FLOOR_TO_FLOOR_HEIGHT)
        # Each function rises or falls steadily with every argument.
        formulas: dict[str, tuple[tuple[Name, ...], Callable[..., float]]] = {
            "footprint_area": (plan, lambda x, y: x * y),
            "gross_floor_area": (plan, lambda x, y: x * y * floors),
            "building_height": ((Name.FLOOR_TO_FLOOR_HEIGHT,), lambda h: floors * h),
            "enclosed_volume": (block, lambda x, y, h: x * y * floors * h),
            "exposed_surface_area": (block, lambda x, y, h: 2 * (x + y) * floors * h + x * y),
            "surface_to_volume": (block, lambda x, y, h: 2 * (x + y) / (x * y) + 1 / (floors * h)),
        }
        return tuple(
            IndicatorOutput(
                k,
                v,
                (InputKind.SCENARIO,),
                uncertainty=propagate(
                    formulas[k][1], _uncertain_inputs(inputs, formulas[k][0]), v.unit
                ),
            )
            for k, v in values.items()
        )


class ScenarioSiteUseEngine:
    method = AnalysisMethod(
        id="scenario-site-use",
        version="1.2",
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
        uncertainty_note="Stated uncertainties of the block and of the boundary position are "
        "carried through.",
        uncertainty_budget=budget(
            input=(T.PROPAGATED, "The stated uncertainties of the scenario parameters."),
            measurement=(T.PROPAGATED, "The stated position uncertainty of the vertices."),
            model=(T.NOT_QUANTIFIED, "Every building is treated as one rectangular block."),
            numerical=_ROUNDING,
            scenario=_CHOICES,
        ),
        supported_geometry="Any verified boundary.",
        supported_crs="Any CRS supported for boundaries.",
        preconditions=("The boundary is verified and every parameter is greater than zero.",),
        error_conditions=("A footprint larger than the site is flagged, not refused.",),
    )

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        assert inputs.measures is not None
        site = inputs.measures.area
        site_area = site.magnitude
        footprint = _parameter(inputs, Name.BUILDING_LENGTH, Unit.METRE) * _parameter(
            inputs, Name.BUILDING_WIDTH, Unit.METRE
        )
        floors = _parameter(inputs, Name.FLOOR_COUNT, Unit.COUNT)
        flags = (
            (QualityFlag(FlagCode.EXCEEDS_SITE, "The footprint is larger than the site."),)
            if footprint > site_area
            else ()
        )
        assert inputs.boundary is not None
        area_uncertainty, _ = boundary_uncertainty(inputs.boundary)

        def ratio(indicator: str, storeys: float) -> IndicatorOutput:
            uncertainty = area_uncertainty
            if isinstance(area_uncertainty, StandardUncertainty):
                plan = _uncertain_inputs(inputs, (Name.BUILDING_LENGTH, Name.BUILDING_WIDTH))
                area: Input = ("site_area", site, area_uncertainty)
                uncertainty = propagate(
                    lambda x, y, a: x * y * storeys / a, [*plan, area], Unit.RATIO
                )
            return IndicatorOutput(
                indicator,
                Quantity(footprint * storeys / site_area, Unit.RATIO),
                (InputKind.BOUNDARY, InputKind.SCENARIO),
                flags,
                uncertainty=uncertainty,
            )

        return ratio("site_coverage", 1), ratio("floor_area_ratio", floors)


class FacadeSunEngine:
    method = AnalysisMethod(
        id="facade-sun-geometry",
        version="1.1",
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
        uncertainty_note="Not propagated: shading does not change steadily with every input, and "
        "the location has no stated uncertainty.",
        uncertainty_budget=budget(
            input=(T.NOT_QUANTIFIED, "The location has no stated uncertainty."),
            measurement=(T.NOT_APPLICABLE, "No measurement takes part."),
            model=(T.NOT_QUANTIFIED, "The surroundings are left out."),
            numerical=_ROUNDING,
            scenario=_CHOICES,
        ),
        supported_geometry="A point: the boundary centroid, or else the stated site location.",
        supported_crs="Any CRS supported for boundaries; WGS 84 for a stated location.",
        preconditions=("The instant has a UTC offset.",),
        error_conditions=(
            "Fails outside the years 1901 to 2099.",
            "Unknown when no direct sun reaches the facade.",
        ),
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
