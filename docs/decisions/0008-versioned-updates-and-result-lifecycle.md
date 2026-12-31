# ADR 0008: Versioned Updates and Result Lifecycle

- **Status:** Proposed. Implemented in 1.0.0-rc1 for evaluation; the product owner has not accepted it.
- **Date:** 2026-12-31
- **Decision owners:** Wanger GreenSite project owner (decision pending).

## Context

In V1, simultaneous updates could overwrite each other, and results stayed "latest" after their inputs had changed.

## Options for updates

1. **Last write wins.** Simple, but loses data silently.
2. **Reject every update that is based on an old version.** Safe, but refuses changes that do not conflict.
3. **Version check with merging of different fields.** Refuses only real conflicts, but needs a change history.

## Options for result validity

1. **Store a status on each result** and update it when an input changes. Fast to read, but one missed update leaves a wrong status.
2. **Compare the recorded inputs with the present ones on every read.** Slower for a long history, but cannot be out of date.

## Proposed decision

Option 3 for updates and option 2 for validity. A run is stored as `running` first, computed without a database lock, and then completed.

## Consequences

- Clients must send the version that a change is based on.
- Two changes of different fields can be merged into a combination that nobody saw as a whole.
- Judging validity reads the whole history of a site. With 2,000 runs on SQLite, a report took about 0.5 seconds, and the time grows in proportion.
- Previous values stay in the change history until the project is deleted.

## Revisit when

Several people edit the same project, or a site has many thousands of runs.
