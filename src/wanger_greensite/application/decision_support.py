"""Data assessment and rule-based, traceable decision support.

Every finding comes from an explicit rule below and names its basis. No language
model is involved.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import combinations

from wanger_greensite.application.comparison import uses_outdated_inputs
from wanger_greensite.application.context import Context
from wanger_greensite.application.snapshot import SiteSnapshot, load_snapshot
from wanger_greensite.domain.analysis import AnalysisMethod, BlockerCode, InputName
from wanger_greensite.domain.comparison import (
    DataAssessment,
    DataItem,
    DecisionSupport,
    Finding,
    FindingCategory,
    InputState,
    StatementKind,
)
from wanger_greensite.domain.entities import (
    SITE_WIDE_PROPERTIES,
    Evidence,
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
            return assess_data(load_snapshot(uow, site_id), self.methods)

    def advise(self, site_id: str) -> DecisionSupport:
        with self.context.unit_of_work() as uow:
            return build_findings(load_snapshot(uow, site_id), self.methods)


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
    required = [i for i in items if i.required]
    return DataAssessment(
        site_id=s.site.id,
        items=tuple(items),
        required_present=sum(i.state is InputState.PRESENT for i in required),
        required_total=len(required),
    )


def _climate_state(s: SiteSnapshot) -> tuple[InputState, str]:
    if not s.climate_series:
        return InputState.MISSING, "No climate data is supplied. None is fetched or assumed."
    if all(c.classification is Classification.SYNTHETIC for c in s.climate_series):
        return InputState.WEAK, "Every climate series is synthetic, not real site data."
    return InputState.PRESENT, f"{len(s.climate_series)} series supplied."


def _boundary_item(s: SiteSnapshot, needed_for: tuple[str, ...]) -> DataItem:
    if s.boundary is None:
        state, text = InputState.MISSING, "No boundary is supplied."
    elif s.boundary.verification.measures is None:
        state, text = InputState.WEAK, "The boundary CRS is unknown."
    elif not s.boundary.evidence_ids:
        state, text = InputState.WEAK, "The boundary has no evidence for its source."
    elif s.boundary.classification is Classification.UNKNOWN:
        state, text = InputState.WEAK, "The boundary has no stated classification."
    elif s.boundary.classification is Classification.SYNTHETIC:
        state, text = InputState.WEAK, "The boundary is synthetic, not real site data."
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
        *_assumption_findings(s),
        *_conflicts(s.observations),
        *_boundary_findings(s),
        *_result_findings(s),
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
            )


def _conflicts(observations: tuple[Observation, ...]) -> Iterable[Finding]:
    groups: dict[object, list[Observation]] = defaultdict(list)
    for o in observations:
        if isinstance(o.value, Quantity):
            # Site-wide values should agree. Others only if taken at the same time.
            if o.observed_property in SITE_WIDE_PROPERTIES:
                groups[o.observed_property].append(o)
            elif o.observed_at is not None:
                groups[(o.observed_property, o.observed_at)].append(o)
    for group in groups.values():
        for first, second in combinations(group, 2):
            assert isinstance(first.value, Quantity) and isinstance(second.value, Quantity)
            other = second.value.to(first.value.unit)
            a = uncertainty_bounds(first.value, first.uncertainty)
            b = uncertainty_bounds(second.value, second.uncertainty)
            if b is not None and second.value.unit is not first.value.unit:
                low, high = (
                    Quantity(x, second.value.unit).to(first.value.unit).magnitude for x in b
                )
                b = low, high
            low_a, high_a = a or (first.value.magnitude, first.value.magnitude)
            low_b, high_b = b or (other.magnitude, other.magnitude)
            tolerance = 1e-9 * max(1.0, abs(other.magnitude))
            if low_a > high_b + tolerance or low_b > high_a + tolerance:
                stated = "" if a and b else " At least one uncertainty is not stated."
                yield Finding(
                    StatementKind.UNRESOLVED_QUESTION,
                    FindingCategory.CONFLICTING_EVIDENCE,
                    f"Two {first.observed_property} values disagree: {first.value.magnitude:g} "
                    f"{first.value.unit} and {second.value.magnitude:g} {second.value.unit}."
                    f"{stated}",
                    (first.id, second.id),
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
            )


def _result_findings(s: SiteSnapshot) -> Iterable[Finding]:
    names = {scenario.id: scenario.name for scenario in s.scenarios}
    for scenario_id, run in s.history.latest.items():
        if uses_outdated_inputs(run, s.site, s.boundary):
            continue  # reported by _next_analyses
        for r in run.results:
            name = names.get(scenario_id or "", "")
            if r.indicator == "site_coverage" and isinstance(r.value, Quantity):
                if r.value.magnitude > 1:
                    yield Finding(
                        StatementKind.CALCULATION,
                        FindingCategory.CONSTRAINT,
                        f"The footprint of scenario '{name}' is {r.value.magnitude:.2f} times the "
                        "site area, so it cannot fit.",
                        (r.id,),
                    )
            if r.indicator == "window_shaded_fraction" and isinstance(r.value, Quantity):
                instant = run.parameters.instant
                if r.value.magnitude >= 1:
                    yield Finding(
                        StatementKind.INTERPRETATION,
                        FindingCategory.OPPORTUNITY,
                        f"In scenario '{name}' the overhang alone would shade the whole window at "
                        f"{instant:%Y-%m-%d %H:%M %z}. This covers one instant only.",
                        (r.id,),
                    )


def _next_analyses(s: SiteSnapshot) -> Iterable[Finding]:
    names = {scenario.id: scenario.name for scenario in s.scenarios}
    if None not in s.history.latest:
        yield Finding(
            StatementKind.RECOMMENDATION,
            FindingCategory.NEXT_ANALYSIS,
            "Run the site analyses.",
            (s.site.id,),
        )
    for scenario in s.scenarios:
        if scenario.id not in s.history.latest:
            yield Finding(
                StatementKind.RECOMMENDATION,
                FindingCategory.NEXT_ANALYSIS,
                f"Run the analyses for scenario '{scenario.name}'.",
                (scenario.id,),
            )
    for scenario_id, run in s.history.latest.items():
        label = f"scenario '{names[scenario_id]}'" if scenario_id else "the site"
        if uses_outdated_inputs(run, s.site, s.boundary):
            yield Finding(
                StatementKind.RECOMMENDATION,
                FindingCategory.NEXT_ANALYSIS,
                f"Run the analyses for {label} again: the boundary, "
                "location, or time zone has changed since.",
                (run.id,),
            )
        if omitted := s.history.omitted_methods.get(scenario_id):
            yield Finding(
                StatementKind.RECOMMENDATION,
                FindingCategory.NEXT_ANALYSIS,
                f"Run all analyses for {label} together. Only the latest run is reported, and it "
                f"has no results for: {', '.join(omitted)}. An earlier run has them.",
                (run.id,),
            )
        for execution in run.executions:
            for blocker in execution.blockers:
                if blocker.code is BlockerCode.MISSING_INPUT:
                    yield Finding(
                        StatementKind.RECOMMENDATION,
                        FindingCategory.NEXT_ANALYSIS,
                        f"{execution.method_id} for {label} is blocked. {blocker.explanation}",
                        (run.id,),
                    )


def _professional_review(s: SiteSnapshot) -> Iterable[Finding]:
    if s.boundary is None or s.boundary.classification is not Classification.MEASURED:
        yield Finding(
            StatementKind.RECOMMENDATION,
            FindingCategory.PROFESSIONAL_REVIEW,
            "Have a licensed surveyor confirm the boundary. It is not recorded as measured.",
            (s.boundary.id if s.boundary else s.site.id, SAFETY_RULE),
        )
    for text in (
        "Ground conditions, contamination, and groundwater need a geotechnical investigation. "
        "GreenSite does not assess them.",
        "Flood and other natural hazards need authoritative data and specialist review. "
        "GreenSite does not assess them.",
        "Zoning, planning, and code requirements need review by a local professional. "
        "GreenSite does not assess them.",
    ):
        yield Finding(
            StatementKind.RECOMMENDATION, FindingCategory.PROFESSIONAL_REVIEW, text, (SAFETY_RULE,)
        )
