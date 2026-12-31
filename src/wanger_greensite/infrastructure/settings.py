"""Runtime configuration from environment variables."""

import os
from dataclasses import dataclass

from sqlalchemy.engine import make_url

# data/local/ is excluded from version control.
DEFAULT_DATABASE_URL = "sqlite:///data/local/greensite.db"


@dataclass(frozen=True, slots=True)
class Settings:
    database_url: str = DEFAULT_DATABASE_URL
    # Empty: browsers on other origins may not call the API.
    cors_origins: tuple[str, ...] = ()
    max_request_bytes: int = 5_000_000
    # The documentation page loads scripts from a public server, so it is opt-in.
    api_docs: bool = False

    def __repr__(self) -> str:
        safe_url = make_url(self.database_url).render_as_string(hide_password=True)
        return f"Settings(database_url={safe_url!r}, cors_origins={self.cors_origins!r})"


def load_settings() -> Settings:
    origins = os.environ.get("GREENSITE_CORS_ORIGINS", "")
    parsed = tuple(o.strip() for o in origins.split(",") if o.strip())
    if "*" in parsed:
        raise ValueError("GREENSITE_CORS_ORIGINS must list exact origins, not '*'.")
    return Settings(
        database_url=os.environ.get("GREENSITE_DATABASE_URL", DEFAULT_DATABASE_URL),
        cors_origins=parsed,
        api_docs=os.environ.get("GREENSITE_API_DOCS") == "1",
    )
