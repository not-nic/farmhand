"""
Geometry Service Module for computing the true outer boundary of a group of
adjacent farmland polygons.
"""

from shapely.geometry import Polygon
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union
from shapely.validation import make_valid

# Distance (in map metres) used to close slivers and small gaps between
# neighbouring farmland polygons before simplifying the merged outline.
OUTLINE_GAP_TOLERANCE_M = 2.0

# Tolerance (in map metres) used to simplify the merged outline's vertices.
OUTLINE_SIMPLIFY_TOLERANCE_M = 0.25


def merged_outline(polygons: list[list[list[float]]]) -> list[list[list[float]]] | None:
    """
    Merge a group of farmland polygons into their true outer boundary,
    closing slivers and small gaps between neighbours.
    :param polygons: each farmland's coordinates, as a list of [x, y] points.
    :return: a list of rings (one per resulting polygon's exterior), each a
        list of [x, y] points, or None if no polygon was valid.
    """
    geometries = [
        geometry
        for geometry in (_valid_polygon(points) for points in polygons)
        if geometry is not None
    ]
    if not geometries:
        return None

    merged = unary_union(geometries)
    closed = merged.buffer(OUTLINE_GAP_TOLERANCE_M, join_style="mitre").buffer(
        -OUTLINE_GAP_TOLERANCE_M, join_style="mitre"
    )
    simplified = closed.simplify(OUTLINE_SIMPLIFY_TOLERANCE_M, preserve_topology=True)

    if simplified.geom_type == "Polygon":
        result_polygons = [simplified] if not simplified.is_empty else []
    elif simplified.geom_type == "MultiPolygon":
        result_polygons = [polygon for polygon in simplified.geoms if not polygon.is_empty]
    else:
        result_polygons = []

    rings = [_exterior_ring(polygon) for polygon in result_polygons]
    return rings or None


def _valid_polygon(points: list[list[float]]) -> BaseGeometry | None:
    """
    Build a valid polygonal geometry from a farmland's raw coordinates.
    :param points: the farmland's coordinates, as a list of [x, y] points.
    :return: a valid Polygon/MultiPolygon, or None if it can't be built.
    """
    if not points or len(points) < 3:
        return None

    polygon = Polygon(points)
    if not polygon.is_valid:
        polygon = make_valid(polygon)

    polygon = _polygonal(polygon)
    if polygon is None or polygon.is_empty:
        return None

    return polygon


def _polygonal(geometry: BaseGeometry) -> BaseGeometry | None:
    """
    Reduce a geometry to its polygonal parts, dropping any point/line parts
    that can appear in a `make_valid` result.
    :param geometry: the geometry to reduce.
    :return: a Polygon/MultiPolygon, or None if it has no polygonal part.
    """
    if geometry.geom_type in ("Polygon", "MultiPolygon"):
        return geometry

    if geometry.geom_type == "GeometryCollection":
        parts = [part for part in geometry.geoms if part.geom_type in ("Polygon", "MultiPolygon")]
        if parts:
            return unary_union(parts)

    return None


def _exterior_ring(polygon: Polygon) -> list[list[float]]:
    """
    Get a polygon's exterior ring as a list of points, without the duplicated
    closing point.
    :param polygon: the polygon to read.
    :return: a list of [x, y] points.
    """
    coords = list(polygon.exterior.coords)
    if len(coords) > 1 and coords[0] == coords[-1]:
        coords = coords[:-1]
    return [[float(x), float(y)] for x, y in coords]
