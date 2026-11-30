"""Simulate N fake riders on a real ride channel (first-class deliverable).

Usage:
    python scripts/simulate_riders.py --ride-id <uuid> --n 8 --speed 40

Spawns N asyncio riders that walk a straight test route and broadcast
`position` events to the Supabase Realtime channel `ride:{ride_id}`:
- rider 0 is the deliberate laggard (half speed → triggers left-behind alerts)
- the last rider drops offline mid-run and reconnects
- speeds configurable; positions interpolate along a generated polyline

Requires SUPABASE_URL + SUPABASE_ANON_KEY in the environment.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import random
from datetime import UTC, datetime

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("simulate_riders")


def gen_route(n_points: int = 200) -> list[tuple[float, float]]:
    # Straight ~35 km line north of Bengaluru.
    lat0, lng0 = 12.9716, 77.5946
    return [(lat0 + i * 0.0016, lng0) for i in range(n_points)]


async def fake_rider(
    rider_idx: int,
    ride_id: str,
    route: list[tuple[float, float]],
    speed_kmh: float,
    lag: bool = False,
    drop_offline: bool = False,
    duration_s: float = 120.0,
) -> None:
    from app.services.realtime_service import RealtimeService, build_position_payload

    rt = RealtimeService()
    await rt.join(ride_id)
    user_id = f"sim-rider-{rider_idx}"
    eff_speed = speed_kmh / 2 if lag else speed_kmh
    # points per 5s tick at ~40kmh ≈ 55m ≈ 0.0005deg
    step = max(1, int(eff_speed / 40.0))
    pos = 0
    ticks = int(duration_s / 5)
    for t in range(ticks):
        if drop_offline and ticks // 3 <= t <= 2 * ticks // 3:
            await asyncio.sleep(0.05)  # offline: send nothing, then reconnect
            continue
        pos = min(pos + step, len(route) - 1)
        lat, lng = route[pos]
        payload = build_position_payload(
            user_id, lat, lng, speed=eff_speed / 3.6, ts=datetime.now(UTC).isoformat()
        )
        ok = await rt.broadcast("position", payload)
        logger.info("rider=%s tick=%d pos=%d ok=%s%s", user_id, t, pos, ok,
                    " LAG" if lag else "")
        await asyncio.sleep(0.05)
    await rt.leave()


async def amain(ride_id: str, n: int, speed: float, duration_s: float) -> None:
    route = gen_route()
    tasks = []
    for i in range(n):
        tasks.append(
            fake_rider(
                i, ride_id, route, speed * random.uniform(0.9, 1.1),
                lag=(i == 0),
                drop_offline=(i == n - 1),
                duration_s=duration_s,
            )
        )
    await asyncio.gather(*tasks)


def main() -> None:
    ap = argparse.ArgumentParser(description="Simulate N riders on a ride channel.")
    ap.add_argument("--ride-id", required=True)
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--speed", type=float, default=40.0, help="base speed km/h")
    ap.add_argument("--duration", type=float, default=120.0, help="seconds to run")
    args = ap.parse_args()
    asyncio.run(amain(args.ride_id, args.n, args.speed, args.duration))


if __name__ == "__main__":
    main()
