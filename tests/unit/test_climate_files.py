"""Reading of climate files. Every file here is SYNTHETIC and written by the test."""

from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import pytest

from wanger_greensite.adapters.climate_files import read_csv_samples, read_epw
from wanger_greensite.domain.entities import ClimateVariable
from wanger_greensite.domain.errors import InvalidValueError

T, RH, WIND, SUN = 6, 8, 21, 13
CET = timezone(timedelta(hours=1))


def epw(
    first: date = date(2025, 1, 1),
    days: int = 2,
    *,
    source: str = "Synthetic",
    years: tuple[int, ...] = (),
    changes: dict[int, dict[int, str]] | None = None,
    periods: str = "1,1",
) -> str:
    lines = [f"LOCATION,Nowhere,-,XXX,{source},000000,51.5,9.0,1.0,100.0"]
    lines += ["DESIGN CONDITIONS,0", "TYPICAL/EXTREME PERIODS,0", "GROUND TEMPERATURES,0"]
    lines += ["HOLIDAYS/DAYLIGHT SAVINGS,No,0,0,0", "COMMENTS 1,Synthetic", "COMMENTS 2,"]
    lines += [f"DATA PERIODS,{periods},Data,Sunday, 1/ 1,12/31"]
    for n in range(days * 24):
        day = first + timedelta(days=n // 24)
        year = years[n // 24] if years else day.year
        row = [str(year), str(day.month), str(day.day), str(n % 24 + 1), "60", "?9"]
        row += ["0"] * 29
        row[T], row[RH], row[WIND], row[SUN] = str(n), "50", "2.5", str(n * 10)
        for column, text in (changes or {}).get(n, {}).items():
            row[column] = text
        lines.append(",".join(row))
    return "\r\n".join(lines) + "\r\n"


def test_epw_times_units_and_daily_means() -> None:
    file = read_epw("\ufeff" + epw())
    assert (file.place, file.source, file.typical_year) == ("Nowhere, XXX", "Synthetic", False)
    assert (file.point.latitude, file.point.longitude) == (51.5, 9.0)
    hourly, daily, _, wind, _, sun = file.series
    # Hour 1 ends at 01:00. Temperature applies then; radiation to the hour before it.
    assert hourly.start == datetime(2025, 1, 1, 1, tzinfo=CET)
    assert sun.start == datetime(2025, 1, 1, 0, tzinfo=CET)
    assert hourly.values[:3] == (0, 1, 2) and sun.values[:3] == (0, 10, 20)
    assert set(wind.values) == {2.5}
    assert (daily.start, daily.interval_minutes) == (datetime(2025, 1, 1, tzinfo=CET), 1440)
    # Means of 0..23 and 24..47.
    assert daily.values == (11.5, 35.5)


def test_epw_missing_values_stay_missing() -> None:
    text = epw(changes={3: {T: "99.9", RH: "999", SUN: "9999"}, 4: {WIND: ""}})
    hourly, daily, humidity, wind, _, sun = read_epw(text).series
    assert [hourly.values[3], humidity.values[3], sun.values[3], wind.values[4]] == [None] * 4
    assert daily.values == (None, 35.5)


def test_epw_optional_columns_and_time_zone() -> None:
    V = ClimateVariable
    names = (V.DEW_POINT_TEMPERATURE, V.PRECIPITATION, V.DIRECT_NORMAL_IRRADIANCE)
    text = epw(
        changes={0: {7: "-3.5", 33: "1.2", 34: "1", 14: "9999", 15: "7"}, 1: {33: "4", 34: "6"}}
    )
    dew, rain, direct, diffuse = read_epw(text, (*names, V.DIFFUSE_HORIZONTAL_IRRADIANCE)).series
    assert (dew.values[0], rain.values[:2]) == (-3.5, (1.2, None))
    assert (direct.values[0], diffuse.values[0]) == (None, 7)
    # The rain of hour 1 fell between 00:00 and 01:00.
    assert rain.start == datetime(2025, 1, 1, tzinfo=CET) and rain.column == "EPW field N33"
    short = "\r\n".join(x[:-12] if x.startswith("2025") else x for x in epw().splitlines())
    assert len(read_epw(short, [V.AIR_TEMPERATURE]).series) == 2
    with pytest.raises(InvalidValueError, match="too few columns"):
        read_epw(short, names)
    assert read_epw(epw()).findings == ()
    (finding,) = read_epw(epw().replace("51.5,9.0,1.0", "51.5,150.0,-8.0")).findings
    assert finding.code == "time_zone_mismatch" and "6.0 hours" in finding.explanation
    # On both sides of the date line, 24 hours apart is the same solar time.
    assert read_epw(epw().replace("51.5,9.0,1.0", "1.5,-157.0,14.0")).findings == ()


def test_typical_year_needs_a_nominal_year() -> None:
    text = epw(years=(2004, 1998))
    with pytest.raises(InvalidValueError, match="different years"):
        read_epw(text)
    file = read_epw(text, [ClimateVariable.WIND_SPEED], nominal_year=2027)
    assert file.typical_year and file.series[0].start.year == 2027
    # From 28 February to 1 March: right in a common year, a gap in a leap year.
    text = epw(date(2025, 2, 28), years=(2004, 1998))
    assert read_epw(text, nominal_year=2027).series[0].start.day == 28
    with pytest.raises(InvalidValueError) as error:
        read_epw(text, nominal_year=2028)
    assert "leap year" in str(error.value.hint)
    assert read_epw(epw(source="TMY3")).typical_year


def test_partial_days_have_no_daily_mean() -> None:
    lines = epw(days=3).splitlines()
    text = "\n".join([*lines[:8], *lines[8 + 5 : -3]])
    daily = read_epw(text).series[1]
    assert daily.start == datetime(2025, 1, 2, tzinfo=CET)
    assert daily.values == (35.5,)


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "not an EPW file"),
        ("time,value\n1,2", "not an EPW file"),
        (epw(periods="1,2"), "hourly data"),
        (epw(periods="2,1"), "one data period"),
        (epw(changes={5: {T: "warm"}}), "Line 14: 'warm'"),
        (epw(changes={5: {T: "nan"}}), "not a number"),
        (epw(changes={5: {3: "25"}}), "hour must be"),
        (epw(changes={5: {1: "13"}}), "date is not valid"),
        (epw(changes={5: {1: "1.5"}}), "whole numbers"),
        (epw(changes={5: {0: "1e300"}}), "too large"),
        (epw().replace(",0,0,0,0,0", "").replace(",0,2.5", ""), "too few columns"),
        (epw(days=1).rsplit("\r\n", 2)[0], "between 24"),
        (epw().replace(",1.0,100.0", ",99,100.0"), "time zone"),
    ],
)
def test_unusable_epw_files_are_refused(text: str, message: str) -> None:
    with pytest.raises(InvalidValueError, match=message):
        read_epw(text)


