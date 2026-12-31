"""Methods that describe supplied climate series: quality, months, and wind.

They describe the data. They do not say that a series represents the site or its climate.
"""

import calendar
import math
from collections import defaultdict
from datetime import datetime, timedelta

from wanger_greensite.analysis.contracts import AnalysisInputs, IndicatorOutput, budget
from wanger_greensite.domain.analysis import (
    AnalysisMethod,
    IndicatorValue,
    InputKind,
    InputName,
    OutputDefinition,
    UncertaintyTreatment,
    ValidationStatus,
)
from wanger_greensite.domain.climate_files import (
    implausible_count,
    longest_constant_run,
    longest_gap,
)
from wanger_greensite.domain.entities import ClimateSeries, ClimateVariable, SampleStatistic
from wanger_greensite.domain.quality import FlagCode, QualityFlag
from wanger_greensite.domain.quantities import Quantity, Unit, Unknown, UnknownReason

T = UncertaintyTreatment
USES = (InputKind.CLIMATE_SERIES,)
DAY = timedelta(days=1)
ONLY_DESCRIBES = "Describes only the supplied period; it is not a climate normal or a forecast."
NOT_THE_SITE = "The measurement location may not represent the site."


class ClimateQualityEngine:
    method = AnalysisMethod(
        id="climate-quality",
        version="1.0",
        name="Quality of climate series",
        category="climate",
        description=(
            "For each series: the longest gap, the longest stretch of equal samples, samples "
            "outside the fixed limits of the WMO guidelines, and other series of the same "
            "variable that cover part of the same period."
        ),
        required_inputs=(InputName.CLIMATE_SERIES,),
        outputs=(
            OutputDefinition("longest_gap", Unit.HOUR, "Without any sample"),
            OutputDefinition("longest_constant_stretch", Unit.HOUR, "Equal samples in a row"),
            OutputDefinition("implausible_samples", Unit.COUNT, "Outside the fixed limits"),
            OutputDefinition("overlapping_series", Unit.COUNT, "Same variable and time"),
        ),
        limitations=(
            "A sample within the limits can still be wrong. The limits are the same everywhere.",
            "Zero radiation and zero rain do not count as a stretch of equal samples.",
            NOT_THE_SITE,
        ),
        applicability="Regularly sampled series with stated source and location.",
        validation_status=ValidationStatus.DEFINITION,
        validation_note="Counting checked against hand-made synthetic examples.",
        uncertainty_note="Counts of the stored samples. They have no uncertainty of their own.",
        uncertainty_budget=budget(
            input=(T.NOT_QUANTIFIED, "Whether the series represents the site is not assessed."),
            measurement=(T.NOT_APPLICABLE, "Samples are counted as they are stored."),
            model=(T.NOT_APPLICABLE, "The result is a definition, not a model."),
            numerical=(T.NEGLIGIBLE, "Rounding of double precision only."),
            scenario=(T.NOT_APPLICABLE, "No scenario takes part."),
        ),
        preconditions=("Samples are evenly spaced, and missing ones are marked.",),
    )

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        everything = inputs.climate_series
        return tuple(o for series in everything for o in self._assess(series, everything))

    def _assess(
        self, series: ClimateSeries, everything: tuple[ClimateSeries, ...]
    ) -> list[IndicatorOutput]:
        others = sum(
            other.id != series.id
            and (other.variable, other.statistic) == (series.variable, series.statistic)
            and other.interval_minutes == series.interval_minutes
            and other.start < series.end
            and series.start < other.end
            for other in everything
        )
        hours = series.interval_minutes / 60
        flags: tuple[QualityFlag, ...] = ()
        if others:
            text = "Another series has the same variable, statistic, and interval at the same time."
            flags = (QualityFlag(FlagCode.OVERLAPPING_SERIES, text),)
        values = {
            "longest_gap": Quantity(longest_gap(series) * hours, Unit.HOUR),
            "longest_constant_stretch": Quantity(longest_constant_run(series) * hours, Unit.HOUR),
            "implausible_samples": Quantity(implausible_count(series), Unit.COUNT),
            "overlapping_series": Quantity(others, Unit.COUNT),
        }
        return [
            IndicatorOutput(
                k, v, USES, flags if k == "overlapping_series" else (), subject=series.id
            )
            for k, v in values.items()
        ]


MONTHS = tuple(name.lower() for name in calendar.month_name[1:])


