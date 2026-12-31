"""The methods this version supports, and those it explicitly does not."""

from wanger_greensite.analysis.contracts import AnalysisEngine
from wanger_greensite.analysis.scenario_methods import (
    FacadeSunEngine,
    ScenarioMassingEngine,
    ScenarioSiteUseEngine,
)
from wanger_greensite.analysis.site_methods import (
    BoundaryOrientationEngine,
    ClimateSummaryEngine,
    SiteGeometryEngine,
    SolarDayEngine,
    SolarPositionEngine,
)

# Known requests that must be answered with a reason rather than a number.
UNSUPPORTED_ANALYSES: dict[str, str] = {
    "building-energy-demand": "Needs a validated simulation engine and a full building model.",
    "daylight": "Needs a validated daylight engine, room geometry, and surroundings.",
    "solar-irradiation": "Needs irradiance data and a transposition method; solar position alone "
    "is not enough.",
    "pv-yield": "Needs irradiance data, a system design, and a validated yield engine.",
    "surrounding-shading": "Needs verified geometry of surrounding buildings and terrain.",
    "embodied-carbon": "Needs material quantities and licensed emission-factor data.",
    "flood-risk": "Needs authoritative hazard data and professional assessment.",
    "geotechnical-suitability": "Needs a ground investigation by a geotechnical engineer.",
    "zoning-compliance": "Needs authoritative regulations and review by a local professional.",
}


def default_engines() -> tuple[AnalysisEngine, ...]:
    return (
        SiteGeometryEngine(),
        BoundaryOrientationEngine(),
        SolarPositionEngine(),
        SolarDayEngine(),
        ClimateSummaryEngine(),
        ScenarioMassingEngine(),
        ScenarioSiteUseEngine(),
        FacadeSunEngine(),
    )