def test_csv_forms() -> None:
    comma = "time,ignored,T\n2026-01-01T00:00Z,x,1.5\n2026-01-01T01:00Z,x,\n2026-01-01T03:00Z,x,3\n"
    read = read_csv_samples(comma, "time", "T")
    assert read.start == datetime(2026, 1, 1, tzinfo=UTC)
    # An empty cell and an absent time both stay missing.
    assert (read.interval_minutes, read.values, read.added_gaps) == (60, (1.5, None, None, 3), 1)
    semicolon = "\ufeffZeit;T\r\n2026-01-01 00:00;1,5\r\n2026-01-02 00:00;NA\r\n\r\n"
    read = read_csv_samples(semicolon, "Zeit", "T", CET)
    assert (read.start, read.values) == (datetime(2026, 1, 1, tzinfo=CET), (1.5, None))


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ("2026-01-01,1\n2026-02-01,2\n2026-03-01,3", "evenly spaced"),
        ("2026-01-02,1\n2026-01-01,2", "must increase"),
        ("2026-01-01,1\n2026-01-01,2", "must increase"),
        ("2026-01-01T00:00:00,1\n2026-01-01T00:00:30,2", "whole minutes"),
        ("01/02/2026,1\n02/02/2026,2", "ISO 8601"),
        ("2026-01-01,1", "at least two"),
        ("2026-01-01,1\n2026-01-02,inf", "not a number"),
        ("2026-01-01,1\n2026-01-02", "too few columns"),
        ("2000-01-01T00:00,1\n2000-01-01T00:01,1\n2026-01-01T00:00,1", "more than 20000"),
    ],
)
def test_unusable_tables_are_refused(rows: str, message: str) -> None:
    with pytest.raises(InvalidValueError, match=message):
        read_csv_samples(f"time,T\n{rows}\n", "time", "T", CET)


@pytest.mark.parametrize("text", ["", "a,b\n1,2", "time,T,T\n2026-01-01,1,1"])
def test_columns_must_be_clear(text: str) -> None:
    with pytest.raises(InvalidValueError):
        read_csv_samples(text, "time", "T", CET)


def test_csv_times_need_an_offset() -> None:
    parts: Any = ("time,T\n2026-01-01T00:00,1\n2026-01-01T01:00,2", "time", "T")
    with pytest.raises(InvalidValueError, match="no UTC offset"):
        read_csv_samples(*parts)
