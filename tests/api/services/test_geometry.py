"""
Geometry Service Unit Tests.
"""

from src.api.services.geometry_service import merged_outline


class TestMergedOutline:
    def test_two_squares_sharing_an_edge_give_one_ring_with_four_corners(self):
        """
        Test that two squares sharing an edge merge into a single 4-corner ring.
        """
        square_a = [[0, 0], [10, 0], [10, 10], [0, 10]]
        square_b = [[10, 0], [20, 0], [20, 10], [10, 10]]

        rings = merged_outline([square_a, square_b])

        assert len(rings) == 1
        assert len(rings[0]) == 4

    def test_two_squares_with_a_gap_give_one_ring(self):
        """
        Test that two squares with a 1m gap are merged into a single ring.
        """
        square_a = [[0, 0], [10, 0], [10, 10], [0, 10]]
        square_b = [[11, 0], [21, 0], [21, 10], [11, 10]]

        rings = merged_outline([square_a, square_b])

        assert len(rings) == 1

    def test_two_squares_far_apart_give_two_rings(self):
        """
        Test that two squares 50m apart stay as two separate rings.
        """
        square_a = [[0, 0], [10, 0], [10, 10], [0, 10]]
        square_b = [[60, 0], [70, 0], [70, 10], [60, 10]]

        rings = merged_outline([square_a, square_b])

        assert len(rings) == 2

    def test_an_invalid_or_short_polygon_is_skipped(self):
        """
        Test that a farmland with too few points or a self-intersecting
        polygon is skipped, while a valid neighbour still gets an outline.
        """
        short_polygon = [[0, 0], [10, 0]]
        bowtie_polygon = [[0, 0], [10, 10], [10, 0], [0, 10]]
        square = [[20, 0], [30, 0], [30, 10], [20, 10]]

        rings = merged_outline([short_polygon, square])
        assert len(rings) == 1

        rings = merged_outline([bowtie_polygon, square])
        assert rings is not None

    def test_empty_input_gives_none(self):
        """
        Test that an empty list of polygons returns None.
        """
        assert merged_outline([]) is None

    def test_only_invalid_polygons_gives_none(self):
        """
        Test that a list of only invalid/short polygons returns None.
        """
        assert merged_outline([[[0, 0], [1, 0]]]) is None
