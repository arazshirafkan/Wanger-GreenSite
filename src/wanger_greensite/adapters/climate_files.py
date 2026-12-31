"""Read climate series from EPW and CSV files. Nothing is filled in or corrected.

EPW: U.S. Department of Energy, EnergyPlus Auxiliary Programs, "EnergyPlus Weather
File (EPW) Data Dictionary". Hour 1 is 00:01 to 01:00. Temperature, humidity, and
wind speed apply to the time indicated, radiation to the hour before it.
"""

import csv
import math
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from wanger_greensite.domain.entities import (
    MAX_SAMPLE_MAGNITUDE,
    MAX_SAMPLES,
    ClimateVariable,
    SampleStatistic,
)
from wanger_greensite.domain.errors import InvalidValueError
from wanger_greensite.domain.geometry import GeographicPoint
from wanger_greensite.domain.quantities import Unit

HOUR, MINUTE = timedelta(hours=1), timedelta(minutes=1)


@dataclass(frozen=True, slots=True)
class FileSeries:
    name: str
    variable: ClimateVariable
    statistic: SampleStatistic
    unit: Unit
    start: datetime
    interval_minutes: int
    values: tuple[float | None, ...]
    note: str


@dataclass(frozen=True, slots=True)
class EpwFile:
    place: str
    source: str
    point: GeographicPoint
    # Months of different years joined into one, so that dates are only nominal.
    typical_year: bool
    series: tuple[FileSeries, ...]


@dataclass(frozen=True, slots=True)
class _Column:
    index: int
    name: str
    statistic: SampleStatistic
    unit: Unit
    missing: float


_EPW_COLUMNS = {
    ClimateVariable.AIR_TEMPERATURE: _Column(
        6, "Dry bulb temperature", SampleStatistic.INSTANTANEOUS, Unit.CELSIUS, 99.9
    ),
    ClimateVariable.RELATIVE_HUMIDITY: _Column(
        8, "Relative humidity", SampleStatistic.INSTANTANEOUS, Unit.PERCENT, 999
    ),
    ClimateVariable.WIND_SPEED: _Column(
        21, "Wind speed", SampleStatistic.INSTANTANEOUS, Unit.METRE_PER_SECOND, 999
    ),
    # Wh/m2 received in one hour equal the mean irradiance of that hour in W/m2.
    ClimateVariable.SOLAR_IRRADIANCE: _Column(
        13, "Global horizontal irradiance", SampleStatistic.MEAN, Unit.WATT_PER_SQUARE_METRE, 9999
    ),
}
EPW_VARIABLES = tuple(_EPW_COLUMNS)
_TYPICAL = re.compile(r"\bTMY|IWEC|typical", re.IGNORECASE)


