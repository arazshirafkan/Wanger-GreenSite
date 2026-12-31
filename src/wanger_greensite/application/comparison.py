"""Scenario comparison that refuses to equate incompatible results."""

from collections.abc import Sequence
from dataclasses import dataclass

from wanger_greensite.application.context import Context
from wanger_greensite.domain.analysis import AnalysisResult, AnalysisRun, InputKind
from wanger_greensite.domain.comparison import (
    Comparability,
    ComparisonCell,
    ComparisonRow,
    Criterion,
    CriterionScore,
    ScenarioComparison,
    ScenarioRunReference,
    ScenarioScore,
    score_quantity,
    subtract,
)
from wanger_greensite.domain.entities import Scenario
from wanger_greensite.domain.errors import ConflictError, InvalidValueError
from wanger_greensite.domain.quantities import Quantity
from wanger_greensite.ports.persistence import UnitOfWork

type Key = tuple[str, str | None]


@dataclass(frozen=True, slots=True)
class ComparisonService:
    context: Context

    def compare(
        self, site_id: str, scenario_ids: Sequence[str], criteria: Sequence[Criterion] = ()
    ) -> ScenarioComparison:
        """Compare the latest run of each scenario. The first one is the baseline."""
        if len(scenario_ids) != len(set(scenario_ids)) or len(scenario_ids) < 2:
            raise InvalidValueError("Select at least two different scenarios.")
        if len({c.indicator for c in criteria}) != len(criteria):
            raise InvalidValueError("Use each indicator in only one criterion.")
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            scenarios = [uow.scenarios.get(s) for s in scenario_ids]
            if any(s.site_id != site_id for s in scenarios):
                raise ConflictError("All scenarios must belong to the same site.")
            boundary = uow.boundaries.latest(site_id)
            runs = latest_runs(uow, site_id)
        return build_comparison(
            site_id, scenarios, runs, tuple(criteria), boundary.id if boundary else None
        )


def latest_runs(uow: UnitOfWork, site_id: str) -> dict[str | None, AnalysisRun]:
    """Return the newest run per scenario; the key None holds the site-only run."""
    return {run.scenario_id: run for run in uow.runs.list(site_id)}


def uses_outdated_boundary(run: AnalysisRun, current_boundary_id: str | None) -> bool:
    return any(
        i.kind is InputKind.BOUNDARY and i.reference != current_boundary_id
        for result in run.results
        for i in result.inputs
    )


def build_comparison(
    site_id: str,
    scenarios: Sequence[Scenario],
    runs: dict[str | None, AnalysisRun],
    criteria: tuple[Criterion, ...],
    current_boundary_id: str | None,
) -> ScenarioComparison:
    selected = {s.id: runs.get(s.id) for s in scenarios}
    results: dict[str, dict[Key, AnalysisResult]] = {
        scenario_id: {(r.indicator, r.subject): r for r in run.results} if run else {}
        for scenario_id, run in selected.items()
    }
    keys = dict.fromkeys(key for found in results.values() for key in found)
    rows = tuple(_row(key, results) for key in keys)
    notes = [f"Scenario '{s.name}' has no analysis run." for s in scenarios if not selected[s.id]]
    notes += [
        f"Scenario '{s.name}' was analysed with an outdated boundary. Run it again."
        for s in scenarios
        if (run := selected[s.id]) and uses_outdated_boundary(run, current_boundary_id)
    ]
    if criteria:
        notes.append(
            "Scores express the stated weights and value ranges, which are user judgements. "
            "They are not a sustainability rating."
        )
    return ScenarioComparison(
        site_id=site_id,
        scenarios=tuple(
            ScenarioRunReference(s.id, s.name, run.id if (run := selected[s.id]) else None)
            for s in scenarios
        ),
        rows=rows,
        criteria=criteria,
        scores=tuple(_score(s.id, criteria, rows) for s in scenarios) if criteria else (),
        notes=tuple(notes),
    )


def _row(key: Key, results: dict[str, dict[Key, AnalysisResult]]) -> ComparisonRow:
    indicator, subject = key
    found = {scenario_id: r.get(key) for scenario_id, r in results.items()}
    present = [r for r in found.values() if r is not None]
    quantities = [r.value for r in present if isinstance(r.value, Quantity)]
    methods = {(r.method_id, r.method_version) for r in present}
    if len(methods) > 1:
        state, why = Comparability.INCOMPATIBLE, "The scenarios used different methods or versions."
    elif len({q.unit for q in quantities}) > 1:
        state, why = Comparability.INCOMPATIBLE, "The results use different units."
    elif len({r.context_fingerprint for r in present}) > 1:
        state, why = (
            Comparability.INCOMPATIBLE,
            "The scenarios used a different boundary, data series, or run parameters.",
        )
    elif len(quantities) < len(found):
        state, why = Comparability.MISSING_VALUES, "At least one scenario has no numeric value."
    else:
        state, why = Comparability.COMPARABLE, "Same method, version, unit, and shared inputs."
    baseline = next(iter(found.values()))
    cells = []
    for scenario_id, result in found.items():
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
            )
        )
    method = " or ".join(sorted(f"{m} {v}" for m, v in methods))
    return ComparisonRow(indicator, subject, method, state, why, tuple(cells))


def _score(
    scenario_id: str, criteria: tuple[Criterion, ...], rows: tuple[ComparisonRow, ...]
) -> ScenarioScore:
    total_weight = sum(c.weight for c in criteria)
    parts = []
    for criterion in criteria:
        matching = [r for r in rows if r.indicator == criterion.indicator]
        value = None
        # Several rows mean several data series; choosing one would be arbitrary.
        if len(matching) == 1 and matching[0].comparability is not Comparability.INCOMPATIBLE:
            value = next(c.value for c in matching[0].cells if c.scenario_id == scenario_id)
        weight = criterion.weight / total_weight
        score = score_quantity(value, criterion) if isinstance(value, Quantity) else None
        parts.append(
            CriterionScore(
                criterion.indicator, weight, score, None if score is None else weight * score
            )
        )
    missing = tuple(p.indicator for p in parts if p.score is None)
    total = None if missing else sum(p.contribution or 0.0 for p in parts)
    return ScenarioScore(scenario_id, total, tuple(parts), missing)
