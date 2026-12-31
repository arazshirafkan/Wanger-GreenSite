"""Deterministic analysis workflow."""

import hashlib
import json
import logging
import time
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from wanger_greensite.analysis.contracts import (
    AnalysisEngine,
    AnalysisInputs,
    ExternalEngine,
    IndicatorOutput,
)
from wanger_greensite.analysis.solar import MAX_ANGLE_ERROR_DEG, sun_path
from wanger_greensite.application.context import (
    Context,
    Page,
    describe_location,
    describe_parameter,
    read_page,
    software_versions,
)
from wanger_greensite.application.snapshot import load_snapshot, newest_boundary
from wanger_greensite.domain.analysis import (
    AnalysisMethod,
    AnalysisParameters,
    AnalysisResult,
    AnalysisRun,
    Blocker,
    BlockerCode,
    ExecutionState,
    InputKind,
    InputName,
    InputReference,
    MethodExecution,
    RunStatus,
    SunPathDay,
    SunPathPoint,
    SunPaths,
    combine_status,
)
from wanger_greensite.domain.entities import InvalidRecord, ScenarioParameterName
from wanger_greensite.domain.errors import ConflictError, DomainError, InvalidValueError
from wanger_greensite.domain.local_time import resolve_local_time
from wanger_greensite.domain.quality import (
    Classification,
    FlagCode,
    QualityFlag,
    classify_derived,
)
from wanger_greensite.domain.quantities import (
    Quantity,
    UncertaintyNotPropagated,
    UncertaintyNotStated,
    Unit,
    Unknown,
    UnknownReason,
)
from wanger_greensite.ports.geospatial import GeospatialProcessor

logger = logging.getLogger(__name__)

_FLAG_BY_CLASSIFICATION = {
    Classification.UNKNOWN: (FlagCode.UNCLASSIFIED_INPUT, "has no stated classification"),
    Classification.ASSUMED: (FlagCode.ASSUMED_INPUT, "is assumed"),
}

_MISSING_TEXT = {
    InputName.VERIFIED_BOUNDARY: "Add a site boundary with a known CRS.",
    InputName.LOCATION: "Add a boundary with a known CRS, or a site location.",
    InputName.TIME_ZONE: "Add the site's IANA time zone.",
    InputName.INSTANT: "State the analysis instant with a UTC offset.",
    InputName.DATE: "State the analysis date.",
    InputName.CLIMATE_SERIES: "Add a climate series with its source.",
    InputName.SCENARIO: "Select a scenario.",
}


