# Repository State

Recorded on 2026-12-31. All statements here were checked with Git or the GitHub API before publication.

## Branches

| Branch | Commit | On GitHub before this delivery |
| --- | --- | --- |
| `main` | `dbc4db6` | Yes |
| `docs/integration-first-strategy` | `c06a06a` | Yes, pull request 1 |
| `claude/phase-0-foundation-audit` | `a078d71` | Yes |
| `claude/greensite-v1-complete` | `2dba243` | **No, local only** |
| `review/greensite-v1-audit-delivery` | this branch | Added by this delivery |

- **V1 base:** `c06a06ae4ad4e2790038519cadfb6e8550bdc43e` on the strategy branch, joined with the Phase 0 branch in `0eb0bc1`.
- **V1 commits:** all five reported commits exist: `0eb0bc1`, `1fcbd20`, `6a6be54`, `1a9f4da`, and `2dba243`.
- **Uncommitted changes in V1:** none when the audit started.
- **V1 branch:** not changed by the audit. The fixes are only on this branch.
- **Pull request 1:** open, not merged, still at `c06a06a`.
- **ADRs 0001 and 0002:** identical to the strategy branch.

This branch contains the V1 commits as its history, because the review needs them. The V1 branch itself was not pushed.

## Changes made by the audit

- `src/` and `tests/`: fixes for the defects in `KNOWN_LIMITATIONS.md`, with tests.
- `docs/`: ADRs 0003 to 0007 returned to proposed, and measured results corrected.
- `artifacts/greensite-v1-audit/`: this package.

## Bundle

| Property | Value |
| --- | --- |
| File | `wanger-greensite-v1-audit.bundle` |
| Size | 256507 bytes |
| SHA-256 | `58481b67e4658dca34228d584b3bf41e513767e5603d2a2e9b8aebb3003b6abd` |
| Branches | `claude/greensite-v1-complete` at `2dba243`; this branch at `2fc8aaf` |
| History | Complete; no other repository is needed |
| `git bundle verify` | Passed. A clone from the bundle also gave V1 at the right commit. |

A bundle cannot contain the commit that adds it, so it ends just before the last commit of this delivery.

```bash
git bundle verify wanger-greensite-v1-audit.bundle
git clone -b claude/greensite-v1-complete wanger-greensite-v1-audit.bundle greensite-v1
```
