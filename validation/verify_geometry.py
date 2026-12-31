"""Compare GreenSite area and perimeter with geographiclib's own implementation.

Usage: python verify_geometry.py OUTPUT.json. See validation/README.md.
Shapes: single rings, rings with one hole, and two-part MultiPolygons.
"""

import json
import random
import sys
from importlib.metadata import version

import numpy as np
from geographiclib.geodesic import Geodesic

from wanger_greensite import __version__
from wanger_greensite.adapters.geospatial import PyprojGeospatialProcessor
from wanger_greensite.domain.geometry import BoundaryGeometry, CoordinateReference

SEED = 20261231
rng = random.Random(SEED)
processor = PyprojGeospatialProcessor()


def ring(lat, lon, size, n, smallest=0.5):
    """A star-shaped ring, counted from north, so it runs clockwise."""
    points = []
    for k in range(n):
        end = Geodesic.WGS84.Direct(lat, lon, 360 * k / n, size * rng.uniform(smallest, 1))
        points.append((end["lon2"], end["lat2"]))
    return points


def reference(points):
    polygon = Geodesic.WGS84.Polygon()
    for x, y in points:
        polygon.AddPoint(y, x)
    _, perimeter, area = polygon.Compute()
    return abs(area), perimeter


def closed(points):
    return (*points, points[0])


errors, skipped = {}, 0
for i in range(3000):
    lat, lon = rng.uniform(-89, 89), rng.uniform(-179, 179)
    size = 10 ** rng.uniform(1.3, 4)  # radius of 20 m to 10 km
    kind = ("single ring", "with a hole", "two parts")[i % 3]
    outer = ring(lat, lon, size, rng.randint(6, 14), 0.7)
    parts = [outer]
    polygons = ((closed(outer),),)
    if kind == "with a hole":
        parts.append(ring(lat, lon, size * 0.3, 5))
        polygons = ((closed(outer), closed(parts[1])),)
    elif kind == "two parts":
        away = Geodesic.WGS84.Direct(lat, lon, 180 if lat > 0 else 0, 3 * size)
        parts.append(ring(away["lat2"], away["lon2"], size, 7))
        polygons = ((closed(outer),), (closed(parts[1]),))
    longitudes = [x for part in parts for x, _ in part]
    if max(longitudes) - min(longitudes) > 180:
        skipped += 1  # crosses the antimeridian, which GreenSite does not support
        continue
    measures = processor.verify(
        BoundaryGeometry(polygons), CoordinateReference("EPSG", "4326")
    ).measures
    areas, perimeters = zip(*map(reference, parts), strict=True)
    area = areas[0] + (-areas[1] if kind == "with a hole" else sum(areas[1:]))
    band = errors.setdefault(kind, ([], []))
    band[0].append(abs(measures.area.magnitude / area - 1))
    band[1].append(abs(measures.perimeter.magnitude / sum(perimeters) - 1))

document = {
    "greensite": __version__,
    "reference": f"geographiclib {version('geographiclib')}",
    "pyproj": version("pyproj"),
    "seed": SEED,
    "skipped_at_the_antimeridian": skipped,
    "relative_errors": {
        kind: {
            name: {"count": len(e), "mean": float(np.mean(e)), "max": float(np.max(e))}
            for name, e in (("area", a), ("perimeter", p))
        }
        for kind, (a, p) in errors.items()
    },
}
with open(sys.argv[1], "w", encoding="utf-8") as file:
    file.write(json.dumps(document, indent=1) + "\n")
