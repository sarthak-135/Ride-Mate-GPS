"""Local SQLite store: offline session cache + unsent ping queue.

Used when there is no network: pings queue locally in arrival order and
flush in order on reconnect (spec section 7). Route JSON is cached for
offline navigation.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path


@dataclass
class QueuedPing:
    id: int
    ride_id: str
    user_id: str
    lat: float
    lng: float
    speed: float
    heading: float
    accuracy: float
    recorded_at: str  # ISO8601


_SCHEMA = """
CREATE TABLE IF NOT EXISTS ping_queue (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ride_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    lat REAL NOT NULL,
    lng REAL NOT NULL,
    speed REAL DEFAULT 0,
    heading REAL DEFAULT 0,
    accuracy REAL DEFAULT 0,
    recorded_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS kv_store (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


class LocalDb:
    def __init__(self, path: str | Path = "ridemate_local.db") -> None:
        self.path = Path(path)
        self._conn = sqlite3.connect(str(self.path))
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def queue_ping(
        self,
        ride_id: str,
        user_id: str,
        lat: float,
        lng: float,
        speed: float = 0.0,
        heading: float = 0.0,
        accuracy: float = 0.0,
        recorded_at: str = "",
    ) -> int:
        cur = self._conn.execute(
            "INSERT INTO ping_queue"
            " (ride_id, user_id, lat, lng, speed, heading, accuracy, recorded_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (ride_id, user_id, lat, lng, speed, heading, accuracy, recorded_at),
        )
        self._conn.commit()
        return int(cur.lastrowid or 0)

    def pending_pings(self, ride_id: str, limit: int = 500) -> list[QueuedPing]:
        rows = self._conn.execute(
            "SELECT id, ride_id, user_id, lat, lng, speed, heading, accuracy, recorded_at"
            " FROM ping_queue WHERE ride_id = ? ORDER BY id ASC LIMIT ?",
            (ride_id, limit),
        ).fetchall()
        return [QueuedPing(*r) for r in rows]

    def rider_queue(self, ride_id: str, user_id: str) -> list[QueuedPing]:
        rows = self._conn.execute(
            "SELECT id, ride_id, user_id, lat, lng, speed, heading, accuracy, recorded_at "
            "FROM ping_queue WHERE ride_id = ? AND user_id = ? ORDER BY id LIMIT 25",
            (ride_id, user_id),
        ).fetchall()
        return [QueuedPing(*row) for row in rows]

    def acknowledge(self, ping: QueuedPing) -> None:
        self._conn.execute(
            "DELETE FROM ping_queue WHERE id = ? AND ride_id = ? AND user_id = ?",
            (ping.id, ping.ride_id, ping.user_id),
        )
        self._conn.commit()

    def pending_count(self, ride_id: str) -> int:
        row = self._conn.execute(
            "SELECT COUNT(*) FROM ping_queue WHERE ride_id = ?", (ride_id,)
        ).fetchone()
        return int(row[0]) if row else 0

    def delete_up_to(self, ride_id: str, max_id: int) -> None:
        self._conn.execute(
            "DELETE FROM ping_queue WHERE ride_id = ? AND id <= ?", (ride_id, max_id)
        )
        self._conn.commit()

    def clear_ride(self, ride_id: str) -> None:
        self._conn.execute("DELETE FROM ping_queue WHERE ride_id = ?", (ride_id,))
        self._conn.commit()

    def kv_set(self, key: str, value: str) -> None:
        self._conn.execute(
            "INSERT INTO kv_store (key, value) VALUES (?, ?)"
            " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )
        self._conn.commit()

    def kv_get(self, key: str) -> str | None:
        row = self._conn.execute("SELECT value FROM kv_store WHERE key = ?", (key,)).fetchone()
        return str(row[0]) if row else None

    def cache_route(self, ride_id: str, route_json: dict) -> None:
        self.kv_set(f"route:{ride_id}", json.dumps(route_json))

    def cached_route(self, ride_id: str) -> dict | None:
        raw = self.kv_get(f"route:{ride_id}")
        return json.loads(raw) if raw else None

    def close(self) -> None:
        self._conn.close()
