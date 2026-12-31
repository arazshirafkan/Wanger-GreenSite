"""Time the reading of a site with a long analysis history, on SYNTHETIC data.

Usage: python measure_history.py OUTPUT.json. See validation/README.md.
"""

import json
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta

from wanger_greensite.bootstrap import build_services
from wanger_greensite.domain.analysis import AnalysisParameters
from wanger_greensite.infrastructure.settings import Settings
from wanger_greensite.interfaces.demo import create_demo

result = []
with tempfile.TemporaryDirectory() as folder:
    services = build_services(Settings(database_url=f"sqlite:///{folder}/a.db"))
    site_id = create_demo(services)
    runs = services.analysis.list_runs(site_id, limit=1, offset=0).total
    start = datetime(2026, 1, 1, tzinfo=UTC)
    for target in (100, 500, 2000):
        began = time.perf_counter()
        added = target - runs
        while runs < target:
            # A different instant each time, so that no run supersedes another.
            instant = start + timedelta(hours=runs)
            services.analysis.run(
                site_id,
                method_ids=["solar-position", "site-geometry"],
                parameters=AnalysisParameters(instant=instant),
            )
            runs += 1
        row = {"runs": runs, "seconds_per_new_run": (time.perf_counter() - began) / added}
        for name, action in (
            ("history", services.analysis.history),
            ("report", services.reports.site_report),
            ("decision_support", services.decisions.advise),
        ):
            times = []
            for _ in range(3):
                began = time.perf_counter()
                action(site_id)
                times.append(time.perf_counter() - began)
            row[f"{name}_seconds"] = min(times)
        result.append({k: round(v, 3) for k, v in row.items()})
    services.engine.dispose()
print(json.dumps(result, indent=1))
with open(sys.argv[1], "w", encoding="utf-8") as file:
    file.write(json.dumps({"database": "SQLite", "results": result}, indent=1) + "\n")
