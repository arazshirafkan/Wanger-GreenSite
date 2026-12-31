"""Everything known about one site, read in one unit of work."""

from dataclasses import dataclass, replace

from wanger_greensite.application.lifecycle import History, PresentInputs, judge_history
from wanger_greensite.domain.analysis import AnalysisMethod, AnalysisRun
from wanger_greensite.domain.climate_files import ClimateImport
from wanger_greensite.domain.entities import (
    Assumption,
    ClimateSeries,
    DecisionRecord,
    Evidence,
    InvalidRecord,
    Observation,
    Project,
    Scenario,
    Site,
    SiteBoundary,
)
from wanger_greensite.domain.errors import InvalidRecordError
from wanger_greensite.domain.geometry import SoftwareVersion
from wanger_greensite.ports.persistence import UnitOfWork


@dataclass(frozen=True, slots=True)
class SiteSnapshot:
    project: Project
    site: Site
    # None if there is no boundary, or if the newest one is invalid.
    boundary: SiteBoundary | None
    evidence: tuple[Evidence, ...]
    observations: tuple[Observation, ...]
    assumptions: tuple[Assumption, ...]
    climate_series: tuple[ClimateSeries, ...]
    climate_imports: tuple[ClimateImport, ...]
    scenarios: tuple[Scenario, ...]
    runs: tuple[AnalysisRun, ...]
    history: History
    decisions: tuple[DecisionRecord, ...]
    # Stored records that were left out because they are not valid.
    invalid_records: tuple[InvalidRecord, ...]
    boundary_is_readable: bool

    @property
    def contains_synthetic_data(self) -> bool:
        return contains_synthetic_data(
            self.site,
            (self.boundary,) if self.boundary else (),
            self.evidence,
            self.observations,
            self.assumptions,
            self.climate_series,
            self.scenarios,
            self.runs,
        )


def contains_synthetic_data(
    site: Site,
    boundaries: tuple[SiteBoundary, ...],
    evidence: tuple[Evidence, ...],
    observations: tuple[Observation, ...],
    assumptions: tuple[Assumption, ...],
    climate_series: tuple[ClimateSeries, ...],
    scenarios: tuple[Scenario, ...],
    runs: tuple[AnalysisRun, ...],
) -> bool:
    return (
        site.location_synthetic
        or any(b.synthetic for b in boundaries)
        or any(o.synthetic for o in observations)
        or any(c.synthetic for c in climate_series)
        or any(run.contains_synthetic_data for run in runs)
        or any(e.synthetic for e in evidence)
        or any(a.synthetic for a in assumptions)
        or any(s.synthetic for s in scenarios)
    )


def newest_boundary(uow: UnitOfWork, site_id: str) -> tuple[SiteBoundary | None, bool]:
    """Return the newest boundary and whether its record is readable.

    An older revision never takes the place of an invalid one.
    """
    try:
        return uow.boundaries.latest(site_id), True
    except InvalidRecordError:
        return None, False


def load_snapshot(
    uow: UnitOfWork,
    site_id: str,
    methods: tuple[AnalysisMethod, ...],
    geometry_software: tuple[SoftwareVersion, ...],
) -> SiteSnapshot:
    site = uow.sites.get(site_id)
    boundary, readable = newest_boundary(uow, site_id)
    _, bad_boundaries = uow.boundaries.scan(site_id)
    evidence, bad_evidence = uow.evidence.scan(site.project_id)
    observations, bad_observations = uow.observations.scan(site_id)
    assumptions, bad_assumptions = uow.assumptions.scan(site_id)
    climate, bad_climate = uow.climate_series.scan(site_id)
    imports, bad_imports = uow.climate_imports.scan(site_id)
    scenarios, bad_scenarios = uow.scenarios.scan(site_id)
    runs, bad_runs = uow.runs.scan(site_id)
    decisions, bad_decisions = uow.decisions.scan(site.project_id)
    invalid = (
        *bad_boundaries,
        *bad_evidence,
        *bad_observations,
        *bad_assumptions,
        *bad_climate,
        *bad_imports,
        *bad_scenarios,
        *bad_runs,
        *bad_decisions,
    )
    present = PresentInputs(site, boundary, readable, climate, evidence, methods, geometry_software)
    return SiteSnapshot(
        project=uow.projects.get(site.project_id),
        site=site,
        boundary=boundary,
        evidence=evidence,
        observations=observations,
        assumptions=assumptions,
        climate_series=climate,
        climate_imports=imports,
        scenarios=scenarios,
        runs=runs,
        history=judge_history(runs, present),
        decisions=decisions,
        invalid_records=tuple(replace(record, document=None) for record in invalid),
        boundary_is_readable=readable,
    )
