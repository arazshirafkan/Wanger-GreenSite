"""Everything known about one site, read in one unit of work."""

from dataclasses import dataclass

from wanger_greensite.application.comparison import RunHistory, load_run_history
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
from wanger_greensite.domain.quality import Classification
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
    history: RunHistory
    decisions: tuple[DecisionRecord, ...]

    @property
    def contains_synthetic_data(self) -> bool:
        used = {o.classification for o in self.observations}
        used |= {c.classification for c in self.climate_series}
        used |= {r.classification for run in self.history.latest.values() for r in run.results}
        if self.boundary:
            used.add(self.boundary.classification)
        return Classification.SYNTHETIC in used or any(e.synthetic for e in self.evidence)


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
        history=load_run_history(uow, site_id),
        decisions=tuple(uow.decisions.list(site.project_id)),
    )
