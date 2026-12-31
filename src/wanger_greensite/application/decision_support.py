"""Data assessment and rule-based, traceable decision support.

Every finding comes from an explicit rule below and names its basis. No language
model is involved.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import combinations

from wanger_greensite.application.context import Context
from wanger_greensite.application.snapshot import SiteSnapshot, load_snapshot
from wanger_greensite.domain.analysis import (
    AnalysisMethod,
    AnalysisResult,
    BlockerCode,
    Currency,
    InputKind,
    InputName,
)
from wanger_greensite.domain.comparison import (
    DataAssessment,
    DataItem,
    DecisionSupport,
    Finding,
    FindingCategory,
    FindingStrength,
    InputState,
    StatementKind,
)
from wanger_greensite.domain.entities import (
    SITE_WIDE_PROPERTIES,
    Evidence,
    EvidenceType,
    Observation,
    ObservedProperty,
)
from wanger_greensite.domain.quality import (
    Classification,
    Confidence,
    FlagCode,
    Impact,
    ReviewStatus,
)
from wanger_greensite.domain.quantities import Quantity, uncertainty_bounds

SAFETY_RULE = "rule:docs/SAFETY_BOUNDARIES.md"


@dataclass(frozen=True, slots=True)
class DecisionSupportService:
    context: Context
    methods: tuple[AnalysisMethod, ...]

    def assess(self, site_id: str) -> DataAssessment:
        with self.context.unit_of_work() as uow:
            return assess_data(
                load_snapshot(uow, site_id, self.methods, self.context.geometry_software),
                self.methods,
            )

    def advise(self, site_id: str) -> DecisionSupport:
        with self.context.unit_of_work() as uow:
            return build_findings(
                load_snapshot(uow, site_id, self.methods, self.context.geometry_software),
                self.methods,
            )


def assess_data(s: SiteSnapshot, methods: tuple[AnalysisMethod, ...]) -> DataAssessment:
    def needed(*names: InputName) -> tuple[str, ...]:
        return tuple(m.id for m in methods if set(names) & set(m.required_inputs))

    items = [
        _boundary_item(s, needed(InputName.VERIFIED_BOUNDARY, InputName.LOCATION)),
        DataItem(
            "time_zone",
            True,
            InputState.PRESENT if s.site.time_zone else InputState.MISSING,
            s.site.time_zone or "The site time zone is not stated.",
            needed(InputName.TIME_ZONE),
        ),
        DataItem(
            "climate_series",
            False,
            *_climate_state(s),
            needed(InputName.CLIMATE_SERIES),
        ),
        DataItem(
            "scenarios",
            False,
            InputState.PRESENT if s.scenarios else InputState.MISSING,
            f"{len(s.scenarios)} scenarios defined.",
            needed(InputName.SCENARIO),
        ),
    ]
    known = {o.observed_property for o in s.observations if isinstance(o.value, Quantity)}
    items += [
        DataItem(
            str(p),
            False,
            InputState.PRESENT if p in known else InputState.MISSING,
            "Observation supplied." if p in known else "No observation is supplied.",
        )
        for p in (
            ObservedProperty.ELEVATION,
            ObservedProperty.GROUND_SLOPE,
            ObservedProperty.GROUNDWATER_DEPTH,
        )
    ]
    items += [
        DataItem(
            f"series:{c.name}",
            False,
            InputState.WEAK,
            f"{100 * c.completeness:.1f} % of samples are present.",
        )
        for c in s.climate_series
        if c.completeness < 1
    ]
    items += [
        DataItem(
            f"evidence:{e.source_name}",
            False,
            InputState.WEAK,
            f"Not stated: {', '.join(gaps)}.",
        )
        for e in s.evidence
        if (gaps := evidence_gaps(e))
    ]
    items += [
        DataItem(f"record:{r.record_type}:{r.id}", False, InputState.INVALID, r.reason)
        for r in s.invalid_records
    ]
    required = [i for i in items if i.required]
    return DataAssessment(
        site_id=s.site.id,
        items=tuple(items),
        required_present=sum(i.state is InputState.PRESENT for i in required),
        required_total=len(required),
    )


def _climate_state(s: SiteSnapshot) -> tuple[InputState, str]:
    if not s.climate_series and any(r.record_type == "ClimateSeries" for r in s.invalid_records):
        return InputState.INVALID, "Every stored climate series is invalid."
    if not s.climate_series:
        return InputState.MISSING, "No climate data is supplied. None is fetched or assumed."
    if all(c.synthetic for c in s.climate_series):
        return InputState.WEAK, "Every climate series is synthetic, not real site data."
    return InputState.PRESENT, f"{len(s.climate_series)} series supplied."


def _boundary_item(s: SiteSnapshot, needed_for: tuple[str, ...]) -> DataItem:
    if not s.boundary_is_readable:
        state, text = InputState.INVALID, "The newest boundary record is not valid."
    elif s.boundary is None:
        state, text = InputState.MISSING, "No boundary is supplied."
    elif s.boundary.verification.measures is None:
        state, text = InputState.WEAK, "The boundary CRS is unknown."
    elif s.boundary.synthetic:
        state, text = InputState.WEAK, "The boundary is synthetic, not real site data."
    elif not s.boundary.evidence_ids:
        state, text = InputState.WEAK, "The boundary has no evidence for its source."
    elif s.boundary.classification is Classification.UNKNOWN:
        state, text = InputState.WEAK, "The boundary has no stated classification."
    else:
        state = InputState.PRESENT
        text = f"Revision {s.boundary.revision}, classified as {s.boundary.classification}."
    return DataItem("site_boundary", True, state, text, needed_for)


def evidence_gaps(evidence: Evidence) -> tuple[str, ...]:
    gaps = {
        "provider": evidence.provider,
        "reference": evidence.reference,
        "license": evidence.license,
        "retrieval time": evidence.retrieved_at,
        "publication or observation time": evidence.published_at or evidence.observed_from,
    }
    return tuple(name for name, value in gaps.items() if value is None)


def build_findings(s: SiteSnapshot, methods: tuple[AnalysisMethod, ...]) -> DecisionSupport:
    findings = [
        *_data_findings(s, methods),
        *_invalid_records(s),
        *_assumption_findings(s),
        *_conflicts(s),
        *_boundary_findings(s),
        *_result_findings(s),
        *_trade_offs(s),
        *_next_analyses(s),
        *_professional_review(s),
    ]
    if not any(f.category is FindingCategory.OPPORTUNITY for f in findings):
        findings.append(
            Finding(
                StatementKind.UNRESOLVED_QUESTION,
                FindingCategory.OPPORTUNITY,
                "No opportunity is supported by the evidence and analyses recorded so far.",
                ("rule:no-supported-opportunity",),
                FindingStrength.UNSUPPORTED,
                "The supported methods describe geometry and supplied data. They do not measure "
                "energy, cost, or comfort, so they cannot establish a benefit.",
                would_improve=("A validated performance analysis.",),
            )
        )
    return DecisionSupport(s.site.id, s.contains_synthetic_data, tuple(findings))


def _data_findings(s: SiteSnapshot, methods: tuple[AnalysisMethod, ...]) -> Iterable[Finding]:
    for item in assess_data(s, methods).items:
        if item.state is not InputState.PRESENT and (item.required or item.needed_for):
            yield Finding(
                StatementKind.FACT,
                FindingCategory.MISSING_INFORMATION,
                f"{item.name}: {item.explanation}",
                (f"rule:data-assessment:{item.name}",),
                FindingStrength.STRONG,
                "This follows directly from the stored records.",
                method_ids=item.needed_for,
                unknowns=(item.name,),
                would_improve=(f"Supply {item.name} with its source.",),
            )


def _invalid_records(s: SiteSnapshot) -> Iterable[Finding]:
    for r in s.invalid_records:
        yield Finding(
            StatementKind.FACT,
            FindingCategory.MISSING_INFORMATION,
            f"The stored {r.record_type} {r.id} is invalid and was left out: {r.reason}",
            (r.id,),
            FindingStrength.STRONG,
            "The record breaks a rule of its type, so no calculation uses it.",
            unknowns=(f"The content of {r.record_type} {r.id}",),
            would_improve=("Add a corrected record. The project export contains the invalid one.",),
        )


def _assumption_findings(s: SiteSnapshot) -> Iterable[Finding]:
    for a in s.assumptions:
        unresolved = a.review_status is not ReviewStatus.ACCEPTED
        if a.impact is Impact.HIGH and (unresolved or a.confidence is not Confidence.HIGH):
            yield Finding(
                StatementKind.RECOMMENDATION,
                FindingCategory.CRITICAL_ASSUMPTION,
                f"Verify this high-impact assumption ({a.review_status}, confidence "
                f"{a.confidence}): {a.description}",
                (a.id,),
                FindingStrength.CONDITIONAL,
                "The impact and the confidence are judgements recorded with the assumption.",
                evidence_ids=a.evidence_ids,
                assumption_ids=(a.id,),
                unknowns=(a.reason,),
                invalidated_by=("A review that changes the impact or accepts the assumption.",),
                would_improve=("A measurement or document that replaces the assumption.",),
                depends_on_synthetic_data=a.synthetic,
            )


def _conflicts(s: SiteSnapshot) -> Iterable[Finding]:
    groups: dict[object, list[Observation]] = defaultdict(list)
    for o in s.observations:
        if isinstance(o.value, Quantity):
            # Site-wide values should agree. Others only if taken at the same time.
            if o.observed_property in SITE_WIDE_PROPERTIES:
                groups[o.observed_property].append(o)
            elif o.observed_at is not None:
                groups[(o.observed_property, o.observed_at)].append(o)
    for group in groups.values():
        for first, second in combinations(group, 2):
            if finding := _disagreement(first, second):
                yield finding


def _disagreement(first: Observation, second: Observation) -> Finding | None:
    assert isinstance(first.value, Quantity) and isinstance(second.value, Quantity)
    other = second.value.to(first.value.unit)
    a = uncertainty_bounds(first.value, first.uncertainty)
    b = uncertainty_bounds(second.value, second.uncertainty)
    if b is not None and second.value.unit is not first.value.unit:
        low, high = (Quantity(x, second.value.unit).to(first.value.unit).magnitude for x in b)
        b = low, high
    low_a, high_a = a or (first.value.magnitude, first.value.magnitude)
    low_b, high_b = b or (other.magnitude, other.magnitude)
    if first.observed_property is ObservedProperty.WIND_DIRECTION:
        # 359 and 1 degrees are 2 degrees apart.
        turn = -360 * round((other.magnitude - first.value.magnitude) / 360)
        low_b, high_b = low_b + turn, high_b + turn
    tolerance = 1e-9 * max(1.0, abs(other.magnitude))
    if low_a <= high_b + tolerance and low_b <= high_a + tolerance:
        return None
    unstated = () if a and b else ("At least one uncertainty is not stated.",)
    return Finding(
        StatementKind.UNRESOLVED_QUESTION,
        FindingCategory.CONFLICTING_EVIDENCE,
        " ".join(
            (
                f"Two {first.observed_property} values disagree: {first.value.magnitude:g} "
                f"{first.value.unit} and {second.value.magnitude:g} {second.value.unit}.",
                *unstated,
            )
        ),
        (first.id, second.id),
        FindingStrength.PRELIMINARY if unstated else FindingStrength.STRONG,
        "The stated ranges of the two observations do not overlap.",
        evidence_ids=(*first.evidence_ids, *second.evidence_ids),
        unknowns=("Which value is right, and whether both describe the same place.",),
        invalidated_by=("A larger uncertainty of either value.",),
        would_improve=("The uncertainty, datum, and exact place of both observations.",),
        depends_on_synthetic_data=first.synthetic or second.synthetic,
    )


def _boundary_findings(s: SiteSnapshot) -> Iterable[Finding]:
    if s.boundary is None:
        return
    for flag in s.boundary.verification.flags:
        if flag.code in (FlagCode.LOCATION_MISMATCH, FlagCode.POSSIBLE_AXIS_SWAP):
            yield Finding(
                StatementKind.UNRESOLVED_QUESTION,
                FindingCategory.CONFLICTING_EVIDENCE,
                flag.explanation,
                (s.boundary.id, s.site.id),
                FindingStrength.PRELIMINARY,
                "The boundary was compared with the location stated when it was added.",
                evidence_ids=(*s.boundary.evidence_ids, *s.site.location_evidence_ids),
                unknowns=("Whether the boundary, its CRS, or the stated location is wrong.",),
                invalidated_by=("A corrected location or boundary.",),
                would_improve=("A survey or map with a stated CRS.",),
                depends_on_synthetic_data=s.boundary.synthetic,
            )


def _from_result(
    s: SiteSnapshot,
    result: AnalysisResult,
    kind: StatementKind,
    category: FindingCategory,
    statement: str,
    rationale: str,
    would_improve: tuple[str, ...],
) -> Finding:
    """Describe a finding that rests on one calculated result."""
    boundary_used = any(i.kind is InputKind.BOUNDARY for i in result.inputs)
    sourced = s.boundary is not None and bool(s.boundary.evidence_ids)
    return Finding(
        kind,
        category,
        statement,
        (result.id,),
        FindingStrength.CONDITIONAL
        if sourced or not boundary_used
        else FindingStrength.PRELIMINARY,
        rationale,
        evidence_ids=result.evidence_ids,
        assumption_ids=tuple(i.reference for i in result.inputs if i.kind is InputKind.SCENARIO),
        method_ids=(result.method_id,),
        result_ids=(result.id,),
        unknowns=tuple(dict.fromkeys(f.explanation for f in result.flags)),
        invalidated_by=tuple(f"A change of: {i.description}" for i in result.inputs),
        would_improve=would_improve,
        depends_on_synthetic_data=result.synthetic,
    )


def _result_findings(s: SiteSnapshot) -> Iterable[Finding]:
    names = {scenario.id: scenario.name for scenario in s.scenarios}
    # Stale results are reported by _next_analyses only.
    for run, execution, _ in s.history.with_results(Currency.CURRENT):
        name = names.get(run.scenario_id or "", run.scenario_id)
        for r in execution.results:
            if not isinstance(r.value, Quantity):
                continue
            if r.indicator == "site_coverage" and r.value.magnitude > 1:
                yield _from_result(
                    s,
                    r,
                    StatementKind.CALCULATION,
                    FindingCategory.CONSTRAINT,
                    f"The footprint of scenario '{name}' is {r.value.magnitude:.2f} times the "
                    "site area, so it cannot fit.",
                    "A footprint larger than the site cannot lie within the boundary.",
                    ("A surveyed boundary.", "Confirmed building dimensions."),
                )
            if r.indicator == "window_shaded_fraction" and r.value.magnitude >= 1:
                instant = run.parameters.instant
                yield _from_result(
                    s,
                    r,
                    StatementKind.INTERPRETATION,
                    FindingCategory.INDICATION,
                    f"In scenario '{name}' the overhang alone would shade the whole window at "
                    f"{instant:%Y-%m-%d %H:%M %z}. This covers one instant only.",
                    "Shade reduces direct sun, which can help in warm periods and harm in cold "
                    "ones. One instant does not show which effect is larger.",
                    ("Analyses at other times.", "A validated energy or daylight simulation."),
                )


def _trade_offs(s: SiteSnapshot) -> Iterable[Finding]:
    """Report scenario pairs in which more floor area comes with more site coverage."""
    values: dict[str, dict[str, AnalysisResult]] = defaultdict(dict)
    for run, execution, _ in s.history.with_results(Currency.CURRENT):
        for r in execution.results:
            if run.scenario_id and r.indicator in ("gross_floor_area", "site_coverage"):
                values[run.scenario_id][r.indicator] = r
    names = {scenario.id: scenario.name for scenario in s.scenarios}
    complete = [k for k, v in values.items() if len(v) == 2 and k in names]
    for pair in combinations(complete, 2):
        low, high = sorted(pair, key=lambda k: _magnitude(values[k]["gross_floor_area"]))
        results = [values[k][i] for k in (low, high) for i in ("gross_floor_area", "site_coverage")]
        less_floor, less_cover, more_floor, more_cover = map(_magnitude, results)
        if less_floor < more_floor and less_cover < more_cover:
            yield Finding(
                StatementKind.INTERPRETATION,
                FindingCategory.TRADE_OFF,
                f"Scenario '{names[high]}' has more floor area than '{names[low]}' "
                f"({more_floor:,.0f} and {less_floor:,.0f} m2) but covers more of the site "
                f"({100 * more_cover:.0f} % and {100 * less_cover:.0f} %).",
                tuple(r.id for r in results),
                FindingStrength.CONDITIONAL,
                "Both values follow from the scenario dimensions and the boundary. Which matters "
                "more is a project decision.",
                evidence_ids=tuple(dict.fromkeys(e for r in results for e in r.evidence_ids)),
                assumption_ids=(low, high),
                method_ids=tuple(dict.fromkeys(r.method_id for r in results)),
                result_ids=tuple(r.id for r in results),
                unknowns=("The required floor area and open space.",),
                invalidated_by=("A change of the boundary or of either scenario.",),
                would_improve=("A project brief with required areas.",),
                depends_on_synthetic_data=any(r.synthetic for r in results),
            )


def _magnitude(result: AnalysisResult) -> float:
    assert isinstance(result.value, Quantity)
    return result.value.magnitude


def _next_analysis(statement: str, basis: str, reason: str, *improve: str) -> Finding:
    return Finding(
        StatementKind.RECOMMENDATION,
        FindingCategory.NEXT_ANALYSIS,
        statement,
        (basis,),
        FindingStrength.STRONG,
        reason,
        would_improve=improve,
    )


def _next_analyses(s: SiteSnapshot) -> Iterable[Finding]:
    names = {scenario.id: scenario.name for scenario in s.scenarios}
    subjects: dict[str | None, tuple[str, str]] = {None: ("the site", s.site.id)}
    subjects |= {k: (f"scenario '{name}'", k) for k, name in names.items()}
    analysed = {state.scenario_id for state in s.history.states}
    for scenario_id, (label, record) in subjects.items():
        if scenario_id not in analysed:
            yield _next_analysis(
                f"Run the analyses for {label}.", record, "No execution is recorded."
            )
    for run, execution, state in s.history.with_results(Currency.STALE):
        label = subjects.get(run.scenario_id, (f"scenario {run.scenario_id}", ""))[0]
        yield _next_analysis(
            f"Run {execution.method_id} for {label} again: {' '.join(state.reasons)}",
            run.id,
            "The stored results are outdated, so no other finding uses them.",
        )
    for run, execution, _ in s.history.latest_without_results():
        label = subjects.get(run.scenario_id, (f"scenario {run.scenario_id}", ""))[0]
        for blocker in execution.blockers:
            if blocker.code is not BlockerCode.UNSUPPORTED_ANALYSIS:
                yield _next_analysis(
                    f"{execution.method_id} for {label} is {execution.status}. "
                    f"{blocker.explanation}",
                    run.id,
                    "The method has not given a result yet.",
                    *([str(blocker.missing_input)] if blocker.missing_input else []),
                )


def _professional_review(s: SiteSnapshot) -> Iterable[Finding]:
    texts = [
        (
            "Have a licensed surveyor confirm the boundary. " + _survey_note(s),
            "A cadastral survey.",
        ),
        (
            "Ground conditions, contamination, and groundwater need a geotechnical investigation. "
            "GreenSite does not assess them.",
            "A ground investigation.",
        ),
        (
            "Flood and other natural hazards need authoritative data and specialist review. "
            "GreenSite does not assess them.",
            "Official hazard data.",
        ),
        (
            "Zoning, planning, and code requirements need review by a local professional. "
            "GreenSite does not assess them.",
            "The applicable regulations.",
        ),
    ]
    for index, (text, improve) in enumerate(texts):
        record = (s.boundary.id if s.boundary else s.site.id,) if index == 0 else ()
        yield Finding(
            StatementKind.RECOMMENDATION,
            FindingCategory.PROFESSIONAL_REVIEW,
            text,
            (*record, SAFETY_RULE),
            FindingStrength.STRONG,
            "The safety rules of this project always require this review.",
            would_improve=(improve,),
        )


def _survey_note(s: SiteSnapshot) -> str:
    """The classification is the user's own statement, so the advice always stays."""
    if s.boundary is None or s.boundary.classification is not Classification.MEASURED:
        return "It is not recorded as measured."
    surveys = {e.id for e in s.evidence if e.evidence_type is EvidenceType.SURVEY}
    if surveys & set(s.boundary.evidence_ids):
        return "It is recorded as measured by a survey, which GreenSite cannot check."
    return "It is recorded as measured, but no survey is among its evidence."
