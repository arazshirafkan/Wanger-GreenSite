"""The documentation must match the code."""

import json
import re
import shlex
from pathlib import Path

import pytest

from wanger_greensite.adapters.geospatial import PyprojGeospatialProcessor
from wanger_greensite.bootstrap import installed_engines
from wanger_greensite.domain.analysis import UncertaintySource
from wanger_greensite.interfaces.cli import _parser

ROOT = Path(__file__).parents[2]
DOCUMENTS = sorted([*ROOT.glob("*.md"), *ROOT.glob("docs/**/*.md"), *ROOT.glob("validation/*.md")])


def read(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


@pytest.mark.parametrize("path", DOCUMENTS, ids=lambda p: str(p.relative_to(ROOT)))
def test_links_and_named_files_exist(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    for target in re.findall(r"\]\(([^)#\s]+)", text):
        if "://" not in target:
            assert (path.parent / target).exists(), target
    names = re.findall(r"`((?:docs|src|tests|examples|scripts|validation)/[\w./-]+)`", text)
    for name in names:
        assert (ROOT / name).exists(), name


def test_every_method_is_documented_and_complete() -> None:
    text = read("docs/ANALYSIS_METHODS.md")
    for engine in installed_engines(PyprojGeospatialProcessor()):
        method = engine.method
        # The version of an external engine depends on the installation.
        assert f"## {method.id} {method.version.split(' (')[0]}\n" in text, method.id
        assert {s.source for s in method.uncertainty_budget} == set(UncertaintySource), method.id
        assert method.required_inputs and method.outputs and method.limitations, method.id
        assert method.preconditions and method.uncertainty_note and method.units, method.id
        assert method.supported_geometry and method.supported_crs, method.id


def test_every_endpoint_is_documented() -> None:
    documented = set()
    for methods, path in re.findall(r"^\| ([A-Z, ]+) \| `(/[^`]+)` \|", read("docs/API.md"), re.M):
        documented |= {(method, path) for method in methods.split(", ")}
    contract = json.loads(read("docs/openapi.json"))
    actual = {
        (method.upper(), path.removeprefix("/api/v1"))
        for path, operations in contract["paths"].items()
        for method in operations
    }
    assert documented == actual


def test_documented_commands_are_accepted() -> None:
    commands = []
    for path in DOCUMENTS:
        for block in re.findall(r"```bash\n(.*?)```", path.read_text(encoding="utf-8"), re.S):
            for line in block.replace("\\\n", " ").splitlines():
                if line.startswith("uv run greensite "):
                    commands.append(shlex.split(line, comments=True)[3:])
    assert len(commands) > 15
    for command in commands:
        _parser().parse_args(command)  # exits if an argument is not valid


def test_acceptance_names_existing_tests() -> None:
    tests = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "tests").rglob("test_*.py"))
    files = {p.name for p in (ROOT / "tests").rglob("test_*.py")}
    for name in re.findall(r"`(test_\w+(?:\.py)?)`", read("docs/release/ACCEPTANCE.md")):
        assert name in files or f"def {name}(" in tests, name
