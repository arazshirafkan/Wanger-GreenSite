"""Original climate files and the record of what an import did with them."""

import base64
import binascii
import hashlib
import zlib
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from wanger_greensite.domain.entities import ClimateSeries, ClimateVariable
from wanger_greensite.domain.errors import InvalidRecordError, InvalidValueError
from wanger_greensite.domain.quantities import Quantity, Unit

MAX_FILE_BYTES = 5_000_000


@dataclass(frozen=True, slots=True)
class SourceFile:
    """The exact bytes of a file, compressed, and their SHA-256."""

    id: str
    project_id: str
    sha256: str
    size_bytes: int
    # zlib, then Base64, because records are stored as JSON.
    content: str
    created_at: datetime

    def __post_init__(self) -> None:
        if not 0 < self.size_bytes <= MAX_FILE_BYTES:
            raise InvalidValueError(f"A file needs between 1 and {MAX_FILE_BYTES} bytes.")

    @classmethod
    def of(cls, file_id: str, project_id: str, data: bytes, created_at: datetime) -> "SourceFile":
        return cls(
            file_id,
            project_id,
            hashlib.sha256(data).hexdigest(),
            len(data),
            base64.b64encode(zlib.compress(data, 6)).decode(),
            created_at,
        )

    def data(self) -> bytes:
        """Return the original bytes, or refuse if they are not intact."""
        try:
            # Never unpack more than the stated size.
            data = zlib.decompressobj().decompress(
                base64.b64decode(self.content, validate=True), self.size_bytes + 1
            )
        except (binascii.Error, ValueError, zlib.error):
            data = b""
        if len(data) != self.size_bytes or hashlib.sha256(data).hexdigest() != self.sha256:
            raise InvalidRecordError("The stored file is damaged: its checksum does not match.")
        return data


class FileFormat(StrEnum):
    EPW = "epw"
    CSV = "csv"


class FindingCode(StrEnum):
    MISSING_SAMPLES = "missing_samples"
    ABSENT_TIMES = "absent_times"
    IMPLAUSIBLE_VALUES = "implausible_values"
    CONSTANT_SERIES = "constant_series"
    TIME_ZONE_MISMATCH = "time_zone_mismatch"
    TYPICAL_YEAR = "typical_year"
    LEGACY_ENCODING = "legacy_encoding"
    REPEATED_FILE = "repeated_file"
    REPEATED_SERIES = "repeated_series"


@dataclass(frozen=True, slots=True)
class ImportFinding:
    code: FindingCode
    explanation: str
    # Name of the series, or None for the whole file.
    series: str | None = None


@dataclass(frozen=True, slots=True)
class ImportedSeries:
    series_id: str
    variable: ClimateVariable
    # Where in the file the samples come from.
    source_column: str
    samples: int
    missing: int


@dataclass(frozen=True, slots=True)
class ClimateImport:
    """The audit record of one import. It is never changed."""

    id: str
    site_id: str
    file_id: str
    sha256: str
    size_bytes: int
    format: FileFormat
    encoding: str
    software: str
    created_at: datetime
    rows_read: int
    series: tuple[ImportedSeries, ...]
    findings: tuple[ImportFinding, ...]
    # Choices of the person who imported the file, for repeating the import.
    options: tuple[str, ...] = ()
    file_name: str | None = None


# Fixed limits for one-minute values: WMO, "Guidelines on Quality Control Procedures for Data
# from Automatic Weather Stations", CBS/OPAG-IOS/ET AWS-3/Doc. 4(1), 2004, section II a.
# Humidity and direction are limited by their definition, so a series cannot exceed them.
_PLAUSIBLE: dict[ClimateVariable, tuple[Unit, float, float]] = {
    ClimateVariable.AIR_TEMPERATURE: (Unit.CELSIUS, -80, 60),
    ClimateVariable.DEW_POINT_TEMPERATURE: (Unit.CELSIUS, -80, 35),
    ClimateVariable.WIND_SPEED: (Unit.METRE_PER_SECOND, 0, 75),
    ClimateVariable.SOLAR_IRRADIANCE: (Unit.WATT_PER_SQUARE_METRE, 0, 1600),
    ClimateVariable.DIRECT_NORMAL_IRRADIANCE: (Unit.WATT_PER_SQUARE_METRE, 0, 1600),
    ClimateVariable.DIFFUSE_HORIZONTAL_IRRADIANCE: (Unit.WATT_PER_SQUARE_METRE, 0, 1600),
}
_MAX_RAIN_MM_PER_MINUTE = 40
_OFTEN_ZERO = (
    ClimateVariable.PRECIPITATION,
    ClimateVariable.SOLAR_IRRADIANCE,
    ClimateVariable.DIRECT_NORMAL_IRRADIANCE,
    ClimateVariable.DIFFUSE_HORIZONTAL_IRRADIANCE,
)


def plausible_range(series: ClimateSeries) -> tuple[Unit, float, float] | None:
    if series.variable is ClimateVariable.PRECIPITATION:
        return Unit.MILLIMETRE, 0, _MAX_RAIN_MM_PER_MINUTE * series.interval_minutes
    return _PLAUSIBLE.get(series.variable)


def implausible_count(series: ClimateSeries) -> int:
    """Count samples outside the fixed limits. A sample within them can still be wrong."""
    limits = plausible_range(series)
    if limits is None:
        return 0
    unit, low, high = limits
    values = (Quantity(v, series.unit).to(unit).magnitude for v in series.present_values)
    return sum(not low <= v <= high for v in values)


def longest_constant_run(series: ClimateSeries) -> int:
    """Return the length of the longest stretch of equal samples without a gap.

    Zero radiation at night and days without rain are normal, so they do not count.
    """
    ignored = 0.0 if series.variable in _OFTEN_ZERO else None
    longest = run = 0
    last: float | None = None
    for value in series.values:
        run = 0 if value is None or value == ignored else run + 1 if value == last else 1
        longest, last = max(longest, run), value
    return longest


def longest_gap(series: ClimateSeries) -> int:
    longest = run = 0
    for value in series.values:
        run = run + 1 if value is None else 0
        longest = max(longest, run)
    return longest
