"""Tests for app.utils.geo — haversine and point-to-polyline progress."""


import pytest

from app.utils.geo import haversine, point_to_polyline_progress


class TestHaversine:
    def test_one_degree_latitude_on_meridian(self):
        # 1 degree of latitude along a meridian ~ 111,194.9 m (mean Earth radius).
        assert haversine(0.0, 0.0, 1.0, 0.0) == pytest.approx(111_194.93, rel=1e-3)

    def test_one_degree_longitude_on_equator(self):
        # 1 degree of longitude at the equator equals 1 degree on meridian for a sphere.
        assert haversine(0.0, 0.0, 0.0, 1.0) == pytest.approx(111_194.93, rel=1e-3)

    def test_one_degree_longitude_shrinks_towards_poles(self):
        # At 60 degrees latitude a degree of longitude is half the equatorial arc.
        d = haversine(60.0, 0.0, 60.0, 1.0)
        assert d == pytest.approx(111_194.93 / 2, rel=1e-3)

    def test_same_point_is_zero(self):
        assert haversine(12.9716, 77.5946, 12.9716, 77.5946) == 0.0

    def test_symmetric(self):
        assert haversine(19.076, 72.8777, 28.6139, 77.209) == pytest.approx(
            haversine(28.6139, 77.209, 19.076, 72.8777)
        )

    def test_known_city_pair_mumbai_delhi(self):
        # Mumbai -> Delhi is roughly 1,150 km by air.
        assert haversine(19.076, 72.8777, 28.6139, 77.209) == pytest.approx(
            1_150_000, rel=0.02
        )


class TestPointToPolylineProgress:
    def test_empty_polyline_raises(self):
        with pytest.raises(ValueError):
            point_to_polyline_progress(0.0, 0.0, [])

    def test_single_point_polyline(self):
        fraction, off = point_to_polyline_progress(0.0, 0.0, [(0.0, 0.0)])
        assert fraction == 0.0
        assert off == 0.0

    def test_single_point_polyline_off_route(self):
        fraction, off = point_to_polyline_progress(0.0, 0.5, [(0.0, 0.0)])
        assert fraction == 0.0
        assert off == pytest.approx(haversine(0.0, 0.0, 0.0, 0.5))

    def test_on_straight_route_midpoint(self):
        # Route from (0,0) to (0,1) — a straight 1-degree meridian leg.
        fraction, off = point_to_polyline_progress(0.0, 0.5, [(0.0, 0.0), (0.0, 1.0)])
        assert fraction == pytest.approx(0.5, abs=1e-3)
        assert off == pytest.approx(0.0, abs=1.0)

    def test_perpendicular_offset_distance(self):
        # A rider 0.1 degrees of latitude off a 1-degree equatorial leg.
        fraction, off = point_to_polyline_progress(0.1, 0.5, [(0.0, 0.0), (0.0, 1.0)])
        assert fraction == pytest.approx(0.5, abs=1e-3)
        assert off == pytest.approx(11_119.49, rel=1e-3)

    def test_before_start_clamps_to_zero(self):
        fraction, off = point_to_polyline_progress(0.0, -0.5, [(0.0, 0.0), (0.0, 1.0)])
        assert fraction == 0.0
        assert off == pytest.approx(haversine(0.0, -0.5, 0.0, 0.0), rel=1e-3)

    def test_beyond_end_clamps_to_one(self):
        fraction, off = point_to_polyline_progress(0.0, 1.5, [(0.0, 0.0), (0.0, 1.0)])
        assert fraction == 1.0
        assert off == pytest.approx(haversine(0.0, 1.0, 0.0, 1.5), rel=1e-3)

    def test_bend_route_picks_nearest_leg(self):
        # L-shaped route: (0,0) -> (0,2) -> (2,2). A point just east of the
        # second leg is past halfway along the total path.
        polyline = [(0.0, 0.0), (0.0, 2.0), (2.0, 2.0)]
        fraction, off = point_to_polyline_progress(0.25, 2.0001, polyline)
        assert fraction > 0.5
        assert off < 20.0

    def test_later_short_leg_wins_on_distance(self):
        # Long first leg, short second leg. A point near the second leg must
        # project onto the second leg even though the first leg is longer.
        polyline = [(0.0, 0.0), (0.0, 1.0), (0.01, 1.0)]
        fraction, off = point_to_polyline_progress(0.01, 1.0002, polyline)
        assert fraction > 0.99
        assert off < 30.0

    def test_fraction_along_uneven_legs(self):
        # Route (0,0)->(0,0.5)->(0,1.5): total 1.5 deg, first leg 0.5.
        # Point at (0, 0.75) -> 0.75 / 1.5 = 0.5 along the route.
        polyline = [(0.0, 0.0), (0.0, 0.5), (0.0, 1.5)]
        fraction, _ = point_to_polyline_progress(0.0, 0.75, polyline)
        assert fraction == pytest.approx(0.5, abs=1e-3)

    def test_duplicate_consecutive_points_do_not_crash(self):
        polyline = [(0.0, 0.0), (0.0, 0.0), (0.0, 1.0)]
        fraction, off = point_to_polyline_progress(0.0, 0.25, polyline)
        assert fraction == pytest.approx(0.25, abs=1e-3)
        assert off == pytest.approx(0.0, abs=1.0)
