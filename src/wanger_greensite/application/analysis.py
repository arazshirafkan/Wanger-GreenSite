"""Deterministic analysis workflow."""

import hashlib
import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC
from importlib.metadata import version

from wanger_greensite.analysis.contracts import AnalysisEngine, AnalysisInputs, IndicatorOutput
from wanger_greensite.application.context import Context, describe_location, describe_parameter
from wanger_greensite.domain.analysis import (
    AnalysisMethod,
    AnalysisParameters,
    AnalysisResult,
    AnalysisRun,
    Blocker,
    BlockerCode,
    InputKind,
    InputName,
    InputReference,
    MethodExecution,
    RunStatus,
    combine_status,
)
from wanger_greensite.domain.entities import ScenarioParameterName
from wanger_greensite.domain.errors import ConflictError, DomainError, InvalidValueError
from wanger_greensite.domain.geometry import SoftwareVersion
from wanger_greensite.domain.quality import (
    Classification,
    FlagCode,
    QualityFlag,
    classify_derived,
)
from wanger_greensite.domain.quantities import Unknown, UnknownReason
from wanger_greensite.ports.geospatial import GeospatialProcessor

logger = logging.getLogger(__name__)

_FLAG_BY_CLASSIFICATION = {
    Classification.SYNTHETIC: (FlagCode.SYNTHETIC_INPUT, "is synthetic, not real site data"),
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

    def methods(self) -> tuple[AnalysisMethod, ...]:
        return tuple(engine.method for engine in self.engines)

    def run(
        self,
        site_id: str,
        *,
        method_ids: Sequence[str] | None = None,
        scenario_id: str | None = None,
        parameters: AnalysisParameters | None = None,
    ) -> AnalysisRun:
        """Run the requested methods.

        By default, run every scenario method if a scenario is given, and every
        site method otherwise.
        """
        parameters = parameters or AnalysisParameters()
        with self.context.unit_of_work() as uow:
            site = uow.sites.get(site_id)
            scenario = uow.scenarios.get(scenario_id) if scenario_id else None
            if scenario is not None and scenario.site_id != site_id:
                raise ConflictError("The scenario belongs to a different site.")
            inputs = AnalysisInputs(
                site=site,
                boundary=uow.boundaries.latest(site_id),
                scenario=scenario,
                climate_series=tuple(uow.climate_series.list(site_id)),
                parameters=parameters,
            )
            if method_ids is None:
                method_ids = [
                    m.id for m in self.methods() if m.needs_scenario is (scenario is not None)
                ]
            executions = tuple(self._execute(m, inputs) for m in dict.fromkeys(method_ids))
            run = AnalysisRun(
                id=self.context.new_id(),
                site_id=site_id,
                scenario_id=scenario_id,
                parameters=parameters,
                executions=executions,
                status=combine_status([e.status for e in executions]),
                software=(
                    SoftwareVersion("wanger-greensite", version("wanger-greensite")),
                    *self.geospatial.software(),
                ),
                executed_at=self.context.clock(),
            )
            uow.runs.add(run)
            uow.commit()
        return run

    def get(self, run_id: str) -> AnalysisRun:
        with self.context.unit_of_work() as uow:
            return uow.runs.get(run_id)

    def list_runs(self, site_id: str, *, limit: int, offset: int) -> list[AnalysisRun]:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            return uow.runs.list(site_id, limit=limit, offset=offset)

    def _execute(self, method_id: str, inputs: AnalysisInputs) -> MethodExecution:
        engine = next((e for e in self.engines if e.method.id == method_id), None)
        if engine is None:
            if method_id not in self.unsupported:
                raise InvalidValueError(
                    "An analysis method is not known.", hint="List the methods to see valid ids."
                )
            reason = self.unsupported[method_id]
            return MethodExecution(
                method_id,
                None,
                RunStatus.BLOCKED,
                (Blocker(BlockerCode.UNSUPPORTED_ANALYSIS, f"Not supported. {reason}"),),
            )
        method = engine.method
        missing = missing_inputs(method, inputs)
        if missing:
            blockers = tuple(
                Blocker(BlockerCode.MISSING_INPUT, _missing_text(name, inputs), name)
                for name in missing
            )
            return MethodExecution(
                method.id, method.version, RunStatus.BLOCKED, blockers, (), method.limitations
            )
        try:
            outputs = engine.execute(inputs)
            results = tuple(self._result(method, output, inputs) for output in outputs)
        except DomainError as error:
            return self._failure(method, BlockerCode.NOT_APPLICABLE, error.message)
        except Exception:
            # One engine must not hide the results of the others.
            logger.exception("Analysis method %s failed", method.id)
            return self._failure(
                method, BlockerCode.EXECUTION_ERROR, "The method failed. See the server log."
            )
        incomplete = any(
            isinstance(r.value, Unknown) and r.value.reason is UnknownReason.INCOMPLETE_INPUT
            for r in results
        )
        return MethodExecution(
            method.id,
            method.version,
            RunStatus.PARTIAL if incomplete else RunStatus.SUCCESS,
            (),
            results,
            method.limitations,
        )

    @staticmethod
    def _failure(method: AnalysisMethod, code: BlockerCode, text: str) -> MethodExecution:
        return MethodExecution(
            method.id,
            method.version,
            RunStatus.FAILED,
            (Blocker(code, text),),
            (),
            method.limitations,
        )

    def _result(
        self, method: AnalysisMethod, output: IndicatorOutput, inputs: AnalysisInputs
    ) -> AnalysisResult:
        references = _references(method, output, inputs)
        # Parameters are choices about what to ask, not uncertain knowledge.
        used = [r for r in references if r.kind is not InputKind.PARAMETER]
        flags = [*output.flags]
        for reference in used:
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
            subject=output.subject,
        )


