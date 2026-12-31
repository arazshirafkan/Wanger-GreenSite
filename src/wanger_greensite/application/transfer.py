"""Use cases that export a whole project and import it again."""

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from typing import Protocol

from wanger_greensite.application.context import Context, check_evidence, software_versions
from wanger_greensite.application.records import require_source
from wanger_greensite.application.snapshot import contains_synthetic_data
from wanger_greensite.domain.analysis import InputKind
from wanger_greensite.domain.climate_files import SourceFile
from wanger_greensite.domain.entities import InvalidRecord, Project, SiteBoundary
from wanger_greensite.domain.errors import (
    ConflictError,
    InvalidRecordError,
    InvalidValueError,
    NotFoundError,
)
from wanger_greensite.domain.geometry import BoundaryVerification
from wanger_greensite.domain.quality import Classification, classify_derived
from wanger_greensite.ports.geospatial import GeospatialProcessor
from wanger_greensite.ports.persistence import Repository, UnitOfWork
from wanger_greensite.reporting.model import EXPORT_SCHEMA_VERSION, ProjectExport, SiteExport

_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
# Allows for small numerical differences between library versions.
MEASURE_TOLERANCE = 1e-6


class _SiteRecord(Protocol):
    @property
    def id(self) -> str: ...

    @property
    def site_id(self) -> str: ...


@dataclass(frozen=True, slots=True)
class TransferService:
    context: Context
    geospatial: GeospatialProcessor

    def export_project(self, project_id: str) -> ProjectExport:
        """Return every stored record. Invalid ones are included and identified."""
        invalid: list[InvalidRecord] = []

        def read[T](repository: Repository[T], parent_id: str) -> tuple[T, ...]:
            valid, unusable = repository.scan(parent_id)
            invalid.extend(unusable)
            return valid

        with self.context.unit_of_work() as uow:
            project = uow.projects.get(project_id)
            evidence = read(uow.evidence, project_id)
            decisions = read(uow.decisions, project_id)
            source_files = read(uow.source_files, project_id)
            sites = tuple(
                SiteExport(
                    site=site,
                    boundaries=read(uow.boundaries, site.id),
                    observations=read(uow.observations, site.id),
                    assumptions=read(uow.assumptions, site.id),
                    climate_series=read(uow.climate_series, site.id),
                    climate_imports=read(uow.climate_imports, site.id),
                    scenarios=read(uow.scenarios, site.id),
                    analysis_runs=read(uow.runs, site.id),
                )
                for site in read(uow.sites, project_id)
            )
            edited = [project.id, *(s.site.id for s in sites)]
            edited += [a.id for s in sites for a in s.assumptions]
            changes = tuple(c for record in edited for c in read(uow.changes, record))
        return ProjectExport(
            schema_version=EXPORT_SCHEMA_VERSION,
            exported_at=self.context.clock(),
            software=software_versions(self.geospatial),
            contains_synthetic_data=any(e.synthetic for e in evidence)
            or any(
                contains_synthetic_data(
                    s.site,
                    s.boundaries,
                    evidence,
                    s.observations,
                    s.assumptions,
                    s.climate_series,
                    s.scenarios,
                    s.analysis_runs,
                )
                for s in sites
            ),
            project=project,
            evidence=evidence,
            decisions=decisions,
            sites=sites,
            source_files=source_files,
            changes=changes,
            invalid_records=tuple(invalid),
        )

    def import_project(self, export: ProjectExport) -> Project:
        """Store an exported project with its identifiers, or refuse it completely.

        Record rules, references, labels, and boundary measures are checked.
        Stored analysis results cannot be checked and keep their original time.
        """
        if export.schema_version != EXPORT_SCHEMA_VERSION:
            raise InvalidValueError(
                f"Only export schema {EXPORT_SCHEMA_VERSION} can be imported.",
                code="unsupported_schema",
            )
        if export.invalid_records:
            raise InvalidValueError(
                "The export contains invalid records, so importing it would lose data.",
                hint="Correct or remove the entries in invalid_records first.",
            )
        _check_structure(export)
        project = replace(export.project, imported_at=self.context.clock())
        with self.context.unit_of_work(write=True) as uow:
            _require_new(uow, project.id)
            uow.projects.add(project)
            for evidence in export.evidence:
                uow.evidence.add(evidence)
            for file in export.source_files:
                try:
                    file.data()
                except InvalidRecordError as error:
                    # The sender's file is at fault, not a record of this database.
                    raise InvalidValueError(error.message) from error
                uow.source_files.add(file)
            for site in export.sites:
                self._add_site(uow, project.id, site)
            for decision in export.decisions:
                check_evidence(uow, project.id, decision.evidence_ids)
                uow.decisions.add(decision)
            for change in export.changes:
                uow.changes.add(change)
            uow.commit()
        return project

    def _add_site(self, uow: UnitOfWork, project_id: str, export: SiteExport) -> None:
        def check(ids: tuple[str, ...], synthetic: bool) -> None:
            check_evidence(uow, project_id, ids, synthetic)

        site = export.site
        require_source(site.location_classification, site.location_evidence_ids, "location")
        check(site.location_evidence_ids, site.location_synthetic)
        uow.sites.add(site)
        for boundary in export.boundaries:
            require_source(boundary.classification, boundary.evidence_ids, "boundary")
            check(boundary.evidence_ids, boundary.synthetic)
            self._check_measures(boundary)
            uow.boundaries.add(boundary)
        for observation in export.observations:
            check(observation.evidence_ids, observation.synthetic)
            uow.observations.add(observation)
        for assumption in export.assumptions:
            check(assumption.evidence_ids, assumption.synthetic)
            uow.assumptions.add(assumption)
        for series in export.climate_series:
            check(series.evidence_ids, series.synthetic)
            uow.climate_series.add(series)
        for record in export.climate_imports:
            uow.climate_imports.add(record)
        for scenario in export.scenarios:
            uow.scenarios.add(scenario)
        for run in export.analysis_runs:
            uow.runs.add(run)

    def _check_measures(self, boundary: SiteBoundary) -> None:
        computed = self.geospatial.verify(boundary.geometry, boundary.crs)
        if not _agree(computed, boundary.verification):
            raise InvalidValueError(
                f"The stored measures of boundary {boundary.id} do not match its geometry."
            )


