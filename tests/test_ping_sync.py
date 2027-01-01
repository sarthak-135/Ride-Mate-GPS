"""Exercise the persistent queue with isolated accounts and a lost acknowledgement."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services import ping_sync
from app.services.local_db import LocalDb
from app.services.realtime_service import RealtimeService

T1 = "2027-01-01T00:00:00+00:00"
T2 = "2027-01-01T00:00:10+00:00"


async def test_replay_after_lost_ack_and_restart(tmp_path, monkeypatch):
    path = tmp_path / "queue.db"
    db = LocalDb(path)
    db.queue_ping("r", "a", 1, 2, recorded_at=T1)
    db.queue_ping("r", "b", 2, 3, recorded_at=T1)
    db.queue_ping("s", "a", 2, 3, recorded_at=T1)
    db.queue_ping("r", "a", 3, 4, recorded_at=T2)
    client = MagicMock()
    query = client.table.return_value
    query.select.return_value = query.eq.return_value = query.limit.return_value = query
    stored, attempts = {}, []

    async def write(row):
        attempts.append(row["recorded_at"])
        if row["id"] in stored:
            return SimpleNamespace(data=[])
        stored[row["id"]] = row
        if len(attempts) == 1:
            raise TimeoutError()
        return SimpleNamespace(data=[row])

    def upsert(row, *, on_conflict, ignore_duplicates):
        assert on_conflict == "id" and ignore_duplicates
        return SimpleNamespace(execute=lambda: write(row))

    query.upsert.side_effect = upsert
    monkeypatch.setattr(ping_sync, "get_supabase", AsyncMock(return_value=client))
    allowed = AsyncMock(return_value=True)
    assert not await ping_sync.flush_pending(db, "r", "a", allowed, lambda: True)
    assert attempts == [T1]
    db.close()
    db = LocalDb(path)
    query.execute = AsyncMock(return_value=SimpleNamespace(data=list(stored.values())))
    assert await ping_sync.flush_pending(db, "r", "a", allowed, lambda: True)
    assert attempts == [T1, T1, T2]
    assert len(stored) == 2
    assert db.pending_count("r") == db.pending_count("s") == 1
    assert db.rider_queue("r", "b")[0].user_id == "b"
    db.close()


@pytest.mark.parametrize("allowed,visible", [(False, True), (True, False)])
async def test_no_replay_without_active_sharing(monkeypatch, allowed, visible):
    db = LocalDb(":memory:")
    db.queue_ping("r", "a", 1, 2, recorded_at=T1)
    write = AsyncMock()
    monkeypatch.setattr(ping_sync, "persist", write)
    assert not await ping_sync.flush_pending(
        db, "r", "a", AsyncMock(return_value=allowed), lambda: visible,
    )
    write.assert_not_called()
    assert db.pending_count("r") == 1
    db.close()


async def test_disconnected_channel_never_reports_success():
    service = RealtimeService()
    service._channel = MagicMock(is_joined=False)
    assert not await service.broadcast("position", {})
    service._channel.send_broadcast.assert_not_called()
