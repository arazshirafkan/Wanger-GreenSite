"""Scenario comparison that refuses to equate incompatible results."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import combinations

from wanger_greensite.application.context import Context
from wanger_greensite.application.snapshot import SiteSnapshot, load_snapshot
from wanger_greensite.domain.analysis import AnalysisMethod, AnalysisResult, Currency
from wanger_greensite.domain.comparison import (
    Comparability,
    ComparisonCell,
    ComparisonRow,
    Criterion,
    CriterionScore,
    ScenarioComparison,
    ScenarioRunReference,
    ScenarioScore,
    WeightSensitivity,
    is_outside_range,
    score_quantity,
    subtract,
)
from wanger_greensite.domain.entities import Scenario
from wanger_greensite.domain.errors import ConflictError, InvalidValueError
from wanger_greensite.domain.quantities import (
    MethodErrorBound,
    Quantity,
    ResultUncertainty,
    UncertaintyNotPropagated,
    uncertainty_bounds,
)

# Indicator, subject, and the run parameters that define the question.
type Key = tuple[str, str | None, tuple[str, ...]]

SENSITIVITY_FACTORS = (0.5, 2.0)


@dataclass(frozen=True, slots=True)
class _Found:
    result: AnalysisResult
    stale: bool


@dataclass(frozen=True, slots=True)
class ComparisonService:
    context: Context
    methods: tuple[AnalysisMethod, ...]

    def compare(
        self, site_id: str, scenario_ids: Sequence[str], criteria: Sequence[Criterion] = ()
    ) -> ScenarioComparison:
        """Compare the newest results of each scenario. The first one is the baseline."""
        if len(scenario_ids) != len(set(scenario_ids)) or len(scenario_ids) < 2:
            raise InvalidValueError("Select at least two different scenarios.")
        if len({c.indicator for c in criteria}) != len(criteria):
            raise InvalidValueError("Use each indicator in only one criterion.")
        with self.context.unit_of_work() as uow:
            snapshot = load_snapshot(uow, site_id, self.methods, self.context.geometry_software)
            scenarios = [uow.scenarios.get(s) for s in scenario_ids]
            if any(s.site_id != site_id for s in scenarios):
                raise ConflictError("All scenarios must belong to the same site.")
        return build_comparison(snapshot, scenarios, tuple(criteria))


def build_comparison(
    snapshot: SiteSnapshot, scenarios: Sequence[Scenario], criteria: tuple[Criterion, ...] = ()
) -> ScenarioComparison:
    found: dict[str, dict[Key, _Found]] = {s.id: {} for s in scenarios}
    run_ids: dict[str, dict[str, None]] = {s.id: {} for s in scenarios}
    reasons: dict[str, dict[str, None]] = {s.id: {} for s in scenarios}
    for run, execution, state in snapshot.history.with_results(Currency.CURRENT, Currency.STALE):
        if run.scenario_id not in found:
            continue
        run_ids[run.scenario_id][run.id] = None
        reasons[run.scenario_id].update(dict.fromkeys(state.reasons))
        for result in execution.results:
            key = (result.indicator, result.subject, state.parameters)
            found[run.scenario_id][key] = _Found(result, state.currency is Currency.STALE)
    keys = dict.fromkeys(key for results in found.values() for key in results)
    rows = tuple(_row(key, found) for key in keys)
    notes = [f"Scenario '{s.name}' has no results." for s in scenarios if not run_ids[s.id]]
    notes += [
        f"Scenario '{s.name}' has outdated results. {' '.join(reasons[s.id])} Run it again."
        for s in scenarios
        if reasons[s.id]
    ]
    scores = tuple(_score(s.id, criteria, rows) for s in scenarios) if criteria else ()
    if criteria:
        notes.append(
            "Scores express the stated weights and value ranges, which are user judgements. "
            "They are not a sustainability rating. A missing, outdated, or incompatible value "
            "gives no total; it is never replaced."
        )
    if scores and all(s.total is not None for s in scores):
        ranges = [(s.low, s.high) for s in scores]
        if any(low is None for low, _ in ranges):
            notes.append(
                "At least one value has no stated uncertainty, so the scores have no range. "
                "They can look more certain than they are."
            )
        elif any(
            a[0] <= b[1] and b[0] <= a[1]  # type: ignore[operator]
            for a, b in combinations(ranges, 2)
        ):
            notes.append(
                "The ranges of at least two scores overlap. The stated uncertainties do not "
                "support an order between them."
            )
    if any(part.limited for score in scores for part in score.parts):
        notes.append(
            "At least one value lies outside its criterion range and scores exactly 0 or 1."
        )
    return ScenarioComparison(
        site_id=snapshot.site.id,
        contains_synthetic_data=any(s.synthetic for s in scenarios)
        or any(f.result.synthetic for results in found.values() for f in results.values()),
        scenarios=tuple(
            ScenarioRunReference(s.id, s.name, tuple(run_ids[s.id])) for s in scenarios
        ),
        rows=rows,
        criteria=criteria,
        scores=scores,
        notes=tuple(notes),
        weight_sensitivity=_sensitivity(criteria, rows, scores),
    )


def _row(key: Key, results: dict[str, dict[Key, _Found]]) -> ComparisonRow:
    indicator, subject, parameters = key
    found = {scenario_id: r.get(key) for scenario_id, r in results.items()}
    present = [f.result for f in found.values() if f is not None]
    quantities = [r.value for r in present if isinstance(r.value, Quantity)]
    methods = {(r.method_id, r.method_version) for r in present}
    if len(methods) > 1:
        state, why = Comparability.INCOMPATIBLE, "The scenarios used different methods or versions."
    elif len({q.unit for q in quantities}) > 1:
        state, why = Comparability.INCOMPATIBLE, "The results use different units."
    elif len({r.context_fingerprint for r in present}) > 1:
        state, why = (
            Comparability.INCOMPATIBLE,
            "The scenarios used a different boundary, data series, or time zone.",
        )
    elif any(f.stale for f in found.values() if f is not None):
        state, why = Comparability.STALE, "The inputs have changed since the analysis."
    elif len(quantities) < len(found):
        state, why = Comparability.MISSING_VALUES, "At least one scenario has no numeric value."
    else:
        state, why = Comparability.COMPARABLE, "Same method, version, unit, and shared inputs."
    first = next(iter(found.values()))
    baseline = first.result if first else None
    cells = []
    for scenario_id, entry in found.items():
        result = entry.result if entry else None
        difference = None
        if (
            state is Comparability.COMPARABLE
            and result is not baseline
            and result is not None
            and baseline is not None
            and isinstance(result.value, Quantity)
            and isinstance(baseline.value, Quantity)
        ):
            difference = subtract(result.value, baseline.value)
        cells.append(
            ComparisonCell(
                scenario_id,
                result.id if result else None,
                result.value if result else None,
                difference,
                None if result else "No result for this scenario.",
                result.classification if result else None,
                result.uncertainty if result else None,
                result.synthetic if result else False,
            )
        )
    method = " or ".join(sorted(f"{m} {v}" for m, v in methods))
    return ComparisonRow(indicator, subject, method, state, why, tuple(cells), parameters)


def _score(
    scenario_id: str, criteria: tuple[Criterion, ...], rows: tuple[ComparisonRow, ...]
) -> ScenarioScore:
    total_weight = sum(c.weight for c in criteria)
    parts = []
    for criterion in criteria:
        matching = [r for r in rows if r.indicator == criterion.indicator]
        value = None
        uncertainty = None
        # Several rows mean several data series or run times; choosing one would be arbitrary.
        usable = (Comparability.COMPARABLE, Comparability.MISSING_VALUES)
        if len(matching) == 1 and matching[0].comparability in usable:
            cell = next(c for c in matching[0].cells if c.scenario_id == scenario_id)
            value, uncertainty = cell.value, cell.uncertainty
        weight = criterion.weight / total_weight
        score = score_quantity(value, criterion) if isinstance(value, Quantity) else None
        limits = _score_limits(value, uncertainty, criterion)
        parts.append(
            CriterionScore(
                criterion.indicator,
                weight,
                score,
                None if score is None else weight * score,
                isinstance(value, Quantity) and is_outside_range(value, criterion),
                *limits,
            )
        )
    missing = tuple(p.indicator for p in parts if p.score is None)
    total = None if missing else sum(p.contribution or 0.0 for p in parts)
    low = high = None
    if total is not None and all(p.low is not None and p.high is not None for p in parts):
        low = sum(p.normalized_weight * (p.low or 0.0) for p in parts)
        high = sum(p.normalized_weight * (p.high or 0.0) for p in parts)
    return ScenarioScore(scenario_id, total, tuple(parts), missing, low, high)


def _score_limits(
    value: object, uncertainty: ResultUncertainty | None, criterion: Criterion
) -> tuple[float | None, float | None]:
    """Score both ends of the stated uncertainty. A score rises or falls steadily."""
    if not isinstance(value, Quantity) or uncertainty is None:
        return None, None
    if isinstance(uncertainty, UncertaintyNotPropagated | MethodErrorBound):
        return None, None
    bounds = uncertainty_bounds(value, uncertainty)
    if bounds is None:
        return None, None
    scores = [score_quantity(Quantity(b, value.unit), criterion) for b in bounds]
    return min(scores), max(scores)


def _sensitivity(
    criteria: tuple[Criterion, ...],
    rows: tuple[ComparisonRow, ...],
    scores: tuple[ScenarioScore, ...],
) -> tuple[WeightSensitivity, ...]:
    """Halve and double each weight in turn, and tell whether the order changes."""
    if len(criteria) < 2 or any(score.total is None for score in scores):
        return ()
    changed = []
    for index, criterion in enumerate(criteria):
        for factor in SENSITIVITY_FACTORS:
            varied = tuple(
                replace(c, weight=c.weight * factor) if i == index else c
                for i, c in enumerate(criteria)
            )
            other = tuple(_score(score.scenario_id, varied, rows) for score in scores)
            changed.append(
                WeightSensitivity(criterion.indicator, factor, _order(other) != _order(scores))
            )
    return tuple(changed)


def _order(scores: tuple[ScenarioScore, ...]) -> list[int]:
    """Compare each pair of totals: -1, 0, or 1. Differences below 1e-9 are ties."""
    totals = [score.total or 0.0 for score in scores]
    return [0 if abs(a - b) < 1e-9 else (1 if a > b else -1) for a, b in combinations(totals, 2)]
