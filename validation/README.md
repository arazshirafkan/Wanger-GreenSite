# Validation Scripts

These scripts compare GreenSite with independent software. They are not part of the package, and their extra packages are not GreenSite dependencies. [SCIENTIFIC_VALIDATION](../docs/SCIENTIFIC_VALIDATION.md) explains the results. All input is synthetic. The packages are downloaded from PyPI; the calculations need no network.

Run from the repository root:

```bash
R=validation/results
for mode in positions events places; do
  PYTHONPATH=src uv run --no-project --with pvlib==0.16.2 --with tzdata \
    python validation/verify_solar.py pvlib $mode $R/solar-pvlib-$mode.json
  PYTHONPATH=src uv run --no-project --with astropy==8.0.3 --with tzdata \
    python validation/verify_solar.py astropy $mode $R/solar-astropy-$mode.json
done
uv run --with geographiclib==2.2.1 --with numpy python validation/verify_geometry.py $R/geometry.json
```

The slowest command took about 2.5 minutes with four running at once.

For the concurrency check, start a server on an **empty** database, then:

```bash
uv run python validation/check_concurrency.py http://127.0.0.1:8000/api/v1 "SQLite 3" $R/concurrency-sqlite.json
```

It sends 150 pairs of updates to different fields, 150 pairs to the same field, and 40 boundaries. Recorded on 2026-12-31, on SQLite and on PostgreSQL 16.16:

| Check | Version 0.1.0 before the audit | This version |
| --- | --- | --- |
| Pairs that lost an update of a different field | 79 of 150 (134 in an earlier run) | 0 of 150 |
| Pairs on the same field without one winner and one conflict | Not measured; the last write won silently | 0 of 150 |
| Retries with the new version that succeeded | Not possible | 150 of 150 |
| Boundary uploads refused | 29 of 40 | 0 of 40 |

Version 0.1.0 was measured on SQLite only.

`measure_history.py` times a site with a long history. On one development machine, a report took 0.03 s with 100 runs, 0.13 s with 500, and 0.54 s with 2,000. These times depend on the machine.

```bash
uv run python validation/measure_history.py $R/history-sqlite.json
```

`measure_limits.py` measures time and memory at the size limits of the input. Its result is in `validation/results/limits-sqlite.json`.

```bash
uv run python validation/measure_limits.py $R/limits-sqlite.json
```

The comparisons of solar geometry and areas were repeated for version 1.1.0-rc1. The numbers were the same, so the recorded files still name the older version.
