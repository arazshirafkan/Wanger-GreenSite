"""Rewrites stored documents of schema 2 for schema 3, where *synthetic* is its own marker.

Schema 2 had "synthetic" as one of the classifications, so the real classification of such
a record was not stored. It becomes "unknown"; nothing is guessed. Two cases are certain: a
scenario is always assumed, and a result of an unclassified input is estimated (ADR 0005).
The database migration and the import of old project exports share this module. It works on
plain JSON, so later changes of the entities do not affect it.
"""

import copy
from collections.abc import Iterable
from typing import Any

type Json = dict[str, Any]

SYNTHETIC = "synthetic"


def split_label(record: Json, instead: str = "unknown") -> None:
    record[SYNTHETIC] = record.get("classification") == SYNTHETIC
    if record[SYNTHETIC]:
        record["classification"] = instead


def merge_label(record: Json) -> None:
    if record.pop(SYNTHETIC, False):
        record["classification"] = SYNTHETIC


def split_site(site: Json) -> None:
    site["location_synthetic"] = site.get("location_classification") == SYNTHETIC
    if site["location_synthetic"]:
        site["location_classification"] = "unknown"


def merge_site(site: Json) -> None:
    if site.pop("location_synthetic", False):
        site["location_classification"] = SYNTHETIC


def split_change(change: Json) -> None:
    previous = change.get("previous_values", {})
    if "location_classification" in previous:
        split_site(previous)
        change["fields"] = sorted({*change["fields"], "location_synthetic"})


def merge_change(change: Json) -> None:
    merge_site(change.get("previous_values", {}))
    change["fields"] = [f for f in change["fields"] if f != "location_synthetic"]


def _inputs(run: Json) -> Iterable[Json]:
    for execution in run.get("executions", []):
        yield from execution.get("inputs", [])
        for result in execution.get("results", []):
            yield from result.get("inputs", [])


def split_run(run: Json) -> None:
    for used in _inputs(run):
        split_label(used, "assumed" if used.get("kind") == "scenario" else "unknown")
    for execution in run.get("executions", []):
        for result in execution.get("results", []):
            split_label(result, "estimated")


def merge_run(run: Json) -> None:
    for used in _inputs(run):
        merge_label(used)
    for execution in run.get("executions", []):
        for result in execution.get("results", []):
            merge_label(result)


def upgrade_export(document: Any) -> Any:
    """Return an export of schema 2.0 as schema 3.0, and anything else unchanged."""
    if not isinstance(document, dict) or document.get("schema_version") != "2.0":
        return document
    new = copy.deepcopy(document)
    try:
        for site in new["sites"]:
            split_site(site["site"])
            for name in ("boundaries", "observations", "climate_series"):
                for record in site[name]:
                    split_label(record)
            site["climate_imports"] = []
            for run in site["analysis_runs"]:
                split_run(run)
        new["source_files"] = []
        for change in new["changes"]:
            split_change(change)
    except (KeyError, TypeError, AttributeError) as error:
        raise ValueError("The export does not have the structure of schema 2.0.") from error
    new["schema_version"] = "3.0"
    return new
