"""Check of text that comes from outside."""

from typing import Any


def require_storable_text(body: Any) -> Any:
    """Reject lone surrogates and null characters, which databases cannot store."""
    pending = [body]
    while pending:
        item = pending.pop()
        if isinstance(item, str):
            try:
                item.encode()
            except UnicodeEncodeError as error:
                raise ValueError("Text contains invalid Unicode.") from error
            if "\0" in item:
                raise ValueError("Text contains a null character.")
        elif isinstance(item, dict):
            pending.extend(item.keys())
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
    return body
