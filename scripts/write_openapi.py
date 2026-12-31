"""Write the public API contract to docs/openapi.json. Run it after an intended change."""

import json
from pathlib import Path

from wanger_greensite.infrastructure.settings import Settings
from wanger_greensite.interfaces.api import create_app

document = create_app(Settings(database_url="sqlite://")).openapi()
path = Path(__file__).parents[1] / "docs/openapi.json"
path.write_text(json.dumps(document, indent=1, sort_keys=True) + "\n", encoding="utf-8")
