"""Command line entry point. Every command uses the same services as the API."""

import argparse
import base64
import json
import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import date, datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError
from sqlalchemy.engine import make_url

from wanger_greensite import __version__
from wanger_greensite.domain.errors import DomainError, InvalidValueError
from wanger_greensite.infrastructure.settings import Settings, load_settings

MAX_IMPORT_BYTES = 50_000_000
RECORD_KINDS = ("observation", "assumption", "climate-series", "scenario", "decision")
_PARAMETER = re.compile(r"(\w+)=([-+0-9.eE]+?)\s*(m|mm|cm|km|ft|deg|count)?")

type Options = argparse.Namespace
type Command = Callable[[Any, Options], object]


def main(arguments: list[str] | None = None) -> int:
    options = _parser().parse_args(arguments)
    try:
        settings = load_settings()
        if options.database:
            settings = replace(settings, database_url=f"sqlite:///{options.database}")
        return int(options.run(settings, options) or 0)
    except DomainError as error:
        print(f"Error: {error.message}", file=sys.stderr)
        if error.hint:
            print(f"Hint: {error.hint}", file=sys.stderr)
    except ValidationError as error:
        print("Error: the input is not valid.", file=sys.stderr)
        for e in error.errors(include_input=False, include_url=False)[:10]:
            print(f"  {'.'.join(map(str, e['loc']))}: {e['msg']}", file=sys.stderr)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
    return 1


# Input


def _database_file(settings: Settings) -> Path | None:
    url = make_url(settings.database_url)
    return Path(str(url.database)) if url.get_backend_name() == "sqlite" and url.database else None


def _with_services(command: Command) -> Callable[[Settings, Options], int]:
    def run(settings: Settings, options: Options) -> int:
        from wanger_greensite.bootstrap import build_services

        path = _database_file(settings)
        # A mistyped path must not silently start an empty database.
        if path is not None and not path.exists():
            raise InvalidValueError(
                f"There is no database at {path}.", hint="Create it with 'greensite init'."
            )
        services = build_services(settings)
        try:
            result = command(services, options)
        finally:
            services.engine.dispose()
        if result is not None:
            _print(result)
        return 0

    return run


def _read_json(path: Path) -> Any:
    if path.stat().st_size > MAX_IMPORT_BYTES:
        raise InvalidValueError(f"The file is larger than {MAX_IMPORT_BYTES:,} bytes.")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError, RecursionError) as error:
        raise InvalidValueError(f"{path} does not contain valid JSON.") from error


def _parameter(text: str) -> dict[str, Any]:
    match = _PARAMETER.fullmatch(text.strip())
    if match is None:
        raise InvalidValueError(
            f"'{text}' is not a parameter.", hint="Write for example building_length=20m."
        )
    unit = match[3] or ("count" if match[1] == "floor_count" else None)
    if unit is None:
        raise InvalidValueError(f"{match[1]} needs a unit, for example m or deg.")
    return {"name": match[1], "value": {"magnitude": float(match[2]), "unit": unit}}


# Output


def _print(value: object) -> None:
    from wanger_greensite.shared.serialization import to_jsonable

    shown = value if isinstance(value, dict | list) else to_jsonable(value)
    print(json.dumps(shown, indent=2, ensure_ascii=False))


