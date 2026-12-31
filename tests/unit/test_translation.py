"""Every text of the web interface has a Persian translation."""

import json
import re
from pathlib import Path

from wanger_greensite.analysis.registry import default_engines
from wanger_greensite.interfaces import web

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


def words(code: str) -> str:
    text = code.replace("_", " ").replace("-", " ")
    return text[:1].upper() + text[1:]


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
        words(code)
        for name, schema in schemas.items()
        if name != "Unit"
        for code in schema.get("enum", ())
    }
    for engine in default_engines():
        needed.add(engine.method.name)
        needed |= {words(output.indicator) for output in engine.method.outputs}
    assert needed - translations().keys() == set()
