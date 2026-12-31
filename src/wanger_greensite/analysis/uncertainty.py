"""Uncertainty propagation for calculations with independent inputs."""

import math
from collections.abc import Callable, Sequence
from itertools import product

from wanger_greensite.domain.quantities import (
    ExpandedUncertainty,
    Quantity,
    ResultUncertainty,
    StandardUncertainty,
    Uncertainty,
    UncertaintyInterval,
    UncertaintyNotPropagated,
    UncertaintyNotStated,
    Unit,
    uncertainty_bounds,
)

# Above this relative uncertainty, a linear approximation is not used.
MAX_LINEAR_FRACTION = 0.2

type Input = tuple[str, Quantity, Uncertainty]


def propagate(
    function: Callable[..., float], inputs: Sequence[Input], unit: Unit
) -> ResultUncertainty:
    """Carry stated input uncertainties through ``function``.

    Interval inputs give the exact worst case, which requires that the function
    rises or falls steadily with each input. Standard and expanded uncertainties
    are combined to first order for independent inputs (JCGM 100:2008, 5.1.2).
    """
    missing = [n for n, _, u in inputs if isinstance(u, UncertaintyNotStated)]
    if missing:
        return UncertaintyNotPropagated(f"No uncertainty is stated for: {', '.join(missing)}.")
    values = [q.magnitude for _, q, _ in inputs]
    if all(isinstance(u, UncertaintyInterval) for _, _, u in inputs):
        ranges = [uncertainty_bounds(q, u) or (q.magnitude, q.magnitude) for _, q, u in inputs]
        if any(low <= 0 for low, _ in ranges):
            return UncertaintyNotPropagated("A stated interval includes zero.")
        corners = [function(*corner) for corner in product(*ranges)]
        return UncertaintyInterval(
            Quantity(min(corners), unit),
            Quantity(max(corners), unit),
            "Worst case if every input lies within its stated interval",
        )
    if any(isinstance(u, UncertaintyInterval) for _, _, u in inputs):
        return UncertaintyNotPropagated("The inputs mix intervals with statistical uncertainties.")
    total = 0.0
    for index, (name, quantity, uncertainty) in enumerate(inputs):
        value = quantity.magnitude
        standard = _standard(quantity, uncertainty)
        if standard > MAX_LINEAR_FRACTION * abs(value):
            return UncertaintyNotPropagated(
                f"The uncertainty of {name} is too large for a linear approximation."
            )
        step = 1e-4 * value
        high, low = (
            function(*(v + s if i == index else v for i, v in enumerate(values)))
            for s in (step, -step)
        )
        total += ((high - low) / (2 * step) * standard) ** 2
    return StandardUncertainty(Quantity(math.sqrt(total), unit))


def _standard(quantity: Quantity, uncertainty: Uncertainty) -> float:
    bounds = uncertainty_bounds(quantity, uncertainty)
    assert bounds is not None
    factor = uncertainty.coverage_factor if isinstance(uncertainty, ExpandedUncertainty) else 1.0
    return (bounds[1] - bounds[0]) / 2 / factor