def _write(path: Path, content: str | bytes, *, force: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("wb" if force else "xb") as file:
            file.write(content if isinstance(content, bytes) else content.encode())
    except FileExistsError as error:
        raise InvalidValueError(
            f"{path} already exists.", hint="Add --force to replace it."
        ) from error
    print(f"Wrote {path}.")


def _brief(items: Sequence[Any], *names: str) -> list[dict[str, Any]]:
    from wanger_greensite.shared.serialization import to_jsonable

    return [{n: v for n, v in to_jsonable(i).items() if n in names} for i in items]


# Commands


def _init(settings: Settings, _: Options) -> int:
    from wanger_greensite.infrastructure.database import create_engine, migrate

    engine = create_engine(settings.database_url)
    migrate(engine)
    engine.dispose()
    path = _database_file(settings)
    print(f"The database is ready{f': {path}' if path else ''}.")
    return 0


def _serve(settings: Settings, options: Options) -> int:
    import uvicorn

    from wanger_greensite.interfaces.api import create_app

    # Loopback only: the API has no authentication.
    uvicorn.run(create_app(settings), host="127.0.0.1", port=options.port)
    return 0


def _demo(_: Settings, options: Options) -> int:
    from wanger_greensite.bootstrap import build_services
    from wanger_greensite.interfaces.demo import create_demo
    from wanger_greensite.reporting.markdown import render_markdown
    from wanger_greensite.shared.serialization import to_jsonable

    services = build_services(Settings(database_url="sqlite://"))
    report = services.reports.site_report(create_demo(services))
    options.output.mkdir(parents=True, exist_ok=True)
    (options.output / "demo-report.md").write_text(render_markdown(report), encoding="utf-8")
    text = json.dumps(to_jsonable(report), indent=2, ensure_ascii=False)
    (options.output / "demo-report.json").write_text(text, encoding="utf-8")
    print(f"Wrote demo-report.md and demo-report.json to {options.output} (synthetic data).")
    return 0


def _create_project(s: Any, o: Options) -> object:
    from wanger_greensite.interfaces.schemas import ProjectCreate

    values = {"name": o.name, "description": o.description, "country": o.country}
    return s.projects.create(ProjectCreate.model_validate(values).fields())


def _list_projects(s: Any, o: Options) -> object:
    page = s.projects.list_projects(limit=o.limit, offset=o.offset)
    for record in page.invalid_records:
        print(f"Invalid project {record.id}: {record.reason}", file=sys.stderr)
    return _brief(page.items, "id", "name", "status", "version")


def _delete_project(s: Any, o: Options) -> None:
    s.projects.delete(o.project_id, o.confirm_name)
    print("The project and all of its records are deleted.")


def _export(s: Any, o: Options) -> None:
    from wanger_greensite.shared.serialization import to_jsonable

    document = to_jsonable(s.transfer.export_project(o.project_id))
    _write(o.output, json.dumps(document, indent=2, ensure_ascii=False), force=o.force)
    if document["invalid_records"]:
        count = len(document["invalid_records"])
        print(f"Warning: the export contains {count} invalid records.", file=sys.stderr)


def _import(s: Any, o: Options) -> object:
    from wanger_greensite.interfaces.schemas import read_export

    return s.transfer.import_project(read_export(_read_json(o.file)))


def _add_site(s: Any, o: Options) -> object:
    from wanger_greensite.interfaces.schemas import SiteCreate

    values: dict[str, Any] = {"name": o.name, "time_zone": o.time_zone}
    if o.location:
        values["location"] = dict(zip(("latitude", "longitude"), o.location, strict=True))
        values["location_classification"] = o.classification
        values["location_evidence_ids"] = o.evidence
        values["location_synthetic"] = o.synthetic
    return s.sites.register(o.project_id, SiteCreate.model_validate(values).fields())


def _list_sites(s: Any, o: Options) -> object:
    page = s.sites.list_sites(o.project_id, limit=o.limit, offset=o.offset)
    for record in page.invalid_records:
        print(f"Invalid site {record.id}: {record.reason}", file=sys.stderr)
    return _brief(page.items, "id", "name", "time_zone", "version")


def _import_boundary(s: Any, o: Options) -> object:
    from wanger_greensite.interfaces.schemas import BoundaryCreate, read_boundary

    values = {
        "geojson": _read_json(o.file),
        "crs": o.crs,
        "classification": o.classification,
        "evidence_ids": o.evidence,
        "synthetic": o.synthetic,
    }
    if o.position_uncertainty is not None:
        width = {"magnitude": o.position_uncertainty, "unit": "m"}
        values["position_uncertainty"] = {"kind": "standard", "value": width}
    body = BoundaryCreate.model_validate(values)
    boundary = s.sites.set_boundary(
        o.site_id,
        *read_boundary(body),
        body.classification,
        body.evidence_ids,
        body.position_uncertainty,
        body.synthetic,
    )
    shown = ("id", "revision", "crs", "classification", "synthetic", "verification")
    return _brief([boundary], *shown)[0]


def _export_boundary(s: Any, o: Options) -> None:
    from wanger_greensite.adapters.geojson import boundary_feature

    feature = boundary_feature(*s.sites.boundary_in_wgs84(o.site_id, o.accept_accuracy))
    _write(o.output, json.dumps(feature, indent=2), force=o.force)


def _import_climate(s: Any, o: Options, body: Any) -> object:
    stored = s.climate_files.store(o.site_id, body.read(), allow_repeated=body.allow_repeated)
    for finding in stored.record.findings:
        about = f"{finding.series}: " if finding.series else ""
        print(f"Note: {about}{finding.explanation}", file=sys.stderr)
    shown = ("id", "name", "start", "interval_minutes", "classification", "synthetic")
    return {"import_id": stored.record.id, "series": _brief(stored.series, *shown)}


def _climate_values(o: Options) -> dict[str, Any]:
    return {
        "content_base64": base64.b64encode(o.file.read_bytes()).decode(),
        "file_name": o.file.name,
        "allow_repeated": o.allow_repeated,
        "classification": o.classification,
        "evidence_ids": o.evidence,
        "synthetic": o.synthetic,
    }


def _export_climate_file(s: Any, o: Options) -> None:
    _, data = s.climate_files.original(o.import_id)
    _write(o.output, data, force=o.force)


def _list_imports(s: Any, o: Options) -> object:
    from wanger_greensite.shared.serialization import to_jsonable

    page = s.climate_files.list_imports(o.site_id, limit=o.limit, offset=o.offset)
    return to_jsonable(page.items)


def _import_epw(s: Any, o: Options) -> object:
    from wanger_greensite.interfaces.schemas import EpwImport

    values = {
        **_climate_values(o),
        "daily_means": o.daily_means,
        "nominal_year": o.nominal_year,
    }
    if o.variable:
        values["variables"] = o.variable
    return _import_climate(s, o, EpwImport.model_validate(values))


def _import_csv(s: Any, o: Options) -> object:
    from wanger_greensite.interfaces.schemas import CsvImport

    body = CsvImport.model_validate(
        {
            **_climate_values(o),
            "time_column": o.time_column,
            "value_column": o.value_column,
            "utc_offset": o.utc_offset,
            "name": o.name,
            "variable": o.variable,
            "statistic": o.statistic,
            "unit": o.unit,
            "measurement_location": o.measured_at,
        }
    )
    return _import_climate(s, o, body)


def _add_evidence(s: Any, o: Options) -> object:
    from wanger_greensite.interfaces.schemas import EvidenceCreate

    values: dict[str, Any] = _read_json(o.file) if o.file else {}
    given = {
        "source_name": o.source,
        "evidence_type": o.type,
        "provider": o.provider,
        "reference": o.reference,
        "synthetic": o.synthetic,
        "license": {"terms": o.license} if o.license else None,
    }
    values |= {k: v for k, v in given.items() if v is not None}
    body = EvidenceCreate.model_validate(values)
    return s.projects.register_evidence(o.project_id, body.fields())


def _create_scenario(s: Any, o: Options) -> object:
    from wanger_greensite.interfaces.schemas import ScenarioCreate

    parameters = [{**_parameter(p), "reason": o.reason} for p in o.parameter]
    body = ScenarioCreate.model_validate(
        {"name": o.name, "parameters": parameters, "synthetic": o.synthetic}
    )
    return s.sites.create_scenario(o.site_id, body.fields())


def _add_record(s: Any, o: Options) -> object:
    from wanger_greensite.interfaces import schemas

    actions: dict[str, tuple[type[schemas.RequestModel], Callable[..., object]]] = {
        "observation": (schemas.ObservationCreate, s.sites.register_observation),
        "assumption": (schemas.AssumptionCreate, s.sites.register_assumption),
        "climate-series": (schemas.ClimateSeriesCreate, s.sites.register_climate_series),
        "scenario": (schemas.ScenarioCreate, s.sites.create_scenario),
        "decision": (schemas.DecisionCreate, s.projects.record_decision),
    }
    schema, action = actions[o.kind]
    return action(o.owner_id, schema.model_validate(_read_json(o.file)).fields())


def _analyse(s: Any, o: Options) -> object:
    from wanger_greensite.domain.analysis import AnalysisParameters
    from wanger_greensite.domain.quantities import Quantity, Unit

    def base(value: float | None) -> Quantity | None:
        return None if value is None else Quantity(value, Unit.CELSIUS)

    aware = o.instant is not None and o.instant.utcoffset() is not None
    run = s.analysis.run(
        o.site_id,
        method_ids=o.method,
        scenario_id=o.scenario,
        parameters=AnalysisParameters(
            o.instant if aware else None, o.date, base(o.heating_base), base(o.cooling_base)
        ),
        local_instant=None if aware else o.instant,
    )
    print(f"Run {run.id}: {run.status}")
    for execution in run.executions:
        print(f"  {execution.method_id}: {execution.status}, {len(execution.results)} results")
        for blocker in execution.blockers:
            print(f"    {blocker.explanation}")
    if run.contains_synthetic_data:
        print("This run used SYNTHETIC data.")
    return None


def _show_run(s: Any, o: Options) -> object:
    return s.analysis.get(o.run_id)


def _history(s: Any, o: Options) -> None:
    for h in s.analysis.history(o.site_id):
        subject = h.scenario_id or "site"
        print(
            f"{h.executed_at.isoformat(timespec='seconds')}  {h.run_id}  {subject}  "
            f"{h.method_id}  {h.status}  {h.currency}"
        )
        for reason in h.reasons:
            print(f"    {reason}")


def _compare(s: Any, o: Options) -> object:
    from wanger_greensite.domain.comparison import Criterion
    from wanger_greensite.interfaces.schemas import CriterionInput

    items = _read_json(o.criteria) if o.criteria else []
    if not isinstance(items, list):
        raise InvalidValueError("The criteria file must contain a list.")
    criteria = [Criterion(**CriterionInput.model_validate(c).fields()) for c in items]
    return s.comparison.compare(o.site_id, o.scenario_id, criteria)


def _report(s: Any, o: Options) -> None:
    from wanger_greensite.reporting.markdown import render_markdown
    from wanger_greensite.shared.serialization import to_jsonable

    report = s.reports.site_report(o.site_id)
    text = (
        render_markdown(report, o.language)
        if o.format == "markdown"
        else json.dumps(to_jsonable(report), indent=2, ensure_ascii=False)
    )
    _write(o.output, text, force=o.force)
    for warning in report.warnings:
        print(f"Warning: {warning}", file=sys.stderr)


# Parser


def _parser() -> argparse.ArgumentParser:
    from wanger_greensite.domain.entities import EvidenceType
    from wanger_greensite.domain.quality import Classification

    parser = argparse.ArgumentParser(
        prog="greensite",
        description="Evidence-driven site feasibility. Decision support, not certification.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument(
        "--database", type=Path, help="SQLite file; the default is data/local/greensite.db"
    )
    groups = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def add(
        parent: Any, name: str, text: str, action: Command, *arguments: str
    ) -> argparse.ArgumentParser:
        command: argparse.ArgumentParser = parent.add_parser(name, help=text, description=text)
        for argument in arguments:
            command.add_argument(argument)
        command.set_defaults(run=_with_services(action))
        return command

    def group(name: str, text: str) -> Any:
        return groups.add_parser(name, help=text, description=text).add_subparsers(
            dest="action", required=True, metavar="ACTION"
        )

    def output(command: argparse.ArgumentParser) -> None:
        command.add_argument("--output", type=Path, required=True)
        command.add_argument("--force", action="store_true", help="replace an existing file")

    def paged(command: argparse.ArgumentParser) -> None:
        command.add_argument("--limit", type=int, default=50)
        command.add_argument("--offset", type=int, default=0)

    def sourced(command: argparse.ArgumentParser) -> None:
        command.add_argument("--classification", choices=list(Classification), default="unknown")
        command.add_argument(
            "--evidence", action="append", default=[], metavar="ID", help="may be repeated"
        )
        command.add_argument(
            "--synthetic", action="store_true", help="invented; implied by a synthetic source"
        )

    for name in ("init", "migrate"):
        text = "create the database, or update its schema"
        groups.add_parser(name, help=text, description=text).set_defaults(run=_init)
    serve = groups.add_parser("serve", help="run the API on this computer only")
    serve.add_argument("--port", type=int, default=8000)
    serve.set_defaults(run=_serve)
    demo = groups.add_parser("demo", help="write example reports from SYNTHETIC data")
    demo.add_argument("--output", type=Path, default=Path("reports/generated"))
    demo.set_defaults(run=_demo)

    project = group("project", "create, list, delete, export, or import projects")
    create = add(project, "create", "create a project", _create_project, "name")
    create.add_argument("--description")
    create.add_argument("--country", help="two-letter ISO 3166-1 code")
    paged(add(project, "list", "list projects", _list_projects))
    delete = add(project, "delete", "delete a project permanently", _delete_project, "project_id")
    delete.add_argument("--confirm-name", required=True, help="the exact project name")
    output(add(project, "export", "write all records as JSON", _export, "project_id"))
    add(project, "import", "import an exported project", _import).add_argument("file", type=Path)

    site = group("site", "add or list sites")
    new_site = add(site, "add", "add a site", _add_site, "project_id", "name")
    new_site.add_argument("--time-zone", help="IANA name, for example Europe/Berlin")
    new_site.add_argument(
        "--location", nargs=2, type=float, metavar=("LATITUDE", "LONGITUDE"), help="WGS 84"
    )
    sourced(new_site)
    paged(add(site, "list", "list the sites of a project", _list_sites, "project_id"))

    boundary = group("boundary", "import or export a site boundary")
    load = add(boundary, "import", "import a GeoJSON boundary", _import_boundary, "site_id")
    load.add_argument("file", type=Path)
    load.add_argument("--crs", help="for example EPSG:4326; stored as unknown if left out")
    load.add_argument(
        "--position-uncertainty",
        type=float,
        metavar="METRES",
        help="standard uncertainty of each coordinate, if the source states it",
    )
    sourced(load)
    save = add(boundary, "export", "write GeoJSON in WGS 84", _export_boundary, "site_id")
    save.add_argument(
        "--accept-accuracy", type=float, metavar="METRES", help="allow a less accurate operation"
    )
    output(save)

    climate = group("climate", "import climate series from a file")
    epw = add(climate, "import-epw", "import an EnergyPlus weather file", _import_epw, "site_id")
    epw.add_argument("file", type=Path)
    epw.add_argument("--variable", action="append", help="may be repeated; five by default")
    epw.add_argument("--nominal-year", type=int, help="labels the hours of a typical year")
    epw.add_argument(
        "--daily-means",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="also store daily mean temperatures, which degree days need",
    )
    epw.add_argument("--allow-repeated", action="store_true", help="store equal series again")
    sourced(epw)
    table = add(climate, "import-csv", "import one column of a table", _import_csv, "site_id")
    table.add_argument("file", type=Path)
    for option, text in (
        ("--time-column", "name of the column with ISO 8601 times"),
        ("--value-column", "name of the column with the samples"),
        ("--name", "name of the new series"),
        ("--variable", "for example air_temperature"),
        ("--statistic", "instantaneous, mean, or total"),
        ("--unit", "for example degC"),
        ("--measured-at", "where the values were measured"),
    ):
        table.add_argument(option, required=True, help=text)
    table.add_argument(
        "--utc-offset", help="if the times state none, for example --utc-offset=+01:00"
    )
    table.add_argument("--allow-repeated", action="store_true", help="store equal series again")
    sourced(table)
    paged(add(climate, "imports", "list the records of imported files", _list_imports, "site_id"))
    text = "write an imported file again, byte by byte"
    output(add(climate, "export-file", text, _export_climate_file, "import_id"))

    evidence = add(groups, "evidence", "register a source of information", _add_evidence)
    evidence.add_argument("project_id")
    evidence.add_argument("--source", help="name of the source")
    evidence.add_argument("--type", choices=list(EvidenceType))
    evidence.add_argument("--provider")
    evidence.add_argument("--reference", help="URL or identifier; it is never opened")
    evidence.add_argument("--license", help="licence terms as stated by the provider")
    evidence.add_argument(
        "--synthetic", action=argparse.BooleanOptionalAction, help="whether the data is invented"
    )
    evidence.add_argument("--file", type=Path, help="JSON with the fields of the API request")

    scenario = add(groups, "scenario", "create a scenario", _create_scenario, "site_id", "name")
    scenario.add_argument(
        "--parameter", action="append", required=True, help="for example building_length=20m"
    )
    scenario.add_argument("--reason", required=True, help="why these values were chosen")
    scenario.add_argument("--synthetic", action="store_true")

    text = "add another record from a JSON file with the fields of the API request"
    record = add(groups, "add", text, _add_record)
    record.add_argument("kind", choices=RECORD_KINDS)
    record.add_argument("owner_id", help="the project for a decision, otherwise the site")
    record.add_argument("file", type=Path)

    analyse = add(groups, "analyse", "run analyses", _analyse, "site_id")
    analyse.add_argument("--scenario", metavar="ID")
    analyse.add_argument("--method", action="append", help="may be repeated; default: all")
    analyse.add_argument(
        "--instant",
        type=datetime.fromisoformat,
        help="ISO 8601; without an offset it is a clock time at the site",
    )
    analyse.add_argument("--date", type=date.fromisoformat, help="for sunrise and sunset")
    analyse.add_argument("--heating-base", type=float, metavar="DEGC")
    analyse.add_argument("--cooling-base", type=float, metavar="DEGC")

    add(groups, "history", "list executions and their validity", _history, "site_id")
    add(groups, "run", "show one analysis run with its results", _show_run, "run_id")
    compare = add(groups, "compare", "compare scenarios; the first is the baseline", _compare)
    compare.add_argument("site_id")
    compare.add_argument("scenario_id", nargs="+")
    compare.add_argument("--criteria", type=Path, help="JSON list of weighted criteria")
    report = add(groups, "report", "write a site report", _report, "site_id")
    report.add_argument("--format", choices=("markdown", "json"), default="markdown")
    report.add_argument(
        "--language", choices=("en", "fa"), default="en", help="of the Markdown report"
    )
    output(report)
    return parser


if __name__ == "__main__":
    sys.exit(main())
