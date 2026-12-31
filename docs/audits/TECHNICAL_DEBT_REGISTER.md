# Technical Debt Register

**Status:** 2026-12-31. Each entry is known and accepted for now. Severity as in the [repository audit](REPOSITORY_AUDIT.md).

| ID | Severity | Debt | Effect | When to pay it |
| --- | --- | --- | --- | --- |
| TD01 | P2 | The validity of results is judged by reading the whole history of a site | A report took 0.6 s with 2,000 runs, and the time grows in proportion | Before sites with more than about 5,000 runs, or several users |
| TD02 | P2 | Calculations run inside the request | A long calculation blocks its request, and nothing can cancel it | Before an engine that runs for minutes |
| TD03 | P2 | Records are JSON documents | SQL cannot search inside them | When a use case needs such a search |
| TD04 | P2 | Observations, evidence, and scenarios cannot be corrected or deleted one by one | A typing error stays visible; the user adds another record | With the next work on records |
| TD05 | P2 | Boundary uncertainty does not reach bearings, extent, or the setback area | These results say *not propagated* | When a reviewer defines the need |
| TD06 | P3 | `interfaces/web/site.js` holds most pages in one file | Harder to review | With the next larger page |
| TD07 | P3 | Persian texts are matched by their English wording | A changed text needs a changed key; a test finds it | Before a third language |
| TD08 | P3 | The build backend is not in `uv.lock` | A build can use another hatchling within its range | With the first published package |
| TD09 | P3 | Unknown fields in an import file are ignored | A misspelled field is lost without a message | With the next change of the export format |
| TD10 | P3 | The setback area is slow for extreme outlines (RA11) | Up to about 9 s | Before hosting |
| TD11 | P3 | Generated test input is the same on every run | Repeatable, but rare cases are not searched for | Add a separate scheduled run with random input |

Paid with this version: single synthetic category, missing original files, no property-based tests, no tests on Windows and macOS, no contract for external engines.
