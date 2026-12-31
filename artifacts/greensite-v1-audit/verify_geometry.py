"""Compare GreenSite area and perimeter with geographiclib's own implementation.

Run it with GreenSite's dependencies plus geographiclib, and src/ on PYTHONPATH.
"""

import math
import random

from geographiclib.geodesic import Geodesic

from wanger_greensite.adapters.geospatial import PyprojGeospatialProcessor
from wanger_greensite.domain.geometry import BoundaryGeometry, CoordinateReference

rng = random.Random(20261231)
processor = PyprojGeospatialProcessor()
worst: dict[str, tuple[float, float]] = {}
for _ in range(3000):
    lat, lon = rng.uniform(-88, 88), rng.uniform(-179, 179)
    size = 10 ** rng.uniform(1.3, 4)  # radius of 20 m to 10 km
    n = rng.randint(3, 12)
    ring = []
    for k in range(n):
        end = Geodesic.WGS84.Direct(lat, lon, 360 * k / n, size * rng.uniform(0.5, 1))
        ring.append((end["lon2"], end["lat2"]))
    if max(x for x, _ in ring) - min(x for x, _ in ring) > 180:
        continue
    measures = processor.verify(
        BoundaryGeometry((((*ring, ring[0]),),)), CoordinateReference("EPSG", "4326")
    ).measures
    polygon = Geodesic.WGS84.Polygon()
    for x, y in ring:
        polygon.AddPoint(y, x)
    _, perimeter, area = polygon.Compute()
    band = "|lat| < 60" if abs(lat) < 60 else "|lat| 60-88"
    a, p = worst.get(band, (0.0, 0.0))
    worst[band] = (
        max(a, abs(measures.area.magnitude / abs(area) - 1)),
        max(p, abs(measures.perimeter.magnitude / perimeter - 1)),
    )
    assert math.isfinite(area)
for band, (a, p) in sorted(worst.items()):
    print(f"{band}: largest relative difference: area {a:.1e}, perimeter {p:.1e}")
