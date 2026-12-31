"""Time and memory at the size limits of the input, on SYNTHETIC data.

Usage: python measure_limits.py OUTPUT.json. See validation/README.md.
"""

import json
import math
import sys
import tempfile
import time
import tracemalloc
from collections.abc import Callable
from typing import Any

from wanger_greensite.bootstrap import build_services
from wanger_greensite.domain.analysis import AnalysisParameters
from wanger_greensite.domain.entities import (
    Classification,
    EvidenceType,
    ScenarioParameter,
    ScenarioParameterName,
)
from wanger_greensite.domain.geometry import BoundaryGeometry, CoordinateReference
from wanger_greensite.domain.quantities import Quantity, Unit
from wanger_greensite.infrastructure.settings import Settings
from wanger_greensite.interfaces.schemas import EpwImport

VERTICES = 9_999
row: dict[str, Any] = {}


def timed[T](name: str, action: Callable[[], T]) -> T:
    began = time.perf_counter()
    answer = action()
    row[f"{name}_seconds"] = round(time.perf_counter() - began, 3)
    tracemalloc.start()
    action()
    row[f"{name}_peak_mb"] = round(tracemalloc.get_traced_memory()[1] / 1e6, 1)
    tracemalloc.stop()
    return answer


def star() -> BoundaryGeometry:
    """Return a jagged outline with the most vertices that GreenSite accepts."""
    ring = []
    for i in range(VERTICES):
        angle, radius = 2 * math.pi * i / VERTICES, 200 + 20 * (i % 2)
        ring.append((500_000 + radius * math.cos(angle), 5_700_000 + radius * math.sin(angle)))
    return BoundaryGeometry(((tuple([*ring, ring[0]]),),))


def epw() -> bytes:
    head = [
        "LOCATION,SYNTHETIC,-,-,SYNTHETIC,000000,52.0,9.0,1.0,100.0",
        "DESIGN CONDITIONS,0",
        "TYPICAL/EXTREME PERIODS,0",
        "GROUND TEMPERATURES,0",
        "HOLIDAYS/DAYLIGHT SAVINGS,No,0,0,0",
        "COMMENTS 1,SYNTHETIC",
        "COMMENTS 2,",
        "DATA PERIODS,1,1,Data,Sunday, 1/ 1,12/31",
    ]
    days = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    lines = []
    for month, count in enumerate(days, 1):
        for day in range(1, count + 1):
            for hour in range(1, 25):
                value = 10 + 10 * math.sin(hour / 4) + month
                fields = [2025, month, day, hour, 0, "?", f"{value:.1f}", 5.0, 60, 100000]
                fields += [0, 0, 300, 100, 50, 60, 0, 0, 0, 0, (hour * 15) % 360, 3.1]
                fields += [5, 5, 10, 1000, 9, 999999999, 10, 0.1, 0, 88, 0.2, 0, 1]
                lines.append(",".join(map(str, fields)))
    return "\n".join([*head, *lines, ""]).encode()


with tempfile.TemporaryDirectory() as folder:
    services = build_services(Settings(database_url=f"sqlite:///{folder}/a.db"))
    project = services.projects.create({"name": "Synthetic"})
    site = services.sites.register(project.id, {"name": "Synthetic", "time_zone": "UTC"})
    outline, crs = star(), CoordinateReference("EPSG", "25832")
    timed(
        "add_boundary_9999_vertices",
        lambda: services.sites.set_boundary(site.id, outline, crs, Classification.ASSUMED, ()),
    )
    timed("run_site_methods", lambda: services.analysis.run(site.id))
    metre = Unit.METRE
    values = {
        ScenarioParameterName.SETBACK: Quantity(5, metre),
        ScenarioParameterName.BUILDING_LENGTH: Quantity(40, metre),
        ScenarioParameterName.BUILDING_WIDTH: Quantity(12, metre),
        ScenarioParameterName.MAIN_FACADE_AZIMUTH: Quantity(200, Unit.DEGREE),
    }
    parameters = tuple(ScenarioParameter(k, v, "Synthetic") for k, v in values.items())
    scenario = services.sites.create_scenario(
        site.id, {"name": "Synthetic", "parameters": parameters}
    )
    timed(
        "setback_area_9999_vertices",
        lambda: services.analysis.run(
            site.id, scenario_id=scenario.id, method_ids=["setback-area"]
        ),
    )
    data = epw()
    source = services.projects.register_evidence(
        project.id,
        {"source_name": "Synthetic", "evidence_type": EvidenceType.DATASET, "synthetic": True},
    )
    body = EpwImport(
        content=data.decode(),
        classification=Classification.ESTIMATED,
        evidence_ids=(source.id,),
        allow_repeated=True,
    )
    file = timed("read_epw_8760_hours", body.read)
    timed(
        "store_epw_8760_hours",
        lambda: services.climate_files.store(site.id, file, allow_repeated=True),
    )
    bases = AnalysisParameters(heating_base=Quantity(18, Unit.CELSIUS))
    timed("run_all_with_12_series", lambda: services.analysis.run(site.id, parameters=bases))
    timed("report", lambda: services.reports.site_report(site.id))
    services.engine.dispose()
print(json.dumps(row, indent=1))
with open(sys.argv[1], "w", encoding="utf-8") as output:
    output.write(json.dumps(row, indent=1) + "\n")
