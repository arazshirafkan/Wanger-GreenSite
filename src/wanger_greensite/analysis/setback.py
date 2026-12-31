"""The area that a stated setback leaves inside a boundary."""

from wanger_greensite.analysis.contracts import (
    AnalysisInputs,
    Block,
    IndicatorOutput,
    PlotGeometry,
    budget,
)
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
from wanger_greensite.domain.quantities import Quantity, Unit, Unknown, UnknownReason

T = UncertaintyTreatment


class SetbackAreaEngine:
    method = AnalysisMethod(
        id="setback-area",
        version="1.0",
        name="Area inside a stated setback",
        category="massing",
        description=(
            "Area of all points inside the boundary that are at least the stated setback away "
            "from it, its share of the site, and the area where the centre of the rectangular "
            "block can lie if its facade direction is stated."
        ),
        required_inputs=(InputName.VERIFIED_BOUNDARY, InputName.SCENARIO, InputName.SETBACK),
        optional_inputs=(
            InputName.BUILDING_LENGTH,
            InputName.BUILDING_WIDTH,
            InputName.MAIN_FACADE_AZIMUTH,
        ),
        outputs=(
            OutputDefinition("setback_area", Unit.SQUARE_METRE, "Left inside the setback"),
            OutputDefinition("setback_area_share", Unit.RATIO, "Per site area"),
            OutputDefinition(
                "block_position_area", Unit.SQUARE_METRE, "Possible positions of the block centre"
            ),
        ),
        limitations=(
            "Not a zoning or code-compliance check. The setback is what the scenario states; "
            "no regulation is known or applied.",
            "The same setback applies to every side. Real rules differ between street, side, and "
            "rear.",
            "Easements, existing buildings, trees, slope, and access are not included.",
            "The side with the stated length is taken as the main facade.",
        ),
        applicability="Early massing alternatives only.",
        validation_status=ValidationStatus.REFERENCE_TESTED,
        validation_note="Checked against closed formulas for rectangles, triangles, and an "
        "L-shape, and against random points.",
        uncertainty_note="Not propagated: the area does not change steadily where a part of the "
        "site falls away.",
        uncertainty_budget=budget(
            input=(T.NOT_QUANTIFIED, "Whether the boundary is the legal one is not assessed."),
            measurement=(T.NOT_QUANTIFIED, "The boundary position is not carried through."),
            model=(T.NOT_QUANTIFIED, "One setback on every side is a simplification."),
            numerical=(T.BOUNDED, "Arcs at inner corners are drawn with 256 chords per circle."),
            scenario=(T.NOT_QUANTIFIED, "Compare scenarios to see the effect of the choices."),
        ),
        supported_geometry="Any verified boundary, also with holes or several parts.",
        supported_crs="Any CRS supported for boundaries.",
        preconditions=("The boundary is verified and every parameter is greater than zero.",),
        error_conditions=("The area is zero if the setback uses up the whole site.",),
    )

    def __init__(self, geometry: PlotGeometry) -> None:
        self._geometry = geometry

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        boundary, measures = inputs.boundary, inputs.measures
        assert boundary is not None and boundary.crs is not None and measures is not None
        setback = _value(inputs, Name.SETBACK, Unit.METRE)
        assert setback is not None
        length = _value(inputs, Name.BUILDING_LENGTH, Unit.METRE)
        width = _value(inputs, Name.BUILDING_WIDTH, Unit.METRE)
        azimuth = _value(inputs, Name.MAIN_FACADE_AZIMUTH, Unit.DEGREE)
        block = None
        if length is not None and width is not None and azimuth is not None:
            block = Block(length, width, azimuth)
        left = self._geometry.inside_setback(boundary.geometry, boundary.crs, setback, block)
        position: IndicatorValue
        flags: tuple[QualityFlag, ...] = ()
        if left.positions_m2 is None:
            text = "The scenario does not state length, width, and direction of the main facade."
            position = Unknown(UnknownReason.NOT_PROVIDED, text)
        else:
            position = Quantity(left.positions_m2, Unit.SQUARE_METRE)
            if left.positions_m2 == 0:
                text = "The block does not fit inside the setback in this direction."
                flags = (QualityFlag(FlagCode.BLOCK_DOES_NOT_FIT, text),)
        uses = (InputKind.BOUNDARY, InputKind.SCENARIO)
        share = left.area_m2 / measures.area.magnitude
        return (
            IndicatorOutput("setback_area", Quantity(left.area_m2, Unit.SQUARE_METRE), uses),
            IndicatorOutput("setback_area_share", Quantity(share, Unit.RATIO), uses),
            IndicatorOutput("block_position_area", position, uses, flags),
        )


def _value(inputs: AnalysisInputs, name: Name, unit: Unit) -> float | None:
    assert inputs.scenario is not None
    quantity = inputs.scenario.parameter(name)
    return None if quantity is None else quantity.to(unit).magnitude