def read_epw(
    text: str,
    variables: Sequence[ClimateVariable] = EPW_VARIABLES,
    *,
    daily_means: bool = True,
    nominal_year: int | None = None,
) -> EpwFile:
    """Read hourly series, and daily mean temperatures for degree days.

    ``nominal_year`` dates a typical year, whose months come from different years.
    """
    unsupported = [v for v in variables if v not in _EPW_COLUMNS]
    if unsupported:
        raise InvalidValueError(f"{unsupported[0]} is not read from EPW files.")
    lines = text.removeprefix("\ufeff").splitlines()
    header = {line.split(",")[0].strip().upper(): line.split(",") for line in lines[:8]}
    if "LOCATION" not in header or "DATA PERIODS" not in header:
        raise InvalidValueError(
            "This is not an EPW file: it has no LOCATION and DATA PERIODS lines."
        )
    location = [part.strip() for part in header["LOCATION"]]
    if len(location) < 9:
        raise InvalidValueError("The LOCATION line of the EPW file is incomplete.")
    if [_number(part, "DATA PERIODS") for part in header["DATA PERIODS"][1:3]] != [1, 1]:
        raise InvalidValueError("Only EPW files with one data period and hourly data are read.")
    rows = [(n, line.split(",")) for n, line in enumerate(lines[8:], 9) if line.strip()]
    if not 24 <= len(rows) <= MAX_SAMPLES:
        raise InvalidValueError(f"The EPW file needs between 24 and {MAX_SAMPLES} hours.")
    latitude, longitude, offset = (_number(part, "LOCATION") for part in location[6:9])
    if abs(offset) > 14:
        raise InvalidValueError("The time zone of the EPW file is not valid.")
    zone = timezone(timedelta(hours=offset))

    ends = _hours(rows, None)
    typical = ends is None or bool(_TYPICAL.search(_description(lines[:8])))
    if ends is None:
        if nominal_year is None:
            raise InvalidValueError(
                "The hours of this file come from different years, as in a typical year.",
                code="typical_year",
                hint="State a nominal year. It only labels the hours.",
            )
        ends = _hours(rows, nominal_year)
    if ends is None:
        raise InvalidValueError(
            "The hours of the file do not follow each other.",
            hint="For a typical year of 365 days, choose a nominal year that is not a leap year.",
        )
    first = ends[0].replace(tzinfo=zone)
    origin = "Hourly values of a typical year, dated with a nominal year" if typical else "Hourly"
    series = []
    for variable in dict.fromkeys(variables):
        column = _EPW_COLUMNS[variable]
        values = tuple(_epw_value(n, row, column) for n, row in rows)
        instantaneous = column.statistic is SampleStatistic.INSTANTANEOUS
        # A mean covers the hour that starts one hour before the time indicated.
        start = first if instantaneous else first - HOUR
        series.append(
            FileSeries(
                column.name, variable, column.statistic, column.unit, start, 60, values, origin
            )
        )
        if daily_means and variable is ClimateVariable.AIR_TEMPERATURE:
            series.append(_daily_means(series[-1]))
    return EpwFile(
        place=", ".join(p for p in location[1:4] if p and p != "-") or "Not stated in the file",
        source=location[4] or "not stated",
        point=GeographicPoint(latitude, longitude),
        typical_year=typical,
        series=tuple(series),
    )


def _description(header: list[str]) -> str:
    """The lines that describe the data. Another line is named TYPICAL PERIODS in every file."""
    return "\n".join(x for x in header if x.upper().startswith(("LOCATION", "COMMENTS")))


def _hours(rows: list[tuple[int, list[str]]], year: int | None) -> list[datetime] | None:
    """Return the end of each hour, or None if the hours do not follow each other."""
    ends = []
    for line, row in rows:
        if len(row) < 22:
            raise InvalidValueError(f"Line {line} of the EPW file has too few columns.")
        numbers = [_number(part, f"Line {line}") for part in row[:4]]
        if any(value % 1 for value in numbers):
            raise InvalidValueError(f"Line {line}: the date needs whole numbers.")
        stated, month, day, hour = map(int, numbers)
        if not 1 <= hour <= 24:
            raise InvalidValueError(f"Line {line}: the hour must be from 1 to 24.")
        try:
            end = datetime(year or stated, month, day) + timedelta(hours=hour)
        except (ValueError, OverflowError):
            if year is not None:
                return None
            raise InvalidValueError(f"Line {line}: the date is not valid.") from None
        ends.append(end)
    ordered = all(b - a == HOUR for a, b in zip(ends, ends[1:], strict=False))
    return ends if ordered else None


def _epw_value(line: int, row: list[str], column: _Column) -> float | None:
    if not row[column.index].strip():
        return None
    value = _number(row[column.index], f"Line {line}")
    return None if value >= column.missing else value


def _daily_means(hourly: FileSeries) -> FileSeries:
    """Average the 24 values stamped 01:00 to 24:00. A day with a gap has no mean."""
    skipped = (24 - (hourly.start - HOUR).hour) % 24
    days = []
    for first in range(skipped, len(hourly.values) - 23, 24):
        day = hourly.values[first : first + 24]
        present = [v for v in day if v is not None]
        days.append(math.fsum(present) / 24 if len(present) == 24 else None)
    if not days:
        raise InvalidValueError("The file has no complete day.", hint="Leave out daily means.")
    return FileSeries(
        "Daily mean temperature",
        hourly.variable,
        SampleStatistic.MEAN,
        hourly.unit,
        hourly.start - HOUR + timedelta(hours=skipped),
        1440,
        tuple(days),
        f"{hourly.note}. Mean of the 24 hourly values from 01:00 to 24:00 of each day",
    )