def _agree(a: BoundaryVerification, b: BoundaryVerification) -> bool:
    if a.measures is None or b.measures is None:
        return a.measures is b.measures and a.status is b.status
    if b.measures.sensitivity not in (None, a.measures.sensitivity):
        # Small differences between library versions are allowed, as for the other measures.
        mine, theirs = a.measures.sensitivity, b.measures.sensitivity
        assert mine is not None and theirs is not None
        pairs = (
            (mine.area_factor.magnitude, theirs.area_factor.magnitude),
            (mine.perimeter_factor, theirs.perimeter_factor),
            (mine.shortest_edge.magnitude, theirs.shortest_edge.magnitude),
        )
        if not all(math.isclose(x, y, rel_tol=MEASURE_TOLERANCE) for x, y in pairs):
            return False
    first = (a.measures.area.magnitude, a.measures.perimeter.magnitude, *_centre(a))
    second = (b.measures.area.magnitude, b.measures.perimeter.magnitude, *_centre(b))
    return all(
        math.isclose(x, y, rel_tol=MEASURE_TOLERANCE, abs_tol=1e-9)
        for x, y in zip(first, second, strict=True)
    )


def _centre(verification: BoundaryVerification) -> tuple[float, float]:
    assert verification.measures is not None
    centroid = verification.measures.centroid
    return centroid.longitude, centroid.latitude


def _require_new(uow: UnitOfWork, project_id: str) -> None:
    try:
        uow.projects.get(project_id)
    except NotFoundError:
        return
    raise ConflictError(
        "This project already exists here.",
        hint="Import into another database, or delete the existing project first.",
    )


