# Command Line

**Status:** implemented. `greensite --help` and `greensite COMMAND --help` show every option.

Every command works directly on the local database. No server is needed. `--database FILE`, before the command, selects another SQLite file; otherwise `GREENSITE_DATABASE_URL` or its default applies.

| Command | Purpose |
| --- | --- |
| `greensite init` | Create the database, or update its schema (`migrate` does the same) |
| `greensite serve` | Run the web interface and the API on this computer only |
| `greensite demo` | Write example reports from synthetic data |
| `greensite project create`, `list`, `delete`, `export`, `import` | Manage projects |
| `greensite site add`, `list` | Manage sites |
| `greensite boundary import`, `export` | GeoJSON boundaries |
| `greensite evidence` | Register a source |
| `greensite scenario` | Create a scenario from `NAME=VALUEUNIT` parameters |
| `greensite add` | Add an observation, assumption, climate series, or decision from JSON |
| `greensite analyse` | Run analyses |
| `greensite history` | List executions and whether they are still valid |
| `greensite run` | Show one run with its results |
| `greensite compare` | Compare scenarios; the first is the baseline |
| `greensite report` | Write a report as Markdown or JSON |

Records are printed as JSON, so their `id` can be used in the next command. Errors go to standard error with exit status 1. An existing output file is replaced only with `--force`.

## Complete example (synthetic data)

`tests/integration/test_cli.py` runs this workflow. Replace each `*_ID` with the `id` that the command before it printed.

```bash
uv run greensite init
uv run greensite project create "Synthetic example" --country DE
uv run greensite evidence PROJECT_ID --source "Synthetic example" --type dataset --synthetic
uv run greensite site add PROJECT_ID "Synthetic site" --time-zone Europe/Berlin
uv run greensite boundary import SITE_ID examples/boundary.geojson --crs EPSG:4326 \
  --classification synthetic --evidence EVIDENCE_ID
uv run greensite scenario SITE_ID "Short block" --synthetic --reason "Example" \
  --parameter building_length=20m --parameter building_width=12m \
  --parameter floor_count=3 --parameter floor_to_floor_height=3m
uv run greensite analyse SITE_ID --date 2026-06-21 --instant 2026-06-21T12:00
uv run greensite analyse SITE_ID --scenario SCENARIO_ID
uv run greensite history SITE_ID
uv run greensite compare SITE_ID SCENARIO_ID OTHER_SCENARIO_ID --criteria examples/criteria.json
uv run greensite report SITE_ID --output reports/generated/example.md
uv run greensite project export PROJECT_ID --output reports/generated/example.json
```

`boundary import --position-uncertainty 0.1` states the standard uncertainty of each coordinate in metres. Use it only if the source gives one.

`--instant` without a UTC offset is local time at the site. A time that a clock change skipped or repeated is refused.
