"""Command line entry point."""

import argparse
import json
import sys
from pathlib import Path

from wanger_greensite import __version__
from wanger_greensite.infrastructure.settings import Settings, load_settings


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="greensite", description="Wanger GreenSite")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve", help="run the API on this computer only")
    serve.add_argument("--port", type=int, default=8000)
    commands.add_parser("migrate", help="create or update the database schema")
    demo = commands.add_parser("demo", help="write example reports from SYNTHETIC data")
    demo.add_argument("--output", type=Path, default=Path("reports/generated"))
    options = parser.parse_args(arguments)

    if options.command == "serve":
        import uvicorn

        from wanger_greensite.interfaces.api import create_app

        # Loopback only: the API has no authentication.
        uvicorn.run(create_app(), host="127.0.0.1", port=options.port)
    elif options.command == "migrate":
        from wanger_greensite.infrastructure.database import create_engine, migrate

        migrate(create_engine(load_settings().database_url))
        print("The database schema is up to date.")
    else:
        _write_demo(options.output)
    return 0


def _write_demo(output: Path) -> None:
    from wanger_greensite.bootstrap import build_services
    from wanger_greensite.interfaces.demo import create_demo
    from wanger_greensite.reporting.markdown import render_markdown
    from wanger_greensite.shared.serialization import to_jsonable

    services = build_services(Settings(database_url="sqlite://"))
    report = services.reports.site_report(create_demo(services))
    output.mkdir(parents=True, exist_ok=True)
    (output / "demo-report.md").write_text(render_markdown(report), encoding="utf-8")
    text = json.dumps(to_jsonable(report), indent=2, ensure_ascii=False)
    (output / "demo-report.json").write_text(text, encoding="utf-8")
    print(f"Wrote demo-report.md and demo-report.json to {output} (synthetic data).")


if __name__ == "__main__":
    sys.exit(main())