@dataclass(frozen=True, slots=True)
class AnalysisService:
    context: Context
    geospatial: GeospatialProcessor
    engines: tuple[AnalysisEngine, ...]
    unsupported: dict[str, str]

    def __post_init__(self) -> None:
        check_engines(self.engines)

    def methods(self) -> tuple[AnalysisMethod, ...]:
        return tuple(engine.method for engine in self.engines)

    def run(
        self,
        site_id: str,
        *,
        method_ids: Sequence[str] | None = None,
        scenario_id: str | None = None,
        parameters: AnalysisParameters | None = None,
        local_instant: datetime | None = None,
    ) -> AnalysisRun:
        """Run the requested methods.

        By default, run every scenario method if a scenario is given, and every
        site method otherwise. ``local_instant`` is a clock time at the site.
        """
        parameters = parameters or AnalysisParameters()
        with self.context.unit_of_work(write=True) as uow:
            site = uow.sites.get(site_id)
            scenario = uow.scenarios.get(scenario_id) if scenario_id else None
            if scenario is not None and scenario.site_id != site_id:
                raise ConflictError("The scenario belongs to a different site.")
            if local_instant is not None:
                parameters = _with_local_instant(parameters, local_instant, site.time_zone)
            boundary, _ = newest_boundary(uow, site_id)
            if boundary and boundary.verification.software != self.geospatial.software():
                # The stored measures come from other library versions. Measure again.
                measured = self.geospatial.verify(boundary.geometry, boundary.crs, site.location)
                boundary = replace(boundary, verification=measured)
            _, bad_boundaries = uow.boundaries.scan(site_id)
            series, bad_series = uow.climate_series.scan(site_id)
            inputs = AnalysisInputs(
                site=site,
                boundary=boundary,
                scenario=scenario,
                climate_series=series,
                parameters=parameters,
                # Older boundary revisions are not an input, so they cannot block one.
                invalid=(*(bad_boundaries if boundary is None else ()), *bad_series),
            )
            if method_ids is None:
                method_ids = [
                    m.id
                    for m in self.methods()
                    if m.needs_scenario is (scenario is not None) and not m.on_request
                ]
            method_ids = list(dict.fromkeys(method_ids))
            if not method_ids:
                raise InvalidValueError("At least one analysis method is required.")
            known = {m.id for m in self.methods()} | set(self.unsupported)
            if not set(method_ids) <= known:
                raise InvalidValueError(
                    "An analysis method is not known.", hint="List the methods to see valid ids."
                )
            started = AnalysisRun(
                id=self.context.new_id(),
                site_id=site_id,
                scenario_id=scenario_id,
                parameters=parameters,
                executions=(),
                status=RunStatus.RUNNING,
                software=software_versions(self.geospatial),
                executed_at=self.context.clock(),
            )
            uow.runs.add(started)
            uow.commit()
        # The database is not locked while the methods run.
        executions = tuple(self._execute(method_id, inputs) for method_id in method_ids)
        run = replace(
            started,
            executions=executions,
            status=combine_status([e.status for e in executions]),
            completed_at=self.context.clock(),
        )
        with self.context.unit_of_work(write=True) as uow:
            uow.runs.replace(run)
            uow.commit()
        return run

    def history(self, site_id: str) -> tuple[ExecutionState, ...]:
        """Return every execution of a site and whether its results are still valid."""
        with self.context.unit_of_work() as uow:
            return load_snapshot(
                uow, site_id, self.methods(), self.context.geometry_software
            ).history.states

    def sun_paths(self, site_id: str, year: int) -> SunPaths:
        """Return the path of the sun on three days of a year, for a diagram."""
        with self.context.unit_of_work() as uow:
            site = uow.sites.get(site_id)
            boundary, _ = newest_boundary(uow, site_id)
        inputs = AnalysisInputs(site, boundary, None, (), AnalysisParameters())
        location = inputs.location
        if location is None:
            raise InvalidValueError(
                "The location of the site is not known.",
                code="missing_location",
                hint=_MISSING_TEXT[InputName.LOCATION],
            )
        source = inputs.location_source
        zone = ZoneInfo(site.time_zone) if site.time_zone else UTC
        used = boundary if source is InputKind.BOUNDARY else None
        return SunPaths(
            site_id=site_id,
            location=location,
            location_source=source,
            classification=used.classification if used else site.location_classification,
            synthetic=used.synthetic if used else site.location_synthetic,
            time_zone=site.time_zone or "UTC",
            max_angle_error=Quantity(MAX_ANGLE_ERROR_DEG, Unit.DEGREE),
            days=tuple(
                SunPathDay(
                    day,
                    tuple(
                        SunPathPoint(time, position.altitude, position.azimuth)
                        for time, position in sun_path(
                            location.latitude, location.longitude, day, zone
                        )
                        if position.azimuth is not None and position.altitude > 0
                    ),
                )
                for day in (date(year, month, 21) for month in (3, 6, 12))
            ),
        )

    def get(self, run_id: str) -> AnalysisRun:
        with self.context.unit_of_work() as uow:
            return uow.runs.get(run_id)

    def list_runs(self, site_id: str, *, limit: int, offset: int) -> Page[AnalysisRun]:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            return read_page(uow.runs, site_id, limit=limit, offset=offset)

    def _execute(self, method_id: str, inputs: AnalysisInputs) -> MethodExecution:
        engine = next((e for e in self.engines if e.method.id == method_id), None)
        if engine is None:
            reason = self.unsupported[method_id]
            return MethodExecution(
                method_id,
                None,
                RunStatus.BLOCKED,
                (Blocker(BlockerCode.UNSUPPORTED_ANALYSIS, f"Not supported. {reason}"),),
                id=self.context.new_id(),
            )
        method = engine.method
        used = _method_inputs(method, inputs)
        execution = MethodExecution(
            method_id=method.id,
            method_version=method.version,
            status=RunStatus.BLOCKED,
            limitations=method.limitations,
            id=self.context.new_id(),
            inputs=used,
            input_fingerprint=_input_fingerprint(method, used),
        )
        external = engine if isinstance(engine, ExternalEngine) else None
        if external is not None:
            execution = replace(execution, engine=external.software)
            if external.unavailable is not None:
                blocker = Blocker(BlockerCode.ENGINE_UNAVAILABLE, external.unavailable)
                return replace(execution, blockers=(blocker,))
        missing = missing_inputs(method, inputs)
        if missing:
            return replace(execution, blockers=tuple(_blocker(name, inputs) for name in missing))
        started = time.perf_counter()
        try:
            outputs = engine.execute(inputs)
            check_outputs(method, outputs)
            results = tuple(self._result(method, output, inputs) for output in outputs)
        except DomainError as error:
            return _failed(execution, BlockerCode.NOT_APPLICABLE, error.message)
        except Exception:
            # One engine must not hide the results of the others.
            logger.exception("Analysis method %s failed", method.id)
            return _failed(
                execution, BlockerCode.EXECUTION_ERROR, "The method failed. See the server log."
            )
        left_out = tuple(
            Blocker(BlockerCode.INVALID_INPUT, _invalid_text(record), InputName.CLIMATE_SERIES)
            for record in inputs.invalid
            if record.record_type == "ClimateSeries"
            and InputName.CLIMATE_SERIES in method.required_inputs
        )
        incomplete = any(
            isinstance(r.value, Unknown) and r.value.reason is UnknownReason.INCOMPLETE_INPUT
            for r in results
        )
        return replace(
            execution,
            status=RunStatus.PARTIAL if incomplete or left_out else RunStatus.SUCCEEDED,
            blockers=left_out,
            results=results,
            duration_ms=round(1000 * (time.perf_counter() - started)),
        )

    def _result(
        self, method: AnalysisMethod, output: IndicatorOutput, inputs: AnalysisInputs
    ) -> AnalysisResult:
        references = _references(method, output.uses, _series_of(output), inputs)
        # Parameters are choices about what to ask, not uncertain knowledge.
        used = [r for r in references if r.kind is not InputKind.PARAMETER]
        flags = [*output.flags]
        for reference in used:
            if reference.synthetic:
                text = f"{reference.description} is synthetic, not real site data."
                flags.append(QualityFlag(FlagCode.SYNTHETIC_INPUT, text))
            if reference.classification in _FLAG_BY_CLASSIFICATION:
                code, text = _FLAG_BY_CLASSIFICATION[reference.classification]
                flags.append(QualityFlag(code, f"{reference.description} {text}."))
            if reference.kind is InputKind.BOUNDARY:
                assert inputs.boundary is not None
                if not reference.evidence_ids:
                    flags.append(
                        QualityFlag(FlagCode.UNSOURCED_INPUT, "The boundary has no evidence.")
                    )
                flags.extend(inputs.boundary.verification.flags)
        return AnalysisResult(
            id=self.context.new_id(),
            indicator=output.indicator,
            value=output.value,
            method_id=method.id,
            method_version=method.version,
            classification=classify_derived(r.classification for r in used),
            inputs=references,
            context_fingerprint=_fingerprint(references),
            flags=tuple(dict.fromkeys(flags)),
            uncertainty=UncertaintyNotStated()
            if isinstance(output.value, Unknown)
            else output.uncertainty or UncertaintyNotPropagated(method.uncertainty_note),
            subject=output.subject,
            synthetic=any(r.synthetic for r in used),
        )


