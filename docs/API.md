# HTTP API

**Status:** implemented for local use, without authentication. The full schema is at `/openapi.json`. The page at `/docs` loads its scripts from a public CDN.

Paths start with `/api/v1`.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Status and version |
| POST, GET | `/projects` | Create, list |
| GET, PATCH | `/projects/{project_id}` | Read, update |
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
| GET | `/analysis-methods` | Supported methods |
| POST, GET | `/sites/{site_id}/analyses` | Run, list |
| GET | `/analyses/{run_id}` | Read a run |
| POST, GET | `/sites/{site_id}/scenarios` | Create, list |
| GET | `/scenarios/{scenario_id}` | Read |
| POST | `/sites/{site_id}/scenario-comparisons` | Compare the latest run of each scenario |
| GET | `/sites/{site_id}/data-assessment` | Present, weak, and missing inputs |
| GET | `/sites/{site_id}/decision-support` | Findings with their basis |
| GET | `/sites/{site_id}/report?format=json` | Report; `format=markdown` for text |

Lists accept `limit` (up to 200) and `offset`.

## Example (synthetic data)

```bash
curl -X POST http://127.0.0.1:8000/api/v1/boundaries/validate \
  -H 'Content-Type: application/json' \
  -d '{"crs": "EPSG:4326", "geojson": {"type": "Polygon",
       "coordinates": [[[9,51],[9.001,51],[9.001,51.001],[9,51]]]}}'
```

Without `method_ids`, an analysis request runs every site method, or every scenario method if `scenario_id` is given. A blocked analysis is a normal result, so it returns 201 and explains why in `executions`.

## Errors

```json
{"error": {"code": "crs_mismatch", "message": "...", "hint": "...", "fields": []}}
```

| Status | Meaning |
| --- | --- |
| 400 | Unexpected host, or a body that cannot be parsed |
| 404 | No such record or path |
| 409 | The records conflict, or a simultaneous write won; try again |
| 413 | The body is larger than 5 MB |
| 422 | A value is not valid |
