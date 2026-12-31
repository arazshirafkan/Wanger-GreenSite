import math
from typing import Any

import pytest

from tests.conftest import UTM32, rectangle
from wanger_greensite.adapters.geojson import parse_geojson, to_geojson
from wanger_greensite.adapters.geospatial import WGS84, PyprojGeospatialProcessor
from wanger_greensite.domain.errors import CrsError, DomainError, GeometryError
from wanger_greensite.domain.geometry import (
    MAX_VERTICES,
    BoundaryGeometry,
    CoordinateReference,
    GeographicPoint,
    VerificationStatus,
)
from wanger_greensite.domain.quality import FlagCode

GEO = PyprojGeospatialProcessor()
SITE = rectangle(500000, 5700000, 80, 50)
PARSE = CoordinateReference.parse


def flags(geometry: BoundaryGeometry, crs: CoordinateReference, **kw: Any) -> set[FlagCode]:
    return {f.code for f in GEO.verify(geometry, crs, **kw).flags}


@pytest.mark.parametrize(
    "ring",
    [
        ((0, 0), (1, 0), (1, 1)),
        ((0, 0), (1, 0), (1, 1), (0, 1)),
        ((0, 0), (1, 1), (0, 0), (0, 0)),
        ((0, 0), (math.nan, 0), (1, 1), (0, 0)),
    ],
    ids=["too few", "not closed", "two distinct", "not finite"],
)
def test_malformed_ring_is_rejected(ring: Any) -> None:
    with pytest.raises(GeometryError):
        BoundaryGeometry(((ring,),))


def test_empty_geometry_is_rejected() -> None:
    for polygons in ((), ((),)):
        with pytest.raises(GeometryError) as caught:
            BoundaryGeometry(polygons)
        assert caught.value.code == "empty_geometry"


def test_self_intersection_is_rejected_even_far_from_the_origin() -> None:
    x, y = 500000.0, 5700000.0
    ring = ((x, y), (x + 100, y), (x + 100, y + 100), (x + 50, y - 20), (x, y))
    for crs in (UTM32, None):
        with pytest.raises(GeometryError, match="Self-intersection"):
            GEO.verify(BoundaryGeometry(((ring,),)), crs)


def test_flat_ring_is_rejected() -> None:
    with pytest.raises(GeometryError):
        GEO.verify(BoundaryGeometry(((((0, 0), (1, 1), (2, 2), (0, 0)),),)), None)


def test_overlapping_polygons_are_rejected() -> None:
    a, b = SITE.polygons[0], rectangle(500040, 5700000, 80, 50).polygons[0]
    with pytest.raises(GeometryError):
        GEO.verify(BoundaryGeometry((a, b)), UTM32)


def test_multipolygon_and_hole_areas_add_up() -> None:
    single = GEO.verify(SITE, UTM32).measures
    far = rectangle(500200, 5700000, 80, 50).polygons[0]
    double = GEO.verify(BoundaryGeometry((SITE.polygons[0], far)), UTM32).measures
    hole = rectangle(500010, 5700010, 40, 25).polygons[0][0]
    holed = GEO.verify(BoundaryGeometry(((SITE.polygons[0][0], hole),)), UTM32).measures
    assert single and double and holed
    assert double.area.magnitude == pytest.approx(2 * single.area.magnitude, rel=1e-6)
    assert holed.area.magnitude == pytest.approx(0.75 * single.area.magnitude, rel=1e-6)
    assert holed.perimeter.magnitude == pytest.approx(1.5 * single.perimeter.magnitude, rel=1e-6)


def test_unknown_crs_is_recorded_and_not_measured() -> None:
    result = GEO.verify(SITE, None)
    assert result.status is VerificationStatus.CRS_UNKNOWN
    assert result.measures is None
    assert [f.code for f in result.flags] == [FlagCode.CRS_UNKNOWN]


@pytest.mark.parametrize("code", ["EPSG:999999", "EPSG:4978", "EPSG:4979", "EPSG:5555"])
def test_unusable_crs_is_rejected(code: str) -> None:
    """Unknown, geocentric, three-dimensional, and compound."""
    with pytest.raises(CrsError):
        GEO.verify(SITE, PARSE(code))


