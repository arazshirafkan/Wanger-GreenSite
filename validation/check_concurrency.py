"""Send simultaneous writes of SYNTHETIC data to a local GreenSite server.

Start ``greensite serve`` with an empty database first. Usage:
python check_concurrency.py http://127.0.0.1:8000/api/v1 LABEL OUTPUT.json
"""

import collections
import json
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BASE, LABEL, OUTPUT = sys.argv[1:]
PAIRS = 150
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
        return error.code, json.load(error)


project = call("POST", "/projects", {"name": "SYNTHETIC"})[1]["id"]
path = f"/projects/{project}"
site = call("POST", f"{path}/sites", {"name": "SYNTHETIC"})[1]["id"]
version = 1


def pair(first, second):
    """Send two updates at once. Both are based on the same version."""
    changes = [{**c, "expected_version": version} for c in (first, second)]
    answers = list(pool.map(lambda c: call("PATCH", path, c), changes))
    return [status for status, _ in answers], call("GET", path)[1]


with ThreadPoolExecutor(2) as pool:
    lost, codes = 0, collections.Counter()
    for i in range(PAIRS):
        statuses, now = pair({"region": f"a{i}"}, {"intended_use": f"a{i}"})
        codes.update(statuses)
        lost += (now["region"], now["intended_use"]) != (f"a{i}", f"a{i}")
        version = now["version"]
    different = {"pairs": PAIRS, "pairs_with_a_lost_update": lost, "status": codes}

    silent, codes, retried = 0, collections.Counter(), 0
    for i in range(PAIRS):
        values = [f"b{i}-0", f"b{i}-1"]
        statuses, now = pair({"region": values[0]}, {"region": values[1]})
        codes.update(statuses)
        # Exactly one must win, the other must be told, and the winner must be stored.
        fair = sorted(statuses) == [200, 409] and now["region"] == values[statuses.index(200)]
        silent += not fair
        version = now["version"]
        loser = values[statuses.index(409)] if fair else values[0]
        status, now = call("PATCH", path, {"region": loser, "expected_version": version})
        retried += status == 200 and now["region"] == loser
        version = now["version"]
    same = {"pairs": PAIRS, "pairs_without_one_winner": silent, "status": codes}
    same["successful_retries_with_the_new_version"] = retried

boundary = {"crs": "EPSG:4326", "geojson": TRIANGLE}
with ThreadPoolExecutor(10) as pool:
    codes = collections.Counter(
        pool.map(lambda _: call("POST", f"/sites/{site}/boundaries", boundary)[0], range(40))
    )
items = call("GET", f"/sites/{site}/boundaries?limit=200")[1]["items"]
stored = [b["revision"] for b in items]
document = {
    "database": LABEL,
    "updates_of_different_fields": different,
    "updates_of_the_same_field": same,
    "boundary_writes": {
        "requests": 40,
        "status": codes,
        "stored_revisions": len(stored),
        "revisions_are_contiguous": stored == list(range(1, len(stored) + 1)),
    },
}
print(json.dumps(document, indent=1))
with open(OUTPUT, "w", encoding="utf-8") as file:
    file.write(json.dumps(document, indent=1) + "\n")
