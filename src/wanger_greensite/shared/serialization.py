"""JSON conversion of typed dataclasses, using Pydantic outside the domain."""

from collections.abc import Hashable
from functools import lru_cache
from typing import Any, cast

from pydantic import TypeAdapter


@lru_cache(maxsize=64)
def _adapter(kind: Hashable) -> TypeAdapter[Any]:
    return TypeAdapter(cast(type[Any], kind))


def to_jsonable(value: Any) -> dict[str, Any]:
    result: dict[str, Any] = _adapter(cast(Hashable, type(value))).dump_python(value, mode="json")
    return result


def from_jsonable[T](kind: type[T], data: Any) -> T:
    """Rebuild a dataclass. Its own invariants run again."""
    result: T = _adapter(cast(Hashable, kind)).validate_python(data)
    return result
