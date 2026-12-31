"""Use cases that create, read, and update project records."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from wanger_greensite.application.context import Context, check_evidence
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
)
from wanger_greensite.domain.quality import Classification, ReviewStatus
from wanger_greensite.ports.geospatial import GeospatialProcessor

WGS84 = CoordinateReference("OGC", "CRS84")

# Keyword arguments below are passed to entity constructors, which validate them.
type Fields = Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class ProjectService:
    context: Context

    def create(self, fields: Fields) -> Project:
        now = self.context.clock()
        project = Project(id=self.context.new_id(), created_at=now, updated_at=now, **fields)
        with self.context.unit_of_work() as uow:
            uow.projects.add(project)
            uow.commit()
        return project

    def get(self, project_id: str) -> Project:
        with self.context.unit_of_work() as uow:
            return uow.projects.get(project_id)

    def list_projects(self, *, limit: int, offset: int) -> list[Project]:
        with self.context.unit_of_work() as uow:
            return uow.projects.list(limit=limit, offset=offset)

    def update(self, project_id: str, changes: Fields) -> Project:
        with self.context.unit_of_work() as uow:
            project = replace(
                uow.projects.get_for_update(project_id), **changes, updated_at=self.context.clock()
            )
            uow.projects.replace(project)
            uow.commit()
        return project

    def record_decision(self, project_id: str, fields: Fields) -> DecisionRecord:
        with self.context.unit_of_work() as uow:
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

    def list_decisions(self, project_id: str, *, limit: int, offset: int) -> list[DecisionRecord]:
        with self.context.unit_of_work() as uow:
            uow.projects.get(project_id)
            return uow.decisions.list(project_id, limit=limit, offset=offset)

    def register_evidence(self, project_id: str, fields: Fields) -> Evidence:
        with self.context.unit_of_work() as uow:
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

    def list_evidence(self, project_id: str, *, limit: int, offset: int) -> list[Evidence]:
        with self.context.unit_of_work() as uow:
            uow.projects.get(project_id)
            return uow.evidence.list(project_id, limit=limit, offset=offset)


@dataclass(frozen=True, slots=True)
class SiteService:
    context: Context
    geospatial: GeospatialProcessor

    def register(self, project_id: str, fields: Fields) -> Site:
        now = self.context.clock()
        with self.context.unit_of_work() as uow:
            uow.projects.get(project_id)
            site = Site(
                id=self.context.new_id(),
                project_id=project_id,
                created_at=now,
                updated_at=now,
                **fields,
            )
            uow.sites.add(site)
            uow.commit()
        return site

    def get(self, site_id: str) -> Site:
        with self.context.unit_of_work() as uow:
            return uow.sites.get(site_id)

    def list_sites(self, project_id: str, *, limit: int, offset: int) -> list[Site]:
        with self.context.unit_of_work() as uow:
            uow.projects.get(project_id)
            return uow.sites.list(project_id, limit=limit, offset=offset)

    def update(self, site_id: str, changes: Fields) -> Site:
        with self.context.unit_of_work() as uow:
            site = replace(
                uow.sites.get_for_update(site_id), **changes, updated_at=self.context.clock()
            )
            uow.sites.replace(site)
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
    ) -> SiteBoundary:
        """Verify the geometry and store it as a new revision."""
        if classification in (Classification.MEASURED, Classification.OBSERVED) and (
            not evidence_ids
        ):
            raise InvalidValueError(
                "A measured or observed boundary needs evidence, such as a survey."
            )
        with self.context.unit_of_work() as uow:
            site = uow.sites.get(site_id)
            evidence = check_evidence(uow, site.project_id, evidence_ids, classification)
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
            )
            uow.boundaries.add(boundary)
            uow.commit()
        return boundary

    def list_boundaries(self, site_id: str, *, limit: int, offset: int) -> list[SiteBoundary]:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            return uow.boundaries.list(site_id, limit=limit, offset=offset)

    def boundary_in_wgs84(self, site_id: str) -> tuple[SiteBoundary, BoundaryGeometry]:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            boundary = uow.boundaries.latest(site_id)
        if boundary is None:
            raise ConflictError("The site has no boundary.")
        if boundary.crs is None:
            raise CrsError("The boundary CRS is unknown, so it cannot be converted to WGS 84.")
        return boundary, self.geospatial.transform(boundary.geometry, boundary.crs, WGS84)

    def register_observation(self, site_id: str, fields: Fields) -> Observation:
        with self.context.unit_of_work() as uow:
            site = uow.sites.get(site_id)
            observation = Observation(
                id=self.context.new_id(),
                site_id=site_id,
                created_at=self.context.clock(),
                **fields,
            )
            check_evidence(
                uow, site.project_id, observation.evidence_ids, observation.classification
            )
            uow.observations.add(observation)
            uow.commit()
        return observation

    def list_observations(self, site_id: str, *, limit: int, offset: int) -> list[Observation]:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            return uow.observations.list(site_id, limit=limit, offset=offset)

    def register_assumption(self, site_id: str, fields: Fields) -> Assumption:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            assumption = Assumption(
                id=self.context.new_id(),
                site_id=site_id,
                created_at=self.context.clock(),
                **fields,
            )
            uow.assumptions.add(assumption)
            uow.commit()
        return assumption

    def list_assumptions(self, site_id: str, *, limit: int, offset: int) -> list[Assumption]:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            return uow.assumptions.list(site_id, limit=limit, offset=offset)

    def review_assumption(
        self, assumption_id: str, status: ReviewStatus, note: str | None
    ) -> Assumption:
        """Record a review. An accepted assumption is still an assumption."""
        with self.context.unit_of_work() as uow:
            assumption = replace(
                uow.assumptions.get_for_update(assumption_id),
                review_status=status,
                review_note=note,
                reviewed_at=self.context.clock(),
            )
            uow.assumptions.replace(assumption)
            uow.commit()
        return assumption

    def register_climate_series(self, site_id: str, fields: Fields) -> ClimateSeries:
        with self.context.unit_of_work() as uow:
            site = uow.sites.get(site_id)
            series = ClimateSeries(
                id=self.context.new_id(),
                site_id=site_id,
                created_at=self.context.clock(),
                **fields,
            )
            if series.classification is Classification.ASSUMED:
                raise InvalidValueError("A climate series cannot be classified as assumed.")
            check_evidence(uow, site.project_id, series.evidence_ids, series.classification)
            uow.climate_series.add(series)
            uow.commit()
        return series

    def list_climate_series(self, site_id: str, *, limit: int, offset: int) -> list[ClimateSeries]:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            return uow.climate_series.list(site_id, limit=limit, offset=offset)

    def create_scenario(self, site_id: str, fields: Fields) -> Scenario:
        with self.context.unit_of_work() as uow:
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

    def list_scenarios(self, site_id: str, *, limit: int, offset: int) -> list[Scenario]:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            return uow.scenarios.list(site_id, limit=limit, offset=offset)
