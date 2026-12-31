"""Import of climate files: the original, its series, and a record of the import."""

from collections.abc import Sequence
from dataclasses import dataclass

from wanger_greensite.application.context import Context, Page, read_page
from wanger_greensite.application.records import Fields, new_climate_series
from wanger_greensite.domain.climate_files import (
    ClimateImport,
    FileFormat,
    FindingCode,
    ImportedSeries,
    ImportFinding,
    SourceFile,
    implausible_count,
    plausible_range,
)
from wanger_greensite.domain.entities import ClimateSeries
from wanger_greensite.domain.errors import ConflictError
from wanger_greensite.ports.persistence import UnitOfWork

# A whole day of hourly values. Fewer equal values are not remarkable.
MIN_CONSTANT_SAMPLES = 24


@dataclass(frozen=True, slots=True)
class ReadFile:
    """What a reader found in a file. ``columns`` belong to ``series`` one by one."""

    data: bytes
    format: FileFormat
    encoding: str
    software: str
    rows_read: int
    series: tuple[Fields, ...]
    columns: tuple[str, ...]
    findings: tuple[ImportFinding, ...] = ()
    options: tuple[str, ...] = ()
    file_name: str | None = None


@dataclass(frozen=True, slots=True)
class ImportOutcome:
    record: ClimateImport
    series: tuple[ClimateSeries, ...]


@dataclass(frozen=True, slots=True)
class ClimateImportService:
    context: Context

    def store(self, site_id: str, file: ReadFile, *, allow_repeated: bool = False) -> ImportOutcome:
        """Store the file, all of its series, and the import record, or nothing."""
        with self.context.unit_of_work(write=True) as uow:
            site = uow.sites.get(site_id)
            present, _ = uow.climate_series.scan(site_id)
            findings = list(file.findings)
            stored = []
            # First check every series, so that a wrong value is reported before a repetition.
            for series in [new_climate_series(uow, self.context, site, f) for f in file.series]:
                twin = next((s for s in present if _same_data(s, series)), None)
                if twin is not None:
                    text = f"The site already has these samples in the series '{twin.name}'."
                    if not allow_repeated:
                        raise ConflictError(
                            text,
                            hint="Nothing was stored. Allow repeated series to import them again.",
                        )
                    findings.append(ImportFinding(FindingCode.REPEATED_SERIES, text, series.name))
                findings += _screen(series)
                uow.climate_series.add(series)
                stored.append(series)
            new = SourceFile.of(
                self.context.new_id(), site.project_id, file.data, self.context.clock()
            )
            original = _stored_file(uow, new)
            if original is None:
                uow.source_files.add(new)
            else:
                text = "This project already holds the same file. It is stored only once."
                findings.append(ImportFinding(FindingCode.REPEATED_FILE, text))
            kept = original or new
            record = ClimateImport(
                id=self.context.new_id(),
                site_id=site_id,
                file_id=kept.id,
                sha256=kept.sha256,
                size_bytes=kept.size_bytes,
                format=file.format,
                encoding=file.encoding,
                software=file.software,
                created_at=self.context.clock(),
                rows_read=file.rows_read,
                series=tuple(
                    ImportedSeries(
                        s.id,
                        s.variable,
                        column,
                        len(s.values),
                        len(s.values) - len(s.present_values),
                    )
                    for s, column in zip(stored, file.columns, strict=True)
                ),
                findings=tuple(findings),
                options=file.options,
                file_name=file.file_name,
            )
            uow.climate_imports.add(record)
            uow.commit()
        return ImportOutcome(record, tuple(stored))

    def list_imports(self, site_id: str, *, limit: int, offset: int) -> Page[ClimateImport]:
        with self.context.unit_of_work() as uow:
            uow.sites.get(site_id)
            return read_page(uow.climate_imports, site_id, limit=limit, offset=offset)

    def original(self, import_id: str) -> tuple[ClimateImport, bytes]:
        """Return the bytes of the imported file after checking them."""
        with self.context.unit_of_work() as uow:
            record = uow.climate_imports.get(import_id)
            return record, uow.source_files.get(record.file_id).data()


def _stored_file(uow: UnitOfWork, new: SourceFile) -> SourceFile | None:
    """Return the same file if a site of the project has it. Import records are small."""
    for site in uow.sites.scan(new.project_id)[0]:
        for record in uow.climate_imports.scan(site.id)[0]:
            if (record.sha256, record.size_bytes) == (new.sha256, new.size_bytes):
                return uow.source_files.get(record.file_id)
    return None


def _same_data(a: ClimateSeries, b: ClimateSeries) -> bool:
    return (a.variable, a.statistic, a.unit, a.start, a.interval_minutes, a.values) == (
        b.variable,
        b.statistic,
        b.unit,
        b.start,
        b.interval_minutes,
        b.values,
    )


def _screen(series: ClimateSeries) -> Sequence[ImportFinding]:
    """Report what deserves a look. Nothing is removed or corrected."""
    findings = []
    present, total = len(series.present_values), len(series.values)
    if present < total:
        text = f"{total - present} of {total} samples are missing. They stay missing."
        findings.append(ImportFinding(FindingCode.MISSING_SAMPLES, text, series.name))
    if count := implausible_count(series):
        limits = plausible_range(series)
        assert limits is not None
        text = (
            f"{count} samples lie outside {limits[1]:g} to {limits[2]:g} {limits[0]}, the fixed "
            "limits of the WMO guidelines. They are stored unchanged."
        )
        findings.append(ImportFinding(FindingCode.IMPLAUSIBLE_VALUES, text, series.name))
    if present >= MIN_CONSTANT_SAMPLES and len(set(series.present_values)) == 1:
        text = (
            f"All samples are {series.present_values[0]:g} {series.unit}. "
            "Check that the file really has this variable."
        )
        findings.append(ImportFinding(FindingCode.CONSTANT_SERIES, text, series.name))
    return findings
