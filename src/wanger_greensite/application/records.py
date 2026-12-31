"""Use cases that create, read, and update project records."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from wanger_greensite.application.context import (
    Context,
    Page,
    apply_changes,
    check_evidence,
    is_synthetic,
    read_page,
)
from wanger_greensite.domain.entities import (
    Assumption,
    ClimateSeries,
    DecisionRecord,
    Evidence,
    Observation,
    Project,
    Scenario,
    Site,
    SiteBoundary,
)
from wanger_greensite.domain.errors import ConflictError, CrsError, InvalidValueError
from wanger_greensite.domain.geometry import (
    BoundaryGeometry,
    BoundaryVerification,
    CoordinateReference,
    TransformedBoundary,
)
from wanger_greensite.domain.quality import Classification, ReviewStatus
from wanger_greensite.domain.quantities import Uncertainty, UncertaintyNotStated
from wanger_greensite.ports.geospatial import GeospatialProcessor
from wanger_greensite.ports.persistence import UnitOfWork

WGS84 = CoordinateReference("OGC", "CRS84")

# Keyword arguments below are passed to entity constructors, which validate them.
type Fields = Mapping[str, Any]

NOT_STATED = UncertaintyNotStated()


def require_source(
    classification: Classification, evidence_ids: tuple[str, ...], subject: str
) -> None:
    if classification in (Classification.MEASURED, Classification.OBSERVED) and not evidence_ids:
        raise InvalidValueError(
            f"A measured or observed {subject} needs evidence, such as a survey."
        )


def _check_location_source(uow: UnitOfWork, site: Site) -> None:
    require_source(site.location_classification, site.location_evidence_ids, "location")
    check_evidence(uow, site.project_id, site.location_evidence_ids, site.location_synthetic)


def _marked[T: (SiteBoundary, Observation, Assumption, ClimateSeries)](
    uow: UnitOfWork, project_id: str, record: T
) -> T:
    """Mark a record as synthetic if one of its sources is."""
    check_evidence(uow, project_id, record.evidence_ids)
    synthetic = is_synthetic(uow, record.evidence_ids, record.synthetic)
    marked: T = replace(record, synthetic=synthetic)
    return marked


@dataclass(frozen=True, slots=True)
class ProjectService:
    context: Context

    def create(self, fields: Fields) -> Project:
        now = self.context.clock()
        project = Project(id=self.context.new_id(), created_at=now, updated_at=now, **fields)
        with self.context.unit_of_work(write=True) as uow:
            uow.projects.add(project)
            uow.commit()
        return project

    def get(self, project_id: str) -> Project:
        with self.context.unit_of_work() as uow:
            return uow.projects.get(project_id)

    def list_projects(self, *, limit: int, offset: int) -> Page[Project]:
        with self.context.unit_of_work() as uow:
            return read_page(uow.projects, None, limit=limit, offset=offset)

    def update(self, project_id: str, changes: Fields, expected_version: int) -> Project:
        with self.context.unit_of_work(write=True) as uow:
            project = apply_changes(
                self.context, uow, uow.projects, project_id, changes, expected_version
            )
            uow.commit()
        return project

    def delete(self, project_id: str, confirm_name: str) -> None:
        """Permanently delete a project with all of its records."""
        with self.context.unit_of_work(write=True) as uow:
            if uow.projects.get_for_update(project_id).name != confirm_name:
                raise ConflictError(
                    "The confirmation does not match the project name. Nothing was deleted.",
                    code="confirmation_mismatch",
                )
            uow.erase_project(project_id)
            uow.commit()

    def record_decision(self, project_id: str, fields: Fields) -> DecisionRecord:
        with self.context.unit_of_work(write=True) as uow:
            uow.projects.get(project_id)
            decision = DecisionRecord(
                id=self.context.new_id(),
                project_id=project_id,
                created_at=self.context.clock(),
                **fields,
            )
            check_evidence(uow, project_id, decision.evidence_ids)
            site_ids = [uow.runs.get(run).site_id for run in decision.analysis_run_ids]
            if decision.scenario_id is not None:
                site_ids.append(uow.scenarios.get(decision.scenario_id).site_id)
            if any(uow.sites.get(site).project_id != project_id for site in site_ids):
                raise ConflictError("The decision refers to a record in a different project.")
            uow.decisions.add(decision)
            uow.commit()
        return decision

    def list_decisions(self, project_id: str, *, limit: int, offset: int) -> Page[DecisionRecord]:
        with self.context.unit_of_work() as uow:
            uow.projects.get(project_id)
            return read_page(uow.decisions, project_id, limit=limit, offset=offset)

    def register_evidence(self, project_id: str, fields: Fields) -> Evidence:
        with self.context.unit_of_work(write=True) as uow:
            uow.projects.get(project_id)
            evidence = Evidence(
                id=self.context.new_id(),
                project_id=project_id,
                created_at=self.context.clock(),
                **fields,
            )
            if evidence.supersedes_id is not None:
                check_evidence(uow, project_id, [evidence.supersedes_id])
            uow.evidence.add(evidence)
            uow.commit()
        return evidence

    def list_evidence(self, project_id: str, *, limit: int, offset: int) -> Page[Evidence]:
        with self.context.unit_of_work() as uow:
            uow.projects.get(project_id)
            return read_page(uow.evidence, project_id, limit=limit, offset=offset)


@dataclass(frozen=True, slots=True)
class SiteService:
    context: Context
    geospatial: GeospatialProcessor

    def register(self, project_id: str, fields: Fields) -> Site:
        now = self.context.clock()
        with self.context.unit_of_work(write=True) as uow:
            uow.projects.get(project_id)
            site = Site(
                id=self.context.new_id(),
                project_id=project_id,
                created_at=now,
                updated_at=now,
                **fields,
            )
            check_evidence(uow, project_id, site.location_evidence_ids)
            stated = site.location_synthetic
            synthetic = is_synthetic(uow, site.location_evidence_ids, stated)
            site = replace(site, location_synthetic=synthetic)
            _check_location_source(uow, site)
            uow.sites.add(site)
            uow.commit()
        return site

    def get(self, site_id: str) -> Site:
        with self.context.unit_of_work() as uow:
            return uow.sites.get(site_id)

    def list_sites(self, project_id: str, *, limit: int, offset: int) -> Page[Site]:
        with self.context.unit_of_work() as uow:
            uow.projects.get(project_id)
            return read_page(uow.sites, project_id, limit=limit, offset=offset)

    def update(self, site_id: str, changes: Fields, expected_version: int) -> Site:
        """Change some fields. A new location drops the source of the old one."""
        if "location" in changes:
            unsourced = {
                "location_classification": Classification.UNKNOWN,
                "location_evidence_ids": (),
                "location_synthetic": False,
            }
            changes = {**unsourced, **changes}
        with self.context.unit_of_work(write=True) as uow:
            if {"location_synthetic", "location_evidence_ids"} & set(changes):
                present = uow.sites.get_for_update(site_id)
                sources = changes.get("location_evidence_ids", present.location_evidence_ids)
                stated = changes.get("location_synthetic", present.location_synthetic)
                check_evidence(uow, present.project_id, sources)
                synthetic = is_synthetic(uow, sources, stated)
                changes = {**changes, "location_synthetic": synthetic}
            site = apply_changes(self.context, uow, uow.sites, site_id, changes, expected_version)
            _check_location_source(uow, site)
            uow.commit()
        return site

    def validate_boundary(
        self, geometry: BoundaryGeometry, crs: CoordinateReference | None
    ) -> BoundaryVerification:
        return self.geospatial.verify(geometry, crs)

    def set_boundary(
        self,
        site_id: str,
        geometry: BoundaryGeometry,
        crs: CoordinateReference | None,
        classification: Classification,
        evidence_ids: tuple[str, ...],
        position_uncertainty: Uncertainty = NOT_STATED,
        synthetic: bool = False,
    ) -> SiteBoundary:
        """Verify the geometry and store it as a new revision."""
        require_source(classification, evidence_ids, "boundary")
        with self.context.unit_of_work(write=True) as uow:
            # The lock gives simultaneous uploads one revision each.
            site = uow.sites.get_for_update(site_id)
            evidence = check_evidence(uow, site.project_id, evidence_ids)
            previous = uow.boundaries.latest(site_id)
            boundary = SiteBoundary(
                id=self.context.new_id(),
                site_id=site_id,
                revision=previous.revision + 1 if previous else 1,
                geometry=geometry,
                crs=crs,
                classification=classification,
                evidence_ids=evidence,
                verification=self.geospatial.verify(geometry, crs, site.location),
                created_at=self.context.clock(),
                position_uncertainty=position_uncertainty,
                synthetic=is_synthetic(uow, evidence, synthetic),
            )
            uow.boundaries.add(boundary)
            uow.commit()
        return boundary

    def list_boundaries(self, site_id: str, *, limit: int, offset: int) -> Page[SiteBoundary]:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            return read_page(uow.boundaries, site_id, limit=limit, offset=offset)

    def boundary_in_wgs84(
        self, site_id: str, accept_accuracy_m: float | None = None
    ) -> tuple[SiteBoundary, TransformedBoundary]:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            boundary = uow.boundaries.latest(site_id)
        if boundary is None:
            raise ConflictError("The site has no boundary.")
        if boundary.crs is None:
            raise CrsError("The boundary CRS is unknown, so it cannot be converted to WGS 84.")
        return boundary, self.geospatial.transform(
            boundary.geometry, boundary.crs, WGS84, accept_accuracy_m
        )

    def register_observation(self, site_id: str, fields: Fields) -> Observation:
        with self.context.unit_of_work(write=True) as uow:
            site = uow.sites.get(site_id)
            observation = Observation(
                id=self.context.new_id(),
                site_id=site_id,
                created_at=self.context.clock(),
                **fields,
            )
            observation = _marked(uow, site.project_id, observation)
            uow.observations.add(observation)
            uow.commit()
        return observation

    def list_observations(self, site_id: str, *, limit: int, offset: int) -> Page[Observation]:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            return read_page(uow.observations, site_id, limit=limit, offset=offset)

    def register_assumption(self, site_id: str, fields: Fields) -> Assumption:
        with self.context.unit_of_work(write=True) as uow:
            site = uow.sites.get(site_id)
            assumption = Assumption(
                id=self.context.new_id(),
                site_id=site_id,
                created_at=self.context.clock(),
                **fields,
            )
            assumption = _marked(uow, site.project_id, assumption)
            uow.assumptions.add(assumption)
            uow.commit()
        return assumption

    def list_assumptions(self, site_id: str, *, limit: int, offset: int) -> Page[Assumption]:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            return read_page(uow.assumptions, site_id, limit=limit, offset=offset)

    def review_assumption(
        self, assumption_id: str, status: ReviewStatus, note: str | None, expected_version: int
    ) -> Assumption:
        """Record a review. An accepted assumption is still an assumption."""
        with self.context.unit_of_work(write=True) as uow:
            review = {
                "review_status": status,
                "review_note": note,
                "reviewed_at": self.context.clock(),
            }
            assumption = apply_changes(
                self.context, uow, uow.assumptions, assumption_id, review, expected_version
            )
            uow.commit()
        return assumption

    def register_climate_series(self, site_id: str, fields: Fields) -> ClimateSeries:
        return self.register_climate_set(site_id, [fields])[0]

    def register_climate_set(
        self, site_id: str, records: Sequence[Fields]
    ) -> tuple[ClimateSeries, ...]:
        """Store all of the series, or none if one is not valid."""
        with self.context.unit_of_work(write=True) as uow:
            site = uow.sites.get(site_id)
            added = []
            for fields in records:
                series = ClimateSeries(
                    id=self.context.new_id(),
                    site_id=site_id,
                    created_at=self.context.clock(),
                    **fields,
                )
                if series.classification is Classification.ASSUMED:
                    raise InvalidValueError("A climate series cannot be classified as assumed.")
                series = _marked(uow, site.project_id, series)
                uow.climate_series.add(series)
                added.append(series)
            uow.commit()
        return tuple(added)

    def list_climate_series(self, site_id: str, *, limit: int, offset: int) -> Page[ClimateSeries]:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            return read_page(uow.climate_series, site_id, limit=limit, offset=offset)

    def create_scenario(self, site_id: str, fields: Fields) -> Scenario:
        with self.context.unit_of_work(write=True) as uow:
            uow.sites.get(site_id)
            scenario = Scenario(
                id=self.context.new_id(),
                site_id=site_id,
                created_at=self.context.clock(),
                **fields,
            )
            uow.scenarios.add(scenario)
            uow.commit()
        return scenario

    def get_scenario(self, scenario_id: str) -> Scenario:
        with self.context.unit_of_work() as uow:
            return uow.scenarios.get(scenario_id)

    def list_scenarios(self, site_id: str, *, limit: int, offset: int) -> Page[Scenario]:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            return read_page(uow.scenarios, site_id, limit=limit, offset=offset)
