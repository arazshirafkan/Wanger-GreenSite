"""Every text of the web interface has a Persian translation."""

import ast
import json
import re
import time
from pathlib import Path

import pytest

import wanger_greensite
from wanger_greensite.adapters.geospatial import PyprojGeospatialProcessor
from wanger_greensite.analysis.registry import UNSUPPORTED_ANALYSES
from wanger_greensite.bootstrap import installed_engines
from wanger_greensite.interfaces import web
from wanger_greensite.reporting import persian

WEB = Path(web.__file__).parent
STRING = r'"((?:[^"\\]|\\.)*)"'


def template_key(source: str, start: int) -> str:
    """Return the key of a tagged template: every ${...} becomes {0}, {1}, ..."""
    key, count, at = "", 0, start
    while source[at] != "`":
        if source.startswith("${", at):
            depth, at = 1, at + 2
            while depth:
                depth += {"{": 1, "}": -1}.get(source[at], 0)
                at += 1
            key += f"{{{count}}}"
            count += 1
        else:
            key += source[at]
            at += 1
    return key


def used_texts() -> set[str]:
    found = set(re.findall(r'data-text="([^"]*)"', (WEB / "index.html").read_text("utf-8")))
    for path in WEB.glob("*.js"):
        if path.name in ("fa.js", "language.js"):
            continue
        source = path.read_text("utf-8")
        found |= {json.loads(f'"{m[1]}"') for m in re.finditer(rf"\bt\({STRING}", source)}
        found |= {template_key(source, m.end()) for m in re.finditer(r"\bt`", source)}
    return found


def translations() -> dict[str, str]:
    pairs = re.findall(rf"^  {STRING}:\s+{STRING},$", (WEB / "fa.js").read_text("utf-8"), re.M)
    texts = {json.loads(f'"{key}"'): json.loads(f'"{text}"') for key, text in pairs}
    assert len(texts) == len(pairs), "A text is translated twice."
    return texts


def test_every_text_is_translated_with_the_same_places() -> None:
    known = translations()
    used = used_texts()
    assert len(used) > 300
    assert used - known.keys() == set()
    for key, text in known.items():
        assert sorted(re.findall(r"\{\d\}", key)) == sorted(re.findall(r"\{\d\}", text)), key
        assert text.strip(), key


def test_codes_and_methods_of_the_server_are_translated() -> None:
    schemas = json.loads(Path("docs/openapi.json").read_text("utf-8"))["components"]["schemas"]
    needed = {
        code
        for name, schema in schemas.items()
        if name != "Unit"
        for code in schema.get("enum", ())
    }
    needed |= set(UNSUPPORTED_ANALYSES)
    for engine in installed_engines(PyprojGeospatialProcessor()):
        needed |= {engine.method.id, engine.method.name}
        needed |= {output.indicator for output in engine.method.outputs}
    assert [code for code in sorted(needed) if persian.code(code) is None] == []


# Texts that no person reads in Persian: log lines, stored processing steps, and names.
NOT_SHOWN = {
    "Hourly values of a typical year, dated with a nominal year",
    "{0}. Mean of the 24 hourly values from 01:00 to 24:00 of each day",
    "DATA PERIODS",
    "EPSG dataset",
    "Analysis method %s failed",
    "Read column '{0}' of a CSV file",
    "{0}. SHA-256 of the file: {1}",
    "EPW field N{0}",
    ". {0} absent times became missing samples",
    "wanger-greensite {0}",
    "Read from an EPW file. Source stated there: {0}",
    # Log lines and versions.
    "Two engines have the same method id.",
    "{0} returned the undeclared {1}",
    "{0} returned {1} in {2}",
    "{0} would replace results of GreenSite.",
    "pvlib {0}",
    "pvlib not installed",
    # Shown in the API documentation only.
    "Invented for a test or an example. A record with a synthetic source is always marked.",
    # Parts of longer texts, which are translated as a whole.
    "The sun stays below the horizon",
    "The sun stays above the horizon",
    "No {0}. {1} {2} solar noon.",
    "has no stated classification",
    "is assumed",
    "Have a licensed surveyor confirm the boundary. ",
}


