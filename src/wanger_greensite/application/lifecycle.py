"""Judges every stored execution against the present inputs of its site."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from wanger_greensite.application.context import describe_location, describe_parameter
from wanger_greensite.domain.analysis import (
    AnalysisMethod,
    AnalysisRun,
    Currency,
    ExecutionState,
    InputKind,
    InputReference,
    MethodExecution,
    RunStatus,
)
from wanger_greensite.domain.entities import ClimateSeries, Evidence, Site, SiteBoundary
from wanger_greensite.domain.geometry import SoftwareVersion

UNRECORDED_METHOD = "(not recorded)"


@dataclass(frozen=True, slots=True)
class PresentInputs:
    site: Site
    boundary: SiteBoundary | None
    boundary_is_readable: bool
    climate_series: tuple[ClimateSeries, ...]
    evidence: tuple[Evidence, ...]
    methods: tuple[AnalysisMethod, ...]
    geometry_software: tuple[SoftwareVersion, ...]


@dataclass(frozen=True, slots=True)
class History:
    """All executions of a site, oldest first."""

    entries: tuple[tuple[AnalysisRun, MethodExecution | None, ExecutionState], ...]

    @property
    def states(self) -> tuple[ExecutionState, ...]:
        return tuple(state for _, _, state in self.entries)

    def with_results(
        self, *currencies: Currency
    ) -> tuple[tuple[AnalysisRun, MethodExecution, ExecutionState], ...]:
        return tuple(
            (run, execution, state)
            for run, execution, state in self.entries
            if execution is not None and state.currency in currencies
        )

    def latest_without_results(
        self,
    ) -> tuple[tuple[AnalysisRun, MethodExecution, ExecutionState], ...]:
        """Return the newest execution of each method that has never been answered."""
        newest: dict[tuple[str | None, str], tuple[AnalysisRun, MethodExecution, ExecutionState]]
        newest = {}
        answered = set()
        for run, execution, state in self.entries:
            if execution is None:
                continue
            newest[(state.scenario_id, state.method_id)] = (run, execution, state)
            if execution.results:
                answered.add((state.scenario_id, state.method_id))
        return tuple(entry for key, entry in newest.items() if key not in answered)


def judge_history(runs: Sequence[AnalysisRun], present: PresentInputs) -> History:
    superseded: set[int] = set()
    newest: dict[object, int] = {}
    flat = [(run, execution) for run in runs for execution in (run.executions or (None,))]
    for index, (run, execution) in enumerate(flat):
        if execution is not None and execution.results:
            question = (run.scenario_id, execution.method_id, execution.parameter_key)
            if question in newest:
                superseded.add(newest[question])
            newest[question] = index
    entries = []
    for index, (run, execution) in enumerate(flat):
        if execution is None:
            state = ExecutionState(
                run.id,
                run.id,
                run.executed_at,
                run.scenario_id,
                UNRECORDED_METHOD,
                None,
                (),
                run.status,
                Currency.NO_RESULTS,
                ("The run did not finish.",) if run.status is RunStatus.RUNNING else (),
            )
        else:
            state = _state(run, execution, present, index in superseded)
        entries.append((run, execution, state))
    return History(tuple(entries))


def _state(
    run: AnalysisRun, execution: MethodExecution, present: PresentInputs, superseded: bool
) -> ExecutionState:
    if not execution.results:
        currency = Currency.NO_RESULTS
        reasons = tuple(b.explanation for b in execution.blockers)
    else:
        reasons = tuple(dict.fromkeys(_changes(run, execution, present)))
        currency = Currency.STALE if reasons else Currency.CURRENT
        if superseded:
            currency = Currency.SUPERSEDED
            reasons = ("A newer execution answers the same question.", *reasons)
    return ExecutionState(
        run_id=run.id,
        execution_id=execution.id,
        executed_at=run.executed_at,
        scenario_id=run.scenario_id,
        method_id=execution.method_id,
        method_version=execution.method_version,
        parameters=execution.parameter_key,
        status=execution.status,
        currency=currency,
        reasons=reasons,
    )


def _changes(run: AnalysisRun, execution: MethodExecution, present: PresentInputs) -> Iterable[str]:
    versions = {m.id: m.version for m in present.methods}
    if versions.get(execution.method_id) != execution.method_version:
        yield "The method has a different version now."
    if any(i.kind is InputKind.BOUNDARY for i in execution.inputs):
        used_then = {s.name: s.version for s in run.software}
        if any(used_then.get(s.name) != s.version for s in present.geometry_software):
            yield "The geometry libraries have a different version now."
    replaced = {e.supersedes_id for e in present.evidence}
    for used in execution.inputs:
        if replaced & set(used.evidence_ids):
            yield f"{used.description}: newer evidence replaces its source."
        yield from _input_changes(used, present)
    analysed = {i.reference for i in execution.inputs if i.kind is InputKind.CLIMATE_SERIES}
    if analysed and analysed != {c.id for c in present.climate_series}:
        yield "The set of climate series has changed."


def _input_changes(used: InputReference, present: PresentInputs) -> Iterable[str]:
    site, boundary = present.site, present.boundary
    if used.kind is InputKind.BOUNDARY:
        if not present.boundary_is_readable:
            yield "The newest boundary record is invalid."
        elif boundary is None or used.reference != boundary.id:
            yield "The boundary has changed."
    elif used.kind is InputKind.SITE:
        if not present.boundary_is_readable or (boundary and boundary.verification.measures):
            yield "The site has a boundary now, which replaces the stated location."
        elif site.location is None or used.description != describe_location(site.location):
            yield "The site location has changed."
        elif (used.classification, used.evidence_ids, used.synthetic) != (
            site.location_classification,
            site.location_evidence_ids,
            site.location_synthetic,
        ):
            yield "The source of the site location has changed."
    elif used.kind is InputKind.PARAMETER and used.reference == "time_zone":
        if used.description != describe_parameter("time_zone", site.time_zone or ""):
            yield "The site time zone has changed."
