# Security

**Status:** no independent review has taken place; [SECURITY_AUDIT](audits/SECURITY_AUDIT.md) lists what was checked. Suitable for one user on one computer. **Not suitable for a network or the internet.**

## Threat model

The person who runs GreenSite is trusted. The files that they import, and web pages open in their browser, are not.

| Threat | Protection | Remaining risk |
| --- | --- | --- |
| A web page calls the local API | Loopback only, `Host` check, and changes from another origin are refused | Another program on the computer can still call it |
| Someone on the network calls it | `serve` cannot bind to another address | A proxy or tunnel removes this protection |
| Harmful GeoJSON, JSON, or project export | 5 MB limit, 10,000 vertices, 20,000 samples, strict schemas, no unsafe deserialization, domain rules checked again on import | An import can hold plausible but false records |
| Path traversal | The API never reads or writes a path from a request. Identifiers allow only letters, digits, `-`, and `_`. | CLI paths are the user's own and have the user's rights |
| SQL injection | Bound parameters only | None known |
| Text that acts as Markdown or HTML in a report | Escaped | Some viewers turn plain addresses into links |
| Text that acts as code in the web interface | Text is inserted only as text, and the content security policy allows only the scripts that GreenSite serves | None known |
| Links in source references | Stored as text and never opened | A reader may open them |
| Secrets in logs or errors | Database passwords are hidden, SQL parameters are left out, and unexpected errors return no details | The log of an unexpected error has a stack trace |
| Lost or mixed updates | One transaction for each use case, and version checks | See `docs/ARCHITECTURE.md` |
| Vulnerable dependency | Locked versions; CI runs pip-audit and Bandit | Unknown vulnerabilities |

## Not provided

- **Authentication or authorization.** Any program on the same computer can read and change all data.
- **Encryption** of the database or connection. Use disk encryption for sensitive data.
- **Rate limiting**, or a limit on total stored data.

Do not expose the server, for example through a proxy, a tunnel, or a container port. Network use needs authentication, authorization, TLS, rate limits, audit logging, and a separate security review first.

## Data retention and deletion

- Data stays until someone deletes it. Nothing expires.
- `greensite project delete` or `DELETE /projects/{project_id}` removes a project with every record and its change history. It needs the exact project name and cannot be undone.
- On SQLite, the deleted content is overwritten in the database file, and the write-ahead log is emptied. If another program is reading at that moment, the log is emptied later.
- Deletion does **not** reach reports, exports, backups, file system snapshots, or worn blocks of an SSD. PostgreSQL removes the content only after `VACUUM`, and its log or backups can keep it longer.
- Single records cannot be deleted, because results depend on them.

Evidence, assumptions, and decisions should name roles, not people. Real customer data also needs an agreement on access and retention that this software does not provide.

## Publication of this repository

The repository is public. Thirteen commit messages on published branches contain a link to a Claude Code session. The link holds no credential, and a private session opens only for its owner, but whether the session is private cannot be checked from here. Removing the links would need a rewrite of public history, which is not authorized. The owner can check and change the session's visibility with its **Share** button. Newer commits leave the link out.

## Reporting a problem

There is no private reporting channel yet. Do not put sensitive details in a public issue.
