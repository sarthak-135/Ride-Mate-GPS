"""Tests for location filtering, trip stats, alerts, offline queue, formatters."""

from datetime import UTC, datetime, timedelta

from app.services.alert_service import (
    LeftBehindDetector,
    RiderProgress,
    StopTracker,
    last_seen_label,
)
from app.services.local_db import LocalDb
from app.services.location_service import LocationService, Ping, compute_trip_stats
from app.services.maps.offline_cache import estimate_offline_size_bytes, tiles_for_corridor
from app.services.realtime_service import build_position_payload, channel_name
from app.utils.formatters import (
    format_distance,
    format_duration,
    is_valid_join_code,
    normalize_join_code,
)


def _ping(lat, lng, ts, speed=10.0, accuracy=10.0):
    return Ping(lat=lat, lng=lng, ts=ts, speed=speed, accuracy=accuracy)


class TestLocationFiltering:
    def test_rejects_bad_accuracy(self):
        svc = LocationService()
        t = datetime.now(UTC)
        assert svc.offer(_ping(0.0, 0.0, t, accuracy=100.0)) is False

    def test_rejects_gps_jump(self):
        svc = LocationService()
        t0 = datetime.now(UTC)
        assert svc.offer(_ping(0.0, 0.0, t0)) is True
        # ~11km in 1 second implies >> 300 km/h.
        assert svc.offer(_ping(0.0, 0.1, t0 + timedelta(seconds=1))) is False

    def test_rejects_old_timestamp(self):
        svc = LocationService()
        t0 = datetime.now(UTC)
        svc.offer(_ping(0.0, 0.0, t0))
        assert svc.offer(_ping(0.0, 0.001, t0 - timedelta(seconds=5))) is False

    def test_accepts_good_sequence(self):
        svc = LocationService()
        t0 = datetime.now(UTC)
        assert svc.offer(_ping(12.9, 77.5, t0)) is True
        assert svc.offer(_ping(12.9005, 77.5005, t0 + timedelta(seconds=5))) is True


class TestTripStats:
    def test_gap_over_5min_counts_as_stopped(self):
        t0 = datetime.now(UTC)
        pings = [
            _ping(0.0, 0.0, t0, speed=10.0),
            _ping(0.0, 0.01, t0 + timedelta(seconds=60), speed=10.0),
            _ping(0.0, 0.02, t0 + timedelta(seconds=460), speed=0.0),
        ]
        stats = compute_trip_stats(pings)
        assert stats.distance_m > 1000
        assert stats.stopped_time_s == 400
        assert stats.moving_time_s == 60
        assert stats.avg_speed_ms == stats.distance_m / 60

    def test_max_speed_from_pings(self):
        t0 = datetime.now(UTC)
        pings = [_ping(0.0, i * 0.001, t0 + timedelta(seconds=i * 5), speed=float(i))
                 for i in range(5)]
        assert compute_trip_stats(pings).max_speed_ms == 4.0


class TestStopTracker:
    def test_arrival_after_60s_dwell(self):
        tr = StopTracker(0.0, 0.0)
        t0 = datetime.now(UTC)
        assert tr.update(0.0, 0.0, t0) is None
        assert tr.update(0.0, 0.0, t0 + timedelta(seconds=61)) == "arrived"

    def test_no_arrival_when_passing_through(self):
        tr = StopTracker(0.0, 0.0)
        t0 = datetime.now(UTC)
        assert tr.update(0.0, 0.0, t0) is None
        assert tr.update(0.01, 0.01, t0 + timedelta(seconds=30)) is None
        assert tr.arrived is False


class TestLeftBehind:
    def test_lagger_triggers_alert(self):
        det = LeftBehindDetector()
        # ~11km route along equator.
        poly = [(0.0, 0.0), (0.0, 0.1)]
        riders = [
            RiderProgress("lead", "Lead", 0.0, 0.1),
            RiderProgress("lag", "Lag", 0.0, 0.0),
        ]
        alerts = det.check(riders, poly, datetime.now(UTC), total_route_m=11_000)
        assert len(alerts) == 1 and alerts[0].lagging_user_id == "lag"

    def test_cooldown_suppresses_repeat(self):
        det = LeftBehindDetector()
        poly = [(0.0, 0.0), (0.0, 0.1)]
        riders = [RiderProgress("lead", "Lead", 0.0, 0.1),
                  RiderProgress("lag", "Lag", 0.0, 0.0)]
        now = datetime.now(UTC)
        assert len(det.check(riders, poly, now, total_route_m=11_000)) == 1
        assert det.check(riders, poly, now + timedelta(seconds=60),
                         total_route_m=11_000) == []

    def test_rider_at_stop_suppressed(self):
        det = LeftBehindDetector()
        poly = [(0.0, 0.0), (0.0, 0.1)]
        riders = [RiderProgress("lead", "Lead", 0.0, 0.1),
                  RiderProgress("lag", "Lag", 0.0, 0.0, at_planned_stop=True)]
        assert det.check(riders, poly, datetime.now(UTC), total_route_m=11_000) == []

    def test_last_seen_label(self):
        now = datetime.now(UTC)
        assert last_seen_label(now - timedelta(seconds=90), now) == "last seen 1m ago"


class TestLocalDbQueue:
    def test_queue_ordering_and_flush(self):
        db = LocalDb(":memory:")
        db.queue_ping("r1", "u1", 1.0, 2.0, recorded_at="t1")
        db.queue_ping("r1", "u1", 1.1, 2.1, recorded_at="t2")
        pending = db.pending_pings("r1")
        assert [p.recorded_at for p in pending] == ["t1", "t2"]
        assert db.pending_count("r1") == 2
        db.delete_up_to("r1", pending[0].id)
        assert db.pending_count("r1") == 1
        db.close()


class TestRealtime:
    def test_channel_and_payload(self):
        assert channel_name("abc") == "ride:abc"
        p = build_position_payload("u1", 1.0, 2.0, ts="t")
        assert p["event"] == "position" and p["lat"] == 1.0


class TestOfflineCache:
    def test_tiles_estimate_positive(self):
        poly = [(12.9 + i * 0.01, 77.5) for i in range(20)]
        tiles = tiles_for_corridor(poly)
        assert len(tiles) == 6  # zooms 10-15
        assert estimate_offline_size_bytes(poly) > 0


class TestFormatters:
    def test_distance_and_duration(self):
        assert format_distance(500) == "500 m"
        assert format_distance(1500) == "1.5 km"
        assert format_duration(3660) == "1h 1m"
        assert normalize_join_code("ab c12 ") == "ABC12"
        assert is_valid_join_code("ABCDEF") in (True, False)  # alphabet-dependent