def server_texts() -> set[str]:
    """Return the texts with several words in the source. An inserted value becomes {n}."""
    found: set[str] = set()
    root = Path(wanger_greensite.__file__).parent
    for path in root.rglob("*.py"):
        name = path.relative_to(root).as_posix()
        if name.startswith("infrastructure/") or name in (
            "interfaces/api.py",
            "interfaces/cli.py",
            "interfaces/demo.py",
            "reporting/markdown.py",
        ):
            continue
        skipped: set[int] = set()
        tree = ast.parse(path.read_text("utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef) and node.body:
                skipped.add(id(getattr(node.body[0], "value", None)))
            if isinstance(node, ast.keyword) and name in (
                "interfaces/schemas.py",
                "interfaces/views.py",
            ):
                skipped |= {id(node.value)} if node.arg in ("description", "pattern") else set()
            if isinstance(node, ast.JoinedStr):
                skipped |= {id(part) for part in ast.walk(node) if part is not node}
        for node in ast.walk(tree):
            text = ""
            if id(node) in skipped:
                continue
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                text = node.value
            elif isinstance(node, ast.JoinedStr):
                count = 0
                for part in node.values:
                    if isinstance(part, ast.Constant):
                        text += str(part.value)
                    else:
                        text += f"{{{count}}}"
                        count += 1
            if re.search(r"[A-Za-z]{2,} [a-zA-Z{(]", text):
                found.add(text)
    return found


def catalogue() -> dict[str, dict[str, str]]:
    texts: dict[str, dict[str, str]] = json.loads(
        Path(persian.__file__).with_name("fa.json").read_text("utf-8")
    )
    return texts


def test_every_text_of_the_server_is_translated() -> None:
    texts = catalogue()["texts"]
    found = server_texts()
    assert len(found) > 400
    assert found - texts.keys() - NOT_SHOWN == set()
    assert NOT_SHOWN <= found
    for group in ("texts", "report"):
        for text, translation in catalogue()[group].items():
            places = sorted(re.findall(r"\{(\d)\*?\}", translation))
            assert sorted(re.findall(r"\{(\d)\}", text)) == places, text


def visible(text: str) -> str:
    return re.sub("[\u2066-\u2069]", "", text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Observation supplied.", "مشاهده موجود است."),
        ("Boundary revision 3", "بازنگری 3 مرز"),
        ("climate_series: Observation supplied.", "سری اقلیمی: مشاهده موجود است."),
        ("Boundary revision 1 is synthetic, not real site data.", "بازنگری 1 مرز ساختگی است"),
        # A name keeps its wording, even if it is also a code or a sentence.
        ("Scenario 'survey' has no results.", "گزینهٔ «survey» نتیجه‌ای ندارد."),
        (
            "Two elevation values disagree: 1 m and 2 m. At least one uncertainty is not stated.",
            "2 m. دست‌کم یک عدم قطعیت ذکر نشده است.",
        ),
        (
            "Verify this high-impact assumption (unreviewed, confidence low): Level. Really.",
            "(بررسی‌نشده، اطمینان کم): Level. Really.",
        ),
        # An unknown sentence stays, and the others are still translated.
        ("A new sentence. The boundary has changed.", "A new sentence. مرز تغییر کرده است."),
        ("Nothing known here", "Nothing known here"),
        ("", ""),
    ],
)
def test_texts_with_inserted_values(text: str, expected: str) -> None:
    assert expected in visible(persian.translate(text))


def test_long_texts_are_translated_quickly() -> None:
    name = "' has more floor area than '" * 2000 + ". a: " * 500
    start = time.perf_counter()
    assert name[:20] in persian.translate(f"Scenario '{name}' has no results.")
    assert time.perf_counter() - start < 5


def test_every_method_text_is_shown_in_persian() -> None:
    """Also those that the search in the source misses, such as "Years 1901 to 2099."."""
    for engine in installed_engines(PyprojGeospatialProcessor()):
        m = engine.method
        texts = [m.description, m.applicability, m.validation_note, m.uncertainty_note, m.units]
        texts += [*m.limitations, *m.preconditions, *m.error_conditions]
        texts += [*(o.description for o in m.outputs), m.supported_geometry, m.supported_crs]
        texts += [s.explanation for s in m.uncertainty_budget]
        for text in texts:
            assert re.search("[\u0600-\u06ff]", persian.translate(text)), text
