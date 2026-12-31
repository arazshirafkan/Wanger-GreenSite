"""Persian wording of the texts that GreenSite writes itself.

Stored records, the JSON report, and the API stay in English, so there is one wording of
record. This module translates it for reading. ``fa.json`` holds the texts. A template
such as ``Revision {0}`` matches every number; ``{0*}`` in a translation means that the
inserted text is translated too. Everything else that is inserted, such as a name that a
person wrote, is kept as it is. ``interfaces/web/language.js`` applies the same rules.
"""

import json
import re
from functools import cache
from importlib.resources import files

_PLACE = re.compile(r"\{(\d)\}")
_FILL = re.compile(r"\{(\d)(\*?)\}")
_SENTENCES = re.compile(r"(?<=[.:]) (?=\S)")
_CODE = re.compile(r"([a-z]+(?:_[a-z]+)*): (.*)", re.DOTALL)
# A message has a few sentences. Longer runs are not searched as one template.
_MAX_SENTENCES = 6


@cache
def _catalogue() -> dict[str, dict[str, str]]:
    text = files("wanger_greensite.reporting").joinpath("fa.json").read_text("utf-8")
    catalogue: dict[str, dict[str, str]] = json.loads(text)
    return catalogue


@cache
def _templates() -> list[tuple[list[str], list[str], str]]:
    """Return the literal parts, the places, and the translation; most specific first."""
    found = []
    for text, translation in _catalogue()["texts"].items():
        parts = _PLACE.split(text)
        if len(parts) > 1:
            found.append((parts[::2], parts[1::2], translation))
    return sorted(found, key=lambda item: -sum(map(len, item[0])))


def apart(text: object) -> str:
    """Keep inserted text together, in the direction of its own first letter."""
    return f"\u2068{text}\u2069"


def ordered(text: str) -> str:
    """Keep a number with its unit, or a time, in left-to-right order."""
    return f"\u2066{text}\u2069"


def label(text: str, *values: object) -> str:
    """Translate a fixed text of the report itself."""
    translation = _catalogue()["report"][text]
    return _FILL.sub(lambda m: apart(values[int(m[1])]), translation)


def code(text: str) -> str | None:
    """Translate a code such as ``site_area``, or the name of a method."""
    words = text.replace("_", " ").replace("-", " ")
    return _catalogue()["codes"].get(words[:1].upper() + words[1:])


def _match(parts: list[str], text: str) -> list[str] | None:
    """Return the inserted texts. The search is linear, also for long user text."""
    if not text.startswith(parts[0]):
        return None
    values, start = [], len(parts[0])
    for part in parts[1:-1]:
        end = text.find(part, start + 1)
        if end < 0:
            return None
        values.append(text[start:end])
        start = end + len(part)
    end = len(text) - len(parts[-1])
    if end <= start or not text.endswith(parts[-1]):
        return None
    return [*values, text[start:end]]


def _sentence(text: str) -> str | None:
    exact = _catalogue()["texts"].get(text)
    if exact is not None:
        return exact
    for parts, places, translation in _templates():
        values = _match(parts, text)
        if values is not None:
            inserted = dict(zip(places, values, strict=True))

            def fill(match: re.Match[str], inserted: dict[str, str] = inserted) -> str:
                value = inserted[match[1]]
                return _inserted(value) if match[2] else apart(value)

            return _FILL.sub(fill, translation)
    return None


def _inserted(text: str) -> str:
    known = code(text) or _sentence(text)
    if known is not None:
        return known
    parts = text.split(", ")
    if len(parts) > 1 and any(code(part) or _sentence(part) for part in parts):
        return "، ".join(code(part) or _sentence(part) or apart(part) for part in parts)
    return translate(text)


def _split(sentences: list[str], *, all_known: bool) -> str | None:
    """Translate sentence by sentence, with as few sentences per template as possible."""
    done, start = [], 0
    while start < len(sentences):
        for end in range(start + 1, min(len(sentences), start + _MAX_SENTENCES) + 1):
            known = _sentence(" ".join(sentences[start:end]))
            if known is not None:
                break
        else:
            if all_known:
                return None
            end, known = start + 1, apart(sentences[start])
        done.append(known)
        start = end
    return " ".join(done)


def translate(text: str) -> str:
    """Translate a text of the server. A sentence without a translation stays English."""
    exact = _catalogue()["texts"].get(text)
    if exact is not None:
        return exact
    started = _CODE.fullmatch(text)
    if started and (name := code(started[1])):
        return f"{name}: {translate(started[2])}"
    sentences = _SENTENCES.split(text)
    if len(sentences) == 1:
        return _sentence(text) or text
    # A template for the whole text could take a second sentence for an inserted name.
    return (
        _split(sentences, all_known=True)
        or _sentence(text)
        or _split(sentences, all_known=False)
        or text
    )