class MonthlyClimateEngine:
    method = AnalysisMethod(
        id="climate-months",
        version="1.0",
        name="Months of climate series",
        category="climate",
        description=(
            "Mean value, or mean total for precipitation, of each calendar month. Only complete "
            "months are used, and the same month of several years is averaged."
        ),
        required_inputs=(InputName.CLIMATE_SERIES,),
        outputs=(
            OutputDefinition("complete_months", Unit.COUNT, "Months without a missing sample"),
            *(
                OutputDefinition(f"month_{name}", None, "Mean, or mean total for precipitation")
                for name in MONTHS
            ),
        ),
        limitations=(
            ONLY_DESCRIBES,
            NOT_THE_SITE,
            "Months follow the UTC offset of the series, not the legal time of the site.",
            "A month with one missing sample is left out. Nothing is filled in.",
        ),
        applicability="Series with an interval that divides a day. Wind direction is left out.",
        validation_status=ValidationStatus.DEFINITION,
        validation_note="Arithmetic checked against hand-calculated synthetic examples.",
        uncertainty_note="Not propagated: errors of samples in one month are usually related, and "
        "their relation is not known.",
        uncertainty_budget=budget(
            input=(T.NOT_QUANTIFIED, "Whether the series represents the site is not assessed."),
            measurement=(T.NOT_QUANTIFIED, "The relation between sample errors is not known."),
            model=(T.NOT_APPLICABLE, "The result is a definition, not a model."),
            numerical=(T.NEGLIGIBLE, "Rounding of double precision only."),
            scenario=(T.NOT_APPLICABLE, "No scenario takes part."),
        ),
        preconditions=("Samples are evenly spaced, and missing ones are marked.",),
        error_conditions=("A series without a complete month gives only the count, zero.",),
    )

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        return tuple(o for series in inputs.climate_series for o in _months(series))


def _months(series: ClimateSeries) -> list[IndicatorOutput]:
    def output(indicator: str, value: IndicatorValue) -> IndicatorOutput:
        return IndicatorOutput(indicator, value, USES, subject=series.id)

    if series.variable is ClimateVariable.WIND_DIRECTION or 1440 % series.interval_minutes:
        reason = "Months need samples with an arithmetic mean and an interval that divides a day."
        return [output("complete_months", Unknown(UnknownReason.NOT_APPLICABLE, reason))]
    found = complete_months(series)
    outputs = [output("complete_months", Quantity(len(found), Unit.COUNT))]
    by_name: dict[int, list[float]] = defaultdict(list)
    is_total = series.statistic is SampleStatistic.TOTAL
    for (_, month), values in found.items():
        total = math.fsum(values)
        by_name[month].append(total if is_total else total / len(values))
    outputs += [
        output(f"month_{MONTHS[m - 1]}", Quantity(math.fsum(v) / len(v), series.unit))
        for m, v in sorted(by_name.items())
    ]
    return outputs


def complete_months(series: ClimateSeries) -> dict[tuple[int, int], list[float]]:
    """Group the samples of complete months.

    An instantaneous series that starts one interval after midnight stamps the end of each
    interval, as weather files do. Its midnight sample belongs to the day before.
    """
    step = timedelta(minutes=series.interval_minutes)
    start = series.start.replace(tzinfo=None)
    midnight = datetime(start.year, start.month, start.day)
    if series.statistic is SampleStatistic.INSTANTANEOUS and start - midnight == step:
        start = midnight
    months: dict[tuple[int, int], list[float | None]] = defaultdict(list)
    for index, value in enumerate(series.values):
        time = start + index * step
        months[time.year, time.month].append(value)
    per_day = DAY // step
    return {
        key: [v for v in values if v is not None]
        for key, values in months.items()
        if None not in values and len(values) == calendar.monthrange(*key)[1] * per_day
    }


SECTORS = ("n", "ne", "e", "se", "s", "sw", "w", "nw")
# WMO Beaufort number 0: below 0.3 m/s. The direction of calm air has no meaning.
CALM_BELOW_M_S = 0.3