def test_crs_with_other_meridian_or_grads_is_rejected() -> None:
    with pytest.raises(CrsError, match="Greenwich"):
        GEO.verify(rectangle(2, 48, 1, 1), PARSE("EPSG:4807"))


def test_projected_coordinates_declared_as_degrees() -> None:
    with pytest.raises(CrsError) as caught:
        GEO.verify(SITE, PARSE("EPSG:4326"))
    assert caught.value.hint and "projected" in caught.value.hint


def test_degrees_declared_as_projected() -> None:
    with pytest.raises(CrsError) as caught:
        GEO.verify(rectangle(9, 51, 0.001, 0.001), UTM32)
    assert caught.value.code == "crs_mismatch"


def test_swapped_geographic_order_is_detected_when_out_of_range() -> None:
    with pytest.raises(CrsError) as caught:
        GEO.verify(rectangle(-33, 151, 0.001, 0.001), PARSE("EPSG:4326"))
    assert caught.value.hint and "swapped" in caught.value.hint


def test_swapped_projected_order_is_detected() -> None:
    with pytest.raises(CrsError) as caught:
        GEO.verify(rectangle(5700000, 500000, 50, 80), UTM32)
    assert caught.value.code in ("crs_mismatch", "transformation_failed")


def test_plausible_axis_swap_is_flagged_against_the_stated_location() -> None:
    swapped = rectangle(51.45, 9.0, 0.001, 0.001)
    stated = GeographicPoint(latitude=51.45, longitude=9.0)
    found = flags(swapped, PARSE("EPSG:4326"), site_location=stated)
    assert {FlagCode.LOCATION_MISMATCH, FlagCode.POSSIBLE_AXIS_SWAP} <= found
    correct = rectangle(9.0, 51.45, 0.001, 0.001)
    assert FlagCode.LOCATION_MISMATCH not in flags(correct, WGS84, site_location=stated)


def test_extent_flags() -> None:
    assert FlagCode.VERY_SMALL_EXTENT in flags(rectangle(500000, 5700000, 3, 2), UTM32)
    assert FlagCode.LARGE_EXTENT in flags(rectangle(500000, 5700000, 20000, 10000), UTM32)
    assert FlagCode.AMBIGUOUS_ORIENTATION in flags(rectangle(500000, 5700000, 50, 50), UTM32)
    assert flags(SITE, UTM32) == set()


def test_outside_area_of_use_is_flagged() -> None:
    # EPSG:32632 is meant for 6 to 12 degrees east; this is near 13 degrees.
    found = flags(rectangle(775000, 5700000, 80, 50), PARSE("EPSG:32632"))
    assert FlagCode.OUTSIDE_CRS_AREA_OF_USE in found


def test_antimeridian_boundary_is_rejected() -> None:
    ring = ((179.9, 0), (-179.9, 0), (-179.9, 0.1), (179.9, 0.1), (179.9, 0))
    with pytest.raises(GeometryError, match="180"):
        GEO.verify(BoundaryGeometry(((ring,),)), WGS84)


def test_transformation_without_required_grid_fails_instead_of_degrading() -> None:
    with pytest.raises(CrsError) as caught:
        GEO.transform(rectangle(530000, 180000, 50, 50), PARSE("EPSG:27700"), WGS84)
    assert caught.value.code == "transformation_failed"


def test_transform_round_trip() -> None:
    back = GEO.transform(GEO.transform(SITE, UTM32, WGS84).geometry, WGS84, UTM32).geometry
    for a, b in zip(SITE.positions, back.positions, strict=True):
        assert a == pytest.approx(b, abs=1e-4)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("epsg:4326", "EPSG:4326"),
        ("urn:ogc:def:crs:OGC:1.3:CRS84", "OGC:CRS84"),
        ("urn:ogc:def:crs:EPSG::25832", "EPSG:25832"),
    ],
)
def test_crs_identifiers(text: str, expected: str) -> None:
    assert str(PARSE(text)) == expected