def check_outputs(method: AnalysisMethod, outputs: Sequence[IndicatorOutput]) -> None:
    """Refuse outputs that the method did not declare. An engine can be faulty."""
    units = {o.indicator: o.unit for o in method.outputs}
    for output in outputs:
        value = output.value
        if output.indicator not in units:
            raise ValueError(f"{method.id} returned the undeclared {output.indicator}")
        declared = units[output.indicator]
        if isinstance(value, Quantity) and declared is not None and value.unit is not declared:
            raise ValueError(f"{method.id} returned {output.indicator} in {value.unit}")


def check_engines(engines: Sequence[AnalysisEngine]) -> None:
    """An external engine must not take the place of another method or of its indicators."""
    ids = [e.method.id for e in engines]
    if len(set(ids)) != len(ids):
        raise ValueError("Two engines have the same method id.")
    own = {
        o.indicator for e in engines if not isinstance(e, ExternalEngine) for o in e.method.outputs
    }
    for engine in engines:
        if isinstance(engine, ExternalEngine):
            if own & {o.indicator for o in engine.method.outputs} or not engine.method.on_request:
                raise ValueError(f"{engine.method.id} would replace results of GreenSite.")


def _series_of(output: IndicatorOutput) -> tuple[str, ...] | None:
    if output.series_ids:
        return output.series_ids
    return None if output.subject is None else (output.subject,)


