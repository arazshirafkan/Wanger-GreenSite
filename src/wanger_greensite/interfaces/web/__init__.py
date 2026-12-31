"""The local web interface: static files that use the API and nothing else.

The browser modules contain no calculation of a site value. They load nothing from
other servers, and the content security policy forbids it.
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, RedirectResponse
from starlette.exceptions import HTTPException

from wanger_greensite import reporting

FOLDER = Path(__file__).parent
TYPES = {
    ".html": "text/html",
    ".css": "text/css",
    ".js": "text/javascript",
    ".json": "application/json",
    ".svg": "image/svg+xml",
}
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    # An update of the package must not leave a browser with old and new modules.
    "Cache-Control": "no-cache",
}


def add_web(app: FastAPI) -> None:
    """Serve the interface at /app/ and open it from the root address."""
    files = {file.name: file for file in FOLDER.iterdir() if file.suffix in TYPES}
    files["fa.json"] = Path(reporting.__file__).with_name("fa.json")

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse("/app/")

    @app.get("/app/{name:path}", include_in_schema=False)
    def web_file(name: str) -> FileResponse:
        file = files.get(name or "index.html")
        if file is None:
            raise HTTPException(404)
        return FileResponse(file, media_type=TYPES[file.suffix], headers=HEADERS)