@pytest.mark.parametrize("text", ["", "WGS84", "+proj=longlat", "EPSG:", "/etc/passwd"])
def test_other_crs_text_is_rejected(text: str) -> None:
    with pytest.raises(CrsError):
        PARSE(text)


RING = [[9, 51], [9.001, 51], [9.001, 51.001], [9, 51]]
POLYGON = {"type": "Polygon", "coordinates": [RING]}


def test_geojson_forms() -> None:
    feature = {"type": "Feature", "geometry": POLYGON, "properties": {}}
    collection = {"type": "FeatureCollection", "features": [feature]}
    multi = {"type": "MultiPolygon", "coordinates": [[RING]]}
    expected = parse_geojson(POLYGON)
    assert expected[1] is None  # the CRS is never guessed
    for document in (feature, collection, multi):
        assert parse_geojson(document) == expected


def test_geojson_declared_crs() -> None:
    crs = {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::25832"}}
    assert parse_geojson({**POLYGON, "crs": crs})[1] == UTM32


@pytest.mark.parametrize(
    "document",
    [
        None,
        [],
        {},
        {"type": "Point", "coordinates": [1, 2]},
        {"type": "Polygon"},
        {"type": "Polygon", "coordinates": []},
        {"type": "Polygon", "coordinates": [[1, 2]]},
        {"type": "Polygon", "coordinates": [[["9", "51"]]]},
        {"type": "Polygon", "coordinates": [[[9, 51, 100]] * 4]},
        {"type": "Polygon", "coordinates": [[[10**400, 1]] * 4]},
        {"type": "Polygon", "coordinates": [[[0, 0]] * (MAX_VERTICES + 1)]},
        {"type": "MultiPolygon", "coordinates": 5},
        {"type": "Feature", "geometry": None},
        {"type": "Feature", "geometry": {"type": "Feature", "geometry": POLYGON}},
        {"type": "FeatureCollection", "features": []},
        {"type": "FeatureCollection", "features": [POLYGON]},
        {**POLYGON, "crs": {"type": "link"}},
    ],
)
def test_bad_geojson_gives_a_domain_error(document: Any) -> None:
    with pytest.raises(DomainError):
        parse_geojson(document)


def test_geojson_export_round_trip_and_ring_order() -> None:
    clockwise = {"type": "Polygon", "coordinates": [RING[::-1]]}
    geometry, _ = parse_geojson(clockwise)
    exported = to_geojson(geometry, {})
    assert exported["geometry"]["coordinates"] == [RING]


def test_transformation_states_its_operation_and_accuracy() -> None:
    applied = GEO.transform(SITE, UTM32, WGS84).transformation
    assert (applied.source, applied.target) == ("EPSG:25832", "OGC:CRS84")
    assert applied.best_available and applied.accuracy_m == 1.0
    assert "UTM zone 32N" in applied.operation


@pytest.mark.parametrize(
    ("crs", "x", "y", "accuracy"),
    [("EPSG:27700", 530_000, 180_000, 2.0), ("EPSG:2263", 985_000, 200_000, 4.0)],
)
def test_less_accurate_operation_needs_consent(
    crs: str, x: float, y: float, accuracy: float
) -> None:
    shape = rectangle(x, y, 50, 50)
    with pytest.raises(CrsError, match="accuracy|grid|CRS"):
        GEO.transform(shape, PARSE(crs), WGS84)
    with pytest.raises(CrsError):
        GEO.transform(shape, PARSE(crs), WGS84, accept_accuracy_m=1)
    result = GEO.transform(shape, PARSE(crs), WGS84, accept_accuracy_m=10)
    assert not result.transformation.best_available
    assert result.transformation.accuracy_m == accuracy


def test_west_axis_crs_is_refused() -> None:
    # EPSG:5513 counts south and west, so GeoJSON order would be ambiguous.
    with pytest.raises(CrsError, match="west axis"):
        GEO.verify(rectangle(1_040_000, 740_000, 50, 50), PARSE("EPSG:5513"))
