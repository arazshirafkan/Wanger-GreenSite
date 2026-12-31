# Security Review

## Publication check

Scope: all 117 file versions in the history up to V1, and all commit metadata. Tools: detect-secrets, pattern searches, and reading of the matches. A planted test key was found, which shows that the scan worked.

| Item | Finding |
| --- | --- |
| Keys, tokens, private keys | None |
| Passwords | None real. Two invented test values (`hunter2`) check that secrets are rejected or hidden. |
| Private URLs, connection strings | No private hosts. Example addresses only. |
| Local environment files, databases, datasets | None. `.gitignore` excludes them. |
| Personal information in files | None. All test data is synthetic. |
| Third-party material | None copied. Solar equations and reference values cite their sources. |
| Commit metadata | The owner's name and email address appear in 25 commits. **These were already public** on `main` and the strategy branch. |
| Commit messages | Commits by the agent contain a link to a Claude session. It holds no credential, and such links are already public on the Phase 0 branch. The audit did not test who can open it. |

**Decision:** safe to publish. Nothing was removed or rewritten.

The repository is public, and the package is marked "Proprietary - no license granted yet". Anyone can read this branch, but no license to use it is given.

## Application

| Topic | Finding |
| --- | --- |
| Input checks | Strict and typed. Two gaps let bad records break reports (H2, H3, fixed). |
| Size limits | 5 MB per request, 10,000 vertices, 20,000 samples. Tested, including deeply nested input. |
| Host and browser access | Another host name is refused. Other origins are refused by default. Plain-text posts are not accepted as JSON. |
| SQL injection | Parameters are bound. No SQL is built from input. |
| File paths | No request reads or writes a file path |
| Report text | Markdown and HTML are escaped. Plain web addresses may still become links in some viewers. |
| Transactions | One per use case, rolled back on error |
| Simultaneous updates | Lost data in V1 (H1, fixed). For the same field, the last write wins. |
| Migrations | Match the models and can be repeated. There is only one migration, so an upgrade with data is untested. |
| Deletion | Not possible in the application |
| API documentation page | Loads scripts from a public CDN |

## Where it can be used

**One user on one computer only.** It has no authentication, authorization, encryption, rate limits, audit trail, backups, or monitoring, and has had no penetration test. It is not ready for production.