def _check_structure(export: ProjectExport) -> None:
    """Require well-formed identifiers and references that stay inside the project."""
    project_id = export.project.id
    evidence = {e.id for e in export.evidence}
    ids = [project_id, *(e.id for e in export.evidence), *(d.id for d in export.decisions)]
    ids += [c.id for c in export.changes]
    owners = [e.project_id for e in export.evidence] + [d.project_id for d in export.decisions]
    edited = {project_id}
    scenarios: set[str] = set()
    runs: set[str] = set()
    files = {f.id: f for f in export.source_files}
    ids += [f.id for f in export.source_files]
    owners += [f.project_id for f in export.source_files]
    for s in export.sites:
        records: tuple[_SiteRecord, ...] = (
            *s.boundaries,
            *s.observations,
            *s.assumptions,
            *s.climate_series,
            *s.climate_imports,
            *s.scenarios,
            *s.analysis_runs,
        )
        ids += [s.site.id, *(r.id for r in records)]
        owners.append(s.site.project_id)
        _require(all(r.site_id == s.site.id for r in records), "A record names another site.")
        edited |= {s.site.id, *(a.id for a in s.assumptions)}
        scenarios |= {x.id for x in s.scenarios}
        runs |= {r.id for r in s.analysis_runs}
        revisions = [b.revision for b in s.boundaries]
        _require(
            revisions == list(range(1, len(revisions) + 1)),
            "The boundary revisions are incomplete or not in order.",
        )
        _check_runs(s, evidence)
        _check_imports(s, files)
    _require(all(_ID.fullmatch(i) for i in ids), "An identifier is not well formed.")
    _require(len(ids) == len(set(ids)), "An identifier is used twice.")
    _require(set(owners) <= {project_id}, "A record names another project.")
    _require({c.record_id for c in export.changes} <= edited, "A change has no record.")
    versions = {project_id: export.project.version}
    versions |= {s.site.id: s.site.version for s in export.sites}
    versions |= {a.id: a.version for s in export.sites for a in s.assumptions}
    _require(
        all(1 < c.version <= versions[c.record_id] for c in export.changes),
        "A change has a version that its record never had.",
    )
    _require(
        _known((e.supersedes_id for e in export.evidence), evidence)
        and _known((d.scenario_id for d in export.decisions), scenarios)
        and _known((r for d in export.decisions for r in d.analysis_run_ids), runs),
        "A record refers to one that is not in the export.",
    )


def _check_imports(export: SiteExport, files: dict[str, SourceFile]) -> None:
    series = {c.id for c in export.climate_series}
    for record in export.climate_imports:
        file = files.get(record.file_id)
        _require(
            file is not None
            and (file.sha256, file.size_bytes) == (record.sha256, record.size_bytes)
            and {x.series_id for x in record.series} <= series,
            "An import record does not match its file or its series.",
        )


def _check_runs(export: SiteExport, evidence: set[str]) -> None:
    labels: dict[tuple[InputKind, str], tuple[Classification, bool]] = {
        (InputKind.BOUNDARY, b.id): (b.classification, b.synthetic) for b in export.boundaries
    }
    labels |= {
        (InputKind.CLIMATE_SERIES, c.id): (c.classification, c.synthetic)
        for c in export.climate_series
    }
    labels |= {
        (InputKind.SCENARIO, s.id): (Classification.ASSUMED, s.synthetic) for s in export.scenarios
    }
    stored = (InputKind.BOUNDARY, InputKind.CLIMATE_SERIES, InputKind.SCENARIO)
    scenarios = {s.id for s in export.scenarios}
    for run in export.analysis_runs:
        _require(_known([run.scenario_id], scenarios), "A run refers to an unknown scenario.")
        inputs = [i for e in run.executions for i in e.inputs]
        inputs += [i for r in run.results for i in r.inputs]
        _require(
            all(
                set(i.evidence_ids) <= evidence
                and (i.kind not in stored or (i.kind, i.reference) in labels)
                and (i.kind is not InputKind.SITE or i.reference == export.site.id)
                for i in inputs
            ),
            "A run refers to an input or a source that is not in the export.",
        )
        for result in run.results:
            used = [i for i in result.inputs if i.kind is not InputKind.PARAMETER]
            _require(
                all(
                    labels.get((i.kind, i.reference)) == (i.classification, i.synthetic)
                    for i in used
                    if i.kind in stored
                )
                and result.classification is classify_derived(i.classification for i in used)
                and result.synthetic is any(i.synthetic for i in used),
                f"The labels of result {result.id} do not match its inputs.",
            )


def _known(references: Iterable[str | None], ids: set[str]) -> bool:
    return all(r is None or r in ids for r in references)


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise InvalidValueError(message, code="inconsistent_export")