def missing_inputs(method: AnalysisMethod, inputs: AnalysisInputs) -> tuple[InputName, ...]:
    parameters, scenario = inputs.parameters, inputs.scenario
    available = {
        InputName.VERIFIED_BOUNDARY: inputs.measures is not None,
        InputName.LOCATION: inputs.location is not None,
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


def _missing_text(name: InputName, inputs: AnalysisInputs) -> str:
    if name is InputName.VERIFIED_BOUNDARY and inputs.boundary is not None:
        return "The boundary CRS is unknown. Add the boundary again with its CRS."
    return _MISSING_TEXT.get(name, f"Add the scenario parameter {name}.")


def _references(
    method: AnalysisMethod, output: IndicatorOutput, inputs: AnalysisInputs
) -> tuple[InputReference, ...]:
    references: list[InputReference] = []
    if InputKind.BOUNDARY in output.uses and inputs.boundary is not None:
        boundary = inputs.boundary
        references.append(
            InputReference(
                InputKind.BOUNDARY,
                boundary.id,
                f"Boundary revision {boundary.revision}",
                boundary.classification,
                boundary.evidence_ids,
            )
        )
    if InputKind.SITE in output.uses and inputs.site.location is not None:
        references.append(
            InputReference(
                InputKind.SITE,
                inputs.site.id,
                describe_location(inputs.site.location),
                Classification.UNKNOWN,
            )
        )
    if InputKind.CLIMATE_SERIES in output.uses:
        series = next(s for s in inputs.climate_series if s.id == output.subject)
        references.append(
            InputReference(
                InputKind.CLIMATE_SERIES,
                series.id,
                f"Climate series '{series.name}'",
                series.classification,
                series.evidence_ids,
            )
        )
    if InputKind.SCENARIO in output.uses and inputs.scenario is not None:
        references.append(
            InputReference(
                InputKind.SCENARIO,
                inputs.scenario.id,
                f"Scenario '{inputs.scenario.name}'",
                Classification.ASSUMED,
            )
        )
    if InputKind.PARAMETER in output.uses:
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
    if InputName.CLIMATE_SERIES in method.required_inputs:
        for name in ("heating_base", "cooling_base"):
            base = getattr(parameters, name)
            if base is not None:
                values[name] = f"{base.magnitude} {base.unit}"
    return values


def _fingerprint(references: tuple[InputReference, ...]) -> str:
    """Hash the inputs that must match before scenarios can be compared."""
    shared = [
        (r.kind.value, r.reference, r.description)
        for r in references
        if r.kind is not InputKind.SCENARIO
    ]
    return hashlib.sha256(json.dumps(sorted(shared)).encode()).hexdigest()
