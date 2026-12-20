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

# Distance (in map metres) each soil zone grows by, closing the hairline gaps
# between soils and the seams between combined farmlands' zones.
ZONE_GAP_TOLERANCE_M = 2.0

# Distances (in map metres) the soil zones grow by, in turn, to fill the parts
# of a field the traced zones don't reach, from whichever soil is nearest.
ZONE_FILL_STEPS_M = (2.0, 4.0, 8.0, 16.0, 32.0)


def merged_outline(polygons: list[list[list[float]]]) -> list[list[list[float]]] | None:
    """
    Merge a group of farmland polygons into their true outer boundary,
    closing slivers and small gaps between neighbours.
    :param polygons: Each farmland's coordinates, as a list of [x, y] points.
    :return: A list of rings (one per resulting polygon's exterior), each a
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
    :param points: The farmland's coordinates, as a list of [x, y] points.
    :return: A valid Polygon/MultiPolygon, or None if it can't be built.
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
    :param geometry: The geometry to reduce.
    :return: A Polygon/MultiPolygon, or None if it has no polygonal part.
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
    :param polygon: The polygon to read.
    :return: A list of [x, y] points.
    """
    coords = list(polygon.exterior.coords)
    if len(coords) > 1 and coords[0] == coords[-1]:
        coords = coords[:-1]
    return [[float(x), float(y)] for x, y in coords]


def fitted_zones(
    zones: dict[str, list[list[list[float]]]], boundary: list[list[list[float]]]
) -> dict[str, list[list[list[float]]]] | None:
    """
    Fit a field's soil zones to its outline, closing the gaps the per-soil tracing leaves.

    Each soil grows by a small tolerance so hairline gaps between soils and seams between combined farmlands close, then
    is clipped to the field. Uncovered areas are filled from the nearest soil, growing in steps, and anything left goes to
    the soil with the largest area.

    :param zones: (dict[str, list[list[list[float]]]]) polygons per soil type, each a list of [x, y] points.
    :param boundary: (list[list[list[float]]]) the field's outline rings.
    :return: (dict[str, list[list[list[float]]]] | None) rings per soil type, holes included as their own rings, or None if nothing fits.
    """
    field = _union(boundary)
    if field is None:
        return None

    fitted: dict[str, BaseGeometry] = {}
    for soil_type, polygons in zones.items():
        soil = _union(polygons)
        if soil is None:
            continue
        shape = soil.buffer(ZONE_GAP_TOLERANCE_M, join_style="mitre").intersection(field)
        if not shape.is_empty:
            fitted[soil_type] = shape

    if not fitted:
        return None

    uncovered = field.difference(unary_union(list(fitted.values())))
    for distance in ZONE_FILL_STEPS_M:
        if uncovered.area <= 0:
            break
        for soil_type, shape in fitted.items():
            grown = shape.buffer(distance, join_style="mitre").intersection(uncovered)
            if not grown.is_empty:
                fitted[soil_type] = unary_union([shape, grown])
                uncovered = uncovered.difference(grown)

    if uncovered.area > 0:
        main_soil = max(fitted, key=lambda soil_type: fitted[soil_type].area)
        fitted[main_soil] = unary_union([fitted[main_soil], uncovered])

    rings = {soil_type: _rings(shape) for soil_type, shape in fitted.items()}
    return {soil_type: soil_rings for soil_type, soil_rings in rings.items() if soil_rings} or None


def _union(polygons: list[list[list[float]]]) -> BaseGeometry | None:
    """
    Union a list of polygons, skipping any that can't be made valid.
    :param polygons: Each polygon as a list of [x, y] points.
    :return: The polygonal union, or None if no polygon was valid.
    """
    geometries = [
        geometry
        for geometry in (_valid_polygon(points) for points in polygons)
        if geometry is not None
    ]
    if not geometries:
        return None
    return _polygonal(unary_union(geometries))


def _rings(geometry: BaseGeometry) -> list[list[list[float]]]:
    """
    Get every exterior and interior ring of a polygonal geometry, so holes can be drawn with an even-odd fill.
    :param geometry: The geometry to read.
    :return: A list of rings, each a list of [x, y] points.
    """
    polygonal = _polygonal(geometry)
    if polygonal is None:
        return []

    polygons = [polygonal] if polygonal.geom_type == "Polygon" else list(polygonal.geoms)
    rings: list[list[list[float]]] = []
    for polygon in polygons:
        if polygon.is_empty:
            continue
        rings.append(_exterior_ring(polygon))
        rings.extend(_ring_points(interior.coords) for interior in polygon.interiors)
    return rings


def _ring_points(coords) -> list[list[float]]:
    """
    Turn a ring's coordinates into [x, y] points, without the duplicated closing point.
    :param coords: The ring's coordinate sequence.
    :return: A list of [x, y] points.
    """
    points = [[float(x), float(y)] for x, y in coords]
    if len(points) > 1 and points[0] == points[-1]:
        points = points[:-1]
    return points
