"""A consistent read of everything known about one site."""

from dataclasses import dataclass

from wanger_greensite.application.comparison import latest_runs
from wanger_greensite.domain.analysis import AnalysisRun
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
from wanger_greensite.ports.persistence import UnitOfWork


@dataclass(frozen=True, slots=True)
class SiteSnapshot:
    project: Project
    site: Site
    boundary: SiteBoundary | None
    evidence: tuple[Evidence, ...]
    observations: tuple[Observation, ...]
    assumptions: tuple[Assumption, ...]
    climate_series: tuple[ClimateSeries, ...]
    scenarios: tuple[Scenario, ...]
    # Newest run per scenario; the key None holds the newest site-only run.
    runs: dict[str | None, AnalysisRun]
    decisions: tuple[DecisionRecord, ...]


def load_snapshot(uow: UnitOfWork, site_id: str) -> SiteSnapshot:
    site = uow.sites.get(site_id)
    return SiteSnapshot(
        project=uow.projects.get(site.project_id),
        site=site,
        boundary=uow.boundaries.latest(site_id),
        evidence=tuple(uow.evidence.list(site.project_id)),
        observations=tuple(uow.observations.list(site_id)),
        assumptions=tuple(uow.assumptions.list(site_id)),
        climate_series=tuple(uow.climate_series.list(site_id)),
        scenarios=tuple(uow.scenarios.list(site_id)),
        runs=latest_runs(uow, site_id),
        decisions=tuple(uow.decisions.list(site.project_id)),
    )
