# Final Release Checklist

For a stable release after 1.1.0-rc1. **Do not tag or publish before every box is checked.**

## Engineering

- [x] No open P0 or P1 finding ([audit](../audits/REPOSITORY_AUDIT.md))
- [x] Tests, lint, types, build, and wheel installation pass on Linux
- [x] Upgrade from 0.1.0 and 1.0.0-rc1 tested on SQLite and PostgreSQL
- [x] No known vulnerability in the locked dependencies; no secret found in files or history
- [x] Limits are visible in the interface, the reports, and the release notes
- [ ] All CI jobs pass on the commit to be released
- [ ] Release notes, version, and date are final

## Owner

- [ ] Decide on ADRs 0003 to 0010 ([review](../audits/ADR_REVIEW.md))
- [ ] Choose a license, with a legal look at GEOS (LGPL), psycopg (LGPL), and certifi (MPL)
- [ ] Decide about the session links in 13 public commit messages ([SECURITY](../SECURITY.md))
- [ ] Merge the pull requests in order, with merge commits
- [ ] Protect `main` and turn on Dependabot alerts

## People outside the implementation

- [ ] Expert review of the methods ([protocol](../audits/SCIENTIFIC_VALIDATION_REPORT.md))
- [ ] Review of the Persian terms by a building professional
- [ ] Usability test with at least a few target users, one of them with a screen reader

## Release

- [ ] Build from a clean checkout, and run `scripts/check_wheel.py`
- [ ] Tag, and publish only where the license allows it
