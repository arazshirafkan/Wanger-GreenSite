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
| `greensite climate import-epw`, `import-csv` | Climate series from a file |
| `greensite evidence` | Register a source |
| `greensite scenario` | Create a scenario from `NAME=VALUEUNIT` parameters |
| `greensite add` | Add an observation, assumption, climate series, or decision from JSON |
| `greensite analyse` | Run analyses |
| `greensite history` | List executions and whether they are still valid |
| `greensite run` | Show one run with its results |
| `greensite compare` | Compare scenarios; the first is the baseline |
| `greensite report` | Write a report as Markdown (`--language en` or `fa`) or JSON |

Records are printed as JSON, so their `id` can be used in the next command. Errors go to standard error with exit status 1. An existing output file is replaced only with `--force`.

## Complete example (synthetic data)

`tests/integration/test_cli.py` runs this workflow. Replace each `*_ID` with the `id` that the command before it printed.

```bash
uv run greensite init
uv run greensite project create "Synthetic example" --country DE
uv run greensite evidence PROJECT_ID --source "Synthetic example" --type dataset --synthetic
uv run greensite site add PROJECT_ID "Synthetic site" --time-zone Europe/Berlin
uv run greensite boundary import SITE_ID examples/boundary.geojson --crs EPSG:4326 \
  --classification estimated --evidence EVIDENCE_ID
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

## Climate files

```bash
uv run greensite climate import-epw SITE_ID weather.epw --classification modelled --evidence EVIDENCE_ID --nominal-year 2027
uv run greensite climate import-csv SITE_ID table.csv --time-column time --value-column T \
  --name "Air temperature" --variable air_temperature --statistic mean --unit degC \
  --measured-at "Station" --classification measured --evidence EVIDENCE_ID --utc-offset=+01:00
```

- **EPW:** hourly temperature, humidity, wind speed and direction, and global horizontal irradiance, and daily mean temperatures for degree days. `--variable` also reads `dew_point_temperature`, `direct_normal_irradiance`, `diffuse_horizontal_irradiance`, and `precipitation`. A precipitation depth that does not cover exactly one hour becomes a missing sample.
- **Typical years** join months of different years. They need a nominal year that only labels the hours, and they cannot be classified as measured. A file whose hours all state the same year and whose header does not say that it is typical cannot be recognized.
- **CSV:** a header line, ISO 8601 times, and evenly spaced samples. Absent times become missing samples. A decimal comma works if the columns are separated by semicolons or tabs.
- Values that are marked as missing stay missing. If one value is not valid, for example a humidity above 100 %, nothing from the file is stored.
- Register the file as evidence first, with its license. The original file is stored once with the project. `climate export-file` writes it again after checking its SHA-256.
- Every import has a record: the file, its encoding, the rows read, the choices made, and findings such as missing, implausible, or constant values, a time zone that does not fit the place, and repetitions. `climate imports SITE_ID` lists them. Nothing is corrected. Samples that the site already has are refused unless you add `--allow-repeated`.

`boundary import --position-uncertainty 0.1` states the standard uncertainty of each coordinate in metres. Use it only if the source gives one.

`--instant` without a UTC offset is local time at the site. A time that a clock change skipped or repeated is refused.
