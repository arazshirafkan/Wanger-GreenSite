# HTTP API

**Status:** implemented for local use, without authentication. The contract is [openapi.json](openapi.json), also served at `/openapi.json`. Set `GREENSITE_API_DOCS=1` for a page at `/docs`; it loads scripts from a public CDN.

Paths start with `/api/v1`. A change that breaks clients needs a new path version.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | The process answers; states the version |
| GET | `/ready` | 200 if the database can be used, otherwise 503 |
| POST, GET | `/projects` | Create, list |
| POST | `/projects/demo` | Add an example project with SYNTHETIC data |
| POST | `/projects/import` | Restore an exported project of up to 5 MB; use the command line for larger files |
| GET, PATCH, DELETE | `/projects/{project_id}` | Read, update, delete with everything in it |
| GET | `/projects/{project_id}/export` | Every record as JSON |
| POST, GET | `/projects/{project_id}/evidence` | Register, list |
| POST, GET | `/projects/{project_id}/decisions` | Record, list |
| POST, GET | `/projects/{project_id}/sites` | Create, list |
| GET, PATCH | `/sites/{site_id}` | Read, update |
| POST | `/boundaries/validate` | Check a boundary without storing it |
| POST, GET | `/sites/{site_id}/boundaries` | Add a revision, list |
| GET | `/sites/{site_id}/boundary.geojson` | Current boundary in WGS 84 |
| POST, GET | `/sites/{site_id}/observations` | Register, list |
| POST, GET | `/sites/{site_id}/assumptions` | Register, list |
| POST | `/assumptions/{assumption_id}/review` | Record a review |
| POST, GET | `/sites/{site_id}/climate-series` | Register, list |
| POST | `/sites/{site_id}/climate-files/epw` | Store an EnergyPlus weather file, its series, and an import record |
| POST | `/sites/{site_id}/climate-files/csv` | Store a table, one of its columns, and an import record |
| GET | `/sites/{site_id}/climate-imports` | List the import records with their findings |
| GET | `/climate-imports/{import_id}/file` | Return the original file after checking its SHA-256 |
| GET | `/sites/{site_id}/sun-paths` | Path of the sun on three days of a `year`, for a diagram |
| GET | `/unsupported-analyses` | Analyses that are not offered, with the reason |
| GET | `/analysis-methods` | Methods with their inputs, conditions, and limits |
| POST, GET | `/sites/{site_id}/analyses` | Run, list |
| GET | `/sites/{site_id}/analysis-history` | Every execution and whether it is still valid |
| GET | `/analyses/{run_id}` | Read a run |
| POST, GET | `/sites/{site_id}/scenarios` | Create, list |
| GET | `/scenarios/{scenario_id}` | Read |
| POST | `/sites/{site_id}/scenario-comparisons` | Compare the current results of scenarios |
| GET | `/sites/{site_id}/data-assessment` | Present, weak, missing, and invalid inputs |
| GET | `/sites/{site_id}/decision-support` | Findings with their basis |
| GET | `/sites/{site_id}/report` | Report as JSON, or text with `format=markdown`, in English or with `language=fa` in Persian |

## Lists

Lists accept `limit` (up to 200) and `offset`, and return `items`, `total`, `limit`, `offset`, and `invalid_records`. The last names stored records that no longer meet the rules, with the reason.

## Updates

A `PATCH` and an assumption review must send `expected_version`, the `version` that the change is based on.

- If other fields changed since that version, both changes are kept.
- If one of the same fields changed, the request gets 409 `version_conflict` and nothing is stored. Read the record again, decide, and send the new version.

## Deletion

`DELETE /projects/{project_id}?confirm_name=...` needs the exact project name. It cannot be undone.

## Example (synthetic data)

```bash
curl -X POST http://127.0.0.1:8000/api/v1/boundaries/validate \
  -H 'Content-Type: application/json' \
  -d '{"crs": "EPSG:4326", "geojson": {"type": "Polygon",
       "coordinates": [[[9,51],[9.001,51],[9.001,51.001],[9,51]]]}}'
```

Without `method_ids`, an analysis request runs every site method, or every scenario method if `scenario_id` is given. A blocked analysis is a normal result, so it returns 201 and explains why in `executions`. Send either `instant`, with a UTC offset, or `local_instant`, without one.

`boundary.geojson` is refused if only a less accurate conversion is available. `accept_accuracy_m` allows one up to that accuracy; the file states what was used.

## Errors

```json
{"error": {"code": "crs_mismatch", "message": "...", "hint": "...", "fields": []}}
```

`code` is stable; the texts may change.

| Status | Meaning |
| --- | --- |
| 400 | Unexpected host, or a body that cannot be parsed |
| 404 | No such record or path |
| 409 | `version_conflict`, `busy` (try again), or another conflict between records |
| 413 | The body is larger than 5 MB |
| 422 | A value is not valid |
| 500 | `invalid_stored_record` names a stored record that breaks a rule. Other errors give no details. |
