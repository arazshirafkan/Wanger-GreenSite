"""Install a wheel in a new environment and run the main parts of it.

Usage: python scripts/check_wheel.py dist/*.whl
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

PORT = "8765"
wheel = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory() as name:
    folder = Path(name)
    subprocess.run(["uv", "venv", "--quiet", folder / "env"], check=True)
    python = folder / "env/bin/python"
    subprocess.run(["uv", "pip", "install", "--quiet", "--python", python, wheel], check=True)
    environment = os.environ | {"GREENSITE_DATABASE_URL": f"sqlite:///{folder}/smoke.db"}

    def greensite(*arguments: str) -> str:
        command = [folder / "env/bin/greensite", *arguments]
        run = subprocess.run(command, env=environment, cwd=folder, check=True, stdout=-1, text=True)
        return run.stdout

    print(greensite("--version").strip())
    greensite("init")
    greensite("demo", "--output", "reports")
    (report,) = (folder / "reports").glob("*.md")
    assert "SYNTHETIC DATA" in report.read_text(encoding="utf-8")
    greensite("project", "create", "Synthetic")
    server = subprocess.Popen(
        [folder / "env/bin/greensite", "serve", "--port", PORT], env=environment, cwd=folder
    )
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for attempt in range(40):
            try:
                with opener.open(f"http://127.0.0.1:{PORT}/api/v1/ready") as response:
                    assert json.load(response) == {"ready": True}
                with opener.open(f"http://127.0.0.1:{PORT}/") as response:
                    assert b"app.js" in response.read()
                with opener.open(f"http://127.0.0.1:{PORT}/app/app.js") as response:
                    assert response.headers["Content-Type"].startswith("text/javascript")
                break
            except OSError:
                if attempt == 39:
                    raise
                time.sleep(0.5)
    finally:
        server.terminate()
        server.wait(timeout=20)
print("The wheel installs, migrates, reports, and serves.")
