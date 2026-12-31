# Architecture Review

Checked against `AGENTS.md`, `CLAUDE.md`, ADR 0002, and the strategy, architecture, roadmap, data, engineering, and safety documents.

## Strategy

| Requirement | Finding |
| --- | --- |
| Wanger owns the project, evidence, orchestration, comparison, decision, and report models | Met |
| No provider data formats in the domain | Met. A test checks imports. |
| Engines are replaceable | Designed, **not proven**. No outside engine has used the contract. |
| Results keep method, version, unit, sources, and limitations | Met. Uncertainty is always "not stated". |
| No speculative plugin framework | Met. The contract has one method and serves eight built-in methods. |
| No vendor integration | Met |
| API access is not treated as permission to redistribute | Met in `docs/INTEGRATION_CATALOG.md` |
| Do not rebuild mature engines | One exception: solar geometry. See ADR 0006. |

V1 covers items from roadmap phases 1 to 4 at once, on the owner's instruction. The exit gates that need outside review remain open.

## Evidence model

| Question | Finding |
| --- | --- |
| Can evidence silently become fact? | No calculation produces "measured". But the user's own classification is trusted. |
| Does the synthetic label reach results? | Yes. It was missing in comparison and decision support (C1, fixed). A stated location still has no label. |
| Can unknown become zero? | No case found |
| Is missing evidence shown? | Yes |
| Do conflicts stay visible? | Yes, for elevation and slope, and for other values taken at the same time |
| Are sources kept through calculations? | Yes. `solar-day` named an unused input (M1, fixed). |
| Are versions kept? | Yes. **Library versions do not affect comparability.** |

## Scenario comparison

- Values are compared only with the same method, version, unit, and shared inputs. A mismatch is shown as incompatible.
- There is no built-in score. The user supplies weights and ranges, and a missing value prevents a total.
- Comparison uses the latest run only. Hidden results are now announced (H4).
- Differences appear without uncertainty, so **a small difference can look meaningful**.
- Decision support names its basis and what is unknown. It never recommends a scenario, but it also does not explain trade-offs between scenarios.

## Weaknesses

1. The engine contract has never been tested with a real outside tool.
2. Analyses run inside the request, which does not suit long simulations.
3. API responses mirror the domain model.
4. Values inside JSON documents cannot be searched efficiently.
5. Reports and comparisons load every run of a site.
6. The application layer depends on the reporting package.
