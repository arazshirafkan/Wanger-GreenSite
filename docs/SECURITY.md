# Security

**Status:** suitable for one user on one computer. Not suitable for a network or the internet.

## Safeguards

- The `serve` command listens only on `127.0.0.1`, and requests with another `Host` name are refused.
- Browser access from other origins is off by default, and `*` is refused.
- Request bodies are limited to 5 MB, boundaries to 10,000 vertices, and series to 20,000 samples.
- Input is parsed as JSON only. No files are uploaded, no code is evaluated, and no unsafe deserialization is used.
- Source references are stored as text. GreenSite never opens them.
- Error responses do not repeat rejected input. SQL parameters are kept out of logs and errors.
- User text is escaped in Markdown reports.
- PROJ network access is off by default.

## Known gaps

- **No authentication or authorization.** Any program on the same computer can read and change all data.
- **No encryption** of the database or connection.
- **No rate limiting**, and no limit on total stored data.
- **No deletion.** Data stays until the database file is removed. A retention and deletion design is required before storing real customer data.
- **Last write wins** when two requests change the same field. Changes to different fields are both kept.
- **No audit trail** for edits to projects, sites, or assumption reviews.
- **CI does not scan dependencies.** They were checked once, on 2026-12-31, with pip-audit.

Evidence and assumptions should name roles, not people.
