# Web Interface

**Status:** implemented for one person on one computer. It has not been tested with users.

```bash
uv run greensite serve
```

Then open <http://127.0.0.1:8000>. **Open a synthetic example** adds a project with invented data to look around.

## Pages

| Page | What you do there |
| --- | --- |
| Projects | Create, open, or import a project |
| Project | Add sites and sources, record decisions, export, edit, or delete |
| Site: Overview | See the plan, the area, and which information is missing |
| Site: Boundary | Load GeoJSON or type the corners, check them, and save |
| Site: Data | Add observations and assumptions; import weather files (EPW) and tables (CSV); review assumptions |
| Site: Scenarios | Describe building blocks, analyse them, and compare them |
| Site: Analysis | See the paths of the sun; run methods and read results with their uncertainty, limits, and validity |
| Site: Findings | Read what the rules derive, with the reason for each |
| Site: Report | Read, print, or download the report |

## Rules it follows

- All calculations happen on the server. The plan is a picture; the stated area and perimeter are the calculated values.
- Synthetic, unknown, out-of-date, and missing values are named in words, not only shown by color.
- Values are rounded for reading. The JSON report has the unrounded values.
- A missing climate sample is a gap in the chart. Nothing is filled in.
- If a field was changed elsewhere after you opened the page, your change is refused and your input stays on the page.
- Nothing is loaded from other servers, so there is no background map.

## Limits

- English only, like the reports. Names and notes can use any script, including right-to-left.
- These need the command line or the API: files and processing steps of a source, interval or expanded uncertainty, and the height and position of a climate station.
- There is no undo. Records other than projects, sites, and assumption reviews cannot be edited.
- A project of more than 5 MB must be imported with the command line.

The design is described in [ADR 0009](decisions/0009-local-web-interface.md).