def missing_inputs(method: AnalysisMethod, inputs: AnalysisInputs) -> tuple[InputName, ...]:
    parameters, scenario = inputs.parameters, inputs.scenario
    available = {
        InputName.VERIFIED_BOUNDARY: inputs.measures is not None,
        # An unreadable boundary must not be replaced silently by the stated location.
        InputName.LOCATION: inputs.location is not None
        and not any(r.record_type == "SiteBoundary" for r in inputs.invalid),
        InputName.TIME_ZONE: inputs.site.time_zone is not None,
        InputName.INSTANT: parameters.instant is not None,
        InputName.DATE: parameters.day is not None,
        InputName.CLIMATE_SERIES: bool(inputs.climate_series),
        InputName.SCENARIO: scenario is not None,
    }
    for name in ScenarioParameterName:
        available[InputName(name.value)] = (
            scenario is not None and scenario.parameter(name) is not None
        )
    return tuple(name for name in method.required_inputs if not available[name])


def _failed(execution: MethodExecution, code: BlockerCode, text: str) -> MethodExecution:
    return replace(execution, status=RunStatus.FAILED, blockers=(Blocker(code, text),))


def _invalid_text(record: InvalidRecord) -> str:
    return (
        f"The stored {record.record_type} {record.id} is invalid and was not used: {record.reason}"
    )


def _blocker(name: InputName, inputs: AnalysisInputs) -> Blocker:
    kind = "ClimateSeries" if name is InputName.CLIMATE_SERIES else "SiteBoundary"
    if name in (InputName.CLIMATE_SERIES, InputName.VERIFIED_BOUNDARY, InputName.LOCATION):
        # A gap caused by a damaged record is not the same as data never supplied.
        for record in reversed(inputs.invalid):
            if record.record_type == kind:
                return Blocker(BlockerCode.INVALID_INPUT, _invalid_text(record), name)
    if name is InputName.VERIFIED_BOUNDARY and inputs.boundary is not None:
        text = "The boundary CRS is unknown. Add the boundary again with its CRS."
    else:
        text = _MISSING_TEXT.get(name, f"Add the scenario parameter {name}.")
    return Blocker(BlockerCode.MISSING_INPUT, text, name)


def _with_local_instant(
    parameters: AnalysisParameters, local: datetime, time_zone: str | None
) -> AnalysisParameters:
    if parameters.instant is not None:
        raise InvalidValueError("State either an instant or a local time, not both.")
    if time_zone is None:
        raise InvalidValueError(
            "A local time needs the site's time zone.",
            hint="Add the time zone to the site, or state the instant with a UTC offset.",
        )
    return replace(parameters, instant=resolve_local_time(local, time_zone))


