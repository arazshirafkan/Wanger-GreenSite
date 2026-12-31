# ADR 0005: Classified Values, Units, and Uncertainty

- **Status:** Proposed. Implemented in V1 for evaluation; the product owner has not accepted it.
- **Date:** 2026-12-31
- **Decision owners:** Wanger GreenSite project owner (decision pending).

## Context

Project policy requires explicit classification, units, unknowns, and uncertainty. Version 1.0.0-rc1 had *synthetic* as one of the classifications, as the V1 instruction listed it. The owner's finalization instruction asks for independent dimensions, so that synthetic data keeps its actual epistemic category. This version follows it.

## Proposed decision

1. **Classification** is exactly one of measured, observed, modelled, estimated, assumed, or unknown. It says how the value came to be known.
2. **Synthetic** is a separate marker on evidence, records, and results. A record linked to synthetic evidence is marked automatically, and nobody can remove the marker while the source is synthetic. Any synthetic input marks the result.
3. **Derived values** are classified from their inputs:
   - any assumed, estimated, or unknown input gives *estimated*;
   - otherwise the result is *modelled*.

   A calculation never gives *measured* or *observed*. Run parameters, such as the date asked about, do not count as inputs here.
4. **Unknown** values, observations, and results use an explicit type with a reason. An optional descriptive field that was not supplied is `None` and is reported as "unknown (not supplied)".
5. **Units** are a small closed enumeration. Supplied values keep their original unit.
6. **Uncertainty** is explicitly not stated, standard, expanded, or an interval. *Not stated* is never treated as zero.
7. **Results** carry propagated uncertainty where every input states one and the method supports it. Otherwise they say *not propagated*, with the reason.

## Consequences

- Older databases and exports are rewritten. What an old synthetic record stood in for was never stored, so it becomes *unknown* and keeps the marker. It is not guessed.
- Propagation covers massing, climate means and totals, and site area, perimeter, and coverage. Errors of boundary vertices are treated as independent.
- Pint is not needed. Reconsider it when methods need compound-unit algebra.

## Revisit when

Correlated inputs matter, or these forms cannot represent its inputs or results.
