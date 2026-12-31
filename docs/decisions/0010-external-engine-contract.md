# ADR 0010: One Contract for External Engines, First Used for pvlib

- **Status:** Proposed. Implemented for evaluation; the product owner has not accepted it.
- **Date:** 2026-12-31
- **Decision owners:** Wanger GreenSite project owner (decision pending).

## Context

ADR 0002 wants proven engines behind Wanger's own contract. A contract that no engine uses is speculation, so it needs one real adapter. The owner's finalization instruction asks for both, and forbids that an engine silently overrides project data.

## Proposed decision

1. External engines implement `ExternalEngine`, an extension of the contract for built-in methods. [ENGINE_ADAPTERS](../ENGINE_ADAPTERS.md) has the rules.
2. An engine has its own indicator names and runs only when it is named. The program refuses to start if an engine declares a name that a GreenSite method uses.
3. The engine version is part of the method version, so results become stale when the engine changes.
4. The first adapter compares the solar position with pvlib. pvlib is an optional extra.

## Why pvlib first

| Point | Finding |
| --- | --- |
| User value | A second opinion on the solar position. Small, but real, and it tests the contract. |
| Build, integrate, or partner | Integrate |
| License | BSD-3-Clause, from its package metadata |
| Cost | No fee. About 280 MB installed with pandas and SciPy. |
| Privacy | Runs locally. Nothing is sent anywhere. |
| Validation | pvlib has its own tests. Here, only the adapter is tested. |
| Maintenance | Newest release on 2026-12-19. The version range is limited to releases below 0.17. |
| Fallback and exit | Without it, one method is blocked. Removing it loses nothing else. |

## Alternatives

- **Replace the in-house solar geometry by pvlib:** see ADR 0006. The in-house method stays within 0.02° of it, so the replacement would add 280 MB to every installation without a practical gain.
- **EnergyPlus or Radiance first:** more valuable, but both need a building or a surroundings model that GreenSite does not have.
- **A plugin system that loads any engine:** needs trust and compatibility rules that nobody has asked for.

## Consequences

- An engine that runs for minutes still needs a time limit, cancelling, and a separate process. The contract does not have them yet.
- PV yield is not offered. It needs irradiance data, module data, and a validation plan.

## Revisit when

The first engine that needs minutes, files, or a separate program is chosen.