def _method_inputs(method: AnalysisMethod, inputs: AnalysisInputs) -> tuple[InputReference, ...]:
    """Reference every available input that the method takes."""
    needs = set(method.required_inputs)
    uses = {InputKind.PARAMETER}
    if InputName.VERIFIED_BOUNDARY in needs:
        uses.add(InputKind.BOUNDARY)
    if InputName.LOCATION in needs:
        uses.add(inputs.location_source)
    if InputName.SCENARIO in needs:
        uses.add(InputKind.SCENARIO)
    if InputName.CLIMATE_SERIES in needs:
        uses.add(InputKind.CLIMATE_SERIES)
    return _references(method, uses, None, inputs)


def _references(
    method: AnalysisMethod,
    uses: Collection[InputKind],
    series_ids: tuple[str, ...] | None,
    inputs: AnalysisInputs,
) -> tuple[InputReference, ...]:
    references: list[InputReference] = []
    site, boundary, scenario = inputs.site, inputs.boundary, inputs.scenario
    if InputKind.BOUNDARY in uses and boundary is not None:
        references.append(
            InputReference(
                InputKind.BOUNDARY,
                boundary.id,
                f"Boundary revision {boundary.revision}",
                boundary.classification,
                boundary.evidence_ids,
                boundary.synthetic,
            )
        )
    if InputKind.SITE in uses and site.location is not None:
        references.append(
            InputReference(
                InputKind.SITE,
                site.id,
                describe_location(site.location),
                site.location_classification,
                site.location_evidence_ids,
                site.location_synthetic,
            )
        )
    if InputKind.CLIMATE_SERIES in uses:
        references.extend(
            InputReference(
                InputKind.CLIMATE_SERIES,
                series.id,
                f"Climate series '{series.name}'",
                series.classification,
                series.evidence_ids,
                series.synthetic,
            )
            for series in inputs.climate_series
            if series_ids is None or series.id in series_ids
        )
    if InputKind.SCENARIO in uses and scenario is not None:
        references.append(
            InputReference(
                InputKind.SCENARIO,
                scenario.id,
                f"Scenario '{scenario.name}'",
                Classification.ASSUMED,
                synthetic=scenario.synthetic,
            )
        )
    if InputKind.PARAMETER in uses:
        references.extend(
            InputReference(
                InputKind.PARAMETER, name, describe_parameter(name, value), Classification.ASSUMED
            )
            for name, value in _method_parameters(method, inputs).items()
        )
    return tuple(references)


def _method_parameters(method: AnalysisMethod, inputs: AnalysisInputs) -> dict[str, str]:
    parameters = inputs.parameters
    values: dict[str, str] = {}
    if InputName.INSTANT in method.required_inputs and parameters.instant:
        values["instant"] = parameters.instant.astimezone(UTC).isoformat()
    if InputName.DATE in method.required_inputs and parameters.day:
        values["date"] = parameters.day.isoformat()
    if InputName.TIME_ZONE in method.required_inputs and inputs.site.time_zone:
        values["time_zone"] = inputs.site.time_zone
    if {InputName.HEATING_BASE, InputName.COOLING_BASE} & set(method.optional_inputs):
        for name in ("heating_base", "cooling_base"):
            base = getattr(parameters, name)
            if base is not None:
                values[name] = f"{base.magnitude} {base.unit}"
    return values


def _input_fingerprint(method: AnalysisMethod, references: tuple[InputReference, ...]) -> str:
    """Hash everything that determines the results of an execution."""
    used = sorted(
        (
            r.kind.value,
            r.reference,
            r.description,
            r.classification.value,
            r.synthetic,
            sorted(r.evidence_ids),
        )
        for r in references
    )
    text = json.dumps([method.id, method.version, used])
    return hashlib.sha256(text.encode()).hexdigest()


def _fingerprint(references: tuple[InputReference, ...]) -> str:
    """Hash the inputs that must match before scenarios can be compared."""
    shared = [
        (r.kind.value, r.reference, r.description)
        for r in references
        if r.kind is not InputKind.SCENARIO
    ]
    return hashlib.sha256(json.dumps(sorted(shared)).encode()).hexdigest()
