# ADR 0009: Local Web Interface Without a Framework

- **Status:** Proposed. The owner authorized building the interface on 2026-12-31, but has not decided on this design.
- **Date:** 2026-12-31
- **Decision owners:** Wanger GreenSite project owner (decision pending).

## Context

The API and command line cover the whole workflow, but not every planner or engineer uses a terminal. The interface is for one person on one computer.

## Proposed decision

1. **Delivery:** `greensite serve` also serves static files at `/app/`. They are part of the Python package.
2. **Technology:** HTML, CSS, and JavaScript modules, without a framework, a build step, or a package manager.
3. **Boundary:** the interface uses only the public API. It calculates no site value; it only scales the plan and the chart for the screen.
4. **Isolation:** it loads nothing from other servers. For that reason there is no background map.

## Alternatives

- **React or a similar framework:** better for a large interface, but adds a second toolchain and hundreds of dependencies to review.
- **Pages rendered by the server:** little JavaScript, but a second set of routes beside the API.
- **A desktop program:** needs packaging and signing for each operating system.

## Consequences

- Nothing to install or update besides the Python package.
- Browser tests need Playwright, which is used only for testing.
- A much larger interface, or one with several users, would outgrow this design.

## Revisit when

Several people work on the same project, the server becomes reachable from a network, or a map is needed.
