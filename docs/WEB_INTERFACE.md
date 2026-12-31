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

## Languages

The interface is in English and Persian. It starts in the language of the browser, and the button at the top changes it. Persian pages read from right to left; numbers, units, and dates keep the Gregorian calendar and Latin digits, like the reports. Names and notes can use any script and are never translated.

The report has the language of the page. The JSON report, the export, and the API stay in English, so there is one wording of record; what the server wrote is translated for reading.

The texts of the pages are in `fa.js`, and those of the server and the report in `reporting/fa.json`. A test fails if a text or a code has no translation.

## Rules it follows

- All calculations happen on the server. The plan is a picture; the stated area and perimeter are the calculated values.
- Synthetic, unknown, out-of-date, and missing values are named in words, not only shown by color.
- Values are rounded for reading. The JSON report has the unrounded values.
- A missing climate sample is a gap in the chart. Nothing is filled in.
- If a field was changed elsewhere after you opened the page, your change is refused and your input stays on the page.
- Nothing is loaded from other servers, so there is no background map.

## Limits

- The Persian translation has not been reviewed by a building professional. Messages about a malformed request can still be in English.
- The original of a climate file is kept. A file attached to any other source is only described: the browser sends its name, type, size, and checksum.
- There is no undo. Records other than projects, sites, and assumption reviews cannot be edited.
- A project of more than 5 MB must be imported with the command line.

The design is described in [ADR 0009](decisions/0009-local-web-interface.md).
