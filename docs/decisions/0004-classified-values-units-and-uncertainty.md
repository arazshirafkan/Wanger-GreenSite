# ADR 0004: Classified Values, Units, and Uncertainty

- **Status:** Proposed. Not accepted; do not implement as settled.
- **Date:** 2026-12-31
- **Decision owners:** Wanger GreenSite project owner (decision pending).

## Context

Project policy requires explicit classification, units, unknowns, and uncertainty. The documents disagree on the classifications: `docs/DATA_POLICY.md` includes *synthetic*, `CLAUDE.md` does not, and `README.md` refers to *derived* values.

Under the Data Policy's single list, a synthetic fixture cannot also say that it stands in for a measured value, so tests could not exercise both labels together.

## Proposed decision

1. **Classification** is exactly one of measured, observed, modelled, estimated, assumed, or unknown.
2. **Synthetic** is a separate, mandatory marker on evidence. It passes to everything derived from that evidence.
3. **Derived** means that a derivation record exists; it is not a classification.
4. **Unknown** is an explicit type with a reason, never `None`, zero, or an empty string.
5. **Units** are a small closed enumeration attached to every quantity. The source text and unit are preserved.
6. **Uncertainty** is explicitly not stated, standard, expanded, or an interval. *Not stated* is never treated as zero.

## Alternatives considered

- **Synthetic as a classification:** matches the current Data Policy but hides what the fixture represents.
- **Optional fields for missing values:** simpler, but loses the reason and makes accidental defaults easier.
- **Pint for units:** broader than Phase 1 needs; reconsider when compound-unit algebra is required.

## Consequences

- Accepting this ADR requires amending `docs/DATA_POLICY.md`. Until then, the existing policy applies.
- Callers must handle the unknown case explicitly.
- The classification of a value derived from mixed inputs remains undecided.

## Revisit when

The first indicator shows that these forms cannot represent its inputs or results.