@dataclass(frozen=True, slots=True)
class CsvSamples:
    start: datetime
    interval_minutes: int
    values: tuple[float | None, ...]
    # Times that are absent in the file and became missing samples.
    added_gaps: int


_BLANK = {"", "-", "na", "n/a", "nan", "null"}


def read_csv_samples(
    text: str, time_column: str, value_column: str, utc_offset: timezone | None = None
) -> CsvSamples:
    """Read one column of a table with a header line and ISO 8601 times."""
    lines = text.removeprefix("\ufeff").splitlines()
    if not lines:
        raise InvalidValueError("The file is empty.")
    delimiter = max(";\t,", key=lines[0].count)
    table = csv.reader(lines, delimiter=delimiter)
    samples: list[tuple[datetime, float | None]] = []
    try:
        header = [name.strip() for name in next(table)]
        names = [time_column.strip(), value_column.strip()]
        if any(header.count(name) != 1 for name in names):
            raise InvalidValueError(
                "The header line must have both columns, each of them once.",
                hint=f"It has: {', '.join(header)[:300]}",
            )
        columns = [header.index(name) for name in names]
        for row in table:
            if not any(cell.strip() for cell in row):
                continue
            where = f"Line {table.line_num}"
            if len(row) <= max(columns):
                raise InvalidValueError(f"{where} has too few columns.")
            time = _time(row[columns[0]], where, utc_offset)
            cell = row[columns[1]].strip()
            if delimiter != ",":
                cell = cell.replace(",", ".")
            samples.append((time, None if cell.lower() in _BLANK else _number(cell, where)))
            if len(samples) > MAX_SAMPLES:
                raise InvalidValueError(f"The file has more than {MAX_SAMPLES} samples.")
    except csv.Error as error:
        raise InvalidValueError("The file is not a readable table.") from error
    return _regular(samples)


def _time(cell: str, where: str, utc_offset: timezone | None) -> datetime:
    try:
        time = datetime.fromisoformat(cell.strip())
    except ValueError:
        raise InvalidValueError(
            f"{where}: the time is not in ISO 8601 form.", hint="For example 2026-01-31T14:00."
        ) from None
    if time.tzinfo is not None:
        return time
    if utc_offset is None:
        raise InvalidValueError(
            "The times of the file have no UTC offset.", hint="State the offset of the file."
        )
    return time.replace(tzinfo=utc_offset)


def _regular(samples: list[tuple[datetime, float | None]]) -> CsvSamples:
    if len(samples) < 2:
        raise InvalidValueError("The file needs at least two samples.")
    start = samples[0][0]
    steps = [b[0] - a[0] for a, b in zip(samples, samples[1:], strict=False)]
    interval = min(steps)
    if interval < MINUTE or interval % MINUTE:
        raise InvalidValueError("The times must increase by whole minutes.")
    if any(step % interval for step in steps):
        raise InvalidValueError(
            "The samples are not evenly spaced.",
            hint="Months have different lengths, so monthly values cannot be a series.",
        )
    count = (samples[-1][0] - start) // interval + 1
    if count > MAX_SAMPLES:
        raise InvalidValueError(f"The period has more than {MAX_SAMPLES} samples.")
    values: list[float | None] = [None] * count
    for time, value in samples:
        values[(time - start) // interval] = value
    return CsvSamples(start, interval // MINUTE, tuple(values), count - len(samples))


def _number(text: str, where: str) -> float:
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        raise InvalidValueError(f"{where}: '{text.strip()[:30]}' is not a number.")
    if abs(value) > MAX_SAMPLE_MAGNITUDE:
        raise InvalidValueError(f"{where}: '{text.strip()[:30]}' is too large to be a value.")
    return value
