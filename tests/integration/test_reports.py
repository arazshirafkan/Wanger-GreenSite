import json
import re
from pathlib import Path

import pytest

from wanger_greensite.bootstrap import Services
from wanger_greensite.domain.entities import Site
from wanger_greensite.interfaces.cli import main
from wanger_greensite.interfaces.demo import create_demo
from wanger_greensite.reporting.markdown import render_markdown
from wanger_greensite.reporting.model import SiteReport
from wanger_greensite.shared.serialization import from_jsonable, to_jsonable

SECTIONS = [
    "Project summary",
    "Site summary",
    "Boundary and coordinates",
    "Input inventory",
    "Evidence sources",
    "Data completeness",
    "Analysis methods",
    "Results",
    "Analysis history",
    "Scenario comparison",
    "Assumptions",
    "Uncertainty",
    "Quality flags",
    "Missing information",
    "Limitations",
    "Findings and recommendations",
    "Professional review",
    "Decision history",
    "Generation details",
]


def test_json_report_round_trips_and_traces_every_result(services: Services) -> None:
    report = services.reports.site_report(create_demo(services))
    document = json.loads(json.dumps(to_jsonable(report), allow_nan=False))
    assert from_jsonable(SiteReport, document) == report

    evidence = {e["id"] for e in document["evidence"]}
    methods = {(m["id"], m["version"]) for m in document["methods"]}
    inputs = {document["boundary"]["id"], document["site"]["id"]}
    inputs |= {x["id"] for x in document["climate_series"] + document["scenarios"]}
    results = [r for run in document["runs"] for e in run["executions"] for r in e["results"]]
    assert results
    for result in results:
        assert (result["method_id"], result["method_version"]) in methods
        for source in result["inputs"]:
            assert source["kind"] == "parameter" or source["reference"] in inputs
            assert set(source["evidence_ids"]) <= evidence


def test_markdown_report_has_every_section(services: Services) -> None:
    text = render_markdown(services.reports.site_report(create_demo(services)))
    headings = [line[3:] for line in text.splitlines() if line.startswith("## ")]
    assert headings == [f"{i}. {title}" for i, title in enumerate(SECTIONS, start=1)]
    assert "**SYNTHETIC DATA.**" in text
    assert "**unknown** (incomplete_input)" in text
    assert "not ranked" in text


def test_report_of_an_empty_site_says_unknown(services: Services, site: Site) -> None:
    report = services.reports.site_report(site.id)
    text = render_markdown(report)
    assert not report.contains_synthetic_data
    assert "unknown (not supplied)" in text
    assert "No analysis has been run." in text


def test_user_text_cannot_inject_markup(services: Services, site: Site) -> None:
    hostile = "<script>x</script> | [a](javascript:x) `b`\n# Heading"
    services.sites.update(site.id, {"name": hostile, "location_description": hostile}, 1)
    text = render_markdown(services.reports.site_report(site.id))
    assert "<script" not in text
    assert "\n# Heading" not in text
    assert "\\[a\\](" in text and "\\|" in text


def test_demo_command(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["demo", "--output", str(tmp_path)]) == 0
    assert "synthetic" in capsys.readouterr().out
    assert json.loads((tmp_path / "demo-report.json").read_text())["contains_synthetic_data"]
    assert (tmp_path / "demo-report.md").exists()


def test_migrate_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GREENSITE_DATABASE_URL", f"sqlite:///{tmp_path}/a.db")
    assert main(["migrate"]) == 0
    assert (tmp_path / "a.db").exists()


def test_persian_report_has_the_same_structure_and_values(services: Services) -> None:
    report = services.reports.site_report(create_demo(services))
    english, persian = render_markdown(report), render_markdown(report, "fa")
    # The language of one report does not stay for the next.
    assert render_markdown(report) == english
    persian = re.sub("[\u2066-\u2069]", "", persian)
    first, second = english.split("\n"), persian.split("\n")
    assert len(first) == len(second)
    for before, after in zip(first, second, strict=True):
        marks = r"(?:#+ |- |> |\| )?"
        assert re.match(marks, before)[0] == re.match(marks, after)[0]  # type: ignore[index]
        assert before.count("|") == after.count("|")
        # Records and values of each line are the same.
        assert re.findall(r"`[^`]+`", before) == re.findall(r"`[^`]+`", after)
        if before.startswith("|"):
            numbers = r"(?<![\w.-])-?\d[\d,.]*\d(?![\w.-])"
            assert sorted(re.findall(numbers, before)) == sorted(re.findall(numbers, after))
    assert "دادهٔ ساختگی." in persian
    # The only English sentences left are those that a person wrote.
    written = ("Synthetic", "Slab", "Compact", "Chosen", "No terrain data", "The site is level")
    for sentence in re.findall(r"[A-Z][a-z]+(?: [a-z,]+){2,}", persian):
        assert sentence.startswith(written), sentence


def test_persian_report_does_not_translate_or_trust_user_text(
    services: Services, site: Site
) -> None:
    version = services.sites.get(site.id).version
    services.sites.update(site.id, {"location_description": "survey | <b>x</b>"}, version)
    text = render_markdown(services.reports.site_report(site.id), "fa")
    assert r"survey \| &lt;b>x&lt;/b>" in text
