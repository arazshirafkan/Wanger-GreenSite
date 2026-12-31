# Security Audit

- **Date:** 2026-12-31. **Scope:** version 1.1.0-rc1, source code, dependencies, and a running local server.
- **Auditor:** the implementer, an AI coding agent. **No independent security review has taken place.**

**Result:** no known open vulnerability for the supported use, which is one person on one computer. **Not suitable for a network.** [SECURITY](../SECURITY.md) has the threat model.

| Topic | What was checked | Result |
| --- | --- | --- |
| Input validation | Strict schemas, unknown fields refused in requests, domain rules, random damaged requests | Passed after RA01 to RA04 |
| Path traversal | Identifiers, static files, file names in imports | Refused: `test_identifiers_are_not_paths_or_sql`, `test_static_files_stay_in_their_folder`, `test_file_names_cannot_hold_paths` |
| Uploads | 5 MB for each request, also without a stated length; original bytes are stored, never executed or opened by name | `test_request_size_limit` |
| EPW and CSV | Fixed columns, sample and row limits, no formulas, no guessing of missing values | `test_climate_files.py` |
| Compressed data | A stored file is unpacked only up to its stated size, at most 5 MB | 300 MB of zeros needed less than 60 MB of memory; `test_a_compressed_bomb_is_not_unpacked`. The wrong status code was RA06. |
| Response headers | An import cannot choose a download name or header | `test_an_import_cannot_choose_response_headers` |
| SQL injection | Bound parameters only | `test_text_that_looks_like_sql_stays_text`; Bandit |
| Cross-site scripting | Text nodes only, strict content security policy, escaped Markdown | `test_web_interface_is_served_with_a_strict_policy` and the browser tests |
| Cross-site requests, DNS rebinding | `Origin` and `Host` checks | `test_only_the_own_page_may_change_records`, `test_foreign_host_and_origin_are_refused` |
| Cross-origin access | Off; `*` is refused | Same tests |
| Server-side requests | The program opens no network connection; a source reference is only text | `test_a_url_in_a_source_is_never_opened` |
| Resource use | Limits for vertices, samples, size, and pages | Largest outline: 9 s (RA11). No limit on total data. |
| Error messages | No paths, SQL, or stack traces in answers | `test_unexpected_errors_reveal_nothing` |
| Logs | Database passwords hidden, SQL parameters left out | A stack trace of an unexpected error is in the local log |
| Secrets | Files and the history of all branches scanned for key patterns | None found. Session links: RA12. |
| Dependencies | pip-audit on the locked versions, with the optional extra | No known vulnerability on the date above |
| Source code | Bandit | No findings, with check B101 (assert) left out |
| Migrations | Upgrade from 0.1.0 and 1.0.0-rc1, and downgrade of the newest steps | `test_database.py` |
| Authentication, authorization | None | By design for local use. Any program of the same user can read and change all data. |

## Required before any network use

Authentication, roles, separation of projects, TLS, rate and time limits, an audit trail with persons, backups with a tested restore, and an independent review. [ARCHITECTURE](../ARCHITECTURE.md) shows where each part would go. **None of it exists.**

## Open

- Turn on Dependabot alerts and protect `main`. Only the owner can do this.
- There is no private channel for reporting a vulnerability.