class WindSummaryEngine:
    method = AnalysisMethod(
        id="wind-summary",
        version="1.0",
        name="Wind directions",
        category="climate",
        description=(
            "Mean wind speed, share of calm, and share of the time that the wind comes from each "
            "of eight compass sectors, from a speed and a direction series with the same times."
        ),
        required_inputs=(InputName.CLIMATE_SERIES,),
        outputs=(
            OutputDefinition("wind_samples", Unit.COUNT, "Times with speed and direction"),
            OutputDefinition("mean_wind_speed", Unit.METRE_PER_SECOND, "Of these times"),
            OutputDefinition("calm_share", Unit.PERCENT, "Below 0.3 m/s, Beaufort number 0"),
            *(
                OutputDefinition(f"wind_from_{s}", Unit.PERCENT, "Share of these times")
                for s in SECTORS
            ),
        ),
        limitations=(
            ONLY_DESCRIBES,
            "The wind at a station differs from the wind at the site, because buildings, trees, "
            "terrain, and height change speed and direction.",
            "Not a basis for wind loads, pedestrian comfort, or natural ventilation design.",
        ),
        applicability="A wind speed and a wind direction series from the same place and times.",
        validation_status=ValidationStatus.DEFINITION,
        validation_note="Counting checked against hand-made synthetic examples.",
        uncertainty_note="Not propagated: a small direction error can move a sample to the next "
        "sector.",
        uncertainty_budget=budget(
            input=(T.NOT_QUANTIFIED, "Whether the series represents the site is not assessed."),
            measurement=(T.NOT_QUANTIFIED, "The effect on the sector shares is not established."),
            model=(T.NOT_APPLICABLE, "The result is a definition, not a model."),
            numerical=(T.NEGLIGIBLE, "Rounding of double precision only."),
            scenario=(T.NOT_APPLICABLE, "No scenario takes part."),
        ),
        preconditions=("Directions say where the wind comes from, clockwise from true north.",),
        error_conditions=("Unknown without a matching pair of series.",),
    )

    def execute(self, inputs: AnalysisInputs) -> tuple[IndicatorOutput, ...]:
        speeds = _of(inputs, ClimateVariable.WIND_SPEED)
        directions = _of(inputs, ClimateVariable.WIND_DIRECTION)
        pairs = [(s, d) for s in speeds for d in directions if _match(s, d)]
        if not pairs:
            text = "No wind speed and wind direction series have the same place, times, and form."
            missing = Unknown(UnknownReason.NOT_PROVIDED, text)
            return (IndicatorOutput("wind_samples", missing, USES),)
        return tuple(o for speed, direction in pairs for o in _wind(speed, direction))


def _of(inputs: AnalysisInputs, variable: ClimateVariable) -> list[ClimateSeries]:
    return [s for s in inputs.climate_series if s.variable is variable]


def _match(a: ClimateSeries, b: ClimateSeries) -> bool:
    def key(s: ClimateSeries) -> tuple[object, ...]:
        return (
            s.start,
            s.interval_minutes,
            len(s.values),
            s.statistic,
            s.measurement_location,
            s.measurement_point,
        )

    return key(a) == key(b)


def _wind(speed: ClimateSeries, direction: ClimateSeries) -> list[IndicatorOutput]:
    unit = Unit.METRE_PER_SECOND
    samples = [
        (Quantity(v, speed.unit).to(unit).magnitude, d % 360)
        for v, d in zip(speed.values, direction.values, strict=True)
        if v is not None and d is not None
    ]
    total = len(speed.values)
    flags: tuple[QualityFlag, ...] = ()
    if len(samples) < total:
        text = f"{total - len(samples)} of {total} samples are missing."
        flags = (QualityFlag(FlagCode.INCOMPLETE, text),)

    def output(indicator: str, value: IndicatorValue) -> IndicatorOutput:
        return IndicatorOutput(
            indicator, value, USES, flags, subject=speed.id, series_ids=(speed.id, direction.id)
        )

    outputs = [output("wind_samples", Quantity(len(samples), Unit.COUNT))]
    if not samples:
        return outputs
    counts = [0] * len(SECTORS)
    for value, degrees in samples:
        if value >= CALM_BELOW_M_S:
            counts[int((degrees + 22.5) % 360 // 45)] += 1

    def share(count: int) -> Quantity:
        return Quantity(100 * count / len(samples), Unit.PERCENT)

    mean = math.fsum(v for v, _ in samples) / len(samples)
    outputs.append(output("mean_wind_speed", Quantity(mean, unit)))
    outputs.append(output("calm_share", share(len(samples) - sum(counts))))
    outputs += [output(f"wind_from_{s}", share(n)) for s, n in zip(SECTORS, counts, strict=True)]
    return outputs
