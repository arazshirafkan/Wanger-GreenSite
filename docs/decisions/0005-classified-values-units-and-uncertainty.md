# ADR 0005: Classified Values, Units, and Uncertainty

- **Status:** Proposed. Implemented in V1 for evaluation; the product owner has not accepted it.
- **Date:** 2026-12-31
- **Decision owners:** Wanger GreenSite project owner (decision pending).

## Context

Project policy requires explicit classification, units, unknowns, and uncertainty. An earlier draft of this ADR proposed making *synthetic* a separate marker. The owner's V1 instruction and `docs/DATA_POLICY.md` both list it as a classification, so that proposal was dropped.

## Proposed decision

1. **Classification** is exactly one of measured, observed, modelled, estimated, assumed, synthetic, or unknown.
2. **Evidence** also carries a synthetic marker. A value linked to synthetic evidence must be classified as synthetic.
3. **Derived values** are classified from their inputs:
   - any synthetic input gives *synthetic*;
   - otherwise any assumed, estimated, or unknown input gives *estimated*;
   - otherwise the result is *modelled*.

   A calculation never gives *measured* or *observed*. Run parameters, such as the date asked about, do not count as inputs here.
4. **Unknown** values, observations, and results use an explicit type with a reason. An optional descriptive field that was not supplied is `None` and is reported as "unknown (not supplied)".
5. **Units** are a small closed enumeration. Supplied values keep their original unit.
6. **Uncertainty** is explicitly not stated, standard, expanded, or an interval. *Not stated* is never treated as zero.
7. **Results** carry propagated uncertainty where every input states one and the method supports it. Otherwise they say *not propagated*, with the reason.

## Consequences

- A synthetic value cannot also say which real classification it stands in for.
- Propagation covers massing, climate means and totals, and site area, perimeter, and coverage. Errors of boundary vertices are treated as independent.
- Pint is not needed. Reconsider it when methods need compound-unit algebra.

## Revisit when

Correlated inputs matter, or these forms cannot represent its inputs or results.
