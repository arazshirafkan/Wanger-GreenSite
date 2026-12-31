"""Send simultaneous writes of SYNTHETIC data to a local GreenSite server.

Start ``greensite serve`` with an empty database first. Usage:
python check_concurrency.py http://127.0.0.1:8000/api/v1
"""

import collections
import json
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE = sys.argv[1]
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
TRIANGLE = {
    "type": "Polygon",
    "coordinates": [[[9, 51], [9.001, 51], [9.001, 51.001], [9, 51]]],
}


def call(method, path, body=None):
    request = urllib.request.Request(
        BASE + path,
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with OPENER.open(request) as response:
            return response.status, json.load(response)
    except urllib.error.HTTPError as error:
        return error.code, None


project = call("POST", "/projects", {"name": "SYNTHETIC"})[1]["id"]
site = call("POST", f"/projects/{project}/sites", {"name": "SYNTHETIC"})[1]["id"]
boundary = {"crs": "EPSG:4326", "geojson": TRIANGLE}

with ThreadPoolExecutor(10) as pool:
    codes = list(
        pool.map(lambda _: call("POST", f"/sites/{site}/boundaries", boundary)[0], range(40))
    )
stored = [b["revision"] for b in call("GET", f"/sites/{site}/boundaries?limit=200")[1]]
print("40 boundary writes:", dict(collections.Counter(codes)))
print("stored revisions are contiguous:", stored == list(range(1, len(stored) + 1)))

lost = 0
with ThreadPoolExecutor(2) as pool:
    for i in range(150):
        changes = [{"region": f"v{i}"}, {"intended_use": f"v{i}"}]
        list(pool.map(lambda c: call("PATCH", f"/projects/{project}", c), changes))
        now = call("GET", f"/projects/{project}")[1]
        lost += (now["region"], now["intended_use"]) != (f"v{i}", f"v{i}")
print(f"pairs of updates to different fields where one was lost: {lost} of 150")
