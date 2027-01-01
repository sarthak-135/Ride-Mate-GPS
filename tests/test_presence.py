from datetime import UTC, datetime, timedelta

from app.models.ride import RideMember
from app.views.live_ride import apply_position, recent


def test_expire_without_traffic_and_recover():
    rider = RideMember("m", "ride", "rider")
    now = datetime.now(UTC)
    assert not recent(rider, now)
    sample = dict(user_id="rider", lat=0, lng=0, ts=now.isoformat())
    assert apply_position(rider, sample, now)
    assert recent(rider, now + timedelta(seconds=89))
    later = now + timedelta(seconds=120)
    assert not recent(rider, later)
    assert not apply_position(rider, dict(sample, lat=2), later)
    assert rider.last_lat == 0
    assert apply_position(rider, dict(sample, ts=later.isoformat()), later)
    assert rider.is_online


def test_delayed_and_invalid_fixes_do_not_fake_presence():
    rider = RideMember("m", "ride", "rider")
    now = datetime.now(UTC)
    old = dict(user_id="rider", lat=1, lng=2, ts=(now - timedelta(minutes=3)).isoformat())
    assert apply_position(rider, old, now)
    assert not rider.is_online
    for patch in [dict(ts=None), dict(user_id="other"), dict(lat=float("nan")),
                  dict(ts=(now + timedelta(minutes=1)).isoformat()), dict(lng=181)]:
        assert not apply_position(rider, {**dict(old, ts=now.isoformat()), **patch}, now)
    assert not rider.is_online
